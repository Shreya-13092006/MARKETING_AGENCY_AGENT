"""Code pre-checks before the judge, clause tagging, and required opening frames. Offline."""
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from marketing_agent.creative.judge import CreativeJudge, verdict_from_clauses  # noqa: E402
from marketing_agent.creative.media_check import is_first_second_rule, media_check, slot_limit_ms  # noqa: E402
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
    assert verdict_from_clauses([{"clause": "a", "checkable": "visible", "met": "yes"}, nc]) == "pass"
    assert verdict_from_clauses([{"clause": "a", "checkable": "visible", "met": "no"}, nc]) == "fail"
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
