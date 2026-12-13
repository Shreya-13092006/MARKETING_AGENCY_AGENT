"""Mirror-pair check.

Two held cases form a mirror pair when they judge the same ads with the same played windows under different
rules (e.g. a "setup dialog" slot and a "generated notes" slot booked on the same two videos). When one ad
passes both rules, the pair goes to the split model (terra) with both rules side by side, which judges every
(ad, rule) combination. Its answer replaces the first-pass verdict of the ad that passed both:
- an ad_limits line takes terra's yes/no/cannot_tell for that ad and rule;
- a label case (question-text rule, at most one pass) is re-decided from terra's answers for all its ads.
Code-decided verdicts are never changed."""
from __future__ import annotations

import hashlib
import json
from itertools import combinations
from pathlib import Path

from ..agent.model_client import strict_schema
from .judge import prompt_hash, slim_facts

MIRROR_VERSION = "mirror-v2"
MEET = {"yes": "pass", "no": "fail", "cannot_tell": "unknown"}
PLACEMENT_LABEL_PREFIX = "Placement approval requires the shipped creative to use"


def mirror_schema(ad_ids: list[str]) -> dict:
    return strict_schema({
        "assessments": {"type": "array", "items": strict_schema({
            "ad_id": {"type": "string", "enum": ad_ids},
            "rule": {"type": "string", "enum": ["A", "B"]},
            "meets": {"type": "string", "enum": ["yes", "no", "cannot_tell"]},
            "evidence": {"type": "string"}}, title="assessment")},
        "reason": {"type": "string"},
    }, title="mirror")


def case_signature(ctx, lines: dict) -> dict:
    """lines: {'ad|scope': verdict} for one case -> {ads: {ad: played_ms}, rule, label}"""
    from .media_check import rule_core
    from .service import is_label_rule, played_window
    ads, rules, label = {}, set(), False
    for c in ctx.cands:
        k = f"{c.m.ad_id}|{c.m.scope_id}"
        if k not in lines:
            continue
        ads[c.m.ad_id] = played_window(ctx, *c.key)
        if is_label_rule(ctx, c):
            label = True
            rules.add(f"{PLACEMENT_LABEL_PREFIX} {ctx.params.placement_requirement}")
        else:
            rules.add(rule_core(c.creative_rule))
    return {"ads": ads, "rule": " / ".join(sorted(rules)), "label": label}


def find_pairs(sigs: dict[str, dict]) -> list[tuple[str, str]]:
    """Case pairs with identical {ad: played window} and different rule text."""
    out = []
    for a, b in combinations(sorted(sigs, key=lambda c: int(c.split("_")[1])), 2):
        if sigs[a]["ads"] and sigs[a]["ads"] == sigs[b]["ads"] and sigs[a]["rule"] != sigs[b]["rule"]:
            out.append((a, b))
    return out


def ad_verdicts(lines: dict) -> dict[str, dict]:
    return {k.split("|")[0]: v for k, v in lines.items()}


def double_passers(va: dict, vb: dict) -> list[str]:
    return sorted(a for a in va if a in vb and va[a]["verdict"] == "pass" and vb[a]["verdict"] == "pass"
                  and not va[a]["method"].startswith("code") and not vb[a]["method"].startswith("code"))


def no_pass_label_sides(sig_a: dict, sig_b: dict, va: dict, vb: dict) -> list[str]:
    """Return only the side with no passing ad when its opposite placement-label mirror has one."""
    if not sig_a.get("label") or not sig_b.get("label"):
        return []
    prefix = PLACEMENT_LABEL_PREFIX.casefold()
    rule_a = str(sig_a.get("rule") or "").strip()
    rule_b = str(sig_b.get("rule") or "").strip()
    if not rule_a.casefold().startswith(prefix) or not rule_b.casefold().startswith(prefix):
        return []
    if rule_a.casefold() == rule_b.casefold():
        return []
    ads_a, ads_b = sig_a.get("ads") or {}, sig_b.get("ads") or {}
    if not ads_a or set(ads_a) != set(ads_b):
        return []
    a_passes = any(v.get("verdict") == "pass" for v in va.values())
    b_passes = any(v.get("verdict") == "pass" for v in vb.values())
    if a_passes == b_passes:
        return []
    return ["A"] if not a_passes else ["B"]


