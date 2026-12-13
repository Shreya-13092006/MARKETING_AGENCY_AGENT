"""Read-only audit of stored creative evidence; makes no model calls and does not export verdicts."""
from __future__ import annotations

import json
from pathlib import Path
import sys

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from marketing_agent.agent.case_context import CaseContext
from marketing_agent.agent.rules_only_planner import plan_row
from marketing_agent.data_access.case_store import Store
from marketing_agent.creative.creative_facts import CreativeFacts
from marketing_agent.creative.judge import CreativeJudge, slim_facts
from marketing_agent.creative.media_check import rule_core
from marketing_agent.creative.service import apply_creative_verdicts, is_label_rule, played_window

ROOT = Path(__file__).resolve().parents[2]
CASES = (61, 75, 101, 192, 246, 435, 536, 71, 126, 216, 268, 376)
RUN = ROOT / "code" / "runs" / "creative-20261213T055137Z" / "verdicts.json"


def main() -> None:
    cfg = yaml.safe_load((ROOT / "code" / "config.yaml").read_text(encoding="utf-8"))
    store = Store(ROOT / "dataset")
    facts = CreativeFacts(ROOT / "dataset", ROOT / "code" / "creative_cache",
                          ROOT / "code" / "marketing_agent" / "prompts")
    run_verdicts = json.loads(RUN.read_text(encoding="utf-8"))["verdicts"]
    report = []
    for n in CASES:
        case_id = f"case_{n}"
        ctx = CaseContext.build(store, case_id, cfg)
        for c in ctx.cands:
            if not c.creative_rule or c.m.outcome_status != "confirmed":
                continue
            label = is_label_rule(ctx, c)
            rule = (f"Placement approval requires the shipped creative to use {ctx.params.placement_requirement}"
                    if label else rule_core(c.creative_rule))
            segments = []
            for delivery_id in c.m.delivery_ids:
                for seg in store.segments(delivery_id, ctx.req["as_of"]):
                    segments.append({"delivery_id": delivery_id, "start_ms": seg["segment_start_ms"],
                                     "end_ms": seg["segment_end_ms"]})
            window = played_window(ctx, *c.key)
            played_ms = window[1] if window else None
            key = f"{c.m.ad_id}|{c.m.scope_id}"
            saved = run_verdicts.get(case_id, {}).get(key, {})
            method = saved.get("method", "")
            media = []
            if not method.startswith("code") and method not in ("missing_facts", "no_model"):
                for rel in store.media_paths(c.m.ad_id):
                    # Reconstruct the legacy file-cache/end-cutoff facts sent to the saved judge run.
                    f = facts.get(rel)
                    if f:
                        media.append({"media_path": rel, "fact_error": f.get("error"),
                                      "judge_facts": None if f.get("error") else slim_facts([f], played_ms)[0]})
                    else:
                        media.append({"media_path": rel, "judge_facts": None})
            report.append({"case_id": case_id, "ad_id": c.m.ad_id, "scope_id": c.m.scope_id,
                           "rule": rule, "ad_limit_id": (c.limit.limit_id if not label and c.limit and c.limit.limit_id else None),
                           "served_segments": segments, "served_window_ms": window,
                           "legacy_played_length_ms_sent": played_ms,
                           "judge_method": method, "media_descriptions_sent": media, "verdict": saved.get("verdict"),
                           "judge_reason": saved.get("reason"), "judge_evidence": saved.get("requirements")})
    ctx = CaseContext.build(store, "case_246", cfg)
    apply_creative_verdicts(ctx, facts, CreativeJudge(ROOT / "code" / "creative_cache",
                            ROOT / "code" / "marketing_agent" / "prompts", cfg),
                            client=None, facts_model=cfg["models"]["creative"],
                            judge_model=cfg["models"]["creative"], prefer_export=True)
    row = plan_row(ctx)
    rationale = row.get("rationale", "")
    for note in ctx.creative_rationale_notes():
        if note not in rationale:
            rationale = f"{rationale} {note}".strip()
    row["rationale"] = rationale
    print(json.dumps({"evidence": report, "case_246_rules_only_row": row}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
