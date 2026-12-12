"""Read-only, as_of-aware access to the kickoff SQLite files and CSVs.

Visibility rules (R3):
- deliveries: case scopes only, delivery_date <= as_of
- reports: reported_on <= as_of; per (delivery, event|metric) the latest visible row wins,
  except rows whose measurement definition marks them as non-qualifying (operational dashboard
  exports, dashboard placeholders) are never used as qualifying counts (case_164 / case_323)
- null count / numerator => pending; no visible report => unavailable; denominator 0 => unavailable
"""
from __future__ import annotations

import csv
import math
import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .brief_parser import parse_brief

NON_QUALIFYING_DEF = re.compile(r"operational dashboard export|dashboard placeholder", re.I)


def idnum(s) -> int:
    m = re.search(r"(\d+)$", str(s or ""))
    return int(m.group(1)) if m else 0


def _clean(v):
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, str) and v.strip() == "":
        return None
    return v


@dataclass(frozen=True)
class Report:
    source_id: str
    delivery_id: str
    name: str
    numerator: float | None      # outcome count or secondary numerator
    denominator: float | None    # secondary only
    reported_on: str
    settles_on: str | None
    definition: str | None
    window_days: int | None = None

    @property
    def pending(self) -> bool:
        return self.numerator is None


@dataclass
class Limit:
    limit_id: str
    scope_id: str
    ad_id: str
    max_spend_usd: float | None
    remaining_capacity: int | None
    effective_on: str
    reported_on: str
    reason: str
    ignored: list = field(default_factory=list)  # [(limit_id, why)]


