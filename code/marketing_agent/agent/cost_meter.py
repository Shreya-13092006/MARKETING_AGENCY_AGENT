"""Token pricing, budget caps and the lifetime ledger (ARCHITECTURE_PLAN §6.5, guards 2-4).

- Every response's `usage` is priced from the price table in config.yaml:
  - fresh input (input - cached - cache_write) at the input rate;
  - cached and cache-write tokens at their own rates;
  - output (reasoning included) at the output rate.
  An unknown model id raises `UnknownModel`, so nothing runs unpriced.
- `check()` runs before every call. It compares spend plus the worst case for the next call
  (estimated input x input rate + max_output_tokens x output rate) against three caps:
  - lifetime: ledger total;
  - run: this run's spend;
  - case: 0.05 USD, or 0.15 USD for a terra cascade re-run.
  It raises `BudgetExceeded` naming the cap.
- The ledger (`budget_ledger.json`, git-ignored, never deleted) keeps the lifetime total across runs.
  It is rewritten atomically after every priced call.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


class BudgetExceeded(RuntimeError):
    def __init__(self, cap: str, message: str):
        super().__init__(message)
        self.cap = cap          # total | run | case | cascade_cases


class UnknownModel(KeyError):
    pass


class LedgerWriteError(OSError):
    """A priced model call could not be durably recorded; the run must stop."""


@dataclass(frozen=True)
class Price:
    input: float
    cached_input: float
    cache_write: float
    output: float           # USD per 1M tokens


def _get(obj, name, default=0):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default) or default
    return getattr(obj, name, default) or default


def usage_tokens(usage) -> dict:
    """Responses API usage (object or dict) -> plain token counts."""
    det = _get(usage, "input_tokens_details", None)
    odet = _get(usage, "output_tokens_details", None)
    return {"input": int(_get(usage, "input_tokens")), "cached": int(_get(det, "cached_tokens")),
            "cache_write": int(_get(det, "cache_write_tokens")), "output": int(_get(usage, "output_tokens")),
            "reasoning": int(_get(odet, "reasoning_tokens"))}


class CostMeter:
    _ledger_lock = threading.RLock()
    def __init__(self, prices: dict, *, total_cap: float, run_cap: float, case_cap: float, cascade_case_cap: float,
                 max_cascade_cases: int, ledger_path: Path, run_id: str, call_log: Path | None = None):
        self.prices = {m: Price(p["input"], p["cached_input"], p.get("cache_write", p["input"]), p["output"])
                       for m, p in prices.items()}
        self.total_cap, self.run_cap = float(total_cap), float(run_cap)
        self.case_cap, self.cascade_case_cap = float(case_cap), float(cascade_case_cap)
        self.max_cascade_cases = int(max_cascade_cases)
        self.ledger_path, self.run_id, self.call_log = Path(ledger_path), run_id, call_log
        self.lock = threading.Lock()
        self.run_usd = 0.0
        self.by_case: dict[str, float] = defaultdict(float)      # key: case_id, or case_id + "#cascade"
        self.cascade_cases: set[str] = set()
        self.by_model = defaultdict(lambda: {"calls": 0, "input": 0, "cached": 0, "cache_write": 0, "output": 0,
                                             "reasoning": 0, "usd": 0.0})
        self.by_purpose = defaultdict(lambda: {"calls": 0, "usd": 0.0})
        self.ledger = self._load_ledger()

    @classmethod
    def from_config(cls, cfg: dict, run_id: str, base_dir: Path, call_log: Path | None = None) -> "CostMeter":
        b = cfg["budget"]
        lp = Path(b["ledger_path"])
        return cls(cfg["prices"], total_cap=b["total_cap_usd"], run_cap=b["run_cap_usd"], case_cap=b["case_cap_usd"],
                   cascade_case_cap=b["cascade_case_cap_usd"], max_cascade_cases=b["max_cascade_cases"],
                   ledger_path=lp if lp.is_absolute() else Path(base_dir) / lp, run_id=run_id, call_log=call_log)

    # ------------------------------------------------------------------ ledger
    def _load_ledger(self) -> dict:
        if self.ledger_path.exists():
            data = json.loads(self.ledger_path.read_text(encoding="utf-8"))
            data.setdefault("lifetime_usd", 0.0); data.setdefault("runs", {})
            return data
        return {"lifetime_usd": 0.0, "runs": {}, "note": "lifetime model spend; never delete (ARCHITECTURE_PLAN §6.5)"}

    def _save_ledger(self):
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.ledger_path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(self.ledger, fh, indent=1)
                fh.write("\n")
                fh.flush()
                os.fsync(fh.fileno())
            for attempt in range(5):
                try:
                    os.replace(tmp, self.ledger_path)
                    return
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.02 * (2 ** attempt))
        except OSError as exc:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise LedgerWriteError(f"could not persist spend ledger {self.ledger_path}: {exc}") from exc

    @property
    def lifetime_usd(self) -> float:
        return float(self.ledger["lifetime_usd"])

    # ------------------------------------------------------------------ pricing
    def price_of(self, model: str) -> Price:
        if model in self.prices:
            return self.prices[model]
        for k, p in self.prices.items():          # dated snapshots such as gpt-6-luna-2026-11-30
            if model.startswith(k + "-"):
                return p
        raise UnknownModel(f"no price for model {model!r}; add it to config.yaml prices before calling it")

    def cost(self, model: str, input_tokens: int, cached: int = 0, cache_write: int = 0, output_tokens: int = 0) -> float:
        p = self.price_of(model)
        fresh = max(0, input_tokens - cached - cache_write)
        return (fresh * p.input + cached * p.cached_input + cache_write * p.cache_write + output_tokens * p.output) / 1e6

    def worst_case(self, model: str, est_input_tokens: int, max_output_tokens: int) -> float:
        p = self.price_of(model)
        return (est_input_tokens * p.input + max_output_tokens * p.output) / 1e6

    # ------------------------------------------------------------------ caps
    def _case_key(self, case_id: str, cascade: bool) -> str:
        return f"{case_id}#cascade" if cascade else case_id

    def start_cascade(self, case_id: str):
        """Register a terra re-run; refuses past max_cascade_cases."""
        with self.lock:
            if case_id in self.cascade_cases:
                return
            if len(self.cascade_cases) >= self.max_cascade_cases:
                raise BudgetExceeded("cascade_cases", f"cascade limit of {self.max_cascade_cases} cases reached")
            self.cascade_cases.add(case_id)

    def check(self, model: str, est_input_tokens: int, max_output_tokens: int, case_id: str | None = None,
              cascade: bool = False) -> float:
        """Raise BudgetExceeded if the next call could cross a cap. Returns the worst-case cost of that call."""
        nxt = self.worst_case(model, est_input_tokens, max_output_tokens)
        with self.lock:
            if self.lifetime_usd + nxt > self.total_cap:
                raise BudgetExceeded("total", f"lifetime cap ${self.total_cap:.2f}: ledger ${self.lifetime_usd:.4f} "
                                              f"+ next call up to ${nxt:.4f}")
            if self.run_usd + nxt > self.run_cap:
                raise BudgetExceeded("run", f"run cap ${self.run_cap:.2f}: run ${self.run_usd:.4f} + next call up to ${nxt:.4f}")
            if case_id is not None:
                if cascade and case_id not in self.cascade_cases:
                    raise BudgetExceeded("cascade_cases", f"{case_id} was not registered with start_cascade()")
                cap = self.cascade_case_cap if cascade else self.case_cap
                spent = self.by_case[self._case_key(case_id, cascade)]
                if spent + nxt > cap:
                    raise BudgetExceeded("case", f"case cap ${cap:.2f} for {case_id}{' (cascade)' if cascade else ''}: "
                                                 f"${spent:.4f} + next call up to ${nxt:.4f}")
        return nxt

    def would_start(self, est_case_usd: float) -> bool:
        """Before starting a new agent case: is there run and lifetime room for a typical case?"""
        return self.run_usd + est_case_usd <= self.run_cap and self.lifetime_usd + est_case_usd <= self.total_cap

    # ------------------------------------------------------------------ record
    def record(self, model: str, usage, case_id: str | None = None, purpose: str = "agent", cascade: bool = False) -> float:
        t = usage_tokens(usage)
        usd = self.cost(model, t["input"], t["cached"], t["cache_write"], t["output"])
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.lock, self._ledger_lock:
            self.run_usd += usd
            if case_id is not None:
                self.by_case[self._case_key(case_id, cascade)] += usd
            m = self.by_model[model]
            m["calls"] += 1; m["usd"] += usd
            for k in ("input", "cached", "cache_write", "output", "reasoning"):
                m[k] += t[k]
            self.by_purpose[purpose]["calls"] += 1; self.by_purpose[purpose]["usd"] += usd
            self.ledger["lifetime_usd"] = round(self.lifetime_usd + usd, 8)
            r = self.ledger["runs"].setdefault(self.run_id, {"started": now, "usd": 0.0, "calls": 0})
            r["usd"] = round(r["usd"] + usd, 8); r["calls"] += 1; r["updated"] = now
            self.ledger["updated"] = now
            self._save_ledger()
            if self.call_log:
                self.call_log.parent.mkdir(parents=True, exist_ok=True)
                with open(self.call_log, "a", encoding="utf-8", newline="\n") as fh:
                    fh.write(json.dumps({"ts": round(time.time(), 3), "model": model, "case_id": case_id, "purpose": purpose,
                                         "cascade": cascade, **t, "usd": round(usd, 8)}) + "\n")
        return usd

    def summary(self) -> dict:
        return {"total_usd": round(self.run_usd, 6), "lifetime_usd": round(self.lifetime_usd, 6),
                "caps": {"total": self.total_cap, "run": self.run_cap, "case": self.case_cap, "cascade_case": self.cascade_case_cap,
                         "max_cascade_cases": self.max_cascade_cases},
                "cascade_cases": len(self.cascade_cases),
                "by_model": {k: dict(v, usd=round(v["usd"], 6)) for k, v in self.by_model.items()},
                "by_purpose": {k: dict(v, usd=round(v["usd"], 6)) for k, v in self.by_purpose.items()},
                "cases_with_spend": len(self.by_case)}
