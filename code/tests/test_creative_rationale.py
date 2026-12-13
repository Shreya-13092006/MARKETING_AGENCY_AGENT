"""Creative failure and uncertainty must stay explicit in generated rationale."""
import sys
from pathlib import Path
from types import SimpleNamespace

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from marketing_agent.agent.case_context import (CaseContext, append_creative_rationale,
    creative_rationale_for_candidate)  # noqa: E402


def test_fail_rationale_names_broken_rule_evidence():
    text = creative_rationale_for_candidate("ad_71", "fail", "Panchvati storefront", 
        {"reason": "the image address identifies Sambhajinagar, not Panchvati"})
    assert "ad_71 fails the creative rule" in text
    assert "image address identifies Sambhajinagar" in text


def test_unknown_rationale_says_insufficient_evidence_and_rule_need():
    text = creative_rationale_for_candidate("ad_206", "unknown",
        "Show the green-sweater discussion shot with the laptop out of frame in the video.", {})
    assert text == "held: insufficient evidence that Show the green-sweater discussion shot with the laptop out of frame in the video (ad ad_206)."


def test_unknown_case_without_a_pass_has_case_level_hold_wording():
    ctx = object.__new__(CaseContext)
    ctx.cands = [SimpleNamespace(creative_rule="Show a green-sweater discussion shot.", creative_verdict="unknown")]
    note, = ctx.creative_case_unknown_notes()
    assert note == "held: insufficient evidence; no ad could be confirmed to meet Show a green-sweater discussion shot."
    row = append_creative_rationale({"rationale": "Fund nothing today."}, [], [note])
    assert note in row["rationale"]
    assert "no ad could be confirmed to meet Show a green-sweater discussion shot" in row["rationale"]


def test_case_level_unknown_hold_is_suppressed_when_an_ad_passes():
    ctx = object.__new__(CaseContext)
    ctx.cands = [
        SimpleNamespace(creative_rule="Rule A", creative_verdict="unknown"),
        SimpleNamespace(creative_rule="Rule B", creative_verdict="pass"),
    ]
    assert ctx.creative_case_unknown_notes() == []


def test_pass_adds_no_creative_rationale():
    before = "Fund ad_1 $10."
    row = append_creative_rationale({"rationale": before}, [], [])
    assert row["rationale"] == before


def test_adding_unknown_wording_does_not_change_any_amounts():
    before = {"allocations_json": "[{\"ad_variant_id\":\"ad_1\",\"amount_usd\":10}]",
              "unallocated_budget_usd": 5, "rationale": "Fund ad_1 $10."}
    after = append_creative_rationale(before, ["held: insufficient evidence that show X."])
    assert after["allocations_json"] == before["allocations_json"]
    assert after["unallocated_budget_usd"] == before["unallocated_budget_usd"]
