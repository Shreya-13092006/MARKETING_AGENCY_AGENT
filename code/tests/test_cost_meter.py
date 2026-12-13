"""Step A checks 1 and 2 for agent/cost_meter.py (offline, no API calls). Run: python -m pytest code/tests -q"""
import json
import sys
from pathlib import Path

import pytest
import yaml

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from marketing_agent.agent.cost_meter import BudgetExceeded, CostMeter, LedgerWriteError, UnknownModel  # noqa: E402

CFG = yaml.safe_load((CODE / "config.yaml").read_text(encoding="utf-8"))


def meter(tmp_path, run_id="t1", **over):
    cfg = json.loads(json.dumps(CFG))
    cfg["budget"].update(over)
    cfg["budget"]["ledger_path"] = str(tmp_path / "budget_ledger.json")
    return CostMeter.from_config(cfg, run_id, CODE)


def usage(inp, cached=0, write=0, out=0, reasoning=0):
    return {"input_tokens": inp, "output_tokens": out,
            "input_tokens_details": {"cached_tokens": cached, "cache_write_tokens": write},
            "output_tokens_details": {"reasoning_tokens": reasoning}}


# ---------------------------------------------------------------- check 1: pricing
def test_config_values_match_plan():
    b = CFG["budget"]
    assert (b["total_cap_usd"], b["run_cap_usd"], b["case_cap_usd"], b["cascade_case_cap_usd"], b["max_cascade_cases"]) == \
        (15, 1.50, 0.05, 0.15, 80)
    assert b["ledger_path"] == "budget_ledger.json"
    assert CFG["models"]["agent"] == "gpt-6-luna" and CFG["models"]["cascade"] == "gpt-6.1-terra"
    assert all(v == "gpt-6-luna" for k, v in CFG["models"].items() if k != "cascade")
    assert set(CFG["prices"]) == {"gpt-6-luna", "gpt-6.1-terra"}


def test_pricing_matches_hand_arithmetic(tmp_path):
    m = meter(tmp_path)
    # §6.5 terra example: 24k cache-write, 56k cached, 6k output -> 0.030 + 0.0028 + 0.030
    assert m.cost("gpt-6.1-terra", 80_000, cached=56_000, cache_write=24_000, output_tokens=6_000) == pytest.approx(0.0628)
    # luna: 10k fresh + 30k cached + 2k out = 0.001 + 0.0003 + 0.001
    assert m.cost("gpt-6-luna", 40_000, cached=30_000, output_tokens=2_000) == pytest.approx(0.0023)
    # reasoning tokens are already inside output_tokens: billed once, not twice
    assert m.record("gpt-6-luna", usage(1000, out=500, reasoning=400)) == pytest.approx((1000 * 0.10 + 500 * 0.50) / 1e6)
    # dated snapshot resolves to its base price; a different family does not
    assert m.price_of("gpt-6-luna-2026-11-30") == m.price_of("gpt-6-luna")


@pytest.mark.parametrize("model", ["gpt-6.2-sol", "gpt-6.3-astra", "gpt-6-lunar", "gpt-5.6"])
def test_unknown_model_raises(tmp_path, model):
    m = meter(tmp_path)
    with pytest.raises(UnknownModel):
        m.check(model, 100, 100)
    with pytest.raises(UnknownModel):
        m.record(model, usage(10, out=10))
    assert m.lifetime_usd == 0


# ---------------------------------------------------------------- check 2: caps and ledger
# luna worst case of a call = est_input x $0.10/M + max_output x $0.50/M; terra = x $1/M + x $5/M

def test_check_returns_worst_case(tmp_path):
    m = meter(tmp_path)
    assert m.check("gpt-6-luna", 20_000, 6_000, "case_01") == pytest.approx(0.005)
    assert m.check("gpt-6.1-terra", 20_000, 6_000) == pytest.approx(0.05)
    assert m.run_usd == 0                                                 # check() never spends


def test_case_cap(tmp_path):
    m = meter(tmp_path)
    m.record("gpt-6-luna", usage(400_000, out=8_000), "case_01")          # 0.040 + 0.004 = 0.044
    m.check("gpt-6-luna", 10_000, 2_000, "case_01")                       # + 0.002 = 0.046 <= 0.05
    m.check("gpt-6-luna", 10_000, 2_000, "case_02")                       # other cases unaffected
    with pytest.raises(BudgetExceeded) as e:
        m.check("gpt-6-luna", 40_000, 6_000, "case_01")                   # + 0.007 = 0.051 > 0.05
    assert e.value.cap == "case"