class Store:
    def __init__(self, dataset_dir: Path):
        self.dir = Path(dataset_dir)
        t = {n: self._rows(n) for n in ("ads", "case_scopes", "delivery_report", "outcome_reports",
                                         "secondary_reports", "ad_limits", "ab_tests", "video_segment_metrics")}
        self.ads = {r["ad_id"]: r for r in t["ads"]}
        self.scopes = {r["scope_id"]: r for r in t["case_scopes"]}
        self.deliveries = {r["delivery_id"]: r for r in t["delivery_report"]}
        self.limits_rows = t["ad_limits"]
        self.ab_rows = t["ab_tests"]
        self.segments_rows = t["video_segment_metrics"]
        self.outcome_by_d = defaultdict(list)
        for r in t["outcome_reports"]:
            self.outcome_by_d[r["delivery_id"]].append(r)
        self.secondary_by_d = defaultdict(list)
        for r in t["secondary_reports"]:
            self.secondary_by_d[r["delivery_id"]].append(r)
        self.outcome_by_id = {r["report_id"]: r for r in t["outcome_reports"]}
        self.secondary_by_id = {r["report_id"]: r for r in t["secondary_reports"]}
        self.scopes_by_case = defaultdict(list)
        for s in sorted(t["case_scopes"], key=lambda s: idnum(s["scope_id"])):
            if s["case_id"]:
                self.scopes_by_case[s["case_id"]].append(s)
        self.deliv_by_scope = defaultdict(list)
        for d in sorted(t["delivery_report"], key=lambda d: idnum(d["delivery_id"])):
            self.deliv_by_scope[d["scope_id"]].append(d)
        self.ab_by_delivery = defaultdict(list)
        for a in self.ab_rows:
            self.ab_by_delivery[a["delivery_id"]].append(a)
        self.seg_by_delivery = defaultdict(list)
        for s in self.segments_rows:
            self.seg_by_delivery[s["delivery_id"]].append(s)
        self.requests = {}
        for split, f in (("scored", "marketing_requests.csv"), ("sample", "sample_marketing_requests.csv")):
            p = self.dir / f
            if not p.exists():
                continue
            with open(p, encoding="utf-8", newline="") as fh:
                for r in csv.DictReader(fh):
                    r = {k: _clean(v) for k, v in r.items()}
                    for k in ("budget_usd", "outcome_value_usd", "incentive_cost_usd", "secondary_limit_pct"):
                        r[k] = float(r[k]) if r.get(k) is not None else None
                    r["split"] = split
                    self.requests.setdefault(r["case_id"], r)
        self.briefs = {}
        bdir = self.dir / "campaign_briefs"
        if bdir.exists():
            for p in sorted(bdir.glob("*.md")):
                b = parse_brief(p)
                if b.get("campaign_id"):
                    b["brief_file"] = f"campaign_briefs/{p.name}"
                    self.briefs[b["campaign_id"]] = b
        # every citable id -> reported date (None when undated)
        self.id_dates: dict[str, str | None] = {}
        for k in self.ads: self.id_dates[k] = None
        for k in self.scopes: self.id_dates[k] = None
        for k, d in self.deliveries.items(): self.id_dates[k] = d["delivery_date"]
        for rows in self.outcome_by_d.values():
            for r in rows: self.id_dates[r["report_id"]] = r["reported_on"]
        for rows in self.secondary_by_d.values():
            for r in rows: self.id_dates[r["report_id"]] = r["reported_on"]
        for r in self.limits_rows: self.id_dates[r["limit_id"]] = r["reported_on"]
        for a in self.ab_rows:
            self.id_dates.setdefault(a["comparison_id"], a["reported_on"])
            self.id_dates.setdefault(a["arm_id"], a["reported_on"])
        for s in self.segments_rows: self.id_dates[s["segment_report_id"]] = s["reported_on"]
        for k in self.requests: self.id_dates[k] = None

    def _rows(self, name):
        con = sqlite3.connect(f"file:{(self.dir / (name + '.sqlite')).as_posix()}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        rows = [{k: _clean(v) for k, v in dict(r).items()} for r in con.execute(f'select * from "{name}"')]
        con.close()
        return rows

    # ------------------------------------------------------------------ request / brief
    def request(self, case_id: str) -> dict:
        return dict(self.requests[case_id])

    def brief(self, campaign_id: str) -> dict | None:
        return self.briefs.get(campaign_id)

    def base_guardrail(self, campaign_id: str, exclude_metric: str) -> tuple[str, str, float] | None:
        """The campaign's ordinary '<=' guardrail (used to double-check audit-floor cases)."""
        c = {}
        for r in self.requests.values():
            if r["campaign_id"] == campaign_id and r["secondary_metric"] != exclude_metric and r["secondary_operator"] == "<=" \
                    and r["split"] == "scored":
                c[(r["secondary_metric"], r["secondary_operator"], r["secondary_limit_pct"])] = c.get(
                    (r["secondary_metric"], r["secondary_operator"], r["secondary_limit_pct"]), 0) + 1
        return max(c, key=c.get) if c else None

    # ------------------------------------------------------------------ structure
    def case_scopes(self, case_id: str) -> list[dict]:
        return self.scopes_by_case.get(case_id, [])

    def case_deliveries(self, case_id: str, as_of: str) -> list[dict]:
        out = []
        for s in self.case_scopes(case_id):
            out += [d for d in self.deliv_by_scope.get(s["scope_id"], []) if d["delivery_date"] <= as_of]
        return out

    def delivery(self, delivery_id: str) -> dict | None:
        return self.deliveries.get(delivery_id)

    def ad(self, ad_id: str) -> dict | None:
        return self.ads.get(ad_id)

    def media_paths(self, ad_id: str) -> list[str]:
        a = self.ads.get(ad_id) or {}
        return [p for p in (a.get("media_path") or "").split("\n") if p]

    # ------------------------------------------------------------------ reports
    def visible_outcomes(self, delivery_ids, event: str, as_of: str):
        """-> (reports used, ignored [(report_id, why)])"""
        used, ignored = [], []
        for did in delivery_ids:
            rows = [r for r in self.outcome_by_d.get(did, []) if r["event"] == event and r["stage"] == "outcome"]
            for r in rows:
                if r["reported_on"] > as_of:
                    ignored.append((r["report_id"], f"reported {r['reported_on']} after as_of"))
            vis = [r for r in rows if r["reported_on"] <= as_of]
            for r in vis:
                if NON_QUALIFYING_DEF.search(r.get("measurement_definition") or ""):
                    ignored.append((r["report_id"], "non-qualifying measurement definition (dashboard export/placeholder)"))
            vis = [r for r in vis if not NON_QUALIFYING_DEF.search(r.get("measurement_definition") or "")]
            if not vis:
                continue
            vis.sort(key=lambda r: (r["reported_on"], idnum(r["report_id"])))
            for r in vis[:-1]:
                ignored.append((r["report_id"], f"restated by {vis[-1]['report_id']}"))
            r = vis[-1]
            used.append(Report(r["report_id"], did, event, r["count"], None, r["reported_on"], r["settles_on"],
                               r.get("measurement_definition")))
        return used, ignored

    def visible_funnel(self, delivery_ids, as_of: str):
        out = []
        for did in delivery_ids:
            best = {}
            for r in self.outcome_by_d.get(did, []):
                if r["reported_on"] <= as_of and (r["stage"] == "funnel"):
                    k = r["event"]
                    if k not in best or r["reported_on"] > best[k]["reported_on"]:
                        best[k] = r
            out += list(best.values())
        return out

    def visible_secondary(self, delivery_ids, metric: str, as_of: str):
        used, ignored = [], []
        for did in delivery_ids:
            rows = [r for r in self.secondary_by_d.get(did, []) if r["metric"] == metric]
            for r in rows:
                if r["reported_on"] > as_of:
                    ignored.append((r["report_id"], f"reported {r['reported_on']} after as_of"))
            vis = sorted([r for r in rows if r["reported_on"] <= as_of], key=lambda r: (r["reported_on"], idnum(r["report_id"])))
            if not vis:
                continue
            for r in vis[:-1]:
                ignored.append((r["report_id"], f"restated by {vis[-1]['report_id']}"))
            r = vis[-1]
            used.append(Report(r["report_id"], did, metric, r["numerator"], r["denominator"], r["reported_on"],
                               r["settles_on"], None, r["window_days"]))
        return used, ignored

    def current_limit(self, scope_id: str, ad_id: str, as_of: str, policy: str = "reported_and_effective") -> Limit | None:
        """The selected row per ad_limits.limit_timing (dates only); other rows are kept with their timing status."""
        from ..rules.ad_limits import limit_timing   # local import: rules sits above data_access
        rows = [r for r in self.limits_rows if r["scope_id"] == scope_id and r["ad_id"] == ad_id]
        if not rows:
            return None
        timing = limit_timing(rows, as_of, policy)
        why = {"older_visible": "superseded by the selected row", "reported_later": "reported after as_of",
               "effective_later": "effective after as_of"}
        ignored = []
        for r in sorted(rows, key=lambda r: idnum(r["limit_id"])):
            t = timing[r["limit_id"]]
            if t != "selected":
                date = r["reported_on"] if t == "reported_later" else r["effective_on"]
                ignored.append((r["limit_id"], f"{why[t]} ({date})"))
        sel = next((r for r in rows if timing[r["limit_id"]] == "selected"), None)
        if sel is None:
            return Limit("", scope_id, ad_id, None, None, "", "", "", ignored)
        return Limit(sel["limit_id"], scope_id, ad_id, sel["max_spend_usd"], sel["remaining_capacity"], sel["effective_on"],
                     sel["reported_on"], sel["reason"], ignored)

    def ab_for_deliveries(self, delivery_ids, as_of: str):
        comps = {}
        for did in delivery_ids:
            for a in self.ab_by_delivery.get(did, []):
                comps.setdefault(a["comparison_id"], None)
        out = {}
        for cid in comps:
            rows = [a for a in self.ab_rows if a["comparison_id"] == cid]
            out[cid] = {"rows": rows, "visible": all(a["reported_on"] <= as_of for a in rows)}
        return out

    def segments(self, delivery_id: str, as_of: str) -> list[dict]:
        return sorted([s for s in self.seg_by_delivery.get(delivery_id, []) if s["reported_on"] <= as_of],
                      key=lambda s: s["segment_start_ms"])
