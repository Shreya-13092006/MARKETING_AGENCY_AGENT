#!/usr/bin/env python3
"""Deterministic evaluator for HackerRank Orchestrate Dec 2026 campaign plans.

Checks an output.csv against the published contract and against the as_of-visible
SQLite evidence. Emits one verdict per case: PASS, REVIEW (needs semantic/LLM
review: free-text rules, creative claims) or FAIL (a hard rule is broken).

Usage:
  python check_output.py --output output.csv \
      --requests dataset/marketing_requests.csv --dataset dataset \
      [--matrix dataset/evaluation_matrix.csv] [--report evaluation.md] [--json verdicts.json]

Run on the worked samples to self-test (expect 37 PASS/REVIEW, 0 FAIL):
  python check_output.py --output dataset/sample_output.csv \
      --requests dataset/sample_marketing_requests.csv --dataset dataset --allow-crlf
"""
from __future__ import annotations

import argparse, csv, io, json, math, re, sqlite3, sys
from collections import defaultdict
from pathlib import Path

HEADER = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
          "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale"]
JSON_COLS = [c for c in HEADER if c.endswith("_json")]
STATUSES = {"confirmed", "pending", "unavailable", "partial_window", "projected"}
# signed reconciliations supersede these rows even when the dashboard row is later (case_164 / case_323)
NONQUAL = re.compile(r"operational dashboard export|dashboard placeholder", re.I)
# the request supplies its own adjudicated/unresolved cohort for a worst-case rate (case_642 / case_643)
WORST_CASE = re.compile(r"adjudicated and \w+ are unresolved", re.I)
TOL = 0.011  # money / 2-dp rounding tolerance
# ad_limits.reason phrases that change what may be booked (blocks, slots, creative gates)
CONTRACT_TERMS = re.compile(r"indivisible|no partial|block|supersede|crop|render|slot|footage|played|asset|image|caption|"
                            r"headline|visual|hero|do not ship|excluded|cannot substitute|other market|not approved", re.I)
OBJ_UNIT = {"cost_per_outcome": "USD", "net_value": "USD", "max_confirmed_outcomes": "count"}


