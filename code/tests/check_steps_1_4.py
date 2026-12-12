"""ARCHITECTURE_PLAN §9 build steps 1-4: run each step's check and print PASS/FAIL per item.

Run from the repository root: python code/tests/check_steps_1_4.py   (offline, read-only, no API calls)
Gate reason-code unit tests (Step 4, last item) live in test_gate_reasons.py (pytest).
--list-creative prints every selected creative row for the Step 3 eyeball check.
"""
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from marketing_agent.agent.case_context import CaseContext  # noqa: E402
from marketing_agent.data_access.case_store import Store  # noqa: E402
from marketing_agent.rules import ad_limits as AL  # noqa: E402
from marketing_agent.rules.case_params import regex_extract  # noqa: E402
from marketing_agent.rules.eligibility_gate import build_candidates  # noqa: E402
from marketing_agent.rules.metrics import case_pairs  # noqa: E402
from marketing_agent.settings import load_settings  # noqa: E402

RESULTS = []


def check(step, name, ok, detail=""):
    RESULTS.append((step, name, bool(ok)))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))


def main() -> int:
    s = load_settings()
    cfg = s.cfg
    st = Store(s.dataset_dir)
    ctx = {cid: CaseContext.build(st, cid, cfg) for cid in st.requests}
    cand = lambda cid, ad, sc: ctx[cid].cand(ad, sc)  # noqa: E731

    # ------------------------------------------------------------------ Step 1
    print("Step 1. Loader with as_of visibility (R3)")
    c01 = ctx["case_01"]
    r05 = st.secondary_by_id["secondary-report_05"]
    used = {rid for c in c01.cands for rid in c.m.sec_report_ids}
    check(1, "case_01: secondary-report_05 invisible",
          "secondary-report_05" not in used and r05["reported_on"] > c01.req["as_of"],
          f"reported {r05['reported_on']} > as_of {c01.req['as_of']}")
    sea = [c for c in c01.cands if c.m.region == "Seattle" and (st.ad(c.m.ad_id)["media_path"] or "") == ""]
    check(1, "case_01: Seattle text secondary pending", sea and all(c.sec_status == "pending" for c in sea),
          ", ".join(f"{c.m.ad_id}/{c.m.scope_id} {c.sec_status}" for c in sea))
    late = sum(1 for cid, r in st.requests.items() for d in st.case_deliveries(cid, r["as_of"]) if d["delivery_date"] > r["as_of"])
    check(1, "0 visible deliveries after as_of across 537 cases", late == 0 and len(st.requests) == 537,
          f"{len(st.requests)} cases, {late} late deliveries")
    og = Counter((r["delivery_id"], r["event"]) for rows in st.outcome_by_d.values() for r in rows)
    sg = Counter((r["delivery_id"], r["metric"]) for rows in st.secondary_by_d.values() for r in rows)
    o_multi = [k for k, n in og.items() if n > 1]
    s_multi = [k for k, n in sg.items() if n > 1]
    far = "9999-12-31"
    o_one = all(len(st.visible_outcomes([d], e, far)[0]) <= 1 for d, e in o_multi)
    s_one = all(len(st.visible_secondary([d], m, far)[0]) <= 1 for d, m in s_multi)
    check(1, "167 / 76 restated groups resolve to one row each",
          (len(o_multi), len(s_multi)) == (167, 76) and o_one and s_one, f"{len(o_multi)} / {len(s_multi)} groups")

    # ------------------------------------------------------------------ Step 2
    print("Step 2. Candidates and metrics")
    c = cand("case_01", "ad_13", "scope_110")
    check(2, "case_01 ad_13/scope_110: spend 72, outcomes 12, cpo 6.0, secondary 12.0",
          (c.m.spend_usd, c.m.outcomes, c.primary, c.sec_rate) == (72, 12, 6.0, 12.0),
          f"{c.m.spend_usd}, {c.m.outcomes}, {c.primary}, {c.sec_rate}")
    c = cand("case_12", "ad_51", "scope_46")
    check(2, "case_12 ad_51/scope_46: net value 436", c.primary == 436, f"{c.primary}")
    ref = list(csv.DictReader(open(s.dataset_dir / "sample_output.csv", encoding="utf-8", newline="")))
    n = val_ok = stat_ok = meets_ok = 0
    bad = []
    for r in ref:
        mine = {(m["ad_variant_id"], m["scope"]["scope_id"]): m for m in ctx[r["case_id"]].decision_metrics()}
        for m in json.loads(r["decision_metrics_json"]):
            n += 1
            x = mine.get((m["ad_variant_id"], m["scope"]["scope_id"]))
            if x is None:
                bad.append(f"{r['case_id']} {m['ad_variant_id']} missing"); continue
            same = lambda a, b: (a is None and b is None) or (a is not None and b is not None and abs(float(a) - float(b)) < 0.011)  # noqa: E731
            v = same(x["primary"]["value"], m["primary"]["value"]) and same(x["secondary"]["value"], m["secondary"]["value"])
            t = x["primary"]["status"] == m["primary"]["status"] and x["secondary"]["status"] == m["secondary"]["status"]
            val_ok += v; stat_ok += t; meets_ok += x["secondary"]["meets_limit"] == m["secondary"]["meets_limit"]
            if not (v and t):
                bad.append(f"{r['case_id']} {m['ad_variant_id']}/{m['scope']['scope_id']}")
    check(2, "270/270 sample metric values and statuses", n == 270 and val_ok == n and stat_ok == n,
          f"values {val_ok}/{n}, statuses {stat_ok}/{n}" + (f"; first misses {bad[:3]}" if bad else ""))

    # ------------------------------------------------------------------ Step 3
    print("Step 3. Limits resolver + reason classifier (revised Dec 13: timing from dates, content on selected rows)")
    groups = defaultdict(list)
    for r in st.limits_rows:
        groups[(r["scope_id"], r["ad_id"])].append(r)
    timing, row_case = {}, {}
    for (sc, ad), rows in groups.items():
        cid = st.scopes[sc]["case_id"]
        timing.update(AL.limit_timing(rows, st.requests[cid]["as_of"], cfg["rules"]["ad_limit_policy"]))
        row_case.update({r["limit_id"]: cid for r in rows})
    tc = Counter(timing.values())
    by_id = {r["limit_id"]: r for r in st.limits_rows}
    selected = [by_id[i] for i, t in timing.items() if t == "selected"]
    late = [r["limit_id"] for r in selected if max(r["reported_on"], r["effective_on"]) > st.requests[row_case[r["limit_id"]]]["as_of"]]
    used = {c.limit.limit_id for cx in ctx.values() for c in cx.cands if c.limit is not None and c.limit.limit_id}
    check(3, "424 rows selected across the 537 cases; none reported or effective after as_of",
          len(selected) == 424 and not late and used <= set(r["limit_id"] for r in selected),
          f"{len(selected)} selected, {len(late)} late, {len(used)} used by case lines")
    check(3, "not selected: 184 older but visible, 184 not yet visible (116 reported later, 68 effective later)",
          (tc["older_visible"], tc["reported_later"] + tc["effective_later"], tc["reported_later"], tc["effective_later"]) == (184, 184, 116, 68),
          f"{tc['older_visible']} older, {tc['reported_later']} reported later, {tc['effective_later']} effective later")
    content = {r["limit_id"]: AL.classify_content(r["reason"], r["max_spend_usd"]) for r in selected}
    cc = Counter(content.values())
    cre = [i for i, v in content.items() if v == "creative_requirement"]
    cre_cases = {row_case[i] for i in cre}
    exact = (cc["blocked_zero"], cc["indivisible_block"], cc["contribution_terms"], cc["test_quote"]) == (21, 20, 20, 6)
    check(3, "content on selected rows: $0 21, block 20, contribution 20, test quote 6, creative about 86 (43 cases), rest plain",
          exact and abs(len(cre) - 86) <= 4 and abs(len(cre_cases) - 43) <= 2 and sum(cc.values()) == 424,
          ", ".join(f"{k} {cc[k]}" for k in AL.CONTENT) + f"; creative in {len(cre_cases)} cases")
    L = next(x.limit for x in ctx["case_01"].cands if x.limit and x.limit.limit_id == "ad-limit_01")
    check(3, "case_01 ad-limit_01 = $55", L.max_spend_usd == 55, f"${L.max_spend_usd} on {L.ad_id}/{L.scope_id}")
    if "--list-creative" in sys.argv:
        print("\n  Creative rows (selected, eyeball each: it must say what the served creative has to show or fit):")
        for i in sorted(cre, key=lambda i: (int(row_case[i].split("_")[1]), int(i.split("_")[1]))):
            r = by_id[i]
            print(f"  {row_case[i]:9} {i:13} {r['ad_id']:7} ${r['max_spend_usd']:<6g} {r['reason']}")
        print()

    # ------------------------------------------------------------------ Step 4
    print("Step 4. Gate (R1, R2, eligibility)")
    check(4, "270/270 meets_limit", meets_ok == 270, f"{meets_ok}/{n}")
    on_limit = ["case_38", "case_116", "case_179", "case_180", "case_218", "case_219", "case_243", "case_299", "case_322",
                "case_349", "case_361", "case_382", "case_389", "case_417", "case_461", "case_481", "case_497", "case_507",
                "case_521", "case_553", "case_562", "case_590"]
    hits, fails = 0, []
    for cid in on_limit:
        lim = ctx[cid].req["secondary_limit_pct"]
        rows = [c for c in ctx[cid].cands if c.sec_rate is not None and abs(c.sec_rate - lim) < 1e-9]
        hits += bool(rows)
        fails += [f"{cid} {c.m.ad_id}" for c in rows if c.meets_limit is not True]
    check(4, "all 22 on-limit cases pass (inclusive)", hits == 22 and not fails,
          f"{hits}/22 cases have a line exactly on the limit; {len(fails)} judged failing")
    c429 = ctx["case_429"]
    check(4, "case_429: no fundable line", not any(c.fundable for c in c429.cands) and not c429.allocation.lines,
          "; ".join(f"{c.m.ad_id}/{c.m.scope_id} {','.join(c.reasons)}" for c in c429.cands if c.m.eligible))
    zero = ["case_55", "case_109", "case_119", "case_124", "case_168", "case_172", "case_281", "case_482", "case_571", "case_578"]
    bad0, n0 = [], 0
    for cid in zero:
        cx = ctx[cid]
        zs = [c for c in cx.cands if c.m.outcomes == 0 and c.m.eligible]
        n0 += len(zs)
        funded = {(l.ad_id, l.scope_id) for l in cx.allocation.lines}
        bad0 += [f"{cid} {c.m.ad_id}/{c.m.scope_id}" for c in zs if c.fundable or c.key in funded or "ZERO_OUTCOMES" not in c.reasons]
    check(4, "the 10 zero-outcome cases fund nothing on those lines", n0 >= 10 and not bad0,
          f"{n0} eligible zero-outcome lines, all ZERO_OUTCOMES and unfunded" if not bad0 else f"bad: {bad0}")
    print("  (one unit test per reason code: python -m pytest code/tests/test_gate_reasons.py -q)")

    passed = sum(ok for *_, ok in RESULTS)
    print(f"\n{passed}/{len(RESULTS)} checks passed")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
