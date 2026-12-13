"""Evaluator: deterministic L1 checks per case + sample scoring + trace checks -> evaluation.md, usage_report.md.

Usage: python code/evaluation/main.py [--output output.csv] [--run-dir code/runs/<run_id>]
Run from anywhere; paths default relative to the repository."""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
REPO = CODE.parent
sys.path.insert(0, str(CODE))

from evaluation import output_checks as L1  # noqa: E402
from marketing_agent.agent.case_context import CaseContext  # noqa: E402
from marketing_agent.agent.rules_only_planner import plan_row  # noqa: E402
from marketing_agent.data_access.case_store import Store  # noqa: E402
from marketing_agent.settings import load_settings  # noqa: E402


def _rows(path: Path) -> list[dict]:
    return list(csv.DictReader(io.StringIO(path.read_bytes().decode("utf-8").lstrip("﻿"))))


def _alloc_key(js: str):
    return sorted((a["ad_variant_id"], a["scope"]["scope_id"], round(float(a["allocation_usd"]), 2)) for a in json.loads(js))


def score_samples(s, store: Store) -> dict:
    """Run the deterministic planner on the 37 public samples and compare with sample_output.csv."""
    ref = {r["case_id"]: r for r in _rows(s.dataset_dir / "sample_output.csv")}
    alloc_ok, metric_ok, metric_n, misses = 0, 0, 0, []
    for cid, r in ref.items():
        ctx = CaseContext.build(store, cid, s.cfg)
        row = plan_row(ctx)
        if _alloc_key(row["allocations_json"]) == _alloc_key(r["allocations_json"]) and \
                abs(float(row["unallocated_budget_usd"]) - float(r["unallocated_budget_usd"])) < 0.011:
            alloc_ok += 1
        else:
            misses.append(cid)
        mine = {(m["ad_variant_id"], m["scope"]["scope_id"]): m for m in json.loads(row["decision_metrics_json"])}
        for m in json.loads(r["decision_metrics_json"]):
            metric_n += 1
            k = (m["ad_variant_id"], m["scope"]["scope_id"]); x = mine.get(k)
            if x and all((x[f]["value"] is None and m[f]["value"] is None) or
                         (x[f]["value"] is not None and m[f]["value"] is not None and abs(float(x[f]["value"]) - float(m[f]["value"])) < 0.011)
                         for f in ("primary", "secondary")) and x["secondary"]["meets_limit"] == m["secondary"]["meets_limit"]:
                metric_ok += 1
    return {"cases": len(ref), "allocation_exact": alloc_ok, "metrics": metric_n, "metrics_exact": metric_ok, "misses": misses}


def trace_checks(run_dir: Path | None, cids: list[str]) -> dict:
    out = {}
    if not run_dir:
        return out
    man = {}
    mp = run_dir / "manifest.json"
    if mp.exists():
        man = {c["case_id"]: c for c in json.loads(mp.read_text(encoding="utf-8")).get("case_info", [])}
    for cid in cids:
        notes = []
        tp = run_dir / "traces" / f"{cid}.jsonl"
        if not tp.exists():
            notes.append("no trace")
        else:
            recs = [json.loads(l) for l in tp.read_text(encoding="utf-8").splitlines() if l.strip()]
            tools = [r for r in recs if r.get("kind") == "tool"]
            if recs and recs[0].get("kind") == "start":
                names = [t["name"] for t in tools]
                if "get_case_overview" not in names:
                    notes.append("agent never read the case overview")
                if "submit_plan" not in names:
                    notes.append("agent did not submit")
                bad = [t for t in tools if not t["ok"]]
                if bad:
                    notes.append(f"{len(bad)} tool errors")
        info = man.get(cid, {})
        st = info.get("status", "")
        if "fallback" in st or st in ("ERROR", "BUDGET", "MAX_STEPS", "NO_SUBMIT"):
            notes.append(f"status {st}" + (f": {info.get('error')[:120]}" if info.get("error") else ""))
        out[cid] = {"status": st, "notes": notes, "usd": info.get("usd", 0.0)}
    return out


