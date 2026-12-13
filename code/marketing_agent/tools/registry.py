"""Tools the agent can call. Every result uses one envelope; as_of is injected, never model-supplied.

Read tools only return records visible at the case's as_of. Write tools change judgments
(constraints with a verbatim quote, creative verdicts with evidence, exclusions with a reason code);
amounts are always recomputed by the deterministic allocator."""
from __future__ import annotations

import json
import re

from ..agent.case_context import CaseContext, num
from ..agent.rules_only_planner import comparisons as det_comparisons
from ..creative.service import facts_for_ad, played_window
from ..output.row_builder import build_row
from ..output.submission_checks import check_plan

EXCLUDE_CODES = ["TEXT_CONDITION_UNMET", "CLOSED_MARKET", "SLOT_RULE_FAIL", "NOT_IN_REQUESTED_MARKETS", "CLIENT_INSTRUCTION"]
SETTABLE = {"require_at_least_n": "integer", "shared_caps": "list of [effective_on, usd]", "shared_cap_ads": "list of ad ids",
            "signed_terms": "object ad_id->usd", "signed_terms_effective_on": "date", "test_report_by": "date",
            "followup_only_if_zero_ad": "ad id or null", "placement_requirement": "string or null",
            "require_zero_base_events": "boolean", "block_mode": "none|at_most_one_block", "reservation_net_value": "boolean"}


def _s(desc, props, req=None):
    return {"type": "function", "name": desc[0], "description": desc[1], "strict": True,
            "parameters": {"type": "object", "properties": props, "required": req if req is not None else list(props),
                           "additionalProperties": False}}


STR = {"type": "string"}
NSTR = {"type": ["string", "null"]}
TOOLS = [
    _s(("get_case_overview", "Request, brief, parsed constraints (with quotes), every ad x market line with as_of-visible "
        "metrics, gate reasons, ad limits (with their reason text) and the current deterministic allocation."), {}),
    _s(("get_records", "Fetch raw rows by id (delivery_, outcome-report_, secondary-report_, ad-limit_, scope_, ad_, "
        "ab-test_, arm_, video-segment_). Rows reported after as_of are withheld."), {"ids": {"type": "array", "items": STR}}),
    _s(("get_comparisons", "Completed A/B comparisons visible at as_of with per-arm pooled metrics and validity flags, plus the "
        "deterministic proposed-test arithmetic."), {}),
    _s(("get_creative", "Ad copy, CTA, media facts (frame-by-frame for video), video segment retention/CTA metrics, the "
        "placement content rule and the current creative verdict for an ad."), {"ad_id": STR}),
    _s(("set_constraint", "Correct one parsed constraint. `quote` must be copied verbatim from the request question. Value is "
        "JSON text. Fields: " + json.dumps(SETTABLE)), {"field": STR, "value_json": STR, "quote": STR}),
    _s(("set_creative_verdict", "Override the creative verdict for an ad in a market after reading get_creative. Evidence "
        "must cite a frame timestamp or visible text."), {"ad_id": STR, "scope_id": STR,
                                                          "verdict": {"type": "string", "enum": ["pass", "fail", "unknown"]},
                                                          "evidence": STR}),
    _s(("exclude_line", "Hold a line the gate would fund, for a reason stated in the request or records. Reason codes: "
        + ", ".join(EXCLUDE_CODES)), {"ad_id": STR, "scope_id": STR, "reason_code": {"type": "string", "enum": EXCLUDE_CODES},
                                       "evidence": STR}),
    _s(("submit_plan", "Submit the final answer. Allocations, metrics and evidence ids are generated from the current state. "
        "You supply the rationale, creative recommendations and wording for comparisons. Returns problems to fix, or accepted."),
       {"rationale": STR,
        "creative_recommendations": {"type": "array", "items": {"type": "object", "additionalProperties": False,
            "properties": {"ad_variant_id": NSTR, "element": STR, "reference": STR, "proposed_change": STR, "reason": STR,
                           "source_id": STR},
            "required": ["ad_variant_id", "element", "reference", "proposed_change", "reason", "source_id"]}},
        "analyzed_findings": {"type": "array", "items": {"type": "object", "additionalProperties": False,
            "properties": {"comparison_id": STR, "finding": STR}, "required": ["comparison_id", "finding"]}},
        "proposed_test": {"type": ["object", "null"], "additionalProperties": False,
            "properties": {"include": {"type": "boolean"}, "arms": {"type": "array", "items": STR},
                           "varied": {"type": "array", "items": STR}, "held_fixed": {"type": "array", "items": STR},
                           "decision_rule": STR},
            "required": ["include", "arms", "varied", "held_fixed", "decision_rule"]}}),
]


