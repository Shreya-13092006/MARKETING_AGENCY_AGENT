"""Free-text rules -> typed CaseParams.

The regex extractor covers the templated phrasings found in all 537 request texts. Every field it
sets carries the exact quote that produced it (`quotes`). The LLM agent may correct fields through
`set_constraints`, but only with a quote that appears in the text (validated in tools)."""
from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

WORDNUM = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
           "nine": 9, "ten": 10}
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}


class FixedOption(BaseModel):
    name: str
    lines: list[dict]                    # [{ad_id, region, spend_usd, outcomes}]
    secondary_events: dict[str, list[int]]  # region -> [numerator(uninstalls), denominator(installs)]


class TestQuote(BaseModel):
    per_arm_usd: float
    setup_fee_usd: float = 0.0
    arms: int = 2
    source: str = "question"             # question | ad_limit:<id>
    min_recipients_per_arm: int | None = None
    slot_date: str | None = None


class WorstCase(BaseModel):
    misroutes: int
    unresolved: int
    denominator: int
    adjudicated: int


class CaseParams(BaseModel):
    template: str = "B00"
    require_at_least_n: int | None = None
    block_mode: Literal["none", "at_most_one_block"] = "none"
    reservation_net_value: bool = False          # full-budget alternatives with signed contribution terms
    signed_terms: dict[str, float] = Field(default_factory=dict)   # ad_id -> value per qualifying unit
    signed_terms_effective_on: str | None = None
    terms_already_net: bool = False
    shared_cap_ads: list[str] = Field(default_factory=list)
    shared_caps: list[tuple[str, float]] = Field(default_factory=list)   # (effective_on, usd)
    test_awaiting_question: str | None = None
    test_quote: TestQuote | None = None
    test_report_by: str | None = None
    test_slot_market: str | None = None
    audit_floor: bool = False
    require_zero_base_events: bool = False       # case_429: "Require zero live-mode misroutes"
    worst_case: WorstCase | None = None
    worst_case_variant_language: str | None = None
    fixed_options: list[FixedOption] = Field(default_factory=list)
    per_market_secondary_cap: float | None = None
    account_notes: list[str] = Field(default_factory=list)
    followup_only_if_zero_ad: str | None = None
    placement_requirement: str | None = None
    reference_deliveries: list[str] = Field(default_factory=list)
    referenced_ads: list[str] = Field(default_factory=list)
    settled_historical_rate: bool = False
    wants_creative_change: bool = False
    wants_timestamp: bool = False
    wants_followup_test: bool = False
    wants_peer_idea: bool = False
    wants_breakdown: bool = False
    wants_claim_check: bool = False
    wants_benchmark_check: bool = False
    wants_funnel_explanation: bool = False
    crop_allowed: bool = False
    production_locked: bool = False
    named_market: str | None = None
    quotes: dict[str, str] = Field(default_factory=dict)


def _m(pat, text, flags=re.I):
    return re.search(pat, text, flags)


def classify_template(q: str) -> str:
    rules = [
        ("T11", r"one more \$\d+ block"),
        ("T06", r"shared cap covers"),
        ("T07", r"split \$\d+ across the two approved markets"),
        ("T14", r"to set an engagement target"),
        ("T13", r"the final result disagree"),
        ("T15", r"Review the A/B report"),
        ("T05", r"Placement approval requires"),
        ("T04", r"revise the next creative after a disappointing launch"),
        ("T09", r"performance deck credits one creative"),
        ("T03", r"credits a single creative edit"),
        ("T02", r"past campaign report looks stronger"),
        ("T10", r"additional spend can we actually use"),
        ("T12", r"commit the last \$\d+ today"),
        ("T08", r"Which creative earns the next"),
        ("T01", r"Explain which breakdown matters"),
    ]
    for t, p in rules:
        if re.search(p, q, re.I):
            return t
    return "B00"


def _date_from_words(text: str, as_of: str) -> str | None:
    m = _m(r"\bby (January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2})\b", text)
    if not m:
        m2 = _m(r"\bby (\d{4}-\d\d-\d\d)\b", text)
        return m2.group(1) if m2 else None
    y = int(as_of[:4]); mo = MONTHS[m.group(1).lower()]; d = int(m.group(2))
    cand = date(y, mo, d)
    if cand.isoformat() < as_of:
        cand = date(y + 1, mo, d)
    return cand.isoformat()