def write_usage(run_dir: Path | None, dest: Path):
    lines = ["# Usage report", ""]
    if not run_dir or not (run_dir / "manifest.json").exists():
        lines.append("No run manifest found.")
    else:
        m = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
        c = m["cost"]
        lines += [f"- Run: `{m['run_id']}` ({m['mode']}, model `{m['model']}`), {m['cases']} cases, {m['seconds']} s wall time",
                  f"- Created: {m['created_utc']}",
                  f"- Total model cost: **${c['total_usd']:.4f}** (OpenAI list prices from config.yaml)",
                  f"- Case statuses: {m['statuses']}", ""]
        cascade = m.get("cascade", {})
        if cascade:
            reason_cases = {}
            for case in m.get("case_info", []):
                reason = case.get("cascade_reason")
                if reason:
                    reason_cases.setdefault(reason, []).append(case["case_id"])
            lines += [f"- Cascade flagged by reason (counts): {cascade.get('flagged_by_reason', {})}"]
            for reason, cases in sorted(reason_cases.items()):
                lines.append(f"  - {reason}: {', '.join(cases)}")
            lines += [
                      f"- Terra changed allocations: {cascade.get('terra_changed', 0)}; terra cost: ${cascade.get('terra_cost_usd', 0):.4f}", ""]
        if c["by_model"]:
            lines += ["| Model | Calls | Input tokens | Cached input | Output tokens | Reasoning tokens | USD |", "|---|---|---|---|---|---|---|"]
            for k, v in c["by_model"].items():
                lines.append(f"| {k} | {v['calls']} | {v['input']:,} | {v['cached']:,} | {v['output']:,} | {v['reasoning']:,} | {v['usd']:.4f} |")
            lines += ["", "| Purpose | Calls | USD |", "|---|---|---|"]
            for k, v in c["by_purpose"].items():
                lines.append(f"| {k} | {v['calls']} | {v['usd']:.4f} |")
        else:
            lines.append("No model calls were made in this run (deterministic rules-only planner).")
        cre = sorted((CODE / "runs").glob("creative-*/verdicts.json"))
        if cre:
            runs = [(p.parent.name, json.loads(p.read_text(encoding="utf-8"))["cost"]) for p in cre]
            tot = sum(c2["total_usd"] for _, c2 in runs)
            lines += ["", f"Offline creative runs (`extract-creatives`): {len(runs)}, total ${tot:.4f}.", "",
                      "| Run | Calls | USD | By purpose |", "|---|---|---|---|"]
            for name, c2 in runs:
                calls = sum(v["calls"] for v in c2["by_purpose"].values())
                bp = ", ".join(f"{k} {v['calls']} (${v['usd']:.4f})" for k, v in c2["by_purpose"].items())
                lines.append(f"| {name} | {calls} | {c2['total_usd']:.4f} | {bp or '-'} |")
        ledger = CODE / "budget_ledger.json"
        if ledger.exists():
            lines += ["", f"Lifetime model spend from `budget_ledger.json`: **${json.loads(ledger.read_text(encoding='utf-8'))['lifetime_usd']:.4f}** "
                          "(cap $15)."]
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default=str(REPO / "output.csv"))
    ap.add_argument("--run-dir")
    ap.add_argument("--report", default=str(CODE / "evaluation" / "evaluation.md"))
    ap.add_argument("--usage", default=str(CODE / "evaluation" / "usage_report.md"))
    a = ap.parse_args(argv)
    s = load_settings()
    store = Store(s.dataset_dir)
    out_path = Path(a.output)
    run_dir = Path(a.run_dir) if a.run_dir else None
    raw = out_path.read_bytes().decode("utf-8")
    file_issues = []
    if "\r\n" in raw:
        file_issues.append("CRLF line endings")
    rows = _rows(out_path)
    hdr = list(rows[0].keys()) if rows else []
    if hdr != L1.HEADER:
        file_issues.append(f"header mismatch: {hdr}")
    reqs = {}
    with open(s.dataset_dir / "marketing_requests.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            for k in ("outcome_value_usd", "incentive_cost_usd"):
                r[k] = r[k] or None
            reqs[r["case_id"]] = r
    ids = [r["case_id"] for r in rows]
    if set(ids) != set(reqs) or len(ids) != len(set(ids)):
        file_issues.append(f"case coverage: {len(set(ids) & set(reqs))}/{len(reqs)} present, {len(ids) - len(set(ids))} duplicates")
    matrix = {}
    mpath = s.dataset_dir / "evaluation_matrix.csv"
    if mpath.exists():
        with open(mpath, encoding="utf-8", newline="") as f:
            matrix = {r["case_id"]: r for r in csv.DictReader(f)}
    ev = L1.Evidence(s.dataset_dir)
    traces = trace_checks(run_dir, ids)
    results = []
    for row in rows:
        cid = row["case_id"]
        if cid not in reqs:
            continue
        c = L1.Case(cid)
        try:
            L1.check_case(row, reqs[cid], ev, matrix.get(cid), c)
        except Exception as e:  # noqa: BLE001
            c.fail.append(f"checker error: {e!r}")
        ctx = CaseContext.build(store, cid, s.cfg)
        det = plan_row(ctx)
        agree = _alloc_key(det["allocations_json"]) == _alloc_key(row["allocations_json"])
        t = traces.get(cid, {})
        notes = list(c.fail) + list(c.review)
        if not agree:
            notes.append("allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint)")
        notes += t.get("notes", [])
        verdict = c.verdict
        if verdict == "PASS" and (t.get("notes")):
            verdict = "REVIEW"
        allocs = json.loads(row["allocations_json"])
        summary = ", ".join(f"{x['ad_variant_id']}/{x['scope']['scope_id']} ${x['allocation_usd']}" for x in allocs) or "none"
        results.append({"case_id": cid, "verdict": verdict, "alloc": summary, "unallocated": row["unallocated_budget_usd"],
                        "agrees": agree, "notes": notes, "status": t.get("status", "")})
    samples = score_samples(s, store)
    tally = Counter(r["verdict"] for r in results)
    rev = Counter()
    for r in results:
        for n in r["notes"]:
            rev[n.split(":")[0] if "free-text" not in n else "free-text rule needs semantic check"] += 1
    L = ["# Evaluation", "",
         f"Generated {datetime.now(timezone.utc).isoformat(timespec='seconds')} for `{out_path.name}`"
         + (f" (run `{run_dir.name}`)" if run_dir else "") + ".", "",
         "## How cases are judged", "",
         "Each scored case gets one verdict from deterministic checks that recompute everything from the read-only kickoff data at the case's `as_of`:",
         "",
         "- the JSON contract and the budget identity;",
         "- scope membership and eligibility;",
         "- that funded lines are settled, have more than zero outcomes and meet the secondary limit;",
         "- shared scope caps, ad limits and indivisible blocks;",
         "- recomputed metrics and exact secondary names;",
         "- that comparison IDs are visible by the cutoff and that test arithmetic is right;",
         "- that evidence IDs exist and date on or before `as_of`.",
         "",
         "Verdicts:",
         "",
         "- **FAIL**: a hard rule is broken.",
         "- **REVIEW**: hard rules pass, but a free-text instruction, a non-random or multi-change comparison, an agent fallback or a departure from the deterministic plan needs a semantic read.",
         "- **PASS**: nothing to flag.",
         "",
         "## Summary", "",
         f"- File checks: {'OK' if not file_issues else '; '.join(file_issues)}",
         f"- Verdicts: {dict(tally)}",
         f"- Public samples (deterministic core vs `sample_output.csv`): allocations {samples['allocation_exact']}/{samples['cases']} exact, "
         f"metrics {samples['metrics_exact']}/{samples['metrics']} exact" + (f"; misses {samples['misses']}" if samples["misses"] else ""),
         f"- Rows that agree with the deterministic plan: {sum(r['agrees'] for r in results)}/{len(results)}", "",
         "Most common review reasons:", ""]
    L += [f"- {v} × {k}" for k, v in rev.most_common(12)]
    L += ["", "## Per-case verdicts", "", "| case_id | verdict | allocations | unallocated | notes |", "|---|---|---|---|---|"]
    for r in results:
        note = "; ".join(r["notes"])[:400].replace("|", "/") or "—"
        L.append(f"| {r['case_id']} | {r['verdict']} | {r['alloc']} | {r['unallocated']} | {note} |")
    Path(a.report).write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
    write_usage(run_dir, Path(a.usage))
    print(f"verdicts {dict(tally)}; samples {samples['allocation_exact']}/{samples['cases']}; wrote {a.report} and {a.usage}")
    return 1 if tally.get("FAIL") or file_issues else 0


if __name__ == "__main__":
    sys.exit(main())