class ToolRegistry:
    def __init__(self, ctx: CaseContext, facts=None, judge=None, client=None, creative_model="gpt-6-luna"):
        self.ctx, self.facts, self.judge, self.client, self.creative_model = ctx, facts, judge, client, creative_model
        self.final_row = None
        self.attempts = 0
        self.rejections = 0
        self.final_accepted = False

    # ------------------------------------------------------------------ dispatch
    def call(self, name: str, args: dict, call_id: str) -> dict:
        try:
            fn = getattr(self, "t_" + name)
        except AttributeError:
            return self._env(name, call_id, False, None, [], [f"unknown tool {name}"])
        try:
            data, ids, warn = fn(**args)
            self.ctx.seen_ids |= set(ids)
            return self._env(name, call_id, True, data, ids, warn)
        except Exception as e:  # noqa: BLE001
            return self._env(name, call_id, False, None, [], [f"{type(e).__name__}: {e}"])

    def _env(self, tool, call_id, ok, data, ids, warnings):
        return {"ok": ok, "tool": tool, "call_id": call_id, "as_of": self.ctx.req["as_of"], "data": data,
                "source_ids": sorted(set(ids)), "warnings": warnings}

    # ------------------------------------------------------------------ read tools
    def t_get_case_overview(self):
        ctx = self.ctx; r = ctx.req; ids = [r["case_id"]]
        lines = []
        for c in ctx.cands:
            m = c.m
            ids += m.outcome_report_ids + m.sec_report_ids + [m.scope_id, m.ad_id] + m.delivery_ids
            lim = None
            if c.limit is not None and c.limit.limit_id:
                lim = {"limit_id": c.limit.limit_id, "max_spend_usd": c.limit.max_spend_usd, "effective_on": c.limit.effective_on,
                       "reported_on": c.limit.reported_on, "class": c.limit_class, "reason": c.limit.reason,
                       "ignored": c.limit.ignored}
                ids.append(c.limit.limit_id)
            lines.append({"ad_id": m.ad_id, "scope_id": m.scope_id, "market": m.region, "eligible": m.eligible,
                          "scope_cap_usd": m.scope_cap_usd, "deliveries": m.delivery_ids, "spend_usd": m.spend_usd,
                          "qualifying_outcomes": m.outcomes, "outcome_status": m.outcome_status,
                          "primary": c.primary, "primary_status": c.primary_status, "value_per_unit": c.value_per_unit,
                          "secondary_rate": c.sec_rate, "secondary_status": c.sec_status,
                          "secondary_counts": [m.sec_numerator, m.sec_denominator], "meets_limit": c.meets_limit,
                          "base_guardrail": m.base_guardrail, "worst_case": c.worst_case, "ad_limit": lim,
                          "creative_rule": c.creative_rule, "creative_verdict": c.creative_verdict,
                          "fundable": c.fundable, "gate_reasons": c.reasons, "ignored_reports": m.ignored[:8],
                          "outcome_definitions": m.definitions})
        a = ctx.allocation
        b = ctx.brief or {}
        data = {"request": {k: r[k] for k in ("case_id", "campaign_id", "as_of", "question", "objective", "success_event", "budget_usd",
                                               "outcome_value_usd", "incentive_cost_usd", "secondary_metric", "secondary_operator",
                                               "secondary_limit_pct")},
                "brief": {k: b.get(k) for k in ("brand", "title", "about", "primary_metric_text", "qualifying_outcome_text",
                                                "testing_allowance_usd", "decision_deadline_text")},
                "parsed_constraints": ctx.params.model_dump(exclude_defaults=True),
                "lines": lines,
                "allocation": {"mode": a.mode, "lines": [l.__dict__ for l in a.lines], "unallocated_usd": a.unallocated,
                               "ranking": a.ranking, "flags": a.flags, "detail": a.detail},
                "exclusions": {f"{k[0]}|{k[1]}": v for k, v in ctx.exclusions.items()},
                "followup_blocked": ctx.followup_blocked()}
        return data, ids, []

    def t_get_records(self, ids):
        st, as_of = self.ctx.store, self.ctx.req["as_of"]
        out, warn, ok_ids = {}, [], []
        for i in ids[:40]:
            d = st.id_dates.get(i, "missing")
            if d == "missing":
                warn.append(f"{i}: unknown id"); continue
            if d and d > as_of:
                warn.append(f"{i}: reported {d}, after as_of; withheld"); continue
            row = (st.outcome_by_id.get(i) or st.secondary_by_id.get(i) or st.deliveries.get(i) or st.scopes.get(i) or st.ads.get(i)
                   or next((x for x in st.limits_rows if x["limit_id"] == i), None)
                   or next((x for x in st.segments_rows if x["segment_report_id"] == i), None)
                   or [x for x in st.ab_rows if i in (x["comparison_id"], x["arm_id"])] or st.requests.get(i))
            out[i] = row; ok_ids.append(i)
        return out, ok_ids, warn

    def t_get_comparisons(self):
        ctx = self.ctx
        analyzed = ctx.analyzed_comparisons()
        ids = []
        for c in analyzed:
            ids.append(c["comparison_id"]); ids += [a["arm_id"] for a in c["arm_results"]]
            ids += [d for a in c["arm_results"] for d in a["deliveries"]]
        hidden = [t["comparison_id"] for t in ctx.ab_tests() if not t["visible"]]
        return {"analyzed": analyzed, "not_yet_visible": hidden, "proposed_test": ctx.proposed_test(),
                "wants_test": ctx.wants_test(), "followup_blocked": ctx.followup_blocked(),
                "test_quote": ctx.test_quote().model_dump() if ctx.test_quote() else None}, ids, []

    def t_get_creative(self, ad_id):
        ctx = self.ctx; st = ctx.store
        ad = st.ad(ad_id)
        if not ad:
            raise ValueError(f"{ad_id} not found")
        facts = facts_for_ad(ctx, self.facts, ad_id, self.client, self.creative_model) if self.facts else []
        segs, ids = [], [ad_id]
        for c in ctx.cands:
            if c.m.ad_id == ad_id:
                for d in c.m.delivery_ids:
                    for s in st.segments(d, ctx.req["as_of"]):
                        segs.append(s); ids.append(s["segment_report_id"])
        rules = [{"scope_id": c.m.scope_id, "rule": c.creative_rule, "verdict": c.creative_verdict,
                  "judge": ctx.creative_notes.get(c.key), "played_window_ms": played_window(ctx, *c.key)}
                 for c in ctx.cands if c.m.ad_id == ad_id and c.creative_rule]
        return {"ad": ad, "media": [{k: v for k, v in (f or {}).items() if k not in ("sha256",)} for f in facts],
                "segments": segs, "rules": rules}, ids, ([] if facts and all(facts) else ["creative facts not available for some media"])

    # ------------------------------------------------------------------ write tools
    def t_set_constraint(self, field, value_json, quote):
        ctx = self.ctx
        if field not in SETTABLE:
            raise ValueError(f"field must be one of {list(SETTABLE)}")
        if quote.strip() not in " ".join(ctx.req["question"].split()) and quote.strip() not in ctx.req["question"]:
            raise ValueError("quote is not a verbatim substring of the request question")
        val = json.loads(value_json)
        if field == "shared_caps":
            val = [(str(d), float(v)) for d, v in val]
        setattr(ctx.params, field, val)
        ctx.params.quotes[field] = quote
        ctx.recompute()
        return {"field": field, "value": val, "allocation": [l.__dict__ for l in ctx.allocation.lines],
                "unallocated_usd": ctx.allocation.unallocated}, [], []

    def t_set_creative_verdict(self, ad_id, scope_id, verdict, evidence):
        ctx = self.ctx; c = ctx.cand(ad_id, scope_id)
        if c is None or not c.creative_rule:
            raise ValueError("no content rule applies to that line")
        if not re.search(r"\d|['\"‘’“”]", evidence):
            raise ValueError("evidence must cite a timestamp or quoted visible text")
        ctx.creative_verdicts[(ad_id, scope_id)] = verdict
        ctx.creative_notes[(ad_id, scope_id)] = {"verdict": verdict, "reason": evidence, "method": "agent"}
        ctx.recompute()
        return {"line": [ad_id, scope_id], "verdict": verdict, "fundable": ctx.cand(ad_id, scope_id).fundable,
                "allocation": [l.__dict__ for l in ctx.allocation.lines]}, [], []

    def t_exclude_line(self, ad_id, scope_id, reason_code, evidence):
        ctx = self.ctx
        if ctx.cand(ad_id, scope_id) is None:
            raise ValueError("unknown line")
        if len(evidence.strip()) < 12:
            raise ValueError("evidence must state the instruction or record behind the exclusion")
        ctx.exclusions[(ad_id, scope_id)] = {"reason_code": reason_code, "evidence": evidence}
        ctx.recompute()
        return {"excluded": [ad_id, scope_id], "allocation": [l.__dict__ for l in ctx.allocation.lines],
                "unallocated_usd": ctx.allocation.unallocated}, [], []

    # ------------------------------------------------------------------ submit
    def t_submit_plan(self, rationale, creative_recommendations, analyzed_findings, proposed_test):
        ctx = self.ctx; self.attempts += 1
        comps = det_comparisons(ctx)
        fmap = {f["comparison_id"]: f["finding"] for f in analyzed_findings}
        problems = []
        for c in comps:
            if c["status"] == "analyzed" and c["comparison_id"] in fmap:
                c["finding"] = fmap[c["comparison_id"]]
        for cid in fmap:
            if cid not in {c.get("comparison_id") for c in comps}:
                problems.append(f"analyzed_findings cites {cid}, which is not a completed comparison visible at as_of")
        det_test = next((c for c in comps if c["status"] == "proposed"), None)
        if proposed_test is not None:
            if not proposed_test["include"]:
                comps = [c for c in comps if c["status"] != "proposed"]
            else:
                base = det_test or {"status": "proposed", "comparison_id": None}
                if det_test is None and ctx.followup_blocked():
                    problems.append(f"proposed test conflicts with the request: {ctx.followup_blocked()}")
                base.update({k: proposed_test[k] for k in ("arms", "varied", "held_fixed", "decision_rule") if proposed_test[k]})
                if len(base.get("varied", [])) != 1:
                    problems.append("a proposed test must vary exactly one element")
                comps = [c for c in comps if c["status"] != "proposed"] + [base]
        known = set(ctx.store.id_dates)
        for r in creative_recommendations:
            sid = r["source_id"]
            if sid not in known:
                problems.append(f"creative recommendation source_id {sid} does not exist")
            elif (ctx.store.id_dates[sid] or "") > ctx.req["as_of"]:
                problems.append(f"creative recommendation source_id {sid} is after as_of")
            if r["ad_variant_id"] and not ctx.store.ad(r["ad_variant_id"]):
                problems.append(f"unknown ad_variant_id {r['ad_variant_id']}")
        problems += self._rationale_checks(rationale)
        ev = ctx.evidence_refs(comps, creative_recommendations)
        row = build_row(ctx.req["case_id"], ctx.allocations_json(), ctx.allocation.unallocated, ctx.decision_metrics(), comps,
                        creative_recommendations, ev, rationale)
        problems += check_plan(ctx, row)
        if problems and self.attempts <= 3:
            self.rejections += 1
            return {"accepted": False, "problems": problems, "attempt": self.attempts}, [], []
        self.final_row = row
        self.final_accepted = not problems
        return {"accepted": True, "problems_ignored": problems}, [], []

    def _rationale_checks(self, text: str) -> list[str]:
        ctx = self.ctx; p = []
        if len(text) < 60:
            p.append("rationale is too short; explain the allocation, what was held and why")
        for l in ctx.allocation.lines:
            if l.ad_id not in text:
                p.append(f"rationale does not mention funded line {l.ad_id}")
        money = {round(float(x.replace(",", "")), 2) for x in re.findall(r"\$(\d[\d,]*(?:\.\d+)?)", text)}
        allowed = {round(float(v), 2) for v in [ctx.req["budget_usd"], ctx.allocation.unallocated, ctx.allocation.allocated]
                   + [l.amount for l in ctx.allocation.lines]}
        for c in ctx.cands:
            allowed |= {round(x, 2) for x in [c.m.spend_usd, c.primary or 0, c.m.scope_cap_usd or 0, c.ad_limit_usd or 0,
                                               c.value_per_unit or 0] if x is not None}
        for r in ctx.allocation.ranking:
            allowed |= {round(float(v), 2) for v in r.values() if isinstance(v, (int, float))}
        t = ctx.proposed_test() or {}
        allowed |= {round(float(t[k]), 2) for k in ("estimated_cost_usd", "available_for_test_usd") if k in t}
        q = ctx.test_quote()
        if q:
            allowed |= {q.per_arm_usd, q.setup_fee_usd}
        allowed |= {round(float(x), 2) for x in re.findall(r"\$(\d+(?:\.\d+)?)", ctx.req["question"])}
        for c in ctx.cands:
            if c.limit is not None and c.limit.reason:
                allowed |= {round(float(x), 2) for x in re.findall(r"\$(\d+(?:\.\d+)?)", c.limit.reason)}
        stray = sorted(m for m in money if not any(abs(m - a) <= 0.011 for a in allowed))
        if stray:
            p.append(f"rationale quotes dollar amounts not found in the plan or records: {stray}")
        return p