# ----------------------------------------------------------------------------- data
class Evidence:
    """Read-only, as_of-aware view over the eight SQLite files."""

    def __init__(self, ddir: Path):
        def rows(db, sql="select * from {t}"):
            con = sqlite3.connect(f"file:{(ddir / (db + '.sqlite')).as_posix()}?mode=ro", uri=True)
            con.row_factory = sqlite3.Row
            out = [dict(r) for r in con.execute(sql.format(t=db))]
            con.close()
            return out
        self.ads = {r["ad_id"]: r for r in rows("ads")}
        self.scopes = {r["scope_id"]: r for r in rows("case_scopes")}
        self.deliv = {r["delivery_id"]: r for r in rows("delivery_report")}
        self.outcomes = rows("outcome_reports")
        self.secondary = rows("secondary_reports")
        self.limits = rows("ad_limits")
        self.ab = rows("ab_tests")
        self.segments = {r["segment_report_id"]: r for r in rows("video_segment_metrics")}
        self.scopes_by_case = defaultdict(list)
        for s in self.scopes.values():
            if s["case_id"]:
                self.scopes_by_case[s["case_id"]].append(s)
        self.deliv_by_scope = defaultdict(list)
        for d in self.deliv.values():
            self.deliv_by_scope[d["scope_id"]].append(d)
        self.out_by_deliv = defaultdict(list)
        for o in self.outcomes:
            self.out_by_deliv[o["delivery_id"]].append(o)
        self.sec_by_deliv = defaultdict(list)
        for s in self.secondary:
            self.sec_by_deliv[s["delivery_id"]].append(s)
        self.ab_by_comp = defaultdict(list)
        for a in self.ab:
            self.ab_by_comp[a["comparison_id"]].append(a)
        # every citable id -> (kind, reported_on or None)
        self.ids = {}
        for k, v in self.ads.items(): self.ids[k] = ("ad", None)
        for k in self.scopes: self.ids[k] = ("scope", None)
        for k, v in self.deliv.items(): self.ids[k] = ("delivery", v["delivery_date"])
        for o in self.outcomes: self.ids[o["report_id"]] = ("outcome", o["reported_on"])
        for s in self.secondary: self.ids[s["report_id"]] = ("secondary", s["reported_on"])
        for l in self.limits: self.ids[l["limit_id"]] = ("ad_limit", l["reported_on"])
        for a in self.ab:
            self.ids.setdefault(a["comparison_id"], ("ab_test", a["reported_on"]))
            self.ids.setdefault(a["arm_id"], ("arm", a["reported_on"]))
        for k, v in self.segments.items(): self.ids[k] = ("segment", v["reported_on"])

    @staticmethod
    def _latest(reports, key, as_of):
        best = {}
        for r in reports:
            if r["reported_on"] > as_of:
                continue
            k = tuple(r[x] for x in key)
            if k not in best or r["reported_on"] > best[k]["reported_on"]:
                best[k] = r
        return list(best.values())

    def pair_stats(self, req, ad, scope):
        """Recompute primary + secondary for one (ad, scope) using the audit's verified rule."""
        as_of = req["as_of"]
        ds = [d for d in self.deliv_by_scope.get(scope, []) if d["ad_id"] == ad and d["delivery_date"] <= as_of]
        if not ds:
            return None
        spend = round(sum(d["spend_usd"] for d in ds), 2)
        outs = self._latest([o for d in ds for o in self.out_by_deliv[d["delivery_id"]]
                             if o["stage"] == "outcome" and o["event"] == req["success_event"]
                             and not NONQUAL.search(o.get("measurement_definition") or "")], ["delivery_id", "event"], as_of)
        secs = self._latest([s for d in ds for s in self.sec_by_deliv[d["delivery_id"]]
                             if s["metric"] == req["secondary_metric"]], ["delivery_id", "metric"], as_of)
        cnt = None if (not outs or any(o["count"] is None for o in outs)) else sum(o["count"] for o in outs)
        if not secs or any(s["numerator"] is None for s in secs):
            rate = None
        else:
            den = sum(s["denominator"] for s in secs)
            rate = None if den == 0 else round(100 * sum(s["numerator"] for s in secs) / den, 2)
        return {"spend": spend, "count": cnt, "rate": rate, "deliveries": [d["delivery_id"] for d in ds]}

    def visible_ad_limit(self, scope, ad, as_of, policy="a"):
        """policy a: reported and effective <= as_of (default). b: reported <= as_of."""
        c = [l for l in self.limits if l["scope_id"] == scope and l["ad_id"] == ad and l["max_spend_usd"] is not None
             and l["reported_on"] <= as_of and (policy == "b" or l["effective_on"] <= as_of)]
        if not c:
            return None
        return max(c, key=lambda l: (l["reported_on"], l["effective_on"]))


def meets(rate, op, limit):
    if rate is None:
        return None
    return rate <= limit + 1e-9 if op == "<=" else rate >= limit - 1e-9


def num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


# ----------------------------------------------------------------------------- checks
class Case:
    def __init__(self, cid):
        self.cid, self.fail, self.review, self.ok = cid, [], [], []

    @property
    def verdict(self):
        return "FAIL" if self.fail else ("REVIEW" if self.review else "PASS")


