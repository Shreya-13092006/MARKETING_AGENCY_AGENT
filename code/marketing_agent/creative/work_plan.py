"""Step B planning: which (ad, rule) pairs hold money, which judge calls and media descriptions they need,
and what that costs. Local only (ffprobe for video length); makes no API call."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ..agent.case_context import CaseContext
from ..agent.model_client import estimate_input_tokens
from . import video_frames as VF
from .creative_facts import FACTS_SCHEMA
from .judge import JUDGE_SCHEMA, cta_check
from .media_check import media_check, rule_core
from .service import boundaries, frame_detail, played_window, required_frames

FACTS_MAX_OUT = JUDGE_MAX_OUT = 4000        # cmd_extract builds its client with max_output_tokens=4000
TYPICAL_OUT = {"video": 1500, "image": 700, "judge": 600}
FACTS_TOKENS_PER_MEDIA = 1200               # size of one file's facts when passed to the judge


@dataclass
class WorkPlan:
    pairs: list[dict] = field(default_factory=list)          # one row per held (case, ad, scope, rule source)
    judge_calls: dict = field(default_factory=dict)          # key -> {ad_id, rule, played_ms, media, cases}
    media: dict = field(default_factory=dict)                # media path -> {kind, frames, ads, cases}
    held_cases: list[str] = field(default_factory=list)


def code_fail(rule: str, ad: dict, media: list[str], played_ms) -> dict | None:
    """What the code checks decide before any model call: the failing check, its regex and the text it matched."""
    cta = cta_check(rule_core(rule), ad.get("cta"))
    if cta and cta[0] == "fail":
        return {"check": "required CTA", "pattern": "CTA", "matched": cta[1].split("'")[1], "evidence": cta[1]}
    v, rows = media_check(rule, media, played_ms)
    if v != "fail":
        return None
    r = next(r for r in rows if r["met"] == "no")
    return {"check": r["requirement"], "pattern": r["pattern"], "matched": r["matched"], "evidence": r["evidence"]}


def build_plan(store, cfg: dict, case_ids: list[str], media_root: Path, ads: set | None = None) -> WorkPlan:
    wp = WorkPlan()
    for cid in case_ids:
        ctx = CaseContext.build(store, cid, cfg)
        held = False
        for c in ctx.cands:
            if not c.creative_rule or not c.m.eligible or c.m.outcome_status != "confirmed":
                continue
            if "SLOT_RULE_UNKNOWN" not in c.reasons or (ads is not None and c.m.ad_id not in ads):
                continue
            held = True
            ad = store.ad(c.m.ad_id)
            pw = played_window(ctx, *c.key)
            sources = []
            if c.limit_class == "creative_requirement":
                sources.append((f"ad_limits:{c.limit.limit_id}", c.limit.reason))
            if ctx.params.placement_requirement:
                sources.append(("question", f"Placement approval requires the shipped creative to use {ctx.params.placement_requirement}"))
            media = store.media_paths(c.m.ad_id)
            cta = cta_check(rule_core(c.creative_rule), ad.get("cta"))
            for src, text in sources:
                wp.pairs.append({"case_id": cid, "ad_id": c.m.ad_id, "scope_id": c.m.scope_id, "source": src, "rule": text,
                                 "media": media, "played_ms": pw, "other_reasons": [r for r in c.reasons if r != "SLOT_RULE_UNKNOWN"],
                                 "cta_precheck": cta[0] if cta else None,
                                 "media_precheck": media_check(text if src == "question" else c.creative_rule, media, pw)[0],
                                 "code_fail": code_fail(text if src == "question" else c.creative_rule, ad, media, pw)})
            label = bool(ctx.params.placement_requirement) and c.limit_class != "creative_requirement"
            # label rules: one call per case for all its candidate ads (at most one passes)
            key = json.dumps(["label", cid]) if label else json.dumps([c.creative_rule, c.m.ad_id, pw])
            jc = wp.judge_calls.setdefault(key, {"ad_id": c.m.ad_id, "rule": c.creative_rule, "played_ms": pw, "media": [],
                                                 "cases": [], "cta_fail": bool(code_fail(c.creative_rule, ad, media, pw)) and not label,
                                                 "label": label})
            jc["media"] = sorted(set(jc["media"]) | set(media))
            if cid not in jc["cases"]:
                jc["cases"].append(cid)
            for rel in media:
                m = wp.media.setdefault(rel, {"kind": None, "frames": 1, "ads": set(), "cases": set(), "boundaries": boundaries(ctx, c.m.ad_id),
                                              "required": [], "detail": "low"})
                m["required"] = sorted(set(m["required"]) | set(required_frames(ctx, c.m.ad_id)))
                if frame_detail(ctx, c.m.ad_id) == "high":
                    m["detail"] = "high"
                m["ads"].add(c.m.ad_id); m["cases"].add(cid)
        if held:
            wp.held_cases.append(cid)
    for rel, m in wp.media.items():
        p = Path(media_root) / rel
        if p.suffix.lower() in (".mp4", ".mov", ".webm"):
            info = VF.probe(p)
            m.update(kind="video", duration_ms=info["duration_ms"], frames=len(VF.pick_timestamps(info["duration_ms"], m["boundaries"], required=m["required"])))
        else:
            m.update(kind="image", frames=1)
    return wp


def estimate(wp: WorkPlan, prompts_dir: Path, price: dict, cached: set[str] | None = None) -> dict:
    """Typical and worst-case cost. Worst case = what CostMeter.check() reserves (max_output_tokens per call)."""
    cached = cached or set()
    describe = (Path(prompts_dir) / "describe_creative.md").read_text(encoding="utf-8")
    judge_prompt = (Path(prompts_dir) / "judge_creative.md").read_text(encoding="utf-8")
    pin, pout = price["input"] / 1e6, price["output"] / 1e6
    rows, tot_in, typ_out, worst_out = [], 0, 0, 0
    for rel, m in sorted(wp.media.items()):
        if rel in cached:
            continue
        detail = m.get("detail", "low") if m["kind"] == "video" else "high"
        items = [{"role": "user", "content": [{"type": "input_text", "text": "x" * 120}] +
                  [{"type": "input_image", "image_url": "", "detail": detail} for _ in range(m["frames"])] +
                  [{"type": "input_text", "text": "t_ms=00000"} for _ in range(m["frames"])]}]
        tin = estimate_input_tokens(items, describe + json.dumps(FACTS_SCHEMA))
        tot_in += tin; typ_out += TYPICAL_OUT[m["kind"]]; worst_out += FACTS_MAX_OUT
        rows.append((rel, m["kind"], m["frames"], tin))
    n_judge, judge_in, n_label = 0, 0, 0
    for jc in wp.judge_calls.values():
        if jc["cta_fail"]:
            continue                                      # decided by the deterministic CTA check, no call
        if jc.get("label"):
            n_label += 1
            continue                                      # label judge: one call per case, not voted
        n_judge += 1
        msg = json.dumps({"placement_rule": jc["rule"], "ad_id": jc["ad_id"]}) + "x" * (3 * FACTS_TOKENS_PER_MEDIA * max(1, len(jc["media"])))
        tin = estimate_input_tokens([{"role": "user", "content": [{"type": "input_text", "text": msg}]}], judge_prompt + json.dumps(JUDGE_SCHEMA))
        tot_in += tin; judge_in += tin; typ_out += TYPICAL_OUT["judge"]; worst_out += JUDGE_MAX_OUT
    return {"facts_calls": len(rows), "judge_calls": n_judge, "input_tokens": tot_in, "typical_output_tokens": typ_out,
            "worst_output_tokens": worst_out, "typical_usd": round(tot_in * pin + typ_out * pout, 4),
            "worst_usd": round(tot_in * pin + worst_out * pout, 4), "media_rows": rows,
            "judge_input_tokens": judge_in, "facts_input_tokens": tot_in - judge_in, "label_calls": n_label,
            "facts_typical_output_tokens": typ_out - n_judge * TYPICAL_OUT["judge"], "facts_worst_output_tokens": worst_out - n_judge * JUDGE_MAX_OUT}


TERRA_TYPICAL_OUT = 1000      # terra reasons longer than luna's ~300 observed; conservative
MIRROR_TYPICAL_OUT = 1500


def mirror_candidates(wp: WorkPlan, store, cfg) -> list[tuple[str, str]]:
    """Upper bound for the mirror check: every mirror pair among the held cases (whether or not an ad passes both)."""
    from ..agent.case_context import CaseContext
    from .mirror import case_signature, find_pairs
    lines = {}
    for p in wp.pairs:
        lines.setdefault(p["case_id"], {})[f"{p['ad_id']}|{p['scope_id']}"] = {}
    sigs = {cid: case_signature(CaseContext.build(store, cid, cfg), ls) for cid, ls in lines.items()}
    return find_pairs(sigs)


def measured_judge_tokens(runs_dir: Path) -> dict | None:
    """Average input/output tokens of creative_judge calls in the latest run that made any."""
    for f in sorted(Path(runs_dir).glob("creative-*/calls.jsonl"), reverse=True):
        rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
        rows = [r for r in rows if r.get("purpose") == "creative_judge"]
        if rows:
            return {"input": sum(r["input"] for r in rows) / len(rows), "output": sum(r["output"] for r in rows) / len(rows),
                    "calls": len(rows), "run": f.parent.name}
    return None


def project(est: dict, prices: dict, cfg: dict, n_pairs: int, measured: dict | None = None, n_mirror_expected: int | None = None,
            split_rate: float = 0.25) -> dict:
    """Cost of a run with luna votes, terra on splits and mirror pairs sent to terra.
    expected: measured tokens, `split_rate` of judgments split, mirror pairs forecast from the current verdicts.
    pessimistic: every judgment splits and every mirror pair goes to terra. worst: what the cost meter reserves."""
    cj = cfg.get("creative_judge", {})
    votes, split = int(cj.get("judge_votes", 1)), cj.get("split_model")
    luna, terra = prices[cfg["models"]["creative"]], prices[split] if split else None
    li, lo = luna["input"] / 1e6, luna["output"] / 1e6
    n = est["judge_calls"]
    jin = measured["input"] * n if measured else est["judge_input_tokens"]
    if measured:
        TYPICAL_OUT["judge"] = int(round(measured["output"]))
    jmax, tmax = int(cj.get("judge_max_output_tokens", 4000)), int(cj.get("terra_max_output_tokens", 4000))
    facts_typ = est["facts_input_tokens"] * li + est["facts_typical_output_tokens"] * lo
    facts_worst = est["facts_input_tokens"] * li + est["facts_worst_output_tokens"] * lo
    luna_typ = votes * (jin * li + n * TYPICAL_OUT["judge"] * lo)
    luna_worst = votes * (jin * li + n * jmax * lo)
    out = {"votes": votes, "luna_calls": votes * n, "label_calls_cached_or_single": est.get("label_calls", 0),
           "tokens_from": f"measured in {measured['run']} ({measured['calls']} judge calls: {measured['input']:.0f} in / "
                          f"{measured['output']:.0f} out avg)" if measured else "estimate",
           "facts_usd": round(facts_typ, 4), "luna_votes_usd": round(luna_typ, 4)}
    if terra:
        ti, to = terra["input"] / 1e6, terra["output"] / 1e6
        per_in = jin / max(n, 1)
        out["terra_if_all_split_usd"] = round(jin * ti + n * TERRA_TYPICAL_OUT * to, 4)
        out[f"terra_if_{int(split_rate * 100)}pct_split_usd"] = round(split_rate * out["terra_if_all_split_usd"], 4)
        per_pair = 2.2 * per_in * ti + MIRROR_TYPICAL_OUT * to
        n_exp = n_pairs if n_mirror_expected is None else n_mirror_expected
        out["mirror_pairs"], out["mirror_pairs_expected"] = n_pairs, n_exp
        out["mirror_usd_expected"] = round(n_exp * per_pair, 4)
        out["mirror_usd_all_pairs"] = round(n_pairs * per_pair, 4)
        out["expected_usd"] = round(facts_typ + luna_typ + out[f"terra_if_{int(split_rate * 100)}pct_split_usd"] + out["mirror_usd_expected"], 4)
        out["pessimistic_usd"] = round(facts_typ + luna_typ + out["terra_if_all_split_usd"] + out["mirror_usd_all_pairs"], 4)
        out["worst_reserved_usd"] = round(facts_worst + luna_worst + jin * ti + n * tmax * to
                                          + n_pairs * (2.2 * per_in * ti + tmax * to), 4)
    else:
        out["expected_usd"] = out["pessimistic_usd"] = round(facts_typ + luna_typ, 4)
        out["worst_reserved_usd"] = round(facts_worst + luna_worst, 4)
    return out