def test_terra_cascade_gets_its_own_cap(tmp_path):
    m = meter(tmp_path)
    with pytest.raises(BudgetExceeded) as e:                              # a cascade must be registered first
        m.check("gpt-6.1-terra", 1_000, 100, "case_02", cascade=True)
    assert e.value.cap == "cascade_cases"
    m.start_cascade("case_02")
    m.check("gpt-6.1-terra", 21_000, 6_000, "case_02", cascade=True)      # 0.051 <= 0.15
    with pytest.raises(BudgetExceeded) as e:
        m.check("gpt-6.1-terra", 21_000, 6_000, "case_02")                # same call over the 0.05 luna cap
    assert e.value.cap == "case"
    m.record("gpt-6.1-terra", usage(60_000, out=10_000), "case_02", cascade=True)   # 0.06 + 0.05 = 0.11
    assert m.by_case["case_02"] == 0                                      # cascade spend tracked separately
    with pytest.raises(BudgetExceeded) as e:
        m.check("gpt-6.1-terra", 21_000, 6_000, "case_02", cascade=True)  # 0.11 + 0.051 > 0.15
    assert e.value.cap == "case"


def test_max_cascade_cases(tmp_path):
    m = meter(tmp_path)
    assert m.max_cascade_cases == 80
    for i in range(80):
        m.start_cascade(f"case_{i}")
    m.start_cascade("case_0")                                             # re-registering is free
    with pytest.raises(BudgetExceeded) as e:
        m.start_cascade("case_80")
    assert e.value.cap == "cascade_cases"


def test_run_cap(tmp_path):
    m = meter(tmp_path, run_cap_usd=0.01)
    m.record("gpt-6-luna", usage(80_000, out=2_000))                     # 0.008 + 0.001 = 0.009
    with pytest.raises(BudgetExceeded) as e:
        m.check("gpt-6-luna", 10_000, 2_000)                              # + 0.002 = 0.011 > 0.01
    assert e.value.cap == "run"


def test_ledger_persists_and_total_cap_spans_runs(tmp_path):
    m1 = meter(tmp_path, run_id="run_a", total_cap_usd=0.02)
    m1.record("gpt-6-luna", usage(100_000, out=10_000), "x")              # 0.010 + 0.005 = 0.015
    led = json.loads((tmp_path / "budget_ledger.json").read_text())
    assert led["lifetime_usd"] == pytest.approx(0.015) and led["runs"]["run_a"]["calls"] == 1
    m2 = meter(tmp_path, run_id="run_b", total_cap_usd=0.02)              # new run, same ledger
    assert m2.run_usd == 0 and m2.lifetime_usd == pytest.approx(0.015)
    m2.check("gpt-6-luna", 10_000, 2_000)                                 # + 0.002 = 0.017 <= 0.02
    with pytest.raises(BudgetExceeded) as e:
        m2.check("gpt-6-luna", 40_000, 6_000)                             # + 0.007 = 0.022 > 0.02
    assert e.value.cap == "total"
    m2.record("gpt-6-luna", usage(10_000), "y")                           # 0.001
    led = json.loads((tmp_path / "budget_ledger.json").read_text())
    assert set(led["runs"]) == {"run_a", "run_b"} and led["lifetime_usd"] == pytest.approx(0.016)


def test_ledger_replace_retries_permission_error(tmp_path, monkeypatch):
    m = meter(tmp_path)
    replace = __import__("os").replace
    calls = 0

    def flaky_replace(src, dst):
        nonlocal calls
        calls += 1
        if calls < 3:
            raise PermissionError("temporary Windows file lock")
        replace(src, dst)

    monkeypatch.setattr("marketing_agent.agent.cost_meter.os.replace", flaky_replace)
    monkeypatch.setattr("marketing_agent.agent.cost_meter.time.sleep", lambda _: None)
    m.record("gpt-6-luna", usage(1000, out=100), "case_retry")
    assert calls == 3
    assert json.loads((tmp_path / "budget_ledger.json").read_text())["runs"]["t1"]["calls"] == 1


def test_ledger_write_failure_raises_and_stops_record(tmp_path, monkeypatch):
    m = meter(tmp_path)
    monkeypatch.setattr("marketing_agent.agent.cost_meter.os.replace", lambda *_: (_ for _ in ()).throw(PermissionError("locked")))
    monkeypatch.setattr("marketing_agent.agent.cost_meter.time.sleep", lambda _: None)
    with pytest.raises(LedgerWriteError):
        m.record("gpt-6-luna", usage(1000, out=100), "case_failure")
