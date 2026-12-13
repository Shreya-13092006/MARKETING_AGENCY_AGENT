"""Self-consistency votes and the mirror-pair check. Offline: fake clients."""
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from marketing_agent.creative.judge import CreativeJudge  # noqa: E402
from marketing_agent.creative.mirror import (apply_mirror, double_passers, find_pairs,
    no_pass_label_sides, should_rejudge_no_pass_label_pair)  # noqa: E402

CFG = {"creative_judge": {"judge_votes": 3, "split_model": "gpt-6.1-terra"}}
AD = {"ad_id": "ad_1", "ad_copy": "Galaxy Z Fold8 with Quick Share", "cta": "Shop Now"}
FACTS = [{"media_path": "m/a.jpg", "kind": "image", "sha256": "x", "frames": [{"t_ms": 0}]}]


class Meter:
    def __init__(self):
        self.cascades = []

    def start_cascade(self, cid):
        self.cascades.append(cid)


class Client:
    """Returns the given luna verdict sequence, then terra's."""
    def __init__(self, luna, terra="yes"):
        self.luna, self.terra, self.calls, self.meter = list(luna), terra, [], Meter()

    def json(self, model, prompt, schema, **kw):
        self.calls.append((model, kw.get("cascade")))
        met = self.terra if model == "gpt-6.1-terra" else self.luna.pop(0)
        return {"clauses": [{"clause": "shows X", "checkable": "visible", "met": met, "evidence": "t=0"}], "reason": met}, None


def judge(tmp_path, client):
    (tmp_path / "judge_creative.md").write_text("p", encoding="utf-8")
    return CreativeJudge(tmp_path, tmp_path, CFG).judge("Show X.", AD, FACTS, None, client, "gpt-6-luna", "case_1", ["m/a.jpg"])


def test_unanimous_votes_stand_without_terra(tmp_path):
    c = Client(["yes", "yes", "yes"])
    v = judge(tmp_path, c)
    assert v["verdict"] == "pass" and v["decided_by"] == "unanimous" and v["luna_votes"] == ["pass"] * 3
    assert [m for m, _ in c.calls] == ["gpt-6-luna"] * 3 and not c.meter.cascades


def test_split_goes_to_terra_through_the_cascade(tmp_path):
    c = Client(["yes", "no", "yes"], terra="no")
    v = judge(tmp_path, c)
    assert v["luna_votes"] == ["pass", "fail", "pass"] and v["decided_by"] == "split_model" and v["verdict"] == "fail"
    assert c.calls[-1] == ("gpt-6.1-terra", True) and c.meter.cascades == ["case_1"]
    again = judge(tmp_path, Client([]))            # everything cached: same answer, no calls
    assert again["verdict"] == "fail" and again["luna_votes"] == ["pass", "fail", "pass"]


def test_find_pairs_and_double_pass():
    sigs = {"case_1": {"ads": {"ad_1": 4000, "ad_2": 4000}, "rule": "A", "label": False},
            "case_2": {"ads": {"ad_1": 4000, "ad_2": 4000}, "rule": "B", "label": False},
            "case_3": {"ads": {"ad_1": 9000, "ad_2": 4000}, "rule": "C", "label": False}}
    assert find_pairs(sigs) == [("case_1", "case_2")]
    p, f = {"verdict": "pass", "method": "model:x"}, {"verdict": "fail", "method": "model:x"}
    assert double_passers({"ad_1": p, "ad_2": f}, {"ad_1": p, "ad_2": p}) == ["ad_1"]
    assert double_passers({"ad_1": dict(p, method="code:media")}, {"ad_1": p}) == []


