"""Classify ad_limits.reason text and extract the terms it carries."""
from __future__ import annotations

import re

# content requirements on what the creative must / must not show (gate on creative verdicts)
CREATIVE_REQ = re.compile(
    r"\bonly\b|\bmust\b|requires?\b|do not ship|cannot (?:fill|substitute)|not approved|outside the placement|excluded|"
    r"cleared for|approved presentation|safely show|use a single|crop|top \d+%|names the other market|"
    r"is the version cleared|needs the|keep its|show the|showing", re.I)
GENERIC = re.compile(
    r"^(Placement approval for this variant and segment|Current signed spend clearance for this placement|"
    r"Current approved ceiling for this delivery line|Next allocation window after the current booking closes|"
    r"Earlier provisional allocation limit|Approved local backup capacity|Provisional clearance before the placement review|"
    r"Revised placement clearance after the next inventory check|Signed placement clearance for the current rollout|"
    r"Signed Northeast rollout clearance[^.]*)\.?$", re.I)


def classify(reason: str, max_spend: float | None) -> str:
    r = reason or ""
    if max_spend == 0:
        return "blocked_zero"
    if re.search(r"indivisible|no partial placement", r, re.I):
        return "indivisible_block"
    if re.search(r"Contribution is \$", r):
        return "contribution_terms"
    if GENERIC.match(r.strip()):
        return "plain_cap"
    if re.search(r"supersede|earlier provisional|preliminary|not approved for the current|too late to use", r, re.I):
        return "superseded_or_unapproved"
    if re.search(r"per arm|for each arm|setup", r, re.I) and re.search(r"\$\d", r):
        return "test_quote"
    if re.search(r"supports? only \$|can support \$|stock supports|backup capacity|cleared up to \$|operations approval for", r, re.I):
        return "capacity_cap"
    if CREATIVE_REQ.search(r):
        return "creative_requirement"
    if re.search(r"stock|capacity", r, re.I):
        return "capacity_cap"
    return "plain_cap"


def contribution(reason: str) -> float | None:
    m = re.search(r"Contribution is \$(\d+(?:\.\d+)?) per qualifying", reason or "")
    return float(m.group(1)) if m else None


def block_price(reason: str) -> float | None:
    m = re.search(r"indivisible booking[^$]*\$(\d+(?:\.\d+)?) total", reason or "", re.I)
    return float(m.group(1)) if m else None
