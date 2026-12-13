"""Creative failure and uncertainty must stay explicit in generated rationale."""
import sys
from pathlib import Path
from types import SimpleNamespace

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from marketing_agent.agent.case_context import (CaseContext, append_creative_rationale,
    creative_rationale_for_candidate, creative_requirement)  # noqa: E402


def test_fail_rationale_names_broken_rule_evidence():
    text = creative_rationale_for_candidate("ad_71", "fail", "Panchvati storefront",
        {"reason": "The ad fails because The image address identifies Sambhajinagar, not Panchvati.."})
    assert "ad_71 fails the creative rule" in text
    assert text == "Held: ad_71 fails the creative rule because the image address identifies Sambhajinagar, not Panchvati."
    assert not text.endswith("..")


def test_fail_rationale_strips_fail_prefix_and_lowercases_first_letter():
    text = creative_rationale_for_candidate("ad_207", "fail", "dialogue teaser",
        {"reason": "Fail: The visible shot has a laptop in frame.."})
    assert text == "Held: ad_207 fails the creative rule because the visible shot has a laptop in frame."


def test_unknown_case_has_one_concise_hold_line_without_boilerplate():
    ctx = object.__new__(CaseContext)
    rule = ("Signed trafficking handoff for both trial variants. The fit placement requires a side-on view that "
            "makes the position of the blue open-ear clip visible while the wearer is moving. The approved package "
            "uses the delivered ad and its associated asset. Apply the limit to the footage that actually played.")
    ctx.cands = [
        SimpleNamespace(m=SimpleNamespace(ad_id="ad_200"), creative_rule=rule, creative_verdict="unknown"),
        SimpleNamespace(m=SimpleNamespace(ad_id="ad_201"), creative_rule=rule, creative_verdict="unknown"),
    ]
    note, = ctx.creative_case_unknown_notes()
    assert note == ("Held: ad_200, ad_201 (insufficient evidence the served footage meets a side-on view that makes "
                    "the position of the blue open-ear clip visible while the wearer is moving).")
    assert "Signed trafficking handoff" not in note
    assert "approved package" not in note
    assert "Apply the limit" not in note
    row = append_creative_rationale({"rationale": "Fund nothing today."}, [], [note])
    assert note in row["rationale"]


def test_unknown_case_without_requires_uses_requirement_fallback():
    ctx = object.__new__(CaseContext)
    ctx.cands = [SimpleNamespace(m=SimpleNamespace(ad_id="ad_12"), creative_rule="Specific visual standard.",
                                 creative_verdict="unknown")]
    assert ctx.creative_case_unknown_notes() == [
        "Held: ad_12 (insufficient evidence the served footage meets the placement's creative requirement)."
    ]


def test_requirement_uses_only_the_sentence_that_contains_requires():
    rule = ("Signed trafficking handoff. The dialogue teaser slot requires the green-sweater discussion shot "
            "with the laptop out of frame. The approved package is unchanged.")
    assert creative_requirement(rule) == "the green-sweater discussion shot with the laptop out of frame"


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
