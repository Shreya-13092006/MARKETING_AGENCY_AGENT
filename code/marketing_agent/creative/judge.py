"""Judge a placement content rule against an ad's copy, CTA and extracted creative facts.

Verdict: pass | fail | unknown. A deterministic CTA check runs first; the model handles visual rules.
Results are cached by (rule, ad, facts, played window, prompt version)."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from ..agent.model_client import ModelClient, strict_schema

JUDGE_VERSION = "judge-v5"
CTAS = ["Learn More", "Learn more", "Shop Now", "Shop now", "Book Now", "Request a demo", "Install Now", "Sign Up", "Order Now",
        "Get Offer", "Download", "Get Quote", "Apply Now", "Contact Us", "Subscribe", "Watch More", "Get Directions", "Send Message"]

JUDGE_SCHEMA = strict_schema({
    "clauses": {"type": "array", "items": strict_schema({
        "clause": {"type": "string"},
        "checkable": {"type": "string", "enum": ["visible", "not_checkable"]},
        "met": {"type": "string", "enum": ["yes", "no", "cannot_tell", "skipped"]},
        "evidence": {"type": "string"}}, title="clause")},
    "reason": {"type": "string"},
}, title="creative_verdict")


def cta_check(rule: str, cta: str | None) -> tuple[str, str] | None:
    """Rule names a required action button -> compare with the ad's CTA."""
    if not cta:
        return None
    for name in CTAS:
        pat = rf"(?:keep the [\w -]*?{re.escape(name)} action|uses {re.escape(name)}\b|requires {re.escape(name)}\b|" \
              rf"with the {re.escape(name)} (?:button|action)|{re.escape(name)} (?:button|action) (?:is|stays) required)"
        if re.search(pat, rule, re.I):
            if cta.strip().lower() == name.lower():
                return "pass", f"CTA '{cta}' matches the required '{name}'"
            return "fail", f"rule requires the '{name}' action but the ad's CTA is '{cta}'"
    return None


