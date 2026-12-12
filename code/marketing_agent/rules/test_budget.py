"""R6: proposed-test arithmetic. Never shrinks the rollout to fit a test."""
from __future__ import annotations

from datetime import date, timedelta

from .case_params import MONTHS, TestQuote


def _slot_date(slot: str | None, as_of: str) -> date | None:
    if not slot:
        return None
    mon, day = slot.split()
    y = int(as_of[:4]); d = date(y, MONTHS[mon.lower()], int(day))
    return d if d.isoformat() >= as_of else date(y + 1, d.month, d.day)


def plan_test(unallocated: float, quote: TestQuote | None, as_of: str, report_by: str | None,
              settle_days: int | None, brief_allowance: float | None = None) -> dict:
    """Fields are returned only when the request gives prices (spec: 'If the request gives prices')."""
    if quote is None:
        return {}
    est = round(quote.arms * quote.per_arm_usd + quote.setup_fee_usd, 2)
    avail = round(unallocated, 2)
    out = {"estimated_cost_usd": est, "available_for_test_usd": avail, "fits_budget": est <= avail + 1e-9}
    if brief_allowance is not None and est > brief_allowance:
        out["fits_budget"] = False
    if report_by:
        start = _slot_date(quote.slot_date, as_of) or (date.fromisoformat(as_of) + timedelta(days=1))
        ready = start + timedelta(days=1 + (settle_days or 0))
        out["fits_deadline"] = ready.isoformat() <= report_by
        out["timing"] = {"test_start": start.isoformat(), "earliest_readout": ready.isoformat(), "report_by": report_by}
    if quote.min_recipients_per_arm:
        out["min_recipients_per_arm"] = quote.min_recipients_per_arm
    return out
