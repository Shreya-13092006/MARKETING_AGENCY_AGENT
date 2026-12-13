"""Code pre-checks before the judge, clause tagging, and required opening frames. Offline."""
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from marketing_agent.creative.judge import CreativeJudge, verdict_from_clauses  # noqa: E402
from marketing_agent.creative.media_check import is_first_second_rule, is_legible_rule, media_check, rule_core, slot_limit_ms  # noqa: E402
from marketing_agent.creative.video_frames import pick_timestamps  # noqa: E402

VID, IMG = "m/a.mp4", "m/a.jpg"


def test_video_rule_without_video_fails():
    assert media_check("Show a working pickup-time choice in the video itself.", [], None)[0] == "fail"
    assert media_check("Show a working pickup-time choice in the video itself.", [IMG], None)[0] == "fail"
    assert media_check("Show a working pickup-time choice in the video itself.", [VID], 10005)[0] is None


def test_caption_only_with_media_fails():
    rule = "Inventory confirmed a caption-only placement. Send no attached image or video."
    assert media_check(rule, [VID], 10005)[0] == "fail"
    v, rows = media_check(rule, [], None)
    assert v is None and rows[0]["met"] == "yes"


def test_image_count_from_files():
    assert media_check("The paid unit accepts exactly one image.", [IMG], None)[0] is None
    assert media_check("The paid unit accepts exactly one image.", [IMG, "m/b.jpg"], None)[0] == "fail"
    assert media_check("Swipe inventory is signed for the full gallery.", [IMG], None)[0] == "fail"
    assert media_check("Swipe inventory is signed for the full gallery.", [IMG, "m/b.jpg"], None)[0] is None


def test_slot_length_uses_played_length():
    rule = "The publisher has sold a maximum 4-second video slot. The played portion must fit the slot."
    assert slot_limit_ms(rule) == 4000
    assert media_check(rule, [VID], 3900)[0] is None       # file is 10 s, but only 3.9 s played
    assert media_check(rule, [VID], 10005)[0] == "fail"
    assert media_check(rule, [VID], None)[1][-1]["met"] == "cannot_tell"


def test_first_second_frames():
    assert is_first_second_rule("During the first second, show the gift promise.")
    assert not is_first_second_rule("Show the order-ahead message.")
    ts = pick_timestamps(6059, [0, 1500, 3300], required=[0, 500, 1000])
    assert {0, 500, 1000} <= set(ts) and len(ts) <= 14


def test_only_visible_clauses_decide():
    nc = {"clause": "destination unchanged", "checkable": "not_checkable", "met": "skipped"}
    assert verdict_from_clauses([{"clause": "a", "checkable": "visible", "met": "yes", "method": "model"}, nc]) == "pass"
    assert verdict_from_clauses([{"clause": "a", "checkable": "visible", "met": "no"}, nc]) == "fail"
    # code checks alone never make a pass: at least one model-judged visible yes is needed
    assert verdict_from_clauses([{"clause": "video file", "checkable": "visible", "met": "yes", "method": "code"}, nc]) == "unknown"
    assert verdict_from_clauses([{"clause": "a", "checkable": "visible", "met": "cannot_tell"}, nc]) == "unknown"
    assert verdict_from_clauses([nc]) == "unknown"


class FakeClient:
    calls = 0

    def json(self, model, prompt, schema, **kw):
        FakeClient.calls += 1
        return {"clauses": [{"clause": "pickup-time choice shown", "checkable": "visible", "met": "yes", "evidence": "t=5836"},
                            {"clause": "the choice works", "checkable": "not_checkable", "met": "cannot_tell", "evidence": "n/a"}],
                "reason": "r"}, None


def test_judge_skips_not_checkable_and_lists_them(tmp_path):
    (tmp_path / "judge_creative.md").write_text("p", encoding="utf-8")
    j = CreativeJudge(tmp_path, tmp_path)
    ad = {"ad_id": "ad_13", "ad_copy": "c", "cta": "Install Now"}
    facts = [{"media_path": VID, "kind": "video", "sha256": "x", "duration_ms": 10005, "frames": [{"t_ms": 5836}]}]
    v = j.judge("Show a working pickup-time choice in the video itself.", ad, facts, 10005, FakeClient(), "gpt-6-luna",
                media_paths=[VID])
    assert v["verdict"] == "pass" and v["not_checked"] == ["the choice works"]
    assert [r["met"] for r in v["requirements"] if r["checkable"] == "not_checkable"] == ["skipped"]
    before = FakeClient.calls
    v2 = j.judge("Show a working pickup-time choice in the video itself.", dict(ad, ad_id="ad_12"), [], None, FakeClient(),
                 "gpt-6-luna", media_paths=[])
    assert v2["verdict"] == "fail" and v2["method"] == "code:media" and FakeClient.calls == before


PAPER = ("Signed trafficking handoff for both trial variants in this placement. {} "
         "Apply the limit to the footage that actually played in this placement. "
         "The approved package uses the delivered ad and its associated asset, caption, and CTA.")


def test_rule_core_strips_paperwork():
    assert rule_core(PAPER.format("The still must show a light upper.")) == "The still must show a light upper."
    assert rule_core("Cross-check this unit against the same placement sign-off. Use one cup.") == "Use one cup."
    assert rule_core("Check the media as served. A preview master is available for production reference. Show X.") == "Show X."


def test_paperwork_words_never_trigger_a_media_rule():
    # "footage" sits only in a paperwork sentence: an image ad must not fail as "needs video"
    v, rows = media_check(PAPER.format("The still must show a light upper."), [IMG], None)
    assert v is None and not any(r["pattern"] == "NEEDS_VIDEO" for r in rows)


def test_fail_rows_name_the_regex_and_match():
    v, rows = media_check("Show a working pickup-time choice in the video itself.", [], None)
    assert v == "fail" and rows[-1]["pattern"] == "NEEDS_VIDEO" and rows[-1]["matched"] == "video"


def test_legible_rule_detection():
    assert is_legible_rule("The price and qualifier must be legible on screen.")
    assert is_legible_rule("A Fold8 screen explicitly labeled Quick Share.")
    assert not is_legible_rule(PAPER.format("Show the shared meal table."))
