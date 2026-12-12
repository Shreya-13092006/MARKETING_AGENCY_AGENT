"""Hard checks a plan must pass before it is written. Returns a list of problems (empty = ok)."""
from __future__ import annotations

import json

TOL = 0.011


def check_plan(ctx, row: dict) -> list[str]:
    p = []
    req, store = ctx.req, ctx.store
    try:
        allocs = json.loads(row["allocations_json"]); metrics = json.loads(row["decision_metrics_json"])
        comps = json.loads(row["comparisons_json"]); recs = json.loads(row["creative_recommendations_json"])
        ev = json.loads(row["evidence_refs_json"])
    except Exception as e:  # noqa: BLE001
        return [f"JSON_INVALID: {e}"]
    total = sum(float(a["allocation_usd"]) for a in allocs)
    if abs(total + float(row["unallocated_budget_usd"]) - req["budget_usd"]) > TOL:
        p.append(f"BUDGET_IDENTITY: {total} + {row['unallocated_budget_usd']} != {req['budget_usd']}")
    if float(row["unallocated_budget_usd"]) < -TOL:
        p.append("NEGATIVE_UNALLOCATED")
    case_scopes = {s["scope_id"]: s for s in store.case_scopes(req["case_id"])}
    per_scope = {}
    for a in allocs:
        sid, ad = a["scope"]["scope_id"], a["ad_variant_id"]
        c = ctx.cand(ad, sid)
        if sid not in case_scopes:
            p.append(f"SCOPE_NOT_IN_CASE: {sid}"); continue
        if not case_scopes[sid]["eligible"]:
            p.append(f"INELIGIBLE: {sid}")
        if c is None:
            p.append(f"NO_HISTORY: {ad}/{sid}"); continue
        if not c.fundable:
            p.append(f"NOT_FUNDABLE: {ad}/{sid} {c.reasons}")
        if a["allocation_usd"] <= 0:
            p.append(f"NONPOSITIVE_ALLOCATION: {ad}/{sid}")
        if c.ad_limit_usd is not None and a["allocation_usd"] > c.ad_limit_usd + TOL:
            p.append(f"AD_LIMIT: {ad}/{sid} {a['allocation_usd']} > {c.ad_limit_usd}")
        per_scope[sid] = per_scope.get(sid, 0) + a["allocation_usd"]
    for sid, amt in per_scope.items():
        cap = case_scopes[sid]["max_spend_usd"]
        if cap is not None and amt > cap + TOL:
            p.append(f"SCOPE_CAP: {sid} {amt} > {cap}")
    keys = {(m["ad_variant_id"], m["scope"]["scope_id"]) for m in metrics}
    for a in allocs:
        if (a["ad_variant_id"], a["scope"]["scope_id"]) not in keys:
            p.append(f"FUNDED_WITHOUT_METRIC: {a['ad_variant_id']}")
    for m in metrics:
        s = m["secondary"]
        if s["name"] != req["secondary_metric"]:
            p.append(f"SECONDARY_NAME: {s['name']}")
        if s["operator"] != req["secondary_operator"] or abs(float(s["limit"]) - req["secondary_limit_pct"]) > 1e-9:
            p.append("SECONDARY_LIMIT_MISMATCH")
    for c in comps:
        if c["status"] == "analyzed":
            if not c.get("comparison_id") or (store.id_dates.get(c["comparison_id"]) or "") > req["as_of"]:
                p.append(f"ANALYZED_NOT_VISIBLE: {c.get('comparison_id')}")
        elif c["status"] == "proposed":
            if c.get("comparison_id") is not None or not c.get("decision_rule"):
                p.append("PROPOSED_SHAPE")
            if "estimated_cost_usd" in c and c["fits_budget"] != (c["estimated_cost_usd"] <= c["available_for_test_usd"] + 1e-9):
                p.append("FITS_BUDGET_ARITHMETIC")
    allowed_extra = {req["case_id"], req["campaign_id"]}
    b = ctx.brief
    if b:
        allowed_extra.add(b.get("brief_file", ""))
    for e in ev + [{"source_id": r.get("source_id")} for r in recs]:
        sid = e.get("source_id")
        if sid in allowed_extra or (sid and sid.startswith("campaign_briefs/")):
            continue
        if sid not in store.id_dates:
            p.append(f"UNKNOWN_SOURCE: {sid}")
        elif (store.id_dates[sid] or "") > req["as_of"]:
            p.append(f"FUTURE_SOURCE: {sid}")
    return p