def parse_quote_text(text: str, source: str) -> TestQuote | None:
    per = (_m(r"\$(\d+(?:\.\d+)?) of media (?:per|for each) arm", text) or _m(r"\$(\d+(?:\.\d+)?)[- ]per[- ]arm", text)
           or _m(r"media floor is \$(\d+(?:\.\d+)?) for each arm", text) or _m(r"Media is \$(\d+(?:\.\d+)?) per arm", text)
           or _m(r"\$(\d+(?:\.\d+)?) for each arm", text))
    if not per:
        return None
    fee = _m(r"one-time \$(\d+(?:\.\d+)?) setup fee", text) or _m(r"setup is \$(\d+(?:\.\d+)?) once", text) \
        or _m(r"\$(\d+(?:\.\d+)?) (?:one-time )?setup", text)
    rec = _m(r"(\d+) (?:distinct |unique )?eligible (?:recipients|people) per arm", text) or \
        _m(r"book (\d+) distinct eligible recipients", text) or _m(r"takes (\d+) unique eligible people per arm", text)
    slot = _m(r"test slot is (January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2})", text)
    return TestQuote(per_arm_usd=float(per.group(1)), setup_fee_usd=float(fee.group(1)) if fee else 0.0, source=source,
                     min_recipients_per_arm=int(rec.group(1)) if rec else None,
                     slot_date=f"{slot.group(1)} {slot.group(2)}" if slot else None)


def regex_extract(req: dict) -> CaseParams:
    q = req["question"] or ""
    p = CaseParams(template=classify_template(q))
    Q = p.quotes

    def take(field, m, value=None):
        if m:
            setattr(p, field, value if value is not None else True)
            Q[field] = m.group(0)
        return m

    if m := _m(r"Require at least (\d+) confirmed outcomes[^.]*\.", q):
        take("require_at_least_n", m, int(m.group(1)))
    if m := _m(r"Book at most one complete block[^.]*\.", q):
        take("block_mode", m, "at_most_one_block")
    if m := _m(r"The reservations are full-budget alternatives\.[^.]*\.", q):
        take("reservation_net_value", m)
    if m := _m(r"signed contribution terms published and effective on (\d{4}-\d\d-\d\d) are ([^.]*?)\.", q):
        terms = {}
        for val, ad in re.findall(r"\$(\d+(?:\.\d+)?) (?:per qualifying \w+ )?for (ad_\d+)", m.group(2)):
            terms[ad] = float(val)
        if terms:
            p.signed_terms, p.signed_terms_effective_on = terms, m.group(1)
            Q["signed_terms"] = m.group(0)
    take("terms_already_net", _m(r"These amounts already reflect returns[^.]*\.", q))
    if m := _m(r"The shared cap covers ((?:ad_\d+(?:,? and |, )?)+) together\.", q):
        p.shared_cap_ads = re.findall(r"ad_\d+", m.group(1)); Q["shared_cap_ads"] = m.group(0)
        caps = re.findall(r"shared cap published and effective on (\d{4}-\d\d-\d\d) (?:was|is) \$(\d+(?:\.\d+)?)", q)
        p.shared_caps = [(d, float(v)) for d, v in caps]
        Q["shared_caps"] = "; ".join(f"{d}: ${v}" for d, v in caps)
    if m := _m(r"The draft creative question is ‘(.+?)’\s*The test is awaiting approval\.", q):
        take("test_awaiting_question", m, m.group(1))
    if tq := parse_quote_text(q, "question"):
        p.test_quote = tq; Q["test_quote"] = "question text"
    if d := _date_from_words(q, req["as_of"]):
        p.test_report_by = d; Q["test_report_by"] = d
    if m := _m(r"Assess a separate test slot in ([^.]+?) using the balance", q):
        take("test_slot_market", m, m.group(1))
    if req.get("secondary_operator") == ">=":
        p.audit_floor = True; Q["audit_floor"] = f"{req['secondary_metric']} >= {req['secondary_limit_pct']}"
    take("require_zero_base_events", _m(r"Require zero [\w -]+ in the separate[^.]*\.", q))
    if m := _m(r"(\d+)-checkout cohort: (\d+) have been adjudicated and (\w+) are unresolved", q):
        k = _m(r"records (\d+) misroutes? among the (\d+) adjudicated", q)
        den = _m(r"denominator stays (\d+)", q)
        if k:
            unres = m.group(3).lower()
            p.worst_case = WorstCase(misroutes=int(k.group(1)), unresolved=WORDNUM.get(unres, int(unres) if unres.isdigit() else 0),
                                     denominator=int(den.group(1)) if den else int(m.group(1)), adjudicated=int(m.group(2)))
            Q["worst_case"] = m.group(0) + " … " + k.group(0)
            lang = _m(r"Require the (\w+) variant’s worst-case rate", q)
            p.worst_case_variant_language = lang.group(1) if lang else None
    if "fixed booking options" in q:
        p.fixed_options = _parse_fixed_options(q); Q["fixed_options"] = "signed media plan options"
        if m := _m(r"(\d+(?:\.\d+)?)% [\w ]+ cap in every funded market", q):
            take("per_market_secondary_cap", m, float(m.group(1)))
    for m in re.finditer(r"Account note: ([^.]*\.)", q):
        p.account_notes.append(m.group(1)); Q.setdefault("account_notes", m.group(0))
    if m := _m(r"follow-up creative test for (ad_\d+) only if the current cohort has a settled count of zero", q):
        take("followup_only_if_zero_ad", m, m.group(1))
    if m := _m(r"Placement approval requires the shipped creative to use ([^.]+)\.", q):
        take("placement_requirement", m, m.group(1))
    p.reference_deliveries = re.findall(r"delivery_\d+", q)
    p.referenced_ads = sorted(set(re.findall(r"\bad_\d+\b", q)), key=lambda a: int(a[3:]))
    take("settled_historical_rate", _m(r"settled historical secondary rate", q))
    take("wants_timestamp", _m(r"timestamp|playback window|portion (?:viewers saw|that actually ran)|what played", q))
    take("wants_creative_change", _m(r"creative edit|next edit|revise|keep visible|go live|opening|what visual element|"
                                     r"should remain in the artwork|single creative edit|propose one change|crop", q))
    take("wants_followup_test", _m(r"\bA/B\b|\btest\b|comparison|experiment", q))
    take("wants_peer_idea", _m(r"idea from the peer creative", q))
    take("wants_breakdown", _m(r"which breakdown matters", q))
    take("wants_claim_check", _m(r"credits (?:a single|one) creative|What can we claim|what can the team credit|credit the new", q))
    take("wants_benchmark_check", _m(r"usable benchmark|engagement target|reference extract", q))
    take("wants_funnel_explanation", _m(r"final result disagree", q))
    take("crop_allowed", _m(r"can ship a signed placement crop", q))
    take("production_locked", _m(r"production is locked", q))
    if m := _m(r"\bin (Northeast|Colorado|Mumbai|Twin Cities|Atlanta|California|New York|Greater London|US Eastern|Seattle|"
               r"Los Angeles|Hyderabad|Dallas–Fort Worth|Texas|Panchvati) (?:before|placement|budget)", q):
        p.named_market = m.group(1)
    return p


