"""One case's deterministic state: params -> pairs -> gate -> allocation -> comparisons/tests/creative/evidence.

Both the rules-only planner and the LLM tools operate on this object. Anything numeric is computed
here; the model can only change params (with quotes), creative verdicts, and exclusions (with reasons)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..data_access.case_store import Store, idnum
from ..rules import ad_limits as AL
from ..rules.budget_allocator import Allocation, allocate
from ..rules.case_params import CaseParams, parse_quote_text, regex_extract
from ..rules.eligibility_gate import Candidate, build_candidates, passes_limit
from ..rules.metrics import case_pairs, rate_of
from ..rules.test_budget import plan_test

UNIT = {"cost_per_outcome": "USD", "net_value": "USD", "max_confirmed_outcomes": "count"}


def ms_ts(ms: int) -> str:
    s, rem = divmod(int(ms), 1000)
    base = f"{s // 60:02d}:{s % 60:02d}"
    return base + (f".{rem // 100}" if rem >= 100 else "")


def num(x):
    if x is None:
        return None
    x = round(float(x), 2)
    return int(x) if x == int(x) else x


def creative_rationale_for_candidate(ad_id: str, verdict: str, rule: str, note: dict) -> str:
    if verdict == "fail":
        reason = note.get("reason") or "the visible creative breaks a placement requirement"
        reason = re.sub(r"^\s*(?:The ad fails because|Fail:)\s*", "", reason, flags=re.IGNORECASE).strip()
        reason = reason.rstrip(" .")
        if reason:
            reason = reason[0].lower() + reason[1:]
        return f"Held: {ad_id} fails the creative rule because {reason}."
    return ""


def creative_requirement(rule: str) -> str:
    normalized = re.sub(r"\s+", " ", (rule or "")).strip()
    for sentence in re.split(r"(?<=[.!?])\s+", normalized):
        match = re.search(r"\brequires\b\s*(.+)$", sentence, flags=re.IGNORECASE)
        if match:
            requirement = match.group(1).strip().rstrip(" .!?\"'")
            if requirement:
                return requirement
    return "the placement's creative requirement"


def append_creative_rationale(row: dict, notes: list[str], case_notes: list[str] | None = None) -> dict:
    """Add wording only; preserve every allocation and numeric output field exactly."""
    out = dict(row)
    rationale = out.get("rationale", "")
    for note in [*notes, *(case_notes or [])]:
        if note not in rationale:
            rationale = f"{rationale} {note}".strip()
    out["rationale"] = rationale
    return out


@dataclass
class CaseContext:
    store: Store
    req: dict
    cfg: dict
    params: CaseParams = None
    creative_verdicts: dict = field(default_factory=dict)    # (ad, scope) or ad -> pass|fail|unknown
    creative_notes: dict = field(default_factory=dict)
    exclusions: dict = field(default_factory=dict)            # (ad, scope) -> {reason_code, evidence}
    pairs: list = field(default_factory=list)
    cands: list[Candidate] = field(default_factory=list)
    allocation: Allocation | None = None
    seen_ids: set = field(default_factory=set)               # ids returned by tools (agent mode)

    @classmethod
    def build(cls, store: Store, case_id: str, cfg: dict) -> "CaseContext":
        req = store.request(case_id)
        ctx = cls(store, req, cfg, regex_extract(req))
        ctx.pairs = case_pairs(store, req)
        ctx.recompute()
        return ctx

    # ------------------------------------------------------------------ core
    def recompute(self):
        rules = self.cfg.get("rules", {})
        self.cands = build_candidates(self.store, self.req, self.params, self.pairs, self.creative_verdicts,
                                      rules.get("ad_limit_policy", "reported_and_effective"),
                                      rules.get("creative_unknown_blocks_funding", True))
        if self.params.reservation_net_value:   # report historical net value with the signed contribution
            inc = self.req.get("incentive_cost_usd") or 0.0
            for c in self.cands:
                ct = AL.contribution(c.limit.reason) if c.limit is not None and c.limit.limit_id else None
                if ct is not None and c.m.outcome_status == "confirmed":
                    c.value_per_unit = ct - inc
                    c.primary = round(c.m.outcomes * c.value_per_unit - c.m.spend_usd, 2); c.primary_status = "confirmed"
        for k, ex in self.exclusions.items():
            for c in self.cands:
                if c.key == tuple(k):
                    c.notes.append(f"excluded by agent: {ex['reason_code']}")
        self.allocation = allocate(self.cands, self.req, self.params, {tuple(k): v for k, v in self.exclusions.items()},
                                   rules.get("r5_flag_multiple", 2.0))

    @property
    def brief(self):
        return self.store.brief(self.req["campaign_id"])

    def cand(self, ad_id, scope_id) -> Candidate | None:
        return next((c for c in self.cands if c.key == (ad_id, scope_id)), None)

    # ------------------------------------------------------------------ decision metrics
    def decision_metrics(self) -> list[dict]:
        req = self.req; out = []
        for c in self.cands:
            pst = c.primary_status
            prim = {"name": req["objective"], "value": num(c.primary) if c.primary is not None else None,
                    "unit": UNIT[req["objective"]], "status": pst}
            if req["objective"] == "max_confirmed_outcomes" and c.primary is not None:
                prim["value"] = int(c.primary)
            sec = {"name": req["secondary_metric"], "value": num(c.sec_rate), "unit": "percent",
                   "status": c.sec_status if c.sec_rate is not None or c.sec_status != "confirmed" else "unavailable",
                   "operator": req["secondary_operator"], "limit": num(req["secondary_limit_pct"]),
                   "meets_limit": c.meets_limit}
            d = {"ad_variant_id": c.m.ad_id, "scope": {"scope_id": c.m.scope_id}, "primary": prim, "secondary": sec,
                 "spend_usd": num(c.m.spend_usd), "qualifying_outcomes": c.m.outcomes}
            if c.worst_case:
                d["secondary_bounds"] = c.worst_case
            if c.m.base_guardrail:
                b = c.m.base_guardrail
                d["base_guardrail"] = {"name": b["metric"], "value": num(b["rate"]), "unit": "percent", "status": b["status"],
                                       "operator": b["op"], "limit": num(b["limit"]), "meets_limit": b["meets"]}
            out.append(d)
        return out

    def allocations_json(self) -> list[dict]:
        return [{"ad_variant_id": l.ad_id, "scope": {"scope_id": l.scope_id}, "allocation_usd": num(l.amount)}
                for l in self.allocation.lines]

    # ------------------------------------------------------------------ comparisons
    def _arm_stats(self, dids: list[str]) -> dict:
        req = self.req
        outs, _ = self.store.visible_outcomes(dids, req["success_event"], req["as_of"])
        secs, _ = self.store.visible_secondary(dids, req["secondary_metric"], req["as_of"])
        spend = round(sum(self.store.deliveries[d]["spend_usd"] for d in dids), 2)
        if len({r.delivery_id for r in outs}) < len(dids) or any(r.pending for r in outs):
            cnt, ost = None, "pending" if any(r.pending for r in outs) else "unavailable"
        else:
            cnt, ost = int(sum(r.numerator for r in outs)), "confirmed"
        n, d, rate, sst = rate_of(secs) if len({r.delivery_id for r in secs}) == len(dids) else (None, None, None, "unavailable")
        cpo = round(spend / cnt, 2) if cnt else None
        meets = None if rate is None else passes_limit(rate, req["secondary_operator"], req["secondary_limit_pct"])
        return {"deliveries": dids, "spend_usd": spend, "outcomes": cnt, "outcome_status": ost, "cost_per_outcome": cpo,
                "secondary_rate": rate, "secondary_num": n, "secondary_den": d, "secondary_status": sst, "meets_limit": meets,
                "outcome_ids": [r.source_id for r in outs], "secondary_ids": [r.source_id for r in secs],
                "ads": sorted({self.store.deliveries[x]["ad_id"] for x in dids})}

    def ab_tests(self) -> list[dict]:
        dids = [d for p in self.pairs for d in p.delivery_ids] + [d for d in self.params.reference_deliveries if d in self.store.deliveries]
        res = []
        for cid, info in sorted(self.store.ab_for_deliveries(dids, self.req["as_of"]).items(), key=lambda kv: idnum(kv[0])):
            rows = info["rows"]
            arms = {}
            for r in rows:
                arms.setdefault(r["arm_id"], []).append(r)
            arm_out = []
            for aid in sorted(arms, key=idnum):
                ar = arms[aid]
                st = self._arm_stats(sorted({r["delivery_id"] for r in ar}, key=idnum))
                st.update({"arm_id": aid, "assignment_method": ar[0]["assignment_method"],
                           "random": all("random" in r["assignment_method"].lower() for r in ar)})
                arm_out.append(st)
            changed = rows[0]["changed_element"]; held = rows[0]["held_fixed"]
            extra = bool(re.search(r"also reports a CTA difference|different languages|different advertised PDF", changed))
            res.append({"comparison_id": cid, "visible": info["visible"], "reported_on": max(r["reported_on"] for r in rows),
                        "changed_element": changed, "held_fixed": held, "arms": arm_out,
                        "randomized": all(a["random"] for a in arm_out), "single_change": not extra,
                        "settled": all(a["outcome_status"] == "confirmed" and a["secondary_status"] == "confirmed" for a in arm_out),
                        "pooled_arms": [a["arm_id"] for a in arm_out if len(a["deliveries"]) > 1]})
        return res

    def analyzed_comparisons(self) -> list[dict]:
        out = []
        prim = self.req["objective"]
        for t in self.ab_tests():
            if not t["visible"]:
                continue
            parts = []
            for a in t["arms"]:
                ads = "/".join(a["ads"])
                p = (f"${a['cost_per_outcome']:g} per outcome ({a['outcomes']} from ${a['spend_usd']:g})" if a["cost_per_outcome"] is not None
                     else f"{a['outcomes'] if a['outcomes'] is not None else 'pending'} outcomes from ${a['spend_usd']:g}")
                s = (f"{self.req['secondary_metric'].replace('_', ' ')} {a['secondary_rate']:g}% ({a['secondary_num']}/{a['secondary_den']}, "
                     f"{'meets' if a['meets_limit'] else 'misses'} the {self.req['secondary_operator']} {self.req['secondary_limit_pct']:g}% limit)"
                     if a["secondary_rate"] is not None else f"{self.req['secondary_metric'].replace('_', ' ')} {a['secondary_status']}")
                pool = f" pooled over {', '.join(a['deliveries'])}" if len(a["deliveries"]) > 1 else ""
                parts.append(f"{a['arm_id']} ({ads}{pool}): {p}; {s}")
            caveats = []
            if not t["randomized"]:
                caveats.append("assignment was not random for every arm, so the gap cannot be credited to the changed element")
            if not t["single_change"]:
                caveats.append("more than one element differed, so credit goes to the full ad, not one element")
            if not t["settled"]:
                caveats.append("some arm results are still pending at the cutoff")
            finding = "; ".join(parts) + "." + (" " + "; ".join(c[0].upper() + c[1:] for c in caveats) + "." if caveats else
                                               " Randomized, single change, settled: the difference can be attributed to the change.")
            held = [h.strip() for h in re.split(r",|\band\b", re.sub(r"^.*?:", "", t["held_fixed"])) if h.strip()]
            out.append({"status": "analyzed", "comparison_id": t["comparison_id"], "arms": [a["arm_id"] for a in t["arms"]],
                        "varied": [t["changed_element"]], "held_fixed": held[:10], "finding": finding,
                        "arm_results": [{"arm_id": a["arm_id"], "deliveries": a["deliveries"], "spend_usd": num(a["spend_usd"]),
                                         "qualifying_outcomes": a["outcomes"], "primary": {"name": prim, "value": num(a["cost_per_outcome"]) if prim == "cost_per_outcome" else a["outcomes"], "status": a["outcome_status"]},
                                         "secondary": {"name": self.req["secondary_metric"], "value": num(a["secondary_rate"]), "status": a["secondary_status"],
                                                       "meets_limit": a["meets_limit"]}} for a in t["arms"]],
                        "valid_for_causal_claim": t["randomized"] and t["single_change"] and t["settled"]})
        return out

    # ------------------------------------------------------------------ proposed test
    def test_quote(self):
        if self.params.test_quote:
            return self.params.test_quote
        for c in self.cands:
            if c.limit is not None and c.limit.limit_id:
                q = parse_quote_text(c.limit.reason, f"ad_limit:{c.limit.limit_id}")
                if q and (not self.params.test_slot_market or (c.m.region or "") == self.params.test_slot_market):
                    return q
        return None

    def base_ad(self) -> str | None:
        if self.params.followup_only_if_zero_ad:
            return self.params.followup_only_if_zero_ad
        if self.allocation.lines:
            return self.allocation.lines[0].ad_id
        ranked = [c for c in self.cands if c.m.eligible and c.primary is not None]
        return ranked[0].m.ad_id if ranked else (self.cands[0].m.ad_id if self.cands else None)

    def wants_test(self) -> bool:
        p = self.params
        return bool(p.test_awaiting_question or p.test_quote or p.test_slot_market or p.followup_only_if_zero_ad
                    or p.wants_followup_test or p.template in ("T03", "T04", "T06", "T07", "T15"))

    def followup_blocked(self) -> str | None:
        ad = self.params.followup_only_if_zero_ad
        if not ad:
            return None
        counts = [c.m.outcomes for c in self.cands if c.m.ad_id == ad and c.m.eligible]
        if any(v is None for v in counts):
            return f"{ad} has no settled count yet, so the account note's condition cannot be confirmed"
        if sum(v or 0 for v in counts) != 0:
            return f"{ad} has a settled count of {sum(v or 0 for v in counts)}, not zero, so the account note rules out the follow-up test"
        return None

    def proposed_test(self) -> dict | None:
        if not self.wants_test() or self.followup_blocked():
            return None
        req = self.req; ad = self.base_ad()
        q = self.params.test_awaiting_question
        varied = [q.rstrip("?")] if q else ["one creative element (the opening or first line), everything else unchanged"]
        held = ["audience", "placement", "offer", "CTA", "destination", "delivery dates", "media budget per arm"]
        prim = {"cost_per_outcome": "lower cost per qualifying outcome", "net_value": "higher net value per dollar",
                "max_confirmed_outcomes": "more confirmed outcomes per dollar"}[req["objective"]]
        t = {"status": "proposed", "comparison_id": None,
             "arms": [f"A: {ad} as currently approved", f"B: {ad} with the single proposed edit"], "varied": varied,
             "held_fixed": held,
             "decision_rule": (f"Randomize the eligible audience between arms. Switch to B only if, once both arms settle, it shows {prim} "
                               f"and {req['secondary_metric'].replace('_', ' ')} stays {'at or below' if req['secondary_operator'] == '<=' else 'at or above'} "
                               f"{req['secondary_limit_pct']:g}%; otherwise keep A.")}
        settle = max([c.m.sec_window_days or 0 for c in self.cands], default=0) or None
        allowance = (self.brief or {}).get("testing_allowance_usd")
        t.update({k: v for k, v in plan_test(self.allocation.unallocated, self.test_quote(), req["as_of"], self.params.test_report_by,
                                             settle, allowance).items() if k != "timing" and k != "min_recipients_per_arm"})
        return t

    # ------------------------------------------------------------------ creative
    def best_segment(self, ad_id: str):
        segs = []
        for c in self.cands:
            if c.m.ad_id == ad_id:
                for d in c.m.delivery_ids:
                    segs += self.store.segments(d, self.req["as_of"])
        if not segs:
            return None
        rate = lambda s: (s["cta_clicks"] or 0) / s["playbacks_at_start"] if s["playbacks_at_start"] else 0  # noqa: E731
        return max(segs, key=lambda s: (s["segment_start_ms"] > 0, rate(s), -s["segment_start_ms"]))

    def creative_recommendations(self) -> list[dict]:
        p = self.params
        wanted = p.wants_creative_change or p.wants_timestamp or p.wants_peer_idea or p.template in ("T04", "T05", "T15") \
            or any(c.creative_rule for c in self.cands)
        if not wanted:
            return []
        recs = []
        ad = self.base_ad()
        if ad:
            seg = self.best_segment(ad)
            a = self.store.ad(ad) or {}
            if seg:
                ref = f"{ms_ts(seg['segment_start_ms'])}–{ms_ts(seg['segment_end_ms'])}"
                rate = (seg["cta_clicks"] or 0) / seg["playbacks_at_start"] * 100 if seg["playbacks_at_start"] else 0
                recs.append({"ad_variant_id": ad, "element": "video opening", "reference": ref,
                             "proposed_change": f"Test a cut that opens with the {ref} moment of the current video, keeping copy, CTA and offer unchanged.",
                             "reason": f"That window drew {seg['cta_clicks']} CTA clicks from {seg['playbacks_at_start']} playbacks ({rate:.1f}%), the strongest point in the video.",
                             "source_id": seg["segment_report_id"]})
            elif a.get("ad_copy"):
                first = re.split(r"(?<=[.!?])\s+", a["ad_copy"].strip())[0]
                recs.append({"ad_variant_id": ad, "element": "first sentence of the copy", "reference": first,
                             "proposed_change": "Keep the approved asset and CTA; test a first sentence that states the qualifying step plainly.",
                             "reason": "The first line carries the offer; a single copy change can be tested without touching the funded asset.",
                             "source_id": ad})
        if p.wants_peer_idea:
            for d in p.reference_deliveries:
                dl = self.store.delivery(d)
                if dl:
                    pa = self.store.ad(dl["ad_id"]) or {}
                    first = re.split(r"(?<=[.!?])\s+", (pa.get("ad_copy") or "").strip())[0] if pa.get("ad_copy") else pa.get("media_path", "")
                    recs.append({"ad_variant_id": None, "element": "new creative idea from the peer ad", "reference": first,
                                 "proposed_change": f"Brief a client version that borrows the peer's framing ({pa.get('brand', 'peer')}) with the client's own offer and CTA; test it, do not fund it from this benchmark.",
                                 "reason": "Peer results measure a different brand and outcome, so they inspire a test but cannot set a target.",
                                 "source_id": d})
                    break
        return recs

    # ------------------------------------------------------------------ evidence
    def evidence_refs(self, comparisons: list[dict], recs: list[dict]) -> list[dict]:
        req = self.req; refs = []
        refs.append({"source_id": req["case_id"], "detail": f"${req['budget_usd']:g} budget; {req['secondary_metric']} {req['secondary_operator']} {req['secondary_limit_pct']:g}%; cutoff {req['as_of']}"})
        funded = {(l.ad_id, l.scope_id) for l in self.allocation.lines}
        for c in self.cands:
            m = c.m; tag = f"{m.ad_id} in {m.region or m.scope_id}"
            for rid in m.outcome_report_ids:
                rep = self.store.outcome_by_id[rid]
                refs.append({"source_id": rid, "detail": f"{tag}: {rep['count'] if rep['count'] is not None else 'pending'} qualifying outcomes ({rep['delivery_id']})"})
            for rid in m.sec_report_ids:
                rep = self.store.secondary_by_id[rid]
                refs.append({"source_id": rid, "detail": f"{tag}: {req['secondary_metric']} {rep['numerator'] if rep['numerator'] is not None else 'pending'}/{rep['denominator']}"})
            if c.limit is not None and c.limit.limit_id:
                refs.append({"source_id": c.limit.limit_id, "detail": f"{tag}: ad limit ${c.limit.max_spend_usd:g}" + (f" ({c.limit_class.replace('_', ' ')})" if c.limit_class not in (None, 'plain_cap') else "")})
            if c.key in funded and m.scope_cap_usd is not None:
                refs.append({"source_id": m.scope_id, "detail": f"{m.region} scope cap ${m.scope_cap_usd:g}, eligible"})
            if not m.eligible and m.scope_id not in {r["source_id"] for r in refs}:
                refs.append({"source_id": m.scope_id, "detail": f"{m.region} scope is not eligible for funding"})
            if m.base_guardrail:
                for rid in m.base_guardrail["ids"]:
                    refs.append({"source_id": rid, "detail": f"{tag}: base guardrail {m.base_guardrail['metric']}"})
        for cm in comparisons:
            if cm.get("comparison_id"):
                refs.append({"source_id": cm["comparison_id"], "detail": f"completed comparison: {cm['varied'][0][:90]}"})
                for ar in cm.get("arm_results", []):
                    refs.append({"source_id": ar["arm_id"], "detail": f"arm over {', '.join(ar['deliveries'])}: ${ar['spend_usd']:g} spend, {ar['qualifying_outcomes']} outcomes"})
        for r in recs:
            if r.get("source_id") and r["source_id"].startswith(("video-segment_", "delivery_")):
                refs.append({"source_id": r["source_id"], "detail": f"{r['element']}: {r['reference']}"})
        for d in self.params.reference_deliveries:
            dl = self.store.delivery(d)
            if dl and d not in {r["source_id"] for r in refs}:
                pa = self.store.ad(dl["ad_id"]) or {}
                refs.append({"source_id": d, "detail": f"reference extract: {pa.get('brand')} {dl['ad_id']} ({pa.get('ad_source')}), ${dl['spend_usd']:g} spend on {dl['delivery_date']}"})
        seen, out = set(), []
        for r in refs:
            if r["source_id"] not in seen:
                seen.add(r["source_id"]); out.append(r)
        return out

    # ------------------------------------------------------------------ rationale (template)
    def creative_rationale_notes(self) -> list[str]:
        return [creative_rationale_for_candidate(c.m.ad_id, c.creative_verdict, c.creative_rule,
                                                 self.creative_notes.get(c.key, {}))
                for c in self.cands if c.creative_verdict == "fail"]

    def creative_case_unknown_notes(self) -> list[str]:
        unknown = [c for c in self.cands if c.creative_rule and c.creative_verdict == "unknown"]
        if not unknown:
            return []
        ads = sorted({c.m.ad_id for c in unknown}, key=lambda ad: int(ad.split("_")[-1]))
        requirements = sorted({creative_requirement(c.creative_rule) for c in unknown})
        requirement = " and ".join(requirements)
        return [f"Held: {', '.join(ads)} (insufficient evidence the served footage meets {requirement})."]

    def template_rationale(self) -> str:
        req, a = self.req, self.allocation
        s = []
        if a.lines:
            parts = [f"{l.ad_id} in {self.store.scopes[l.scope_id].get('region') or l.scope_id} ${num(l.amount)}"
                     f" ({l.binding.lower().replace('_', ' ')})" for l in a.lines]
            s.append("Fund " + "; ".join(parts) + f", ranked on {req['objective'].replace('_', ' ')} among settled lines that meet "
                     f"the {req['secondary_metric'].replace('_', ' ')} {req['secondary_operator']} {req['secondary_limit_pct']:g}% limit.")
        else:
            s.append("Fund nothing today: no eligible line has settled outcomes, a passing secondary metric and room under its caps.")
        held = {}
        for c in self.cands:
            if not c.fundable and c.m.eligible:
                for r in c.reasons:
                    if r in ("SLOT_RULE_FAIL", "SLOT_RULE_UNKNOWN"):
                        continue
                    held.setdefault(r, []).append(c.m.ad_id)
        if held:
            words = {"PENDING_PRIMARY": "outcomes pending", "PENDING_SECONDARY": "secondary pending", "FAILS_LIMIT": "fails the limit",
                     "ZERO_OUTCOMES": "zero qualifying outcomes", "BELOW_N": f"below {self.params.require_at_least_n} confirmed outcomes",
                     "SLOT_RULE_FAIL": "creative does not meet the slot rule", "SLOT_RULE_UNKNOWN": "creative compliance unverified",
                     "ZERO_LIMIT": "$0 ad limit", "UNAVAILABLE_SECONDARY": "no secondary report", "UNAVAILABLE_PRIMARY": "no outcome report",
                     "FAILS_BASE_GUARDRAIL": "fails the base guardrail", "BASE_EVENTS_NOT_ZERO": "non-zero misroutes",
                     "VALUE_UNAVAILABLE": "no signed value", "NONPOSITIVE_NET_VALUE": "non-positive net value"}
            s.append("Held: " + "; ".join(f"{', '.join(sorted(set(v)))} ({words.get(k, k)})" for k, v in held.items()) + ".")
        s.extend(self.creative_rationale_notes())
        s.extend(self.creative_case_unknown_notes())
        if a.unallocated > 0:
            s.append(f"${num(a.unallocated)} stays unallocated until a pending result settles or more cap room is signed.")
        return " ".join(s)
