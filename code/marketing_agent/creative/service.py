"""Attach creative verdicts to a CaseContext (cache-first; model only when a client is given)."""
from __future__ import annotations

from ..agent.case_context import CaseContext
from .creative_facts import CreativeFacts
from .judge import CreativeJudge


def played_window(ctx: CaseContext, ad_id: str, scope_id: str) -> int | None:
    c = ctx.cand(ad_id, scope_id)
    ends = [s["segment_end_ms"] for d in (c.m.delivery_ids if c else []) for s in ctx.store.segments(d, ctx.req["as_of"])]
    return max(ends) if ends else None


def boundaries(ctx: CaseContext, ad_id: str) -> list[int]:
    b = set()
    for c in ctx.cands:
        if c.m.ad_id == ad_id:
            for d in c.m.delivery_ids:
                for s in ctx.store.segments(d, ctx.req["as_of"]):
                    b |= {s["segment_start_ms"], s["segment_end_ms"]}
    return sorted(b)


def facts_for_ad(ctx: CaseContext, facts: CreativeFacts, ad_id: str, client=None, model: str | None = None) -> list[dict]:
    out = []
    for rel in ctx.store.media_paths(ad_id):
        f = facts.get(rel)
        if f is None and client is not None:
            f = facts.extract(rel, client, model, boundaries(ctx, ad_id))
        out.append(f)
    return out


def apply_creative_verdicts(ctx: CaseContext, facts: CreativeFacts, judge: CreativeJudge, client=None,
                            facts_model: str = "gpt-6-luna", judge_model: str = "gpt-6-luna") -> dict:
    """Judge every candidate that carries a content rule. Returns {(ad, scope): verdict dict}."""
    results = {}
    for c in list(ctx.cands):
        if not c.creative_rule or (c.m.ad_id, c.m.scope_id) in ctx.creative_verdicts and ctx.creative_notes.get(c.key, {}).get("method") == "agent":
            continue
        if not c.m.eligible or c.m.outcome_status != "confirmed":
            continue   # verdict cannot change a decision; skip the cost
        ad = ctx.store.ad(c.m.ad_id)
        fl = facts_for_ad(ctx, facts, c.m.ad_id, client, facts_model)
        v = judge.judge(c.creative_rule, ad, fl, played_window(ctx, *c.key), client, judge_model, ctx.req["case_id"])
        ctx.creative_verdicts[c.key] = v["verdict"]
        ctx.creative_notes[c.key] = v
        results[c.key] = v
    ctx.recompute()
    return results