def prompt_hash(text: str) -> str:
    """Goes into every cache key, so editing a prompt invalidates what it produced."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def verdict_from_clauses(rows: list[dict]) -> str:
    """Only visible clauses decide: any 'no' -> fail; pass needs every visible clause 'yes' AND at least one of them
    judged by the model (code checks alone only say the media type is right, not that the content is)."""
    # a clause marked "skipped" (not checkable, or a repeat of a code check) never decides the verdict
    vis = [r for r in rows if r.get("checkable", "visible") == "visible" and r["met"] != "skipped"]
    if any(r["met"] == "no" for r in vis):
        return "fail"
    if vis and all(r["met"] == "yes" for r in vis) and any(r.get("method") == "model" for r in vis):
        return "pass"
    return "unknown"


def finish(rows: list[dict], reason: str, method: str) -> dict:
    return {"verdict": verdict_from_clauses(rows), "reason": reason, "method": method, "requirements": rows,
            "not_checked": [r["clause"] for r in rows if r.get("checkable") == "not_checkable"]}


def slim_facts(facts: list[dict], played_ms: int | tuple[int, int] | None) -> list[dict]:
    """What the judge sees, filtered to the served [start, end] window for window-scoped video facts."""
    out = []
    window = tuple(played_ms) if isinstance(played_ms, (tuple, list)) and len(played_ms) == 2 else None
    for f in facts:
        d = {k: f.get(k) for k in ("media_path", "kind", "served_window_ms", "summary", "visible_text", "people", "products_and_variants",
                                   "setting", "brand_marks", "addresses_or_locations_shown", "text_language", "frames")}
        if f.get("kind") == "video":
            d["file_duration_ms"] = f.get("duration_ms")
            if window is not None:
                start, end = window
                d["served_window_ms"] = [start, end]
                d["frames"] = [fr for fr in f.get("frames", []) if start <= fr.get("t_ms", -1) <= end]
                d["note"] = f"frames and description are limited to served window {start}–{end} ms"
            elif played_ms is not None and f.get("duration_ms") and played_ms < f["duration_ms"]:
                d["frames"] = [fr for fr in f.get("frames", []) if fr.get("t_ms", 0) < played_ms]
                for k in ("summary", "visible_text", "people", "products_and_variants", "setting", "brand_marks"):
                    d.pop(k, None)
                d["note"] = f"only the first {played_ms} ms played; frames after that are omitted"
        out.append(d)
    return out


class CreativeJudge:
    def __init__(self, cache_dir: Path, prompts_dir: Path, cfg: dict | None = None):
        self.cache = Path(cache_dir) / "verdicts"
        self.prompt_dir = Path(prompts_dir)
        self.prompt = (Path(prompts_dir) / "judge_creative.md").read_text(encoding="utf-8")
        cj = (cfg or {}).get("creative_judge", {})
        self.votes = int(cj.get("judge_votes", 1))
        self.split_model = cj.get("split_model")
        self.max_out = int(cj.get("judge_max_output_tokens", 4000))
        self.terra_max_out = int(cj.get("terra_max_output_tokens", 4000))

    def _call(self, key: str, msg: dict, client, model: str, case_id, cascade: bool) -> dict | None:
        """One cached judge call. None when not cached and no client."""
        cp = self.cache / f"{key}.json"
        if cp.exists():
            return json.loads(cp.read_text(encoding="utf-8"))
        if client is None:
            return None
        if cascade:
            client.meter.start_cascade(case_id)
        out, _ = client.json(model, [{"role": "user", "content": [{"type": "input_text", "text": json.dumps(msg, ensure_ascii=False)}]}],
                             JUDGE_SCHEMA, instructions=self.prompt, case_id=case_id,
                             purpose="creative_judge_split" if cascade else "creative_judge", cascade=cascade,
                             max_output_tokens=self.terra_max_out if cascade else self.max_out)
        cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        return out

    def _key(self, *parts) -> str:
        return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]

    def judge(self, rule: str, ad: dict, facts: list[dict], played_ms: int | tuple[int, int] | None, client: ModelClient | None,
              model: str, case_id: str | None = None, media_paths: list[str] | None = None) -> dict:
        from .media_check import media_check, rule_core
        full_rule, rule = rule, rule_core(rule)
        pre_rows = []
        det = cta_check(rule, ad.get("cta"))
        if det:
            pre_rows.append({"clause": "required CTA", "checkable": "visible", "met": "yes" if det[0] == "pass" else "no",
                             "evidence": det[1], "method": "code"})
            if det[0] == "fail":
                return finish(pre_rows, det[1], "code:cta")
        if media_paths is None:
            media_paths = [f.get("media_path") for f in facts if f]
        played_length_ms = (played_ms[1] - played_ms[0] if isinstance(played_ms, (tuple, list)) and len(played_ms) == 2
                            else played_ms)
        mv, mrows = media_check(full_rule, media_paths, played_length_ms)
        pre_rows += [dict(r, clause=r.pop("requirement")) for r in mrows]
        if mv == "fail":
            return finish(pre_rows, next(r["evidence"] for r in pre_rows if r["met"] == "no"), "code:media")
        if any(f is None or f.get("error") for f in facts):
            return {"verdict": "unknown", "reason": "creative facts not extracted for this media", "requirements": pre_rows,
                    "not_checked": [], "method": "missing_facts"}
        base = (JUDGE_VERSION, prompt_hash(self.prompt), rule, ad["ad_id"], ad.get("ad_copy"), ad.get("cta"),
                [(f.get("sha256"), [fr.get("t_ms") for fr in f.get("frames", [])]) for f in facts], played_ms)
        msg = {"placement_rule": rule, "ad_id": ad["ad_id"], "ad_copy": ad.get("ad_copy"), "cta": ad.get("cta"),
               "media_files": {"images": sum(not str(p).lower().endswith((".mp4", ".mov", ".webm")) for p in media_paths),
                               "videos": sum(str(p).lower().endswith((".mp4", ".mov", ".webm")) for p in media_paths)},
               "played_window_ms": list(played_ms) if isinstance(played_ms, (tuple, list)) else None,
               "played_length_ms": played_length_ms, "already_checked_by_code": [r["clause"] for r in pre_rows],
               "creative_facts": slim_facts(facts, played_ms)}

        def as_verdict(out, method):
            rows = pre_rows + [dict(r, method="model") for r in out["clauses"]]
            for r in rows:
                if r.get("checkable") == "not_checkable":
                    r["met"] = "skipped"
            return finish(rows, out.get("reason", ""), method)

        votes = []
        for k in range(self.votes):
            out = self._call(self._key(*base, model, f"vote{k}"), msg, client, model, case_id, cascade=False)
            if out is None:
                return {"verdict": "unknown", "reason": "no model available to judge the visual rule", "requirements": pre_rows,
                        "not_checked": [], "method": "no_model"}
            votes.append(as_verdict(out, f"model:{model}"))
        tally = [x["verdict"] for x in votes]
        if len(set(tally)) == 1 or not self.split_model:
            v = votes[0]
            v["decided_by"] = "unanimous" if len(set(tally)) == 1 else "split_no_split_model"
        else:
            # terra judges the same message independently (it is not shown the luna votes)
            out = self._call(self._key(*base, self.split_model, "split"), msg, client, self.split_model, case_id, cascade=True)
            if out is None:
                return {"verdict": "unknown", "reason": f"luna votes split {tally}; no model available for the tie-break",
                        "requirements": pre_rows, "not_checked": [], "method": "no_model", "luna_votes": tally}
            v = as_verdict(out, f"model:{self.split_model}")
            v["decided_by"] = "split_model"
        v["prompt_version"] = JUDGE_VERSION
        v["luna_votes"] = tally
        v["luna_vote_reasons"] = [x["reason"] for x in votes]
        v["rule_core"] = rule
        return v


LABEL_VERSION = "label-v3"


def label_schema(ad_ids: list[str]) -> dict:
    return strict_schema({
        "per_ad": {"type": "array", "items": strict_schema({
            "ad_id": {"type": "string", "enum": ad_ids},
            "matches_label": {"type": "string", "enum": ["yes", "no", "cannot_tell"]},
            "evidence": {"type": "string"}}, title="ad_eval")},
        "choice": {"type": "string", "enum": ad_ids + ["none", "unsure"]},
        "reason": {"type": "string"},
    }, title="label_choice")


def label_verdicts(out: dict, ad_ids: list[str], method: str) -> dict[str, dict]:
    """choice -> per-ad verdicts. An ad passes only when it is the choice AND its own matches_label is 'yes';
    a choice whose per-ad evidence is 'cannot_tell' is unknown, and a choice marked 'no' fails. At most one pass."""
    ev = {e["ad_id"]: e for e in out.get("per_ad", [])}
    res = {}
    for a in ad_ids:
        own = ev.get(a, {}).get("matches_label", "cannot_tell")
        if out["choice"] == "unsure":
            v = "unknown"
        elif out["choice"] == a:
            v = {"yes": "pass", "no": "fail"}.get(own, "unknown")
        else:
            v = "fail" if own != "yes" or out["choice"] in ad_ids else "unknown"
        res[a] = {"verdict": v, "reason": out.get("reason", ""), "method": method, "choice": out["choice"], "prompt_version": LABEL_VERSION,
                  "requirements": [{"requirement": "matches the placement label", "met": ev.get(a, {}).get("matches_label", "cannot_tell"),
                                    "evidence": ev.get(a, {}).get("evidence", "")}]}
    return res


class LabelJudge:
    """Question rules of the form 'Placement approval requires the shipped creative to use <label>':
    the case's candidate ads are judged together in one call and at most one can pass."""

    def __init__(self, cache_dir: Path, prompts_dir: Path):
        self.cache = Path(cache_dir) / "verdicts"
        self.prompt = (Path(prompts_dir) / "judge_label.md").read_text(encoding="utf-8")

    def judge(self, label: str, ads: list[dict], client: ModelClient | None, model: str, case_id: str | None = None) -> dict[str, dict]:
        """ads: [{ad, facts, played_ms}] -> {ad_id: verdict dict}"""
        ad_ids = [x["ad"]["ad_id"] for x in ads]
        if any(f is None or f.get("error") for x in ads for f in x["facts"]):
            return {a: {"verdict": "unknown", "reason": "creative facts not extracted", "requirements": [], "method": "missing_facts"} for a in ad_ids}
        key = hashlib.sha256(json.dumps([LABEL_VERSION, prompt_hash(self.prompt), label, model, [[x["ad"]["ad_id"], x["ad"].get("ad_copy"), x["ad"].get("cta"),
                                         [(f.get("sha256"), [fr.get("t_ms") for fr in f.get("frames", [])]) for f in x["facts"]],
                                         x["played_ms"]] for x in ads]],
                                        ensure_ascii=False).encode()).hexdigest()[:24]
        cp = self.cache / f"label_{key}.json"
        if cp.exists():
            return label_verdicts(json.loads(cp.read_text(encoding="utf-8")), ad_ids, f"model:{model}")
        if client is None:
            return {a: {"verdict": "unknown", "reason": "no model available", "requirements": [], "method": "no_model"} for a in ad_ids}
        msg = {"placement_label": label, "candidates": [
            {"ad_id": x["ad"]["ad_id"], "ad_copy": x["ad"].get("ad_copy"), "cta": x["ad"].get("cta"), "played_window_ms": x["played_ms"],
             "creative_facts": slim_facts(x["facts"], x["played_ms"])} for x in ads]}
        out, _ = client.json(model, [{"role": "user", "content": [{"type": "input_text", "text": json.dumps(msg, ensure_ascii=False)}]}],
                             label_schema(ad_ids), instructions=self.prompt, case_id=case_id, purpose="creative_label")
        cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        return label_verdicts(out, ad_ids, f"model:{model}")