def check_case(row, req, ev: Evidence, matrix_row, c: Case):
    cid, budget, as_of = req["case_id"], float(req["budget_usd"]), req["as_of"]
    op, lim = req["secondary_operator"], float(req["secondary_limit_pct"])
    case_scopes = {s["scope_id"]: s for s in ev.scopes_by_case.get(cid, [])}

    # --- parse JSON cells
    data = {}
    for col in JSON_COLS:
        raw = row.get(col, "")
        try:
            v = json.loads(raw)
        except Exception as e:  # noqa: BLE001
            c.fail.append(f"{col}: not valid JSON ({e.__class__.__name__})"); data[col] = []; continue
        if not isinstance(v, list) or not all(isinstance(o, dict) for o in v):
            c.fail.append(f"{col}: must be a JSON array of objects"); v = []
        if "\n" in raw or "\r" in raw:
            c.fail.append(f"{col}: JSON must be compact single-line")
        data[col] = v

    # --- budget reconciliation
    try:
        unalloc = float(row["unallocated_budget_usd"])
    except Exception:  # noqa: BLE001
        c.fail.append("unallocated_budget_usd is not a number"); unalloc = float("nan")
    allocs = data["allocations_json"]
    total = 0.0
    for a in allocs:
        amt = a.get("allocation_usd")
        if not num(amt) or amt <= 0:
            c.fail.append(f"allocation amount invalid: {a}"); continue
        total += amt
    if math.isfinite(unalloc):
        if unalloc < -TOL:
            c.fail.append(f"negative unallocated {unalloc}")
        if abs(total + unalloc - budget) > TOL:
            c.fail.append(f"allocations {total:.2f} + unallocated {unalloc:.2f} != budget {budget:.2f}")
        else:
            c.ok.append("budget reconciles")

    # --- allocation legality
    per_scope = defaultdict(float); per_pair = defaultdict(float)
    for a in allocs:
        ad = a.get("ad_variant_id"); sc = (a.get("scope") or {}).get("scope_id")
        amt = a.get("allocation_usd") if num(a.get("allocation_usd")) else 0
        tag = f"{ad}/{sc}"
        if sc not in case_scopes:
            c.fail.append(f"{tag}: scope not in this case's scopes"); continue
        if not case_scopes[sc]["eligible"]:
            c.fail.append(f"{tag}: scope is ineligible (eligible=0)")
        adrow = ev.ads.get(ad)
        if not adrow:
            c.fail.append(f"{tag}: unknown ad"); continue
        if adrow["ad_source"] != "campaign" or adrow["campaign_id"] != req["campaign_id"]:
            c.fail.append(f"{tag}: ad is a peer ad or belongs to another campaign")
        per_scope[sc] += amt; per_pair[(ad, sc)] += amt
        st = ev.pair_stats(req, ad, sc)
        if st is None:
            c.review.append(f"{tag}: funded with no as_of-visible delivery history (unproven; check text rules)")
            continue
        m = meets(st["rate"], op, lim)
        if st["count"] is None:
            c.fail.append(f"{tag}: funded while qualifying outcomes are pending at as_of")
        elif st["count"] == 0:
            c.fail.append(f"{tag}: funded with 0 qualifying outcomes (undefined cost per outcome)")
        if m is None and WORST_CASE.search(req.get("question") or ""):
            c.review.append(f"{tag}: secondary taken from the request's worst-case audit text - verify the bound")
        elif m is None:
            c.fail.append(f"{tag}: funded while secondary {req['secondary_metric']} is pending/unavailable")
        elif m is False:
            c.fail.append(f"{tag}: funded but secondary {st['rate']} fails {op} {lim}")
        if req["objective"] == "net_value" and st["count"] and req.get("outcome_value_usd"):
            v = float(req["outcome_value_usd"]) - float(req.get("incentive_cost_usd") or 0)
            if st["count"] * v - st["spend"] <= 0:
                c.fail.append(f"{tag}: funded with non-positive net value")
    for sc, amt in per_scope.items():
        cap = case_scopes.get(sc, {}).get("max_spend_usd")
        if cap is not None and amt > cap + TOL:
            c.fail.append(f"{sc}: shared scope cap {cap} exceeded ({amt:.2f})")
    for (ad, sc), amt in per_pair.items():
        la = ev.visible_ad_limit(sc, ad, as_of, "a"); lb = ev.visible_ad_limit(sc, ad, as_of, "b")
        if la and amt > la["max_spend_usd"] + TOL:
            c.fail.append(f"{ad}/{sc}: exceeds visible ad limit {la['limit_id']} ${la['max_spend_usd']}")
        if la and re.search(r"indivisible|no partial", la["reason"], re.I) and abs(amt - la["max_spend_usd"]) > TOL:
            c.fail.append(f"{ad}/{sc}: {la['limit_id']} is an indivisible block of ${la['max_spend_usd']}; booked {amt:.2f}")
        elif lb and lb is not la and amt > lb["max_spend_usd"] + TOL:
            c.review.append(f"{ad}/{sc}: exceeds {lb['limit_id']} (reported by as_of, effective later) - confirm timing policy")
        for l in (la, lb):
            if l and CONTRACT_TERMS.search(l["reason"]):
                c.review.append(f"{ad}/{sc}: {l['limit_id']} reason carries contract terms - verify: {l['reason'][:90]}")
                break

    # --- decision metrics recompute
    for dm in data["decision_metrics_json"]:
        ad = dm.get("ad_variant_id"); sc = (dm.get("scope") or {}).get("scope_id"); tag = f"metric {ad}/{sc}"
        p, s = dm.get("primary") or {}, dm.get("secondary") or {}
        for part, o in (("primary", p), ("secondary", s)):
            if o.get("status") not in STATUSES:
                c.fail.append(f"{tag}: {part}.status {o.get('status')!r} not in contract enum")
        if s.get("name") != req["secondary_metric"]:
            c.fail.append(f"{tag}: secondary name {s.get('name')!r} != request metric {req['secondary_metric']!r} (alias trap)")
        if s.get("operator") != op or not num(s.get("limit")) or abs(float(s["limit"]) - lim) > 1e-9:
            c.fail.append(f"{tag}: secondary operator/limit do not match the request ({op} {lim})")
        sv = s.get("value")
        if sv is None and s.get("meets_limit") is not None:
            c.fail.append(f"{tag}: meets_limit must be null when value is null")
        if num(sv) and s.get("meets_limit") is not None and meets(sv, op, lim) != s.get("meets_limit"):
            c.fail.append(f"{tag}: meets_limit inconsistent with value {sv} {op} {lim}")
        if s.get("status") == "pending" and sv is not None:
            c.fail.append(f"{tag}: pending secondary must have null value")
        if sc not in case_scopes:
            c.review.append(f"{tag}: scope outside case scopes (peer/history benchmark?) - check comparability"); continue
        st = ev.pair_stats(req, ad, sc)
        if st is None:
            continue
        if num(sv) and st["rate"] is not None and abs(sv - st["rate"]) > TOL:
            c.fail.append(f"{tag}: secondary {sv} != recomputed {st['rate']}")
        if sv is not None and st["rate"] is None and WORST_CASE.search(req.get("question") or ""):
            c.review.append(f"{tag}: secondary value from the request's worst-case audit text")
        elif sv is not None and st["rate"] is None:
            c.fail.append(f"{tag}: secondary reported but not settled/visible at as_of")
        pv = p.get("value"); obj = req["objective"]
        if p.get("name") != obj:
            c.review.append(f"{tag}: primary name {p.get('name')!r} differs from objective {obj!r}")
        if st["count"] is not None and num(pv):
            exp = None
            if obj == "cost_per_outcome" and st["count"] > 0: exp = round(st["spend"] / st["count"], 2)
            elif obj == "max_confirmed_outcomes": exp = st["count"]
            elif obj == "net_value" and req.get("outcome_value_usd"):
                exp = round(st["count"] * (float(req["outcome_value_usd"]) - float(req.get("incentive_cost_usd") or 0)) - st["spend"], 2)
            if exp is not None and abs(pv - exp) > TOL and p.get("status") == "confirmed":
                c.fail.append(f"{tag}: primary {pv} != recomputed {exp}")
        if st["count"] is None and pv is not None and p.get("status") == "confirmed":
            c.fail.append(f"{tag}: primary marked confirmed but outcomes pending at as_of")
        if obj == "cost_per_outcome" and st["count"] == 0 and pv not in (None,):
            c.fail.append(f"{tag}: zero outcomes -> cost per outcome must be null/unavailable, got {pv}")
    funded = {(a.get("ad_variant_id"), (a.get("scope") or {}).get("scope_id")) for a in allocs}
    reported = {(d.get("ad_variant_id"), (d.get("scope") or {}).get("scope_id")) for d in data["decision_metrics_json"]}
    for k in funded - reported:
        c.fail.append(f"{k[0]}/{k[1]}: funded but no decision_metrics entry")

    # --- comparisons
    for cm in data["comparisons_json"]:
        stt = cm.get("status")
        for k in ("arms", "varied", "held_fixed"):
            if not isinstance(cm.get(k), list) or not all(isinstance(x, str) for x in cm.get(k, [])):
                c.fail.append(f"comparison: {k} must be a list of strings")
        if stt == "analyzed":
            comp = cm.get("comparison_id"); arms = ev.ab_by_comp.get(comp)
            if not arms:
                c.fail.append(f"analyzed comparison {comp!r} does not exist"); continue
            if any(a["reported_on"] > as_of for a in arms):
                c.fail.append(f"{comp}: reported after as_of")
            if not set(cm.get("arms", [])) <= {a["arm_id"] for a in arms}:
                c.fail.append(f"{comp}: arms must be the recorded arm ids")
            if not cm.get("finding"):
                c.fail.append(f"{comp}: analyzed comparison needs a finding")
            if any("random" not in a["assignment_method"].lower() for a in arms):
                c.review.append(f"{comp}: an arm is not randomly assigned/refill/supplemental - causal credit must be withheld")
            if any(re.search(r"also reports a CTA difference|different languages|different advertised PDF", a["changed_element"]) for a in arms):
                c.review.append(f"{comp}: more than one element changed - credit the full ad, not one element")
        elif stt == "proposed":
            if cm.get("comparison_id") is not None:
                c.fail.append("proposed comparison must have comparison_id null")
            if not cm.get("decision_rule"):
                c.fail.append("proposed comparison needs a decision_rule")
            if "estimated_cost_usd" in cm or "fits_budget" in cm:
                est, avail, fits = cm.get("estimated_cost_usd"), cm.get("available_for_test_usd"), cm.get("fits_budget")
                if num(avail) and math.isfinite(unalloc) and abs(avail - unalloc) > TOL:
                    c.review.append(f"available_for_test_usd {avail} != unallocated {unalloc} (ok only if text defines another pool)")
                if num(est) and num(avail) and isinstance(fits, bool) and fits != (est <= avail + TOL):
                    c.fail.append(f"fits_budget {fits} inconsistent with cost {est} vs available {avail}")
        else:
            c.fail.append(f"comparison status {stt!r} must be analyzed or proposed")

    # --- creative recommendations
    for cr in data["creative_recommendations_json"]:
        ad = cr.get("ad_variant_id")
        if ad is not None and ad not in ev.ads:
            c.fail.append(f"creative rec: unknown ad {ad}")
        if not cr.get("element") or not cr.get("proposed_change"):
            c.fail.append("creative rec needs element and proposed_change")
        src = cr.get("source_id")
        if src and src not in ev.ids:
            c.fail.append(f"creative rec: unknown source_id {src}")

    # --- evidence refs
    if not data["evidence_refs_json"]:
        c.review.append("no evidence_refs")
    for e in data["evidence_refs_json"]:
        sid = e.get("source_id")
        if sid == cid:
            continue
        if sid not in ev.ids:
            c.fail.append(f"evidence {sid!r} does not resolve to any record"); continue
        kind, rep = ev.ids[sid]
        if rep and rep > as_of:
            c.fail.append(f"evidence {sid} ({kind}) is dated {rep}, after as_of {as_of}")
        if not e.get("detail"):
            c.review.append(f"evidence {sid} has no detail")

    if not (row.get("rationale") or "").strip():
        c.fail.append("empty rationale")

    # --- free-text rules the deterministic layer cannot fully verify
    if matrix_row:
        cons = (matrix_row.get("constraints") or "").strip()
        if cons and cons.lower() != "nan":
            c.review.append(f"free-text rules to verify semantically: {cons[:160]}")
        if req["objective"] == "net_value" and not req.get("outcome_value_usd"):
            c.review.append("net value must come from signed text terms (no outcome_value_usd column)")


