"""Funding gate (R1-R3 plus eligibility, limits, creative verdicts). Machine reason codes."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import ad_limits as AL
from .case_params import CaseParams
from .metrics import PairMetrics, primary_value

SPANISH = re.compile(r"\b(prueba|comparte|tu|el|la|los|las|enlace|modo|ábrelo|pago|como|para)\b", re.I)


def passes_limit(rate: float, op: str, limit: float) -> bool:
    return rate <= limit + 1e-9 if op == "<=" else rate >= limit - 1e-9


def copy_language(ad_copy: str | None) -> str:
    if not ad_copy:
        return "unknown"
    return "Spanish" if len(SPANISH.findall(ad_copy)) >= 3 else "English"


@dataclass
class Candidate:
    m: PairMetrics
    primary: float | None
    primary_status: str
    value_per_unit: float | None
    sec_rate: float | None
    sec_status: str
    meets_limit: bool | None
    limit: object | None                 # data_access Limit
    limit_class: str | None
    fundable: bool = False
    reasons: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    creative_verdict: str | None = None  # pass | fail | unknown | None (no rule)
    creative_rule: str | None = None
    worst_case: dict | None = None

    @property
    def key(self):
        return (self.m.ad_id, self.m.scope_id)

    @property
    def ad_limit_usd(self):
        return getattr(self.limit, "max_spend_usd", None) if self.limit is not None and getattr(self.limit, "limit_id", "") else None


def value_per_unit(req: dict, params: CaseParams, ad_id: str) -> float | None:
    if req["objective"] != "net_value":
        return None
    if params.signed_terms and ad_id in params.signed_terms and (params.signed_terms_effective_on or "") <= req["as_of"]:
        return params.signed_terms[ad_id]           # already net of returns when the text says so
    if req.get("outcome_value_usd") is not None:
        return req["outcome_value_usd"] - (req.get("incentive_cost_usd") or 0.0)
    return None


def build_candidates(store, req: dict, params: CaseParams, pairs: list[PairMetrics], creative_verdicts: dict,
                     policy: str = "reported_and_effective", unknown_blocks: bool = True) -> list[Candidate]:
    out = []
    op, lim = req["secondary_operator"], req["secondary_limit_pct"]
    for p in pairs:
        vpu = value_per_unit(req, params, p.ad_id)
        prim, pst = primary_value(p, req, vpu)
        limit = store.current_limit(p.scope_id, p.ad_id, req["as_of"], policy)
        lclass = AL.classify_content(limit.reason, limit.max_spend_usd) if limit is not None and limit.limit_id else None
        rate, sst = p.sec_rate, p.sec_status
        c = Candidate(p, prim, pst, vpu, rate, sst, None, limit, lclass)
        # worst-case override from text (case_642/643)
        if params.worst_case and params.worst_case_variant_language:
            ad = store.ad(p.ad_id) or {}
            if copy_language(ad.get("ad_copy")) == params.worst_case_variant_language:
                w = params.worst_case
                best = round(100 * w.misroutes / w.denominator, 2)
                worst = round(100 * (w.misroutes + w.unresolved) / w.denominator, 2)
                tol = max(0, int(lim * w.denominator / 100) - w.misroutes)
                c.worst_case = {"best_case_pct": best, "worst_case_pct": worst, "max_additional_misroutes": tol,
                                "denominator": w.denominator, "adjudicated": w.adjudicated, "unresolved": w.unresolved}
                c.sec_rate, c.sec_status = worst, "partial_window"
                c.notes.append(f"secondary taken from the text's routing audit worst case {worst}% (best case {best}%)")
        c.meets_limit = None if c.sec_rate is None else passes_limit(c.sec_rate, op, lim)
        # creative verdict
        rule = None
        if lclass == "creative_requirement":
            rule = limit.reason
        if params.placement_requirement:
            rule = (rule + " | " if rule else "") + f"Placement approval requires the shipped creative to use {params.placement_requirement}"
        if rule:
            c.creative_rule = rule
            c.creative_verdict = creative_verdicts.get(c.key) or creative_verdicts.get(p.ad_id) or "unknown"
        gate(c, req, params, unknown_blocks)
        out.append(c)
    return out


def gate(c: Candidate, req: dict, params: CaseParams, unknown_blocks: bool = True):
    r = c.reasons; p = c.m
    if not p.eligible:
        r.append("INELIGIBLE_SCOPE")
    if p.outcome_status == "pending":
        r.append("PENDING_PRIMARY")
    elif p.outcome_status == "unavailable":
        r.append("UNAVAILABLE_PRIMARY")
    elif p.outcomes == 0:
        r.append("ZERO_OUTCOMES")
    elif params.require_at_least_n and p.outcomes < params.require_at_least_n:
        r.append("BELOW_N")
    if req["objective"] == "net_value" and p.outcome_status == "confirmed" and p.outcomes:
        if c.value_per_unit is None and not params.reservation_net_value:
            r.append("VALUE_UNAVAILABLE")
        elif c.primary is not None and c.primary <= 0 and not params.reservation_net_value:
            r.append("NONPOSITIVE_NET_VALUE")
    if c.sec_status in ("pending", "unavailable") and c.sec_rate is None:
        r.append("PENDING_SECONDARY" if c.sec_status == "pending" else "UNAVAILABLE_SECONDARY")
    elif c.meets_limit is False:
        r.append("FAILS_LIMIT")
    if p.base_guardrail:
        b = p.base_guardrail
        if b["meets"] is None:
            r.append("BASE_GUARDRAIL_UNKNOWN")
        elif not b["meets"]:
            r.append("FAILS_BASE_GUARDRAIL")
        if params.require_zero_base_events and (b["numerator"] is None or b["numerator"] > 0):
            r.append("BASE_EVENTS_NOT_ZERO")
    if c.limit_class == "blocked_zero":
        r.append("ZERO_LIMIT")
    if c.creative_verdict == "fail":
        r.append("SLOT_RULE_FAIL")
    elif c.creative_verdict == "unknown" and unknown_blocks:
        r.append("SLOT_RULE_UNKNOWN")
    c.fundable = not r
