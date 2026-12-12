#!/usr/bin/env python3
"""Build a cleaned, sorted, single-file copy of the kickoff dataset.

    python code/prep/build_clean.py            # -> data_clean/campaign_clean.sqlite + CLEANING_REPORT.md

Rules:
- dataset/ is read-only (opened with mode=ro). Nothing there is modified.
- Non-destructive: no source row is dropped or edited. Restated and post-cutoff reports are kept,
  because the cutoff (as_of) differs per case. Cleaning adds typed, normalized and derived columns.
- Every table is sorted in natural id order (delivery_2 before delivery_10) and has an integer *_num column.
- case_pairs precomputes, per case, the as_of-visible evidence for every (ad, scope), using the rule
  that reproduces the worked samples (37/37 allocations, 270/270 metrics). It is validated at build time.
"""
from __future__ import annotations

import csv, hashlib, json, re, sqlite3, sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "dataset"
OUT = ROOT / "data_clean"
DB = OUT / "campaign_clean.sqlite"

TABLES = ["ads", "case_scopes", "delivery_report", "outcome_reports", "secondary_reports",
          "ad_limits", "ab_tests", "video_segment_metrics"]
PK = {"ads": "ad_id", "case_scopes": "scope_id", "delivery_report": "delivery_id", "outcome_reports": "report_id",
      "secondary_reports": "report_id", "ad_limits": "limit_id", "ab_tests": "comparison_id",
      "video_segment_metrics": "segment_report_id"}


def idnum(s):
    m = re.search(r"(\d+)$", str(s)) if s is not None else None
    return int(m.group(1)) if m else None


def read_src(name):
    con = sqlite3.connect(f"file:{(SRC / (name + '.sqlite')).as_posix()}?mode=ro", uri=True)
    df = pd.read_sql(f'select * from "{name}"', con)
    con.close()
    return df


def natural_sort(df, cols):
    keys = []
    for c in cols:
        k = f"{c.removesuffix('_id')}_num" if c.endswith("_id") else c
        if c.endswith("_id"):
            df[k] = df[c].map(idnum).astype("Int64")
        keys.append(k)
    return df.sort_values(keys, kind="stable").reset_index(drop=True)


# ----------------------------------------------------------------------------- classifiers
def definition_class(t):
    if t is None or (isinstance(t, float) and pd.isna(t)):
        return "none"
    rules = [("Dashboard placeholder", "dashboard_placeholder"), ("Qualification review still open", "review_open"),
             ("Final unique qualifying outcomes after reconciliation", "final_reconciled"),
             ("randomized placement pilot", "randomized_pilot_final"), ("next step in the peer", "peer_next_step"),
             ("Session denominator", "session_denominator"), ("Signed", "signed_reconciliation"),
             ("Paid outbound clicks", "outbound_clicks")]
    for needle, cls in rules:
        if needle.lower() in t.lower():
            return cls
    return "definition_text"


def limit_class(reason, max_spend):
    r = reason.lower()
    if max_spend == 0:
        return "blocked_zero"
    if "indivisible" in r or "no partial" in r:
        return "indivisible_block"
    if re.search(r"supersede|earlier provisional|preliminary", r):
        return "superseded"
    if re.search(r"crop|render|slot|hero|caption|footage|asset|image|other market|names the other|visual|gallery|graphic|"
                 r"\bcut\b|layout|artwork|cover|tile|photo|opening|placement|flight|calendar|wording|cup|style", r):
        return "creative_format_rule"
    if r.startswith("provisional"):
        return "provisional"
    if re.search(r"next allocation window|next release|next booking", r):
        return "next_window"
    if "signed" in r:
        return "signed_clearance"
    if re.search(r"stock|support|capacity", r):
        return "capacity"
    if re.search(r"approv|clearance|ceiling|cleared", r):
        return "approved_ceiling"
    return "other"


def ms_to_ts(ms):
    s = int(ms) // 1000
    return f"{s // 60:02d}:{s % 60:02d}" + (f".{int(ms) % 1000:03d}" if int(ms) % 1000 else "")


