"""Rebuild only creative guardrail rationale from a saved run's traces and output."""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE_DIR))

from marketing_agent.agent.case_context import creative_requirement, creative_rationale_for_candidate


UNKNOWN_RE = re.compile(
    r"held:\s*insufficient evidence that (.*?)\s+\(ad\s+(ad_\d+)\)\.", re.IGNORECASE
)
FAIL_START_RE = re.compile(
    r"Held:\s*(ad_\d+)\s+fails the creative rule because\s*", re.IGNORECASE
)
CASE_UNKNOWN_START_RE = re.compile(
    r"held:\s*insufficient evidence;\s*no ad could be confirmed to meet\s*", re.IGNORECASE
)
GUARDRAIL_START_RE = re.compile(
    r"(?i)(?:Held:\s*ad_\d+\s+fails the creative rule because|"
    r"held:\s*insufficient evidence(?:;\s*no ad could be confirmed to meet| that))"
)


def _notes_and_spans(rationale: str) -> tuple[list[str], list[tuple[int, int]]]:
    unknown = [(m.group(2), re.sub(r"\s+", " ", m.group(1)).strip()) for m in UNKNOWN_RE.finditer(rationale)]
    spans = [(m.start(), m.end()) for m in UNKNOWN_RE.finditer(rationale)]

    # The old case-level note repeats the full raw rule for each unique unknown rule.
    old_rules = sorted({rule.rstrip(" .") for _, rule in unknown})
    for rule in old_rules:
        text = f"held: insufficient evidence; no ad could be confirmed to meet {rule}."
        start = 0
        while True:
            pos = rationale.find(text, start)
            if pos < 0:
                break
            spans.append((pos, pos + len(text)))
            start = pos + len(text)

    fail_matches = list(FAIL_START_RE.finditer(rationale))
    markers = sorted({m.start() for m in fail_matches}
                     | {m.start() for m in UNKNOWN_RE.finditer(rationale)}
                     | {m.start() for m in CASE_UNKNOWN_START_RE.finditer(rationale)})
    failures = []
    for match in fail_matches:
        end = next((pos for pos in markers if pos > match.start()), len(rationale))
        reason = rationale[match.end():end].strip()
        failures.append((match.group(1), reason))
        spans.append((match.start(), end))

    fresh = [creative_rationale_for_candidate(ad, "fail", "", {"reason": reason})
             for ad, reason in sorted(failures, key=lambda item: int(item[0].split("_")[-1]))]
    if unknown:
        ads = sorted({ad for ad, _ in unknown}, key=lambda ad: int(ad.split("_")[-1]))
        requirements = sorted({creative_requirement(rule) for _, rule in unknown})
        requirement = " and ".join(requirements)
        fresh.append(f"Held: {', '.join(ads)} (insufficient evidence the served footage meets {requirement}).")
    return fresh, spans


def _strip_spans(text: str, spans: list[tuple[int, int]]) -> str:
    for start, end in sorted(set(spans), reverse=True):
        text = text[:start] + text[end:]
    return re.sub(r"\s{2,}", " ", text).strip()


def _saved_rationale(trace_path: Path) -> str | None:
    selected = None
    for line in trace_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if event.get("kind") != "tool" or event.get("name") != "submit_plan" or not event.get("ok"):
            continue
        if not event.get("data", {}).get("accepted", True):
            continue
        rationale = event.get("args", {}).get("rationale")
        if isinstance(rationale, str):
            selected = rationale
    return selected


def rebuild(source: Path, trace_dir: Path, destination: Path) -> list[dict[str, str]]:
    with source.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fieldnames = reader.fieldnames
        if not fieldnames or "case_id" not in fieldnames or "rationale" not in fieldnames:
            raise ValueError("source CSV must contain case_id and rationale columns")
        rows = list(reader)
    if len(rows) != 500:
        raise ValueError(f"expected 500 source rows, found {len(rows)}")

    rebuilt = []
    for row in rows:
        cid = row["case_id"]
        original = row["rationale"]
        new_notes, spans = _notes_and_spans(original)
        trace_path = trace_dir / f"{cid}.jsonl"
        if not trace_path.is_file():
            raise FileNotFoundError(f"missing saved trace for {cid}: {trace_path}")
        base = _saved_rationale(trace_path)
        if base is None:
            base = _strip_spans(original, spans)
        row["rationale"] = (base + " " + " ".join(new_notes)).strip()
        rebuilt.append(row)

    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_suffix(destination.suffix + ".tmp")
    with temp.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rebuilt)
    temp.replace(destination)

    with destination.open("r", encoding="utf-8-sig", newline="") as fh:
        after = list(csv.DictReader(fh))
    stable_fields = [name for name in fieldnames if name != "rationale"]
    if len(after) != len(rows) or any(
        any(before[name] != current[name] for name in stable_fields)
        for before, current in zip(rows, after)
    ):
        destination.unlink(missing_ok=True)
        raise AssertionError("non-rationale output columns changed; removed rebuilt file")

    by_case = {row["case_id"]: row for row in after}
    for cid in ("case_192", "case_246", "case_86"):
        print(f"{cid}: {by_case[cid]['rationale']}")
    print(f"Rebuilt {len(after)} rows; all non-rationale columns match {source}.")
    print(f"wrote {destination}")
    return after


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path, default=Path("code/runs/full500"))
    parser.add_argument("--output", type=Path, default=Path("code/runs/full500-reword/output.csv"))
    args = parser.parse_args()
    rebuild(args.run_dir / "output.csv", args.run_dir / "traces", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
