"""Judge a placement content rule against an ad's copy, CTA and extracted creative facts.

Verdict: pass | fail | unknown. A deterministic CTA check runs first; the model handles visual rules.
Results are cached by (rule, ad, facts, played window, prompt version)."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from ..agent.model_client import ModelClient, strict_schema

JUDGE_VERSION = "judge-v1"
CTAS = ["Learn More", "Learn more", "Shop Now", "Shop now", "Book Now", "Request a demo", "Install Now", "Sign Up", "Order Now",
        "Get Offer", "Download", "Get Quote", "Apply Now", "Contact Us", "Subscribe", "Watch More", "Get Directions", "Send Message"]

JUDGE_SCHEMA = strict_schema({
    "requirements": {"type": "array", "items": strict_schema({
        "requirement": {"type": "string"}, "met": {"type": "string", "enum": ["yes", "no", "cannot_tell"]},
        "evidence": {"type": "string"}}, title="req")},
    "verdict": {"type": "string", "enum": ["pass", "fail", "unknown"]},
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


class CreativeJudge:
    def __init__(self, cache_dir: Path, prompts_dir: Path):
        self.cache = Path(cache_dir) / "verdicts"
        self.prompt = (Path(prompts_dir) / "judge_creative.md").read_text(encoding="utf-8")

    def _key(self, *parts) -> str:
        return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]

    def judge(self, rule: str, ad: dict, facts: list[dict], played_ms: int | None, client: ModelClient | None,
              model: str, case_id: str | None = None) -> dict:
        det = cta_check(rule, ad.get("cta"))
        if det and det[0] == "fail":
            return {"verdict": "fail", "reason": det[1], "requirements": [], "method": "cta_rule"}
        if any(f is None or f.get("error") for f in facts) or not facts:
            return {"verdict": "unknown", "reason": "creative facts not extracted for this media", "requirements": [], "method": "missing_facts"}
        key = self._key(JUDGE_VERSION, rule, ad["ad_id"], ad.get("ad_copy"), ad.get("cta"),
                        [f.get("sha256") for f in facts], played_ms, model)
        cp = self.cache / f"{key}.json"
        if cp.exists():
            return json.loads(cp.read_text(encoding="utf-8"))
        if client is None:
            return {"verdict": "unknown", "reason": "no model available to judge the visual rule", "requirements": [], "method": "no_model"}
        slim = [{k: f.get(k) for k in ("media_path", "kind", "duration_ms", "summary", "visible_text", "people", "products_and_variants",
                                       "setting", "brand_marks", "addresses_or_locations_shown", "text_language", "frames")} for f in facts]
        msg = {"placement_rule": rule, "ad_id": ad["ad_id"], "ad_copy": ad.get("ad_copy"), "cta": ad.get("cta"),
               "played_window_ms": played_ms, "creative_facts": slim}
        out, _ = client.json(model, [{"role": "user", "content": [{"type": "input_text", "text": json.dumps(msg, ensure_ascii=False)}]}],
                             JUDGE_SCHEMA, instructions=self.prompt, case_id=case_id, purpose="creative_judge")
        out["method"] = f"model:{model}"
        if det and det[0] == "pass":
            out["requirements"].append({"requirement": "required CTA", "met": "yes", "evidence": det[1]})
        cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        return out
