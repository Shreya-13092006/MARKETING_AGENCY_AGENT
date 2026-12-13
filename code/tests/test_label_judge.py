"""Label rules ('Placement approval requires the shipped creative to use <label>'): one call judges all candidate
ads of a case and at most one passes. Offline: a fake client stands in for the API."""
import sys
from pathlib import Path

import pytest

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from marketing_agent.creative.judge import LabelJudge, label_schema  # noqa: E402

ADS = [{"ad": {"ad_id": "ad_09", "ad_copy": "Watch", "cta": "Shop Now"}, "facts": [{"sha256": "a", "summary": "watch close-up"}], "played_ms": None},
       {"ad": {"ad_id": "ad_11", "ad_copy": "AirPods", "cta": "Shop Now"}, "facts": [{"sha256": "b", "summary": "headphones"}], "played_ms": None}]


class FakeClient:
    def __init__(self, choice):
        self.choice, self.calls = choice, 0

    def json(self, model, prompt, schema, **kw):
        self.calls += 1
        assert schema["properties"]["choice"]["enum"] == ["ad_09", "ad_11", "none", "unsure"]
        return {"per_ad": [{"ad_id": "ad_09", "matches_label": "yes", "evidence": "close-up of the watch face"},
                           {"ad_id": "ad_11", "matches_label": "no", "evidence": "headphones only"}],
                "choice": self.choice, "reason": "r"}, None


# per_ad says ad_09 matches (yes) and ad_11 does not (no)
@pytest.mark.parametrize("choice,expected", [("ad_09", {"ad_09": "pass", "ad_11": "fail"}),
                                             ("ad_11", {"ad_09": "fail", "ad_11": "fail"}),     # chosen but its own match is "no"
                                             ("none", {"ad_09": "unknown", "ad_11": "fail"}),   # "none" contradicts ad_09's "yes"
                                             ("unsure", {"ad_09": "unknown", "ad_11": "unknown"})])
def test_one_call_at_most_one_pass(tmp_path, choice, expected):
    (tmp_path / "judge_label.md").write_text("prompt", encoding="utf-8")
    j = LabelJudge(tmp_path, tmp_path)
    fc = FakeClient(choice)
    out = j.judge("Apple Watch close-up", ADS, fc, "gpt-6-luna", "case_132")
    assert {a: v["verdict"] for a, v in out.items()} == expected
    assert sum(v["verdict"] == "pass" for v in out.values()) <= 1
    assert fc.calls == 1
    again = j.judge("Apple Watch close-up", ADS, fc, "gpt-6-luna", "case_132")   # cached: no second call
    assert fc.calls == 1 and {a: v["verdict"] for a, v in again.items()} == expected


def test_missing_facts_is_unknown_without_a_call(tmp_path):
    (tmp_path / "judge_label.md").write_text("prompt", encoding="utf-8")
    fc = FakeClient("ad_09")
    out = LabelJudge(tmp_path, tmp_path).judge("x", [ADS[0], dict(ADS[1], facts=[None])], fc, "gpt-6-luna")
    assert all(v["verdict"] == "unknown" for v in out.values()) and fc.calls == 0


def test_schema_is_strict():
    s = label_schema(["ad_1", "ad_2"])
    assert s["additionalProperties"] is False and set(s["required"]) == {"per_ad", "choice", "reason"}


def test_label_prompt_allows_theme_in_copy_and_explanatory_copy():
    prompt = (CODE / "marketing_agent" / "prompts" / "judge_label.md").read_text(encoding="utf-8").lower()
    assert "image or the copy" in prompt
    assert '"explainer", "walkthrough" or "guide"' in prompt
    assert "literal numbered steps are not required" in prompt
    assert "require a visual property" in prompt or "require support from the frame" in prompt
    assert "different place or address" in prompt


def test_chosen_ad_with_cannot_tell_is_unknown(tmp_path):
    (tmp_path / "judge_label.md").write_text("prompt", encoding="utf-8")

    class C(FakeClient):
        def json(self, model, prompt, schema, **kw):
            self.calls += 1
            return {"per_ad": [{"ad_id": "ad_09", "matches_label": "cannot_tell", "evidence": ""},
                               {"ad_id": "ad_11", "matches_label": "no", "evidence": ""}], "choice": "ad_09", "reason": "r"}, None
    out = LabelJudge(tmp_path, tmp_path).judge("Apple Watch close-up", ADS, C("ad_09"), "gpt-6-luna")
    assert out["ad_09"]["verdict"] == "unknown" and out["ad_11"]["verdict"] == "fail"


def test_prompt_text_is_in_the_cache_key(tmp_path):
    (tmp_path / "judge_label.md").write_text("prompt one", encoding="utf-8")
    fc = FakeClient("ad_09")
    LabelJudge(tmp_path, tmp_path).judge("x", ADS, fc, "gpt-6-luna")
    (tmp_path / "judge_label.md").write_text("prompt two", encoding="utf-8")
    LabelJudge(tmp_path, tmp_path).judge("x", ADS, fc, "gpt-6-luna")
    assert fc.calls == 2
