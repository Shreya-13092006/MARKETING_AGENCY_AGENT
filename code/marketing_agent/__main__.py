"""CLI: python -m marketing_agent {run,extract-creatives,evaluate}  (or python code/main.py ...)."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from .agent.case_context import CaseContext
from .agent.cost_meter import CostMeter
from .agent.rules_only_planner import plan_row
from .creative.creative_facts import CreativeFacts
from .creative.judge import CreativeJudge
from .creative.service import apply_creative_verdicts
from .data_access.case_store import Store
from .output.csv_writer import write_csv
from .output.submission_checks import check_plan
from .settings import CODE_DIR, REPO_DIR, load_settings


def _case_ids(store: Store, split: str, cases: list[str] | None, limit: int | None) -> list[str]:
    if cases:
        ids = cases
    else:
        ids = [c for c, r in store.requests.items() if split == "all" or r["split"] == split]
    return ids[:limit] if limit else ids


def _meter(s, run_dir: Path) -> CostMeter:
    """Caps and the lifetime ledger come from config.yaml (§6.5); per-call lines go to the run folder."""
    return CostMeter.from_config(s.cfg, run_dir.name, CODE_DIR, call_log=run_dir / "calls.jsonl")


def cmd_run(a):
    s = load_settings()
    store = Store(s.dataset_dir)
    run_id = a.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ("-rules" if a.rules_only else "-agent")
    run_dir = s.runs_dir / run_id
    (run_dir / "traces").mkdir(parents=True, exist_ok=True)
    ids = _case_ids(store, a.split, a.cases, a.limit)
    use_model = not a.rules_only
    if use_model and not os.environ.get("OPENAI_API_KEY"):
        print("OPENAI_API_KEY not set; running rules-only.", file=sys.stderr)
        use_model = False
    meter = _meter(s, run_dir)
    model = s.cfg["models"]["agent"]          # luna; terra only through the cascade (§6.4)
    facts = CreativeFacts(s.media_dir, s.creative_cache_dir, s.prompts_dir)
    judge = CreativeJudge(s.creative_cache_dir, s.prompts_dir)
    client = None
    if use_model:
        from .agent.model_client import ModelClient
        client = ModelClient(meter, s.cfg.get("reasoning_effort", "low"), s.cfg.get("max_output_tokens", 6000))
    if a.dry_run:
        est = {"cases": len(ids), "model": model if use_model else None,
               "approx_usd": round(len(ids) * 0.007, 2) if use_model else 0.0,
               "ledger_lifetime_usd": round(meter.lifetime_usd, 4), "caps": meter.summary()["caps"]}
        print(json.dumps(est)); return 0
    system_prompt = (s.prompts_dir / "agent_system.md").read_text(encoding="utf-8")
    creative_model = s.cfg["models"]["creative"]

    def one(cid):
        ctx = CaseContext.build(store, cid, s.cfg)
        apply_creative_verdicts(ctx, facts, judge, client if (use_model and a.judge_creatives) else None, creative_model, creative_model)
        if not use_model:
            row = plan_row(ctx); info = {"case_id": cid, "status": "rules_only"}
            _write_rules_trace(run_dir / "traces" / f"{cid}.jsonl", ctx, row)
        else:
            from .agent.agent_loop import run_case
            from .tools.registry import ToolRegistry
            reg = ToolRegistry(ctx, facts, judge, client if a.judge_creatives else None, creative_model)
            row, info = run_case(ctx, client, model, system_prompt, reg, run_dir / "traces" / f"{cid}.jsonl",
                                 s.cfg["loop"]["max_steps"])
        probs = check_plan(ctx, row)
        if probs:   # never write a row that breaks a hard rule: fall back to the deterministic plan
            info["check_problems"] = probs
            row = plan_row(ctx)
            info["status"] = info["status"] + "+fallback"
        info["usd"] = round(meter.by_case.get(cid, 0.0), 5)
        return row, info

    rows, infos = {}, []
    t0 = time.time()
    workers = 1 if not use_model else max(1, int(a.concurrency or s.cfg["loop"]["concurrency"]))
    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(one, cid): cid for cid in ids}
        for i, f in enumerate(as_completed(futs), 1):
            cid = futs[f]
            try:
                row, info = f.result()
            except Exception as e:  # noqa: BLE001
                ctx = CaseContext.build(store, cid, s.cfg)
                row, info = plan_row(ctx), {"case_id": cid, "status": "CRASH+fallback", "error": f"{type(e).__name__}: {e}"}
            rows[cid] = row; infos.append(info)
            if use_model and (i % 10 == 0 or i == len(ids)):
                print(f"[{i}/{len(ids)}] ${meter.run_usd:.3f}", file=sys.stderr)
    ordered = [rows[c] for c in ids]
    out = write_csv(ordered, run_dir / "output.csv")
    manifest = {"run_id": run_id, "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "mode": "agent" if use_model else "rules_only", "model": model if use_model else None, "split": a.split,
                "cases": len(ids), "seconds": round(time.time() - t0, 1), "cost": meter.summary(),
                "statuses": _count(i["status"] for i in infos), "case_info": sorted(infos, key=lambda x: ids.index(x["case_id"]))}
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(f"wrote {out} ({len(ordered)} rows); statuses {manifest['statuses']}; cost ${meter.run_usd:.4f}")
    if a.split == "scored" and not a.cases and not a.limit and not a.no_publish:
        shutil.copyfile(out, REPO_DIR / "output.csv")
        print(f"published {REPO_DIR / 'output.csv'}")
    return 0


def _count(it):
    d = {}
    for x in it:
        d[x] = d.get(x, 0) + 1
    return d


def _write_rules_trace(path: Path, ctx, row):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        rec = {"case_id": ctx.req["case_id"], "kind": "rules_only", "as_of": ctx.req["as_of"],
               "params": ctx.params.model_dump(exclude_defaults=True),
               "gate": [{"line": list(c.key), "fundable": c.fundable, "reasons": c.reasons} for c in ctx.cands],
               "allocation_mode": ctx.allocation.mode, "flags": ctx.allocation.flags,
               "creative": {f"{k[0]}|{k[1]}": v for k, v in ctx.creative_notes.items()},
               "allocations": row["allocations_json"], "unallocated": row["unallocated_budget_usd"]}
        fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")


def cmd_extract(a):
    """Extract creative facts for every media file referenced by a content-rule line, then judge the rules."""
    s = load_settings()
    store = Store(s.dataset_dir)
    run_dir = s.runs_dir / ("creative-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    meter = _meter(s, run_dir)
    meter.case_cap = meter.run_cap           # offline extraction is not a case; the run and lifetime caps still apply
    from .agent.model_client import ModelClient
    client = ModelClient(meter, "low", 4000)
    facts = CreativeFacts(s.media_dir, s.creative_cache_dir, s.prompts_dir)
    judge = CreativeJudge(s.creative_cache_dir, s.prompts_dir)
    m = s.cfg["models"]["creative"]
    ids = _case_ids(store, a.split, a.cases, a.limit)
    todo = []
    for cid in ids:
        ctx = CaseContext.build(store, cid, s.cfg)
        if any(c.creative_rule and c.m.eligible and c.m.outcome_status == "confirmed" for c in ctx.cands):
            todo.append(cid)
    if a.dry_run:
        n_media = len({p for cid in todo for c in CaseContext.build(store, cid, s.cfg).cands if c.creative_rule
                       for p in store.media_paths(c.m.ad_id)})
        print(json.dumps({"cases_with_rules": len(todo), "media_files": n_media})); return 0
    verdicts = {}
    for i, cid in enumerate(todo, 1):
        ctx = CaseContext.build(store, cid, s.cfg)
        res = apply_creative_verdicts(ctx, facts, judge, client, m, m)
        verdicts[cid] = {f"{k[0]}|{k[1]}": v["verdict"] for k, v in res.items()}
        print(f"[{i}/{len(todo)}] {cid} {verdicts[cid]} ${meter.run_usd:.3f}", file=sys.stderr)
    (run_dir / "verdicts.json").write_text(json.dumps({"cost": meter.summary(), "verdicts": verdicts}, indent=1), encoding="utf-8")
    print(f"judged {len(todo)} cases; cost ${meter.run_usd:.4f}; {run_dir / 'verdicts.json'}")
    return 0


def cmd_evaluate(a):
    from evaluation.main import main as eval_main
    argv = ["--output", a.output] + (["--run-dir", a.run_dir] if a.run_dir else [])
    return eval_main(argv)


def main(argv=None):
    p = argparse.ArgumentParser(prog="marketing_agent")
    sub = p.add_subparsers(dest="cmd")
    r = sub.add_parser("run", help="plan every request and write output.csv")
    r.add_argument("--rules-only", action="store_true", help="no model calls (deterministic planner)")
    r.add_argument("--split", default="scored", choices=["scored", "sample", "all"])
    r.add_argument("--cases", nargs="*")
    r.add_argument("--limit", type=int)
    r.add_argument("--concurrency", type=int)
    r.add_argument("--run-id")
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--no-publish", action="store_true", help="do not copy output.csv to the repository root")
    r.add_argument("--judge-creatives", action=argparse.BooleanOptionalAction, default=True,
                   help="let the model extract/judge creatives missing from the cache")
    e = sub.add_parser("extract-creatives", help="offline creative facts + rule verdicts (cached)")
    e.add_argument("--split", default="all", choices=["scored", "sample", "all"])
    e.add_argument("--cases", nargs="*"); e.add_argument("--limit", type=int); e.add_argument("--dry-run", action="store_true")
    v = sub.add_parser("evaluate", help="score an output.csv and write evaluation/evaluation.md")
    v.add_argument("--output", default=str(REPO_DIR / "output.csv")); v.add_argument("--run-dir")
    a = p.parse_args(argv if argv is not None else (sys.argv[1:] or ["run"]))
    return {"run": cmd_run, "extract-creatives": cmd_extract, "evaluate": cmd_evaluate}[a.cmd or "run"](a)


if __name__ == "__main__":
    sys.exit(main())
