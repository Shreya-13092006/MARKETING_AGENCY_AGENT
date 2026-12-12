"""Deterministic allocation (R4 tie order, R5 flag, shared caps, blocks, reservations, fixed options).

The model never supplies amounts. Leftover money stays unallocated."""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

from . import ad_limits as AL
from ..data_access.case_store import idnum
from .case_params import CaseParams
from .eligibility_gate import Candidate, passes_limit

EPS = 1e-9


@dataclass
class Line:
    ad_id: str
    scope_id: str
    amount: float
    binding: str               # SCOPE_CAP | AD_LIMIT | SHARED_CAP | BUDGET | BLOCK | RESERVATION | FIXED_OPTION
    note: str = ""


@dataclass
class Allocation:
    lines: list[Line]
    budget: float
    mode: str
    ranking: list[dict] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    detail: dict = field(default_factory=dict)

    @property
    def allocated(self) -> float:
        return round(sum(l.amount for l in self.lines), 2)

    @property
    def unallocated(self) -> float:
        return round(self.budget - self.allocated, 2)


def sort_key(c: Candidate, objective: str, op: str):
    m = c.m
    if objective == "cost_per_outcome":
        primary = c.primary
    elif objective == "net_value":
        primary = -(c.primary / m.spend_usd) if m.spend_usd else 0
    else:
        primary = -(m.outcomes / m.spend_usd) if m.spend_usd else 0
    safer = (c.sec_rate if op == "<=" else -c.sec_rate) if c.sec_rate is not None else math.inf
    return (primary, safer, -(m.outcomes or 0), idnum(m.ad_id), idnum(m.scope_id))


def _current_shared_cap(params: CaseParams, as_of: str) -> float | None:
    caps = [(d, v) for d, v in params.shared_caps if d <= as_of]
    return max(caps)[1] if caps else None


def allocate(cands: list[Candidate], req: dict, params: CaseParams, excluded: dict | None = None,
             r5_multiple: float = 2.0) -> Allocation:
    budget = float(req["budget_usd"])
    excluded = excluded or {}
    op = req["secondary_operator"]
    fund = [c for c in cands if c.fundable and c.key not in excluded]
    if params.fixed_options:
        return _fixed_options(cands, req, params, budget)
    if params.block_mode == "at_most_one_block":
        return _one_block(fund, req, budget)
    if params.reservation_net_value:
        return _reservation(fund, req, budget)
    fund.sort(key=lambda c: sort_key(c, req["objective"], op))
    used_scope, used_shared, lines = {}, 0.0, []
    shared_cap = _current_shared_cap(params, req["as_of"]) if params.shared_cap_ads else None
    remaining = budget
    ranking = [{"rank": i + 1, "ad_id": c.m.ad_id, "scope_id": c.m.scope_id, "primary": c.primary,
                "secondary": c.sec_rate} for i, c in enumerate(fund)]
    for c in fund:
        caps = {"BUDGET": remaining}
        if c.m.scope_cap_usd is not None:
            caps["SCOPE_CAP"] = c.m.scope_cap_usd - used_scope.get(c.m.scope_id, 0.0)
        if c.ad_limit_usd is not None:
            caps["AD_LIMIT"] = c.ad_limit_usd
        if shared_cap is not None and c.m.ad_id in params.shared_cap_ads:
            caps["SHARED_CAP"] = shared_cap - used_shared
        binding = min(caps, key=lambda k: (caps[k], k != "BUDGET"))
        amt = round(max(0.0, caps[binding]), 2)
        if amt <= EPS:
            continue
        lines.append(Line(c.m.ad_id, c.m.scope_id, amt, binding))
        used_scope[c.m.scope_id] = used_scope.get(c.m.scope_id, 0.0) + amt
        if shared_cap is not None and c.m.ad_id in params.shared_cap_ads:
            used_shared += amt
        remaining = round(remaining - amt, 2)
        if remaining <= EPS:
            break
    a = Allocation(lines, budget, "greedy", ranking)
    if shared_cap is not None:
        a.detail["shared_cap_usd"] = shared_cap
    for l in lines:
        c = next(x for x in fund if x.key == (l.ad_id, l.scope_id))
        if c.m.spend_usd and l.amount > r5_multiple * c.m.spend_usd:
            a.flags.append(f"R5: {l.ad_id}/{l.scope_id} ${l.amount:g} is above {r5_multiple:g}x its past spend ${c.m.spend_usd:g}")
    return a


def _one_block(fund: list[Candidate], req: dict, budget: float) -> Allocation:
    """'Book at most one complete block': project floor(price / hist_spend * hist_outcomes); best projection wins."""
    opts = []
    for c in fund:
        if c.limit_class != "indivisible_block":
            continue
        price = AL.block_price(c.limit.reason) or c.ad_limit_usd
        if price is None or price > budget + EPS or (c.m.scope_cap_usd is not None and price > c.m.scope_cap_usd + EPS):
            continue
        proj = math.floor(price / c.m.spend_usd * c.m.outcomes + 1e-9) if c.m.spend_usd else 0
        opts.append((c, price, proj))
    ranking = [{"ad_id": c.m.ad_id, "scope_id": c.m.scope_id, "block_usd": pr, "projected_outcomes": pj,
                "limit_id": c.limit.limit_id} for c, pr, pj in opts]
    if not opts:
        return Allocation([], budget, "one_block", ranking)
    op = req["secondary_operator"]
    opts.sort(key=lambda t: (-t[2], t[1], (t[0].sec_rate if op == "<=" else -t[0].sec_rate) if t[0].sec_rate is not None else 0,
                             idnum(t[0].m.ad_id)))
    c, price, proj = opts[0]
    a = Allocation([Line(c.m.ad_id, c.m.scope_id, price, "BLOCK", f"projected {proj} outcomes")], budget, "one_block", ranking)
    a.detail["chosen"] = {"ad_id": c.m.ad_id, "projected_outcomes": proj, "block_usd": price}
    return a


