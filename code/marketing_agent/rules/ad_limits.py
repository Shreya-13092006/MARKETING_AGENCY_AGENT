"""ad_limits in two steps (ARCHITECTURE_PLAN §3.4, Step 3 revised Dec 13).

1. `limit_timing(rows, as_of)`: dates only. For one (scope, ad) pair, every row gets one status:
   - selected: the latest row reported AND effective on or before as_of;
   - older_visible: visible and effective, but superseded by the selected row;
   - reported_later: reported after as_of, so invisible;
   - effective_later: reported in time, but not effective until after as_of.
2. `classify_content(reason, max_spend)`: text, applied to the selected row only. First match wins, in this order:
   zero -> block -> contribution -> test quote -> creative -> plain.
"""
from __future__ import annotations

import re

TIMING = ("selected", "older_visible", "reported_later", "effective_later")
CONTENT = ("blocked_zero", "indivisible_block", "contribution_terms", "test_quote", "creative_requirement", "plain_cap")

BLOCK = re.compile(r"indivisible|no partial placement", re.I)
CONTRIBUTION = re.compile(r"Contribution is \$\d")
TEST_QUOTE = re.compile(r"per arm|for each arm|setup (?:is|fee)|test slot", re.I)
# A creative rule names what the served creative must show or fit, so it needs a content noun...
CREATIVE_NOUN = re.compile(
    r"\b(creative|artwork|image|still|photo|render|video|footage|frame|cut|card|gallery|caption|copy|headline|CTA|"
    r"Learn More|Book Now|Shop Now|Request a demo|crop|cropped|presentation|display|show(?:s|ing)?|shown|visible|"
    r"visibly|hero|pack shot|side profile|wording|language|storefront|address|logo|swoosh|SKU|colorway|cup|drink|screen|"
    r"legible|label(?:ed)?|wrapper|sequence|version|shot|see)\b", re.I)
# ...and a requirement or restriction on it.
CREATIVE_RULE = re.compile(
    r"\b(only|must|requires?|required|needs?|cannot|can safely|do not ship|not satisfy|does not satisfy|outside the placement|"
    r"excluded|is the only|cleared for|approved presentation|use (?:a|the)|keep (?:the|its|both)|start on|introduce|"
    r"exactly one|top \d+%|only if|not approved|cleared under|insufficient)\b", re.I)
# Money-only sentences that also say "only" (stock, capacity and clearance amounts) are never creative rules.
CAPACITY = re.compile(r"(?:stock|capacity|inventory|clearance|supports?)[^.]*\$\d|\$\d[^.]*(?:of additional spend|clearance)", re.I)


def _num(limit_id: str) -> int:
    m = re.search(r"(\d+)$", limit_id or "")
    return int(m.group(1)) if m else 0


def limit_timing(rows: list[dict], as_of: str, policy: str = "reported_and_effective") -> dict[str, str]:
    """limit_id -> timing status for the rows of one (scope, ad) pair."""
    def usable(r):
        return r["reported_on"] <= as_of and (policy != "reported_and_effective" or r["effective_on"] <= as_of)
    ok = [r for r in rows if usable(r)]
    sel = max(ok, key=lambda r: (r["reported_on"], r["effective_on"], _num(r["limit_id"]))) if ok else None
    out = {}
    for r in rows:
        if sel is not None and r["limit_id"] == sel["limit_id"]:
            out[r["limit_id"]] = "selected"
        elif r["reported_on"] > as_of:
            out[r["limit_id"]] = "reported_later"
        elif not usable(r):
            out[r["limit_id"]] = "effective_later"
        else:
            out[r["limit_id"]] = "older_visible"
    return out


def is_creative_rule(reason: str) -> bool:
    for sentence in re.split(r"(?<=[.!?])\s+", reason or ""):
        if CAPACITY.search(sentence):
            continue
        if CREATIVE_NOUN.search(sentence) and CREATIVE_RULE.search(sentence):
            return True
    return False


def classify_content(reason: str, max_spend: float | None) -> str:
    r = reason or ""
    if max_spend == 0:
        return "blocked_zero"
    if BLOCK.search(r):
        return "indivisible_block"
    if CONTRIBUTION.search(r):
        return "contribution_terms"
    if TEST_QUOTE.search(r) and re.search(r"\$\d", r):
        return "test_quote"
    if is_creative_rule(r):
        return "creative_requirement"
    return "plain_cap"


def contribution(reason: str) -> float | None:
    m = re.search(r"Contribution is \$(\d+(?:\.\d+)?) per qualifying", reason or "")
    return float(m.group(1)) if m else None


def block_price(reason: str) -> float | None:
    m = re.search(r"indivisible booking[^$]*\$(\d+(?:\.\d+)?) total", reason or "", re.I)
    return float(m.group(1)) if m else None