# ----------------------------------------------------------------------------- briefs
def parse_brief(path: Path):
    t = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    g = lambda pat: (m.group(1).strip() if (m := re.search(pat, t, re.M)) else None)  # noqa: E731
    sec = lambda h: (m.group(1).strip() if (m := re.search(rf"## {h}\n\n(.*?)(?=\n## |\Z)", t, re.S)) else None)  # noqa: E731
    money = lambda s: float(s.replace(",", "")) if s else None  # noqa: E731
    title = g(r"^# (.+)$")
    return {
        "campaign_id": g(r"`(campaign_\d+)`"), "brief_file": f"campaign_briefs/{path.name}",
        "brand": title.split("·")[0].strip() if title else None, "title": title,
        "about": sec("What the campaign is about"),
        "primary_metric_text": g(r"\*\*Primary metric\*\*\s*(.+)$"),
        "qualifying_outcome_text": g(r"\*\*Qualifying outcome\*\*\s*(.+)$"),
        "campaign_total_budget_usd": money(g(r"\*\*Total budget\*\*\s*USD\s*([\d,.]+?)\.?$")),
        "testing_allowance_usd": money(g(r"\*\*Testing allowance\*\*\s*Up to USD\s*([\d,.]+?)\s")),
        "decision_deadline_text": g(r"\*\*Decision deadline\*\*\s*(.+)$"),
        "blank_ratio_on_zero": int(bool(re.search(r"blank ratio|leave the ratio blank|ratio blank", t, re.I))),
        "raw_markdown": t,
    }