def test_placement_label_mirror_rejudges_only_side_without_passing_ad():
    prefix = "Placement approval requires the shipped creative to use"
    a = {"ads": {"ad_1": 4000, "ad_2": 4000}, "rule": f"{prefix} theme A", "label": True}
    b = {"ads": {"ad_1": 4000, "ad_2": 4000}, "rule": f"{prefix} theme B", "label": True}
    fails = {"ad_1": {"verdict": "fail"}, "ad_2": {"verdict": "fail"}}
    assert not should_rejudge_no_pass_label_pair(a, b, fails, fails)
    one_pass = {"ad_1": {"verdict": "pass"}, "ad_2": {"verdict": "fail"}}
    assert no_pass_label_sides(a, b, fails, one_pass) == ["A"]
    assert no_pass_label_sides(a, b, one_pass, fails) == ["B"]
    assert no_pass_label_sides(dict(a, label=False), b, fails, one_pass) == []
    assert no_pass_label_sides(dict(a, rule="other label"), b, fails, one_pass) == []
    assert no_pass_label_sides(a, dict(b, ads={"ad_1": 4000, "ad_3": 4000}), fails, one_pass) == []
    assert no_pass_label_sides(dict(a, rule=f"  {prefix.upper()} theme A  "), b, fails, one_pass) == ["A"]


def test_case61_is_only_rejudged_against_passing_case257():
    prefix = "Placement approval requires the shipped creative to use"
    sig61 = {"ads": {"ad_63": None, "ad_64": None}, "rule": f"{prefix} football-season first-app-session explainer", "label": True}
    sig257 = {"ads": {"ad_63": None, "ad_64": None}, "rule": f"{prefix} Battle Royale first-session explainer", "label": True}
    none_pass = {"ad_63": {"verdict": "fail"}, "ad_64": {"verdict": "fail"}}
    one_pass = {"ad_63": {"verdict": "pass"}, "ad_64": {"verdict": "fail"}}
    assert no_pass_label_sides(sig61, sig257, none_pass, one_pass) == ["A"]


def test_apply_mirror_ad_limits_and_label():
    out = {"assessments": [{"ad_id": "ad_1", "rule": "A", "meets": "yes", "evidence": "e"},
                           {"ad_id": "ad_1", "rule": "B", "meets": "no", "evidence": "e2"},
                           {"ad_id": "ad_2", "rule": "B", "meets": "yes", "evidence": "e3"}], "reason": "r", "_model": "terra"}
    lines = {"ad_1|s": {"verdict": "pass", "method": "model:x"}, "ad_2|s": {"verdict": "pass", "method": "model:x"}}
    ch = apply_mirror(out, "case_2", "B", {"label": False}, lines, ["ad_1"], ("case_1", "case_2"))
    assert ch == ["ad_1|s"] and lines["ad_1|s"]["verdict"] == "fail" and lines["ad_2|s"]["verdict"] == "pass"
    lab = {"ad_1|s": {"verdict": "pass", "method": "model:x"}, "ad_2|s": {"verdict": "fail", "method": "model:x"}}
    apply_mirror(out, "case_2", "B", {"label": True}, lab, ["ad_1"], ("case_1", "case_2"))
    assert lab["ad_1|s"]["verdict"] == "fail" and lab["ad_2|s"]["verdict"] == "pass"   # still at most one pass


def test_stale_export_entries_are_flagged():
    from marketing_agent.creative.service import stale_entries
    ex = {"c|a|s": {"verdict": "pass", "method": "model:gpt-6-luna", "prompt_version": "judge-v3"},
          "c|b|s": {"verdict": "fail", "method": "model:gpt-6-luna", "prompt_version": "judge-v4"},
          "c|d|s": {"verdict": "fail", "method": "code:media", "prompt_version": "code"},
          "c|e|s": {"verdict": "pass", "method": "model:gpt-6-luna"},
          "c|f|s": {"verdict": "pass", "method": "model:gpt-6-luna", "choice": "f", "prompt_version": "label-v2"}}
    assert [k for k, _, _ in stale_entries(ex)] == ["c|a|s", "c|b|s", "c|e|s", "c|f|s"]