# ----------------------------------------------------------------------------- driver
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", required=True); ap.add_argument("--requests", required=True)
    ap.add_argument("--dataset", required=True); ap.add_argument("--matrix")
    ap.add_argument("--report"); ap.add_argument("--json"); ap.add_argument("--allow-crlf", action="store_true")
    a = ap.parse_args(argv)

    raw = Path(a.output).read_bytes()
    file_issues = []
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        print("FATAL: output is not UTF-8"); return 2
    if text.startswith("﻿"): file_issues.append("UTF-8 BOM present")
    if "\r\n" in text and not a.allow_crlf: file_issues.append("CRLF line endings (contract requires LF)")
    rdr = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    if rdr.fieldnames != HEADER:
        print(f"FATAL: header mismatch\n got {rdr.fieldnames}\n want {HEADER}"); return 2
    out_rows = list(rdr)

    with open(a.requests, encoding="utf-8", newline="") as f:
        reqs = {r["case_id"]: r for r in csv.DictReader(f)}
    for r in reqs.values():
        for k in ("outcome_value_usd", "incentive_cost_usd"):
            r[k] = r[k] or None
    matrix = {}
    if a.matrix and Path(a.matrix).exists():
        with open(a.matrix, encoding="utf-8", newline="") as f:
            matrix = {r["case_id"]: r for r in csv.DictReader(f)}

    ids = [r["case_id"] for r in out_rows]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    missing = sorted(set(reqs) - set(ids)); extra = sorted(set(ids) - set(reqs))
    if dup: file_issues.append(f"duplicate case_ids: {dup[:10]}")
    if missing: file_issues.append(f"{len(missing)} request case_ids missing: {missing[:10]}")
    if extra: file_issues.append(f"{len(extra)} unknown case_ids: {extra[:10]}")

    ev = Evidence(Path(a.dataset))
    cases = []
    for row in out_rows:
        if row["case_id"] not in reqs:
            continue
        c = Case(row["case_id"])
        try:
            check_case(row, reqs[row["case_id"]], ev, matrix.get(row["case_id"]), c)
        except Exception as e:  # noqa: BLE001  never let one row kill the run
            c.fail.append(f"checker error: {e!r}")
        cases.append(c)
    for m in missing:
        c = Case(m); c.fail.append("no output row"); cases.append(c)

    tally = defaultdict(int)
    for c in cases: tally[c.verdict] += 1
    print("file:", "OK" if not file_issues else "; ".join(file_issues))
    print("verdicts:", dict(tally))
    for c in cases:
        if c.verdict == "FAIL":
            print(f"  FAIL {c.cid}: " + " | ".join(c.fail[:4]))

    if a.report:
        lines = ["# Evaluation report", "", f"Output: `{a.output}`  ", f"File checks: {'OK' if not file_issues else '; '.join(file_issues)}  ",
                 f"Verdicts: {dict(tally)}", "", "| case_id | verdict | reasons |", "|---|---|---|"]
        for c in sorted(cases, key=lambda c: int(re.sub(r'\D', '', c.cid) or 0)):
            why = c.fail or c.review or c.ok or ["all deterministic checks passed"]
            lines.append(f"| {c.cid} | {c.verdict} | " + "; ".join(why).replace("|", "/")[:600] + " |")
        Path(a.report).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    if a.json:
        Path(a.json).write_text(json.dumps([{"case_id": c.cid, "verdict": c.verdict, "fail": c.fail, "review": c.review} for c in cases], indent=1),
                                encoding="utf-8", newline="\n")
    return 1 if (file_issues or tally["FAIL"]) else 0


if __name__ == "__main__":
    sys.exit(main())