def should_rejudge_no_pass_label_pair(sig_a: dict, sig_b: dict, va: dict, vb: dict) -> bool:
    return bool(no_pass_label_sides(sig_a, sig_b, va, vb))


class MirrorJudge:
    def __init__(self, cache_dir: Path, prompts_dir: Path, model: str, max_out: int = 3000):
        self.cache = Path(cache_dir) / "verdicts"
        self.prompt = (Path(prompts_dir) / "judge_mirror.md").read_text(encoding="utf-8")
        self.model, self.max_out = model, max_out

    def judge(self, rule_a: str, rule_b: str, ads: list[dict], client, case_id: str) -> dict | None:
        """ads: [{ad, facts, played_ms}] -> raw model output, or None if not cached and no client."""
        ids = [x["ad"]["ad_id"] for x in ads]
        key = hashlib.sha256(json.dumps([MIRROR_VERSION, prompt_hash(self.prompt), self.model, rule_a, rule_b,
                                         [[x["ad"]["ad_id"], x["ad"].get("ad_copy"), x["ad"].get("cta"), x["played_ms"],
                                           [(f.get("sha256"), [fr.get("t_ms") for fr in f.get("frames", [])]) for f in x["facts"]]]
                                          for x in ads]], ensure_ascii=False).encode()).hexdigest()[:24]
        cp = self.cache / f"mirror_{key}.json"
        if cp.exists():
            return json.loads(cp.read_text(encoding="utf-8"))
        if client is None:
            return None
        client.meter.start_cascade(case_id)
        msg = {"rule_A": rule_a, "rule_B": rule_b,
               "ads": [{"ad_id": x["ad"]["ad_id"], "ad_copy": x["ad"].get("ad_copy"), "cta": x["ad"].get("cta"),
                        "played_window_ms": list(x["played_ms"]) if isinstance(x["played_ms"], (tuple, list)) else None,
                        "played_length_ms": (x["played_ms"][1] - x["played_ms"][0]
                                             if isinstance(x["played_ms"], (tuple, list)) else x["played_ms"]),
                        "creative_facts": slim_facts(x["facts"], x["played_ms"])} for x in ads]}
        out, _ = client.json(self.model, [{"role": "user", "content": [{"type": "input_text", "text": json.dumps(msg, ensure_ascii=False)}]}],
                             mirror_schema(ids), instructions=self.prompt, case_id=case_id, purpose="creative_mirror",
                             cascade=True, max_output_tokens=self.max_out)
        cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        return out


def apply_mirror(out: dict, case_id: str, side: str, sig: dict, lines: dict, flagged: list[str], pair: tuple) -> list[str]:
    """Write terra's answers for rule `side` into one case's lines. Returns the 'ad|scope' keys it changed."""
    meets = {a["ad_id"]: a for a in out["assessments"] if a["rule"] == side}
    changed = []

    def put(k, verdict, ev):
        old = lines[k]
        if old["method"].startswith("code"):
            return
        new = dict(old, verdict=verdict, method=f"mirror:{out.get('_model', 'split_model')}", reason=out.get("reason", ""),
                   prompt_version=MIRROR_VERSION,
                   mirror={"pair": list(pair), "rule": side, "evidence": ev, "previous": old["verdict"]})
        if new["verdict"] != old["verdict"]:
            changed.append(k)
        lines[k] = new

    if sig["label"]:
        ys = [a for a, m in meets.items() if m["meets"] == "yes"]
        unsure = any(m["meets"] == "cannot_tell" for m in meets.values())
        for k in lines:
            a = k.split("|")[0]
            if len(ys) == 1:
                v = "pass" if a == ys[0] else "fail"
            elif len(ys) > 1:
                v = "unknown" if a in ys else "fail"
            else:
                v = "unknown" if unsure and meets.get(a, {}).get("meets") == "cannot_tell" else "fail"
            put(k, v, meets.get(a, {}).get("evidence", ""))
    else:
        for k in lines:
            a = k.split("|")[0]
            if a in flagged and a in meets:
                put(k, MEET[meets[a]["meets"]], meets[a]["evidence"])
    return changed
