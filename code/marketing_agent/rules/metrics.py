"""Per (ad, scope) aggregates and metric values from as_of-visible reports.

Reproduces all 270 sample metric objects (spend / outcomes, 100 * Σnum / Σden, 2 dp)."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..data_access.case_store import Store, idnum


@dataclass
class PairMetrics:
    ad_id: str
    scope_id: str
    region: str | None
    eligible: bool
    scope_cap_usd: float | None
    delivery_ids: list[str]
    spend_usd: float
    impressions: int
    clicks: int
    outcomes: int | None
    outcome_status: str            # confirmed | pending | unavailable
    outcome_report_ids: list[str]
    sec_metric: str
    sec_numerator: int | None
    sec_denominator: int | None
    sec_rate: float | None
    sec_status: str                # confirmed | pending | unavailable
    sec_report_ids: list[str]
    sec_window_days: int | None
    definitions: list[str] = field(default_factory=list)
    ignored: list = field(default_factory=list)   # [(id, why)]
    base_guardrail: dict | None = None            # audit-floor cases: {metric, op, limit, rate, status, meets, ids}

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items()}


def rate_of(reports) -> tuple[int | None, int | None, float | None, str]:
    if not reports:
        return None, None, None, "unavailable"
    if any(r.numerator is None for r in reports):
        return None, int(sum(r.denominator or 0 for r in reports)), None, "pending"
    num = int(sum(r.numerator for r in reports)); den = int(sum(r.denominator or 0 for r in reports))
    if den == 0:
        return num, den, None, "unavailable"
    return num, den, round(100 * num / den, 2), "confirmed"


def pair_metrics(store: Store, req: dict, ad_id: str, scope_id: str, deliveries: list[dict]) -> PairMetrics:
    as_of = req["as_of"]
    ds = sorted([d for d in deliveries if d["ad_id"] == ad_id and d["scope_id"] == scope_id], key=lambda d: idnum(d["delivery_id"]))
    dids = [d["delivery_id"] for d in ds]
    scope = store.scopes[scope_id]
    outs, ign_o = store.visible_outcomes(dids, req["success_event"], as_of)
    secs, ign_s = store.visible_secondary(dids, req["secondary_metric"], as_of)
    if len({r.delivery_id for r in outs}) < len(dids):
        cnt, ost = None, "unavailable"
    elif any(r.pending for r in outs):
        cnt, ost = None, "pending"
    else:
        cnt, ost = int(sum(r.numerator for r in outs)), "confirmed"
    if len({r.delivery_id for r in secs}) < len(dids):
        num, den, rate, sst = None, None, None, "unavailable"
    else:
        num, den, rate, sst = rate_of(secs)
    return PairMetrics(
        ad_id=ad_id, scope_id=scope_id, region=scope.get("region"), eligible=bool(scope.get("eligible")),
        scope_cap_usd=scope.get("max_spend_usd"), delivery_ids=dids,
        spend_usd=round(sum(d["spend_usd"] for d in ds), 2), impressions=int(sum(d["impressions"] for d in ds)),
        clicks=int(sum(d["clicks"] for d in ds)), outcomes=cnt, outcome_status=ost,
        outcome_report_ids=[r.source_id for r in outs], sec_metric=req["secondary_metric"], sec_numerator=num,
        sec_denominator=den, sec_rate=rate, sec_status=sst, sec_report_ids=[r.source_id for r in secs],
        sec_window_days=max([r.window_days or 0 for r in secs], default=None),
        definitions=sorted({r.definition for r in outs if r.definition}), ignored=ign_o + ign_s)


def case_pairs(store: Store, req: dict) -> list[PairMetrics]:
    deliveries = store.case_deliveries(req["case_id"], req["as_of"])
    keys = sorted({(d["ad_id"], d["scope_id"]) for d in deliveries}, key=lambda k: (idnum(k[1]), idnum(k[0])))
    out = [pair_metrics(store, req, a, s, deliveries) for a, s in keys]
    if req.get("secondary_operator") == ">=":
        base = store.base_guardrail(req["campaign_id"], req["secondary_metric"])
        all_dids = [d for p in out for d in p.delivery_ids]
        # only audit-floor cases carry the base guardrail on the same deliveries; inverted-alias
        # sample metrics do not, and then there is nothing to double-check
        if base and store.visible_secondary(all_dids, base[0], req["as_of"])[0]:
            for p in out:
                secs, _ = store.visible_secondary(p.delivery_ids, base[0], req["as_of"])
                num, den, rate, st = rate_of(secs) if len({r.delivery_id for r in secs}) == len(p.delivery_ids) else (None, None, None, "unavailable")
                p.base_guardrail = {"metric": base[0], "op": base[1], "limit": base[2], "numerator": num, "denominator": den,
                                    "rate": rate, "status": st, "meets": None if rate is None else rate <= base[2],
                                    "ids": [r.source_id for r in secs]}
    return out


def primary_value(p: PairMetrics, req: dict, value_per_unit: float | None) -> tuple[float | None, str]:
    """-> (value, status) for the request objective."""
    obj = req["objective"]
    if p.outcome_status != "confirmed":
        return None, p.outcome_status
    if obj == "cost_per_outcome":
        return (None, "unavailable") if p.outcomes == 0 else (round(p.spend_usd / p.outcomes, 2), "confirmed")
    if obj == "max_confirmed_outcomes":
        return float(p.outcomes), "confirmed"
    if value_per_unit is None:
        return None, "unavailable"
    return round(p.outcomes * value_per_unit - p.spend_usd, 2), "confirmed"
