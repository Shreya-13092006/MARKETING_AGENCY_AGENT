"""Step 4: one unit test per gate reason code (synthetic lines, no data files, no API)."""
import sys
from pathlib import Path

import pytest

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from marketing_agent.rules.case_params import CaseParams  # noqa: E402
from marketing_agent.rules.eligibility_gate import Candidate, gate, passes_limit  # noqa: E402
from marketing_agent.rules.metrics import PairMetrics  # noqa: E402

REQ = {"objective": "cost_per_outcome", "secondary_operator": "<=", "secondary_limit_pct": 10.0}


def line(**kw):
    m = dict(ad_id="ad_1", scope_id="scope_1", region="X", eligible=True, scope_cap_usd=100.0, delivery_ids=["delivery_1"],
             spend_usd=50.0, impressions=1000, clicks=10, outcomes=10, outcome_status="confirmed", outcome_report_ids=[],
             sec_metric="m", sec_numerator=1, sec_denominator=20, sec_rate=5.0, sec_status="confirmed", sec_report_ids=[],
             sec_window_days=7)
    c = dict(primary=5.0, primary_status="confirmed", value_per_unit=None, sec_rate=5.0, sec_status="confirmed",
             meets_limit=True, limit=None, limit_class=None)
    for k, v in kw.items():
        (m if k in m and k not in c else c)[k] = v
    if "sec_rate" in kw:
        m["sec_rate"] = kw["sec_rate"]
    return Candidate(PairMetrics(**{k: m[k] for k in m}), **c)


def reasons(c, req=REQ, params=None, unknown_blocks=True):
    gate(c, req, params or CaseParams(), unknown_blocks)
    return c.reasons


def test_clean_line_is_fundable():
    c = line()
    assert reasons(c) == [] and c.fundable


@pytest.mark.parametrize("code,kw,req,params", [
    ("INELIGIBLE_SCOPE", dict(eligible=False), REQ, None),
    ("PENDING_PRIMARY", dict(outcome_status="pending", outcomes=None, primary=None, primary_status="pending"), REQ, None),
    ("UNAVAILABLE_PRIMARY", dict(outcome_status="unavailable", outcomes=None, primary=None), REQ, None),
    ("ZERO_OUTCOMES", dict(outcomes=0, primary=None, primary_status="unavailable"), REQ, None),
    ("BELOW_N", dict(outcomes=8), REQ, CaseParams(require_at_least_n=9)),
    ("VALUE_UNAVAILABLE", dict(value_per_unit=None, primary=None), dict(REQ, objective="net_value"), None),
    ("NONPOSITIVE_NET_VALUE", dict(value_per_unit=5.0, primary=0.0), dict(REQ, objective="net_value"), None),
    ("PENDING_SECONDARY", dict(sec_rate=None, sec_status="pending", meets_limit=None), REQ, None),
    ("UNAVAILABLE_SECONDARY", dict(sec_rate=None, sec_status="unavailable", meets_limit=None), REQ, None),
    ("FAILS_LIMIT", dict(sec_rate=12.0, meets_limit=False), REQ, None),
    ("ZERO_LIMIT", dict(limit_class="blocked_zero"), REQ, None),
    ("SLOT_RULE_FAIL", dict(creative_verdict="fail"), REQ, None),
    ("SLOT_RULE_UNKNOWN", dict(creative_verdict="unknown"), REQ, None),
])
def test_reason_code(code, kw, req, params):
    c = line(**kw)
    r = reasons(c, req, params)
    assert code in r and not c.fundable, r


@pytest.mark.parametrize("code,base,params", [
    ("FAILS_BASE_GUARDRAIL", {"meets": False, "numerator": 3}, None),
    ("BASE_GUARDRAIL_UNKNOWN", {"meets": None, "numerator": None}, None),
    ("BASE_EVENTS_NOT_ZERO", {"meets": True, "numerator": 1}, CaseParams(require_zero_base_events=True)),
])
def test_audit_floor_base_guardrail(code, base, params):
    c = line()
    c.m.base_guardrail = base
    r = reasons(c, dict(REQ, secondary_operator=">=", secondary_limit_pct=90.0), params)
    assert code in r and not c.fundable, r


def test_unknown_creative_only_blocks_when_configured():
    c = line(creative_verdict="unknown")
    assert reasons(c, unknown_blocks=False) == [] and c.fundable


@pytest.mark.parametrize("rate,op,limit,ok", [(10.0, "<=", 10.0, True), (10.01, "<=", 10.0, False),
                                              (95.0, ">=", 95.0, True), (94.99, ">=", 95.0, False)])
def test_passes_limit_is_inclusive(rate, op, limit, ok):
    assert passes_limit(rate, op, limit) is ok