def _parse_fixed_options(q: str) -> list[FixedOption]:
    opts = []
    for m in re.finditer(r"(?P<name>[A-Z][\w-]* (?:video|text)): spend \$(?P<spend>\d+) on (?P<ad>ad_\d+) in (?P<region>[\w ]+?) "
                         r"for (?P<orders>\d+) qualifying orders from (?P<inst>\d+) installs with (?P<un>\d+) expected uninstall", q):
        opts.append(FixedOption(name=m["name"], lines=[{"ad_id": m["ad"], "region": m["region"], "spend_usd": float(m["spend"]),
                                                       "outcomes": int(m["orders"])}],
                                secondary_events={m["region"]: [int(m["un"]), int(m["inst"])]}))
    b = _m(r"(?P<name>Two-market bundle): spend \$(?P<s1>\d+) on (?P<r1>\w+) (?P<a1>ad_\d+) for (?P<o1>\d+) qualifying orders and "
           r"\$(?P<s2>\d+) on (?P<r2>\w+) (?P<a2>ad_\d+) for (?P<o2>\d+)", q)
    bp = _m(r"bundle projects (\d+) uninstalls? from (\d+) (\w+) installs and (\d+) from (\d+) (\w+) installs", q)
    if b and bp:
        opts.append(FixedOption(name=b["name"], lines=[
            {"ad_id": b["a1"], "region": b["r1"], "spend_usd": float(b["s1"]), "outcomes": int(b["o1"])},
            {"ad_id": b["a2"], "region": b["r2"], "spend_usd": float(b["s2"]), "outcomes": int(b["o2"])}],
            secondary_events={bp.group(3): [int(bp.group(1)), int(bp.group(2))], bp.group(6): [int(bp.group(4)), int(bp.group(5))]}))
    return opts