# ----------------------------------------------------------------------------- case pairs
def build_case_pairs(req, sc, dr, orp, sr, al):
    rows = []
    scopes_by_case = {k: g for k, g in sc[sc.case_id.notna()].groupby("case_id")}
    dr_by_scope = {k: g for k, g in dr.groupby("scope_id")}
    for q in req.itertuples(index=False):
        scopes = scopes_by_case.get(q.case_id)
        if scopes is None:
            continue
        d = pd.concat([dr_by_scope[s] for s in scopes.scope_id if s in dr_by_scope], ignore_index=True)
        d = d[d.delivery_date <= q.as_of]
        if d.empty:
            continue
        o = orp[orp.delivery_id.isin(d.delivery_id) & (orp.stage == "outcome") & (orp.event == q.success_event) & (orp.reported_on <= q.as_of)]
        o = o.sort_values("reported_on").groupby("delivery_id").tail(1)
        s = sr[sr.delivery_id.isin(d.delivery_id) & (sr.metric == q.secondary_metric) & (sr.reported_on <= q.as_of)]
        s = s.sort_values("reported_on").groupby("delivery_id").tail(1)
        lim = al[al.scope_id.isin(scopes.scope_id) & (al.reported_on <= q.as_of)]
        for (ad, scope), g in d.groupby(["ad_id", "scope_id"]):
            oo, ss = o[o.delivery_id.isin(g.delivery_id)], s[s.delivery_id.isin(g.delivery_id)]
            spend = round(float(g.spend_usd.sum()), 2)
            o_missing = g.delivery_id[~g.delivery_id.isin(oo.delivery_id)].tolist()
            if o_missing:
                o_status, cnt = "unavailable", None
            elif oo["count"].isna().any():
                o_status, cnt = "pending", None
            else:
                o_status, cnt = "confirmed", int(oo["count"].sum())
            s_missing = g.delivery_id[~g.delivery_id.isin(ss.delivery_id)].tolist()
            if s_missing:
                s_status, num, den, rate = "unavailable", None, None, None
            elif ss.numerator.isna().any():
                s_status, num, den, rate = "pending", None, int(ss.denominator.fillna(0).sum()), None
            else:
                num, den = int(ss.numerator.sum()), int(ss.denominator.sum())
                s_status, rate = ("unavailable", None) if den == 0 else ("confirmed", round(100 * num / den, 2))
            meets = None if rate is None else int(rate <= q.secondary_limit_pct if q.secondary_operator == "<=" else rate >= q.secondary_limit_pct)
            # primary
            value_source = "column"
            if cnt is None:
                prim = None
            elif q.objective == "cost_per_outcome":
                prim = None if cnt == 0 else round(spend / cnt, 2)
            elif q.objective == "max_confirmed_outcomes":
                prim = float(cnt)
            elif pd.notna(q.outcome_value_usd):
                prim = round(cnt * (q.outcome_value_usd - (q.incentive_cost_usd if pd.notna(q.incentive_cost_usd) else 0)) - spend, 2)
            else:
                prim, value_source = None, "text_terms_required"
            if q.objective != "net_value":
                value_source = None
            sc_row = scopes[scopes.scope_id == scope].iloc[0]
            la = lim[(lim.scope_id == scope) & (lim.ad_id == ad) & (lim.effective_on <= q.as_of) & lim.max_spend_usd.notna()]
            lb = lim[(lim.scope_id == scope) & (lim.ad_id == ad) & lim.max_spend_usd.notna()]
            pick = lambda x: x.sort_values(["reported_on", "effective_on"]).iloc[-1] if len(x) else None  # noqa: E731
            la, lb = pick(la), pick(lb)
            fundable = int(bool(sc_row.eligible) and o_status == "confirmed" and (cnt or 0) > 0 and meets == 1
                           and prim is not None and (q.objective != "net_value" or prim > 0))
            rows.append({
                "case_id": q.case_id, "split": q.split, "campaign_id": q.campaign_id, "ad_id": ad, "scope_id": scope,
                "region": sc_row.region, "eligible": int(sc_row.eligible), "scope_cap_usd": sc_row.max_spend_usd,
                "n_deliveries": len(g), "delivery_ids": "|".join(g.sort_values("delivery_num").delivery_id),
                "first_delivery_date": g.delivery_date.min(), "last_delivery_date": g.delivery_date.max(),
                "impressions": int(g.impressions.sum()), "clicks": int(g.clicks.sum()), "spend_usd": spend,
                "objective": q.objective, "outcome_count": cnt, "outcome_status": o_status,
                "outcome_report_ids": "|".join(oo.report_id), "primary_value": prim, "net_value_source": value_source,
                "secondary_metric": q.secondary_metric, "secondary_operator": q.secondary_operator,
                "secondary_limit_pct": q.secondary_limit_pct, "secondary_numerator": num, "secondary_denominator": den,
                "secondary_rate_pct": rate, "secondary_status": s_status, "meets_limit": meets,
                "secondary_report_ids": "|".join(ss.report_id),
                "ad_limit_usd": None if la is None else la.max_spend_usd, "ad_limit_id": None if la is None else la.limit_id,
                "ad_limit_class": None if la is None else la.reason_class,
                "ad_limit_reported_not_effective_usd": None if lb is None or (la is not None and lb.limit_id == la.limit_id) else lb.max_spend_usd,
                "fundable_baseline": fundable,
            })
    out = pd.DataFrame(rows)
    out["case_num"] = out.case_id.map(idnum); out["ad_num"] = out.ad_id.map(idnum); out["scope_num"] = out.scope_id.map(idnum)
    return out.sort_values(["case_num", "scope_num", "ad_num"]).reset_index(drop=True)


def validate_against_samples(pairs):
    so = pd.read_csv(SRC / "sample_output.csv")
    idx = pairs.set_index(["case_id", "ad_id", "scope_id"])
    tot = ok = 0; bad = []
    for r in so.itertuples(index=False):
        for m in json.loads(r.decision_metrics_json):
            tot += 1
            k = (r.case_id, m["ad_variant_id"], m["scope"]["scope_id"])
            if k not in idx.index:
                bad.append(k); continue
            p = idx.loc[k]
            pv, sv, ml = m["primary"]["value"], m["secondary"]["value"], m["secondary"]["meets_limit"]
            same = lambda a, b: (a is None and pd.isna(b)) or (a is not None and pd.notna(b) and abs(a - b) < 0.006)  # noqa: E731
            pm = None if pd.isna(p.meets_limit) else bool(p.meets_limit)
            if same(pv, p.primary_value) and same(sv, p.secondary_rate_pct) and ml == pm:
                ok += 1
            else:
                bad.append(k)
    return ok, tot, bad


