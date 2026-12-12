"""Build output rows in the published column order. Compact JSON, LF, whole numbers as ints."""
from __future__ import annotations

import json

COLUMNS = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
           "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale"]


def dumps(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def money(x):
    x = round(float(x), 2)
    return int(x) if x == int(x) else x


def build_row(case_id, allocations, unallocated, metrics, comparisons, recs, evidence, rationale) -> dict:
    return {"case_id": case_id, "allocations_json": dumps(allocations), "unallocated_budget_usd": money(unallocated),
            "decision_metrics_json": dumps(metrics), "comparisons_json": dumps(comparisons),
            "creative_recommendations_json": dumps(recs), "evidence_refs_json": dumps(evidence),
            "rationale": " ".join(str(rationale).split())}
