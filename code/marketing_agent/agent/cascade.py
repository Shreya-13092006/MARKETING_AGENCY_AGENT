"""Measured-doubt signals for the luna-to-terra cascade."""
from __future__ import annotations


def needs_escalation(state) -> str | None:
    """Use run_case info fields: rejections (validator rejects) and status."""
    rejections = int(state.get("rejections", 0) or 0)
    status = str(state.get("status", ""))
    if rejections >= 2:
        return "REVISED_TWICE"
    if status != "BUDGET" and ("fallback" in status.lower() or status in {"ERROR", "MAX_STEPS", "NO_SUBMIT"}):
        return "FELL_BACK"
    return None


def accepted_terra_row(terra_row, rules_row, validator_accepted: bool):
    """Only a validator-accepted terra plan can replace the deterministic rules row."""
    return terra_row if validator_accepted else rules_row
