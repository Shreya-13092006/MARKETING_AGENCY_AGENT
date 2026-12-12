"""Deterministic planner: produces a complete, contract-valid row with no model calls.

Used for --rules-only runs, as the baseline the LLM plan is validated against, and as the fallback
when the agent loop fails or runs out of budget."""
from __future__ import annotations

from ..output.row_builder import build_row
from .case_context import CaseContext


def comparisons(ctx: CaseContext) -> list[dict]:
    out = []
    for c in ctx.analyzed_comparisons():
        c = {k: v for k, v in c.items() if k not in ("arm_results", "valid_for_causal_claim")}
        out.append(c)
    t = ctx.proposed_test()
    if t:
        out.append(t)
    return out


def plan_row(ctx: CaseContext, rationale: str | None = None, recs: list | None = None, extra_notes: list | None = None) -> dict:
    comps = comparisons(ctx)
    recs = ctx.creative_recommendations() if recs is None else recs
    ev = ctx.evidence_refs(comps, recs)
    text = rationale or ctx.template_rationale()
    blocked = ctx.followup_blocked()
    if blocked and not rationale:
        text += f" No follow-up test: {blocked}."
    if ctx.allocation.flags and not rationale:
        text += " " + " ".join(ctx.allocation.flags) + "."
    if extra_notes:
        text += " " + " ".join(extra_notes)
    return build_row(ctx.req["case_id"], ctx.allocations_json(), ctx.allocation.unallocated, ctx.decision_metrics(),
                     comps, recs, ev, text)