def _reservation(fund: list[Candidate], req: dict, budget: float) -> Allocation:
    """Full-budget alternatives: net = floor(price*outcomes/spend) * (contribution - incentive) - price; best positive wins."""
    inc = req.get("incentive_cost_usd") or 0.0
    opts = []
    for c in fund:
        contrib = AL.contribution(c.limit.reason) if c.limit is not None and c.limit.limit_id else None
        price = c.ad_limit_usd
        if contrib is None or price is None or price > budget + EPS:
            continue
        proj = math.floor(price * c.m.outcomes / c.m.spend_usd + 1e-9) if c.m.spend_usd else 0
        net = round(proj * (contrib - inc) - price, 2)
        opts.append((c, price, proj, contrib, net))
    ranking = [{"ad_id": c.m.ad_id, "scope_id": c.m.scope_id, "reservation_usd": pr, "projected_outcomes": pj,
                "contribution_per_order": ct, "incentive_per_order": inc, "net_value_usd": nv, "limit_id": c.limit.limit_id}
               for c, pr, pj, ct, nv in opts]
    pos = [o for o in opts if o[4] > 0]
    if not pos:
        return Allocation([], budget, "reservation", ranking)
    pos.sort(key=lambda t: (-t[4], idnum(t[0].m.ad_id)))
    c, price, proj, contrib, net = pos[0]
    a = Allocation([Line(c.m.ad_id, c.m.scope_id, price, "RESERVATION", f"net value ${net:g}")], budget, "reservation", ranking)
    a.detail["chosen"] = {"ad_id": c.m.ad_id, "net_value_usd": net, "projected_outcomes": proj}
    return a


def _fixed_options(cands: list[Candidate], req: dict, params: CaseParams, budget: float) -> Allocation:
    """case_293 / case_442: buy each option at most once; the bundle overlaps both standalones."""
    by_region = {}
    for c in cands:
        by_region.setdefault((c.m.ad_id, (c.m.region or "").lower()), c)
    opts = params.fixed_options
    names = [o.name for o in opts]
    bundle = [o for o in opts if "bundle" in o.name.lower()]
    best, evals = None, []
    for k in range(1, len(opts) + 1):
        for combo in itertools.combinations(opts, k):
            if any("bundle" in o.name.lower() for o in combo) and len(combo) > 1:
                continue                                   # bundle overlaps both standalone buys
            spend = sum(l["spend_usd"] for o in combo for l in o.lines)
            orders = sum(l["outcomes"] for o in combo for l in o.lines)
            ev = {"options": [o.name for o in combo], "spend_usd": spend, "projected_outcomes": orders, "ok": True, "why": []}
            if spend > budget + EPS:
                ev["ok"] = False; ev["why"].append("over budget")
            per_line = {}
            for o in combo:
                for l in o.lines:
                    per_line[(l["ad_id"], l["region"].lower())] = per_line.get((l["ad_id"], l["region"].lower()), 0) + l["spend_usd"]
            for (ad, reg), amt in per_line.items():
                c = by_region.get((ad, reg))
                if c is None or not c.m.eligible:
                    ev["ok"] = False; ev["why"].append(f"{ad} {reg}: no eligible scope"); continue
                if c.m.scope_cap_usd is not None and amt > c.m.scope_cap_usd + EPS:
                    ev["ok"] = False; ev["why"].append(f"{ad} {reg}: scope cap {c.m.scope_cap_usd:g}")
                if c.ad_limit_usd is not None and amt > c.ad_limit_usd + EPS:
                    ev["ok"] = False; ev["why"].append(f"{ad} {reg}: ad limit {c.ad_limit_usd:g} ({c.limit.limit_id})")
            num = sum(v[0] for o in combo for v in o.secondary_events.values())
            den = sum(v[1] for o in combo for v in o.secondary_events.values())
            rate = round(100 * num / den, 2) if den else None
            ev["combined_secondary_pct"] = rate
            if rate is None or not passes_limit(rate, req["secondary_operator"], req["secondary_limit_pct"]):
                ev["ok"] = False; ev["why"].append(f"combined secondary {rate}% fails")
            if params.per_market_secondary_cap is not None:
                for o in combo:
                    for reg, (n, d) in o.secondary_events.items():
                        r = round(100 * n / d, 2)
                        if r > params.per_market_secondary_cap + EPS:
                            ev["ok"] = False; ev["why"].append(f"{o.name} {reg} {r}% above per-market cap {params.per_market_secondary_cap:g}%")
            evals.append(ev)
            if ev["ok"] and (best is None or (orders, -spend) > (best[1]["projected_outcomes"], -best[1]["spend_usd"])):
                best = (combo, ev)
    a = Allocation([], budget, "fixed_options", ranking=evals)
    if best:
        merged = {}
        for o in best[0]:
            for l in o.lines:
                c = by_region[(l["ad_id"], l["region"].lower())]
                merged[(c.m.ad_id, c.m.scope_id)] = merged.get((c.m.ad_id, c.m.scope_id), 0) + l["spend_usd"]
        a.lines = [Line(ad, sc, amt, "FIXED_OPTION", " + ".join(best[1]["options"])) for (ad, sc), amt in merged.items()]
        a.detail["chosen"] = best[1]
    return a