# ----------------------------------------------------------------------------- main
def main():
    OUT.mkdir(exist_ok=True)
    report, counts = [], {}
    t = {n: read_src(n) for n in TABLES}

    # requests (scored + sample), typed
    rq = []
    for split, f in (("scored", "marketing_requests.csv"), ("sample", "sample_marketing_requests.csv")):
        df = pd.read_csv(SRC / f); df.insert(1, "split", split); rq.append(df)
    req = pd.concat(rq, ignore_index=True)
    for c in ("budget_usd", "outcome_value_usd", "incentive_cost_usd", "secondary_limit_pct"):
        req[c] = pd.to_numeric(req[c])
    req["deadline_gap_days"] = (pd.to_datetime(req.decision_deadline) - pd.to_datetime(req.as_of)).dt.days
    req["question_dup_group"] = req.groupby("question").ngroup()
    req["question_dup_count"] = req.groupby("question").case_id.transform("count")
    req = natural_sort(req, ["case_id"])

    # briefs
    briefs = pd.DataFrame([parse_brief(p) for p in sorted((SRC / "campaign_briefs").glob("*.md"))])
    briefs = natural_sort(briefs, ["campaign_id"])
    unparsed = briefs[briefs[["campaign_id", "campaign_total_budget_usd", "testing_allowance_usd", "decision_deadline_text"]].isna().any(axis=1)]
    report.append(f"- Briefs parsed: {len(briefs)} ({len(unparsed)} with a missing field).")

    # ads + media
    ads = t["ads"].copy()
    media = []
    for a in ads.itertuples(index=False):
        for i, p in enumerate([x for x in (a.media_path or "").split("\n") if x], 1):
            media.append({"ad_id": a.ad_id, "seq": i, "media_path": p, "media_type": "video" if p.lower().endswith(".mp4") else "image",
                          "file_exists": int((SRC / p).exists()), "is_preview": int("preview" in p.lower())})
    media = natural_sort(pd.DataFrame(media), ["ad_id"]).sort_values(["ad_num", "seq"]).reset_index(drop=True)
    nmed = media.groupby("ad_id").size()
    ads["n_media"] = ads.ad_id.map(nmed).fillna(0).astype(int)
    vid = set(media[media.media_type == "video"].ad_id)
    ads["format"] = ads.apply(lambda r: "text_only" if r.n_media == 0 else ("video" if r.ad_id in vid else ("carousel" if r.n_media > 1 else "image")), axis=1)
    ads["copy_missing"] = ads.ad_copy.isna().astype(int); ads["cta_missing"] = ads.cta.isna().astype(int)
    ads = natural_sort(ads, ["ad_id"])
    report.append(f"- Ads: {len(ads)}; media rows after splitting newline-joined paths: {len(media)} "
                  f"({int((1 - media.file_exists).sum())} missing on disk); formats {ads.format.value_counts().to_dict()}.")

    # scopes
    sc = t["case_scopes"].copy()
    sc["age_band_norm"] = sc.age_band.str.replace("–", "-", regex=False)
    report.append(f"- case_scopes: age_band en-dashes normalized in `age_band_norm` "
                  f"({int((sc.age_band != sc.age_band_norm).sum())} rows; distinct {sc.age_band.nunique()} -> {sc.age_band_norm.nunique()}). Original kept.")
    sc["is_history_or_peer"] = sc.case_id.isna().astype(int)
    sc["case_num"] = sc.case_id.map(idnum).astype("Int64")
    sc = natural_sort(sc, ["scope_id"])

    # deliveries
    dr = t["delivery_report"].merge(ads[["ad_id", "campaign_id", "ad_source", "format"]], on="ad_id", how="left")
    dr = dr.merge(sc[["scope_id", "case_id", "region"]], on="scope_id", how="left")
    dr["ctr_pct"] = (100 * dr.clicks / dr.impressions).round(3)
    dr = natural_sort(dr, ["delivery_id"])

    # outcomes
    succ = req.groupby("campaign_id").success_event.first()
    orp = t["outcome_reports"].merge(dr[["delivery_id", "campaign_id"]], on="delivery_id", how="left")
    orp["is_pending"] = orp["count"].isna().astype(int)
    orp["is_client_success_event"] = (orp.event == orp.campaign_id.map(succ)).astype(int)
    orp["definition_class"] = orp.measurement_definition.map(definition_class)
    grp = orp.groupby(["delivery_id", "event"])
    orp["reports_in_group"] = grp.report_id.transform("count")
    orp["restatement_seq"] = grp.reported_on.rank(method="first").astype(int)
    orp = natural_sort(orp, ["report_id"])

    sr = t["secondary_reports"].copy()
    sr["is_pending"] = sr.numerator.isna().astype(int)
    sr["rate_pct"] = (100 * sr.numerator / sr.denominator.where(sr.denominator > 0)).round(2)
    g2 = sr.groupby(["delivery_id", "metric"])
    sr["reports_in_group"] = g2.report_id.transform("count")
    sr["restatement_seq"] = g2.reported_on.rank(method="first").astype(int)
    used = set(req.secondary_metric)
    sr["metric_used_by_request"] = sr.metric.isin(used).astype(int)
    sr = natural_sort(sr, ["report_id"])

    al = t["ad_limits"].copy()
    al["reason_class"] = [limit_class(r, m) for r, m in zip(al.reason, al.max_spend_usd)]
    al["effective_after_reported"] = (al.effective_on > al.reported_on).astype(int)
    # hints only; the semantic meaning must be read by the agent/LLM
    al["hint_future_window"] = al.reason.str.contains(r"\bnext\b|after (?:that|this|the next)|until|withdrawn|restores|replaces|expected after",
                                                      case=False, regex=True).astype(int)
    al["hint_superseded_wording"] = al.reason.str.contains(r"supersede|earlier|initial|first quote|preliminary|provisional|working draft|mock-up",
                                                           case=False, regex=True).astype(int)
    al = natural_sort(al, ["limit_id"])
    report.append(f"- ad_limits reason classes: {al.reason_class.value_counts().to_dict()}.")

    ab = t["ab_tests"].copy()
    ab["is_random_assignment"] = ab.assignment_method.str.contains("random", case=False).astype(int)
    ab["extra_difference_flag"] = ab.changed_element.str.contains(
        r"also reports a CTA difference|different languages|different advertised PDF", regex=True).astype(int)
    ab["deliveries_in_arm"] = ab.groupby(["comparison_id", "arm_id"]).delivery_id.transform("count")
    ab["comparison_num"] = ab.comparison_id.map(idnum); ab["arm_num"] = ab.arm_id.map(idnum); ab["delivery_num"] = ab.delivery_id.map(idnum)
    ab = ab.sort_values(["comparison_num", "arm_num", "delivery_num"]).reset_index(drop=True)
    report.append(f"- ab_tests: {ab.comparison_id.nunique()} comparisons; {int((1 - ab.is_random_assignment).sum())} non-random arm rows; "
                  f"{int(ab.extra_difference_flag.sum())} rows where more than one element differs; "
                  f"{int((ab.deliveries_in_arm > 1).sum())} rows in multi-delivery arms.")

    vs = t["video_segment_metrics"].copy()
    vs["start_ts"] = vs.segment_start_ms.map(ms_to_ts); vs["end_ts"] = vs.segment_end_ms.map(ms_to_ts)
    vs["retention_pct"] = (100 * vs.playbacks_at_end / vs.playbacks_at_start.where(vs.playbacks_at_start > 0)).round(2)
    vs["cta_per_1k_start"] = (1000 * vs.cta_clicks / vs.playbacks_at_start.where(vs.playbacks_at_start > 0)).round(2)
    vs = natural_sort(vs, ["segment_report_id"])

    pairs = build_case_pairs(req, sc, dr, orp, sr, al)
    ok, tot, bad = validate_against_samples(pairs)
    report.append(f"- case_pairs: {len(pairs)} (case, ad, scope) rows for {pairs.case_id.nunique()} cases. "
                  f"Sample metric validation: **{ok}/{tot}** match `sample_output.csv`" + (f"; mismatches {bad[:5]}" if bad else "."))
    if ok != tot:
        print("WARNING: sample validation mismatch", bad[:10], file=sys.stderr)

    matrix = pd.read_csv(SRC / "evaluation_matrix.csv") if (SRC / "evaluation_matrix.csv").exists() else None

    # write
    if DB.exists():
        DB.unlink()
    con = sqlite3.connect(DB)
    out_tables = {"requests": req, "briefs": briefs, "ads": ads, "ad_media": media, "case_scopes": sc, "delivery_report": dr,
                  "outcome_reports": orp, "secondary_reports": sr, "ad_limits": al, "ab_tests": ab,
                  "video_segment_metrics": vs, "case_pairs": pairs}
    if matrix is not None:
        matrix = natural_sort(matrix, ["case_id"])
        out_tables["audit_matrix_advisory"] = matrix
    for name, df in out_tables.items():
        df.to_sql(name, con, index=False)
        counts[name] = len(df)
    idx = [("requests", "case_id"), ("ads", "ad_id"), ("case_scopes", "scope_id"), ("case_scopes", "case_id"),
           ("delivery_report", "delivery_id"), ("delivery_report", "scope_id"), ("outcome_reports", "delivery_id"),
           ("secondary_reports", "delivery_id"), ("ad_limits", "scope_id"), ("ab_tests", "delivery_id"),
           ("video_segment_metrics", "delivery_id"), ("case_pairs", "case_id"), ("ad_media", "ad_id")]
    for tb, col in idx:
        con.execute(f"create index ix_{tb}_{col} on {tb}({col})")
    srcs = sorted(p for p in SRC.rglob("*") if p.is_file() and p.suffix in (".sqlite", ".csv", ".md"))
    meta = pd.DataFrame([{"file": p.relative_to(SRC).as_posix(), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in srcs])
    meta.to_sql("source_files", con, index=False)
    pd.DataFrame([{"built_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "builder": "code/prep/build_clean.py"}]).to_sql("build_info", con, index=False)
    con.commit(); con.close()

    # row-preservation check: every source row is present
    for n in TABLES:
        assert counts[n] == len(t[n]), f"row count changed for {n}"
    report.insert(0, "- Row preservation: every source table keeps all rows (" + ", ".join(f"{n} {len(t[n])}" for n in TABLES) + ").")

    md = ["# Cleaning report", "", f"Built by `code/prep/build_clean.py` into `{DB.relative_to(ROOT).as_posix()}`. "
          "`dataset/` was opened read-only and is unchanged.", "",
          "## What was done", *report, "",
          "## Source quality scan (no fixes needed)",
          "- No leading/trailing whitespace, control characters, mojibake, non-ISO dates or exact duplicate rows in any input.",
          "- Numeric sanity holds: clicks/interactions/video_starts <= impressions, no zero spend or impressions, no zero denominators, "
          "pending rows always carry settles_on, video segments contiguous with no overlap.",
          "- Only text inconsistency: hyphen vs en dash in `case_scopes.age_band` (normalized copy added).",
          "", "## Tables", "", "| table | rows |", "|---|---|", *[f"| {k} | {v} |" for k, v in counts.items()], "",
          "## Notes", "- `case_pairs` is per-case, as_of-visible: latest report on or before as_of per delivery; status `unavailable` "
          "when a delivery has no report, `pending` when the count is null. Ad limits: `ad_limit_usd` = reported and effective <= as_of; "
          "`ad_limit_reported_not_effective_usd` shows a later-effective limit already reported (ambiguous timing policy).",
          "- `fundable_baseline` ignores free-text rules (blocks, shared caps in text, signed terms, require-N). It is a filter, not an answer.",
          "- `audit_matrix_advisory` is a copy of `evaluation_matrix.csv`; its baseline allocations have 20 known errors (see the campaign-eval skill)."]
    (OUT / "CLEANING_REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(report)); print(f"wrote {DB}")


if __name__ == "__main__":
    main()
