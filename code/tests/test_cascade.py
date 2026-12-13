"""Cascade doubt and safety checks; no model calls."""
import sys
from pathlib import Path

import pytest

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from marketing_agent.agent.cascade import accepted_terra_row, needs_escalation  # noqa: E402
from marketing_agent.agent.cost_meter import BudgetExceeded, CostMeter  # noqa: E402
import yaml  # noqa: E402


@pytest.mark.parametrize("state,reason", [
    ({"rejections": 2, "status": "ok"}, "REVISED_TWICE"),
    ({"rejections": 0, "status": "ERROR"}, "FELL_BACK"),
    ({"rejections": 0, "status": "NO_SUBMIT"}, "FELL_BACK"),
])
def test_escalation_reasons(state, reason):
    assert needs_escalation(state) == reason


def test_no_escalation_when_stable():
    assert needs_escalation({"rejections": 0, "status": "ok"}) is None


def test_exactly_one_validator_rejection_does_not_escalate():
    assert needs_escalation({"rejections": 1, "status": "ok"}) is None


def test_budget_fallback_is_not_escalated():
    assert needs_escalation({"rejections": 0, "status": "BUDGET"}) is None


def test_rejected_terra_plan_keeps_rules_only_row():
    rules = {"source": "rules-only"}
    assert accepted_terra_row({"source": "terra"}, rules, False) is rules


def test_max_cascade_cases_respected(tmp_path):
    cfg = yaml.safe_load((CODE / "config.yaml").read_text(encoding="utf-8"))
    cfg["budget"]["max_cascade_cases"] = 1
    cfg["budget"]["ledger_path"] = str(tmp_path / "ledger.json")
    meter = CostMeter.from_config(cfg, "cascade-test", CODE)
    meter.start_cascade("case_a")
    with pytest.raises(BudgetExceeded) as exc:
        meter.start_cascade("case_b")
    assert exc.value.cap == "cascade_cases"
