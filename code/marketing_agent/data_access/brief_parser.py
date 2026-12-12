"""Campaign brief markdown -> dict (all 30 briefs share one structure)."""
from __future__ import annotations

import re
from pathlib import Path


def parse_brief(path: Path) -> dict:
    t = path.read_text(encoding="utf-8").replace("\r\n", "\n")

    def g(pat):
        m = re.search(pat, t, re.M)
        return m.group(1).strip() if m else None

    def sec(h):
        m = re.search(rf"## {h}\n\n(.*?)(?=\n## |\Z)", t, re.S)
        return m.group(1).strip() if m else None

    def money(s):
        return float(s.replace(",", "")) if s else None

    title = g(r"^# (.+)$")
    return {
        "campaign_id": g(r"`(campaign_\d+)`"),
        "brand": title.split("·")[0].strip() if title else None,
        "title": title,
        "about": sec("What the campaign is about"),
        "primary_metric_text": g(r"\*\*Primary metric\*\*\s*(.+)$"),
        "qualifying_outcome_text": g(r"\*\*Qualifying outcome\*\*\s*(.+)$"),
        "campaign_total_budget_usd": money(g(r"\*\*Total budget\*\*\s*USD\s*([\d,.]+?)\.?$")),
        "testing_allowance_usd": money(g(r"\*\*Testing allowance\*\*\s*Up to USD\s*([\d,.]+?)\s")),
        "decision_deadline_text": g(r"\*\*Decision deadline\*\*\s*(.+)$"),
        "blank_ratio_on_zero": bool(re.search(r"blank ratio|leave the ratio blank|ratio blank", t, re.I)),
    }
