"""CLI: python -m marketing_agent {run,extract-creatives,evaluate}  (or python code/main.py ...)."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from .agent.case_context import CaseContext, append_creative_rationale
from .agent.cost_meter import CostMeter
from .agent.cost_meter import LedgerWriteError
from .agent.rules_only_planner import plan_row
from .creative.creative_facts import CreativeFacts
from .creative.judge import CreativeJudge
from .creative.service import apply_creative_verdicts
from .data_access.case_store import Store
from .output.csv_writer import write_csv
from .output.submission_checks import check_plan
from .settings import CODE_DIR, REPO_DIR, load_settings


def _case_ids(store: Store, split: str, cases: list[str] | None, limit: int | None) -> list[str]:
    if cases:
        ids = cases
    else:
        ids = [c for c, r in store.requests.items() if split == "all" or r["split"] == split]
    return ids[:limit] if limit else ids


def _meter(s, run_dir: Path) -> CostMeter:
    """Caps and the lifetime ledger come from config.yaml (§6.5); per-call lines go to the run folder."""
    return CostMeter.from_config(s.cfg, run_dir.name, CODE_DIR, call_log=run_dir / "calls.jsonl")


def cmd_run(a):
    s = load_settings()
    store = Store(s.dataset_dir)
    run_id = a.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ("-rules" if a.rules_only else "-agent")
    run_dir = s.runs_dir / run_id
    (run_dir / "traces").mkdir(parents=True, exist_ok=True)
    ids = _case_ids(store, a.split, a.cases, a.limit)
    use_model = not a.rules_only
    if use_model and not os.environ.get("OPENAI_API_KEY"):
        print("OPENAI_API_KEY not set; running rules-only.", file=sys.stderr)
        use_model = False
    meter = _meter(s, run_dir)
    model = s.cfg["models"]["agent"]          # luna; terra only through the cascade (§6.4)
    facts = CreativeFacts(s.media_dir, s.creative_cache_dir, s.prompts_dir)
    judge = CreativeJudge(s.creative_cache_dir, s.prompts_dir, s.cfg)
    client = None
    if use_model:
        from .agent.model_client import ModelClient
        client = ModelClient(meter, s.cfg.get("reasoning_effort", "low"), s.cfg.get("max_output_tokens", 6000))
    if a.dry_run:
        est = {"cases": len(ids), "model": model if use_model else None,
               "approx_usd": round(len(ids) * 0.007, 2) if use_model else 0.0,
               "ledger_lifetime_usd": round(meter.lifetime_usd, 4), "caps": meter.summary()["caps"]}
        print(json.dumps(est)); return 0
    system_prompt = (s.prompts_dir / "agent_system.md").read_text(encoding="utf-8")
    creative_model = s.cfg["models"]["creative"]

    cascade_cfg = s.cfg.get("cascade", {})
    cascade_mode = cascade_cfg.get("mode", "cascade" if cascade_cfg.get("enabled") else "off")
    if not cascade_cfg.get("enabled"):
        cascade_mode = "off"
    cascade_counts = {"flagged_by_reason": {}, "terra_changed": 0, "terra_cost_usd": 0.0}
    cascade_lock = __import__("threading").Lock()

    def one(cid):
        ctx = CaseContext.build(store, cid, s.cfg)
        apply_creative_verdicts(ctx, facts, judge, client if (use_model and a.judge_creatives) else None, creative_model, creative_model,
                                prefer_export=True)
        if not use_model:
            row = plan_row(ctx); info = {"case_id": cid, "status": "rules_only"}
            _write_rules_trace(run_dir / "traces" / f"{cid}.jsonl", ctx, row)
        else:
            from .agent.agent_loop import run_case
            from .tools.registry import ToolRegistry
            reg = ToolRegistry(ctx, facts, judge, client if a.judge_creatives else None, creative_model)
            row, info = run_case(ctx, client, model, system_prompt, reg, run_dir / "traces" / f"{cid}.jsonl",
                                 s.cfg["loop"]["max_steps"])
            from .agent.cascade import needs_escalation
            reason = needs_escalation(info)
            if reason:
                info["cascade_reason"] = reason
                with cascade_lock:
                    cascade_counts["flagged_by_reason"][reason] = cascade_counts["flagged_by_reason"].get(reason, 0) + 1
                if cascade_mode == "cascade" and len(meter.cascade_cases) < meter.max_cascade_cases:
                    meter.start_cascade(cid)
                    terra_reg = ToolRegistry(CaseContext.build(store, cid, s.cfg), facts, judge,
                                             client if a.judge_creatives else None, creative_model)
                    before = meter.by_case.get(f"{cid}#cascade", 0.0)
                    try:
                        terra_row, terra_info = run_case(terra_reg.ctx, client, s.cfg["models"]["cascade"], system_prompt,
                            terra_reg, run_dir / "traces" / f"{cid}.terra.jsonl", s.cfg["loop"]["max_steps"],
                            cascade=True)
                    except Exception as exc:
                        terra_row, terra_info = None, {"status": "ERROR", "error": str(exc)}
                    after = meter.by_case.get(f"{cid}#cascade", 0.0)
                    cascade_counts["terra_cost_usd"] += after - before
                    from .agent.cascade import accepted_terra_row
                    rules_row = plan_row(terra_reg.ctx)
                    if terra_row is not None and not terra_info.get("error") and terra_info.get("validator_accepted"):
                        if terra_row["allocations_json"] != row["allocations_json"] or terra_row["unallocated_budget_usd"] != row["unallocated_budget_usd"]:
                            cascade_counts["terra_changed"] += 1
                        row = accepted_terra_row(terra_row, rules_row, True)
                    else:
                        row = accepted_terra_row(None, rules_row, False)
                    info["terra_status"] = terra_info.get("status")
        probs = check_plan(ctx, row)
        if probs:   # never write a row that breaks a hard rule: fall back to the deterministic plan
            info["check_problems"] = probs
            row = plan_row(ctx)
            info["status"] = info["status"] + "+fallback"
        row = append_creative_rationale(row, ctx.creative_rationale_notes(), ctx.creative_case_unknown_notes())
        info["usd"] = round(meter.by_case.get(cid, 0.0), 5)
        return row, info

    rows, infos = {}, []
    t0 = time.time()
    workers = 1 if not use_model else max(1, int(a.concurrency or s.cfg["loop"]["concurrency"]))
    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(one, cid): cid for cid in ids}
        for i, f in enumerate(as_completed(futs), 1):
            cid = futs[f]
            try:
                row, info = f.result()
            except LedgerWriteError:
                for pending in futs:
                    pending.cancel()
                raise
            except Exception as e:  # noqa: BLE001
                ctx = CaseContext.build(store, cid, s.cfg)
                row, info = plan_row(ctx), {"case_id": cid, "status": "CRASH+fallback", "error": f"{type(e).__name__}: {e}"}
            rows[cid] = row; infos.append(info)
            if use_model and (i % 10 == 0 or i == len(ids)):
                print(f"[{i}/{len(ids)}] ${meter.run_usd:.3f}", file=sys.stderr)
    ordered = [rows[c] for c in ids]
    out = write_csv(ordered, run_dir / "output.csv")
    manifest = {"run_id": run_id, "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "mode": "agent" if use_model else "rules_only", "model": model if use_model else None, "split": a.split,
                "cases": len(ids), "seconds": round(time.time() - t0, 1), "cost": meter.summary(),
                "statuses": _count(i["status"] for i in infos), "cascade": cascade_counts,
                "case_info": sorted(infos, key=lambda x: ids.index(x["case_id"]))}
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(f"wrote {out} ({len(ordered)} rows); statuses {manifest['statuses']}; cost ${meter.run_usd:.4f}")
    if a.split == "scored" and not a.cases and not a.limit and not a.no_publish:
        shutil.copyfile(out, REPO_DIR / "output.csv")
        print(f"published {REPO_DIR / 'output.csv'}")
    return 0


def _count(it):
    d = {}
    for x in it:
        d[x] = d.get(x, 0) + 1
    return d


def _write_rules_trace(path: Path, ctx, row):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        rec = {"case_id": ctx.req["case_id"], "kind": "rules_only", "as_of": ctx.req["as_of"],
               "params": ctx.params.model_dump(exclude_defaults=True),
               "gate": [{"line": list(c.key), "fundable": c.fundable, "reasons": c.reasons} for c in ctx.cands],
               "allocation_mode": ctx.allocation.mode, "flags": ctx.allocation.flags,
               "creative": {f"{k[0]}|{k[1]}": v for k, v in ctx.creative_notes.items()},
               "allocations": row["allocations_json"], "unallocated": row["unallocated_budget_usd"]}
        fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")


def cmd_extract(a):
    """Describe the media of every held (ad, rule) line, then judge the rules. --dry-run plans and prices it, no calls."""
    s = load_settings()
    store = Store(s.dataset_dir)
    m = s.cfg["models"]["creative"]
    facts = CreativeFacts(s.media_dir, s.creative_cache_dir, s.prompts_dir)
    judge = CreativeJudge(s.creative_cache_dir, s.prompts_dir, s.cfg)
    ids = _case_ids(store, a.split, a.cases, a.limit)
    from .creative.work_plan import build_plan, estimate, mirror_candidates, project
    ads = set(a.ads) if a.ads else None
    base_payload = json.loads(Path(a.base_verdicts).read_text(encoding="utf-8")) if a.base_verdicts else None
    old_export = json.loads((CODE_DIR / "evaluation" / "creative_verdicts.json").read_text(encoding="utf-8"))["verdicts"]
    code_locked = set()
    for key, value in old_export.items():
        method = value.get("method", "")
        if method.startswith("exported:"):
            method = method.split(":", 1)[1]
        if method.startswith("code"):
            code_locked.add(key)
    wp = build_plan(store, s.cfg, ids, s.media_dir, ads, videos_only=a.videos_only,
                    excluded_lines=code_locked if a.videos_only else None)
    cached = {key for key, row in wp.media.items() if facts.get(row["media_path"], row.get("window")) is not None}
    est = estimate(wp, s.prompts_dir, s.cfg["prices"][m], cached)
    pairs = mirror_candidates(wp, store, s.cfg)
    from .creative.mirror import ad_verdicts, case_signature, double_passers, should_rejudge_no_pass_label_pair
    from .creative.service import exported_verdicts
    from .creative.work_plan import measured_judge_tokens
    ex = {}
    for k, v in exported_verdicts().items():
        c, rest = k.split("|", 1)
        ex.setdefault(c, {})[rest] = v
    case_sigs = {cid: case_signature(CaseContext.build(store, cid, s.cfg), ex[cid]) for cid in ex if cid in store.requests}
    n_exp = 0
    for x, y in pairs:
        if x not in ex or y not in ex:
            continue
        va, vb = ad_verdicts(ex[x]), ad_verdicts(ex[y])
        if double_passers(va, vb) or should_rejudge_no_pass_label_pair(case_sigs[x], case_sigs[y], va, vb):
            n_exp += 1
    proj = project(est, s.cfg["prices"], s.cfg, len(pairs), measured_judge_tokens(s.runs_dir), n_exp)
    limit = float(a.run_cap_usd if a.run_cap_usd is not None else
                  s.cfg.get("creative_judge", {}).get("stop_if_projected_usd_over", 1e9))
    if a.dry_run:
        _print_work_plan(wp, est, m, s, cached, limit)
        _print_projection(proj, pairs, limit)
        return 0
    if proj["expected_usd"] > limit:
        print(f"STOP: projected ${proj['expected_usd']:.4f} is over ${limit:.2f}; no call made.", file=sys.stderr)
        return 3
    run_dir = s.runs_dir / ("creative-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    meter = _meter(s, run_dir)
    meter.case_cap = meter.run_cap           # offline extraction is not a case; the run and lifetime caps still apply
    if a.run_cap_usd is not None:
        meter.run_cap = meter.case_cap = min(meter.run_cap, float(a.run_cap_usd))
    if limit < meter.run_cap:                 # the stop limit is also a hard cap on what this run can spend
        meter.run_cap = meter.case_cap = limit
    from .agent.model_client import ModelClient
    from . import settings as _settings
    from .creative import service as _svc
    _svc.MEDIA_NEEDS.update({key: {"required": m["required"], "detail": m["detail"]} for key, m in wp.media.items()})
    _svc.VIDEO_WINDOWS_ONLY = a.videos_only
    print(f"OPENAI_API_KEY source: {_settings.KEY_SOURCE}", file=sys.stderr)
    client = ModelClient(meter, "low", 4000, max_retries=1)
    verdicts, ctxs, stopped = {}, {}, False
    for i, cid in enumerate(wp.held_cases, 1):
        ctx = CaseContext.build(store, cid, s.cfg)
        try:
            selected_ads = ads if ads is not None else ({p["ad_id"] for p in wp.pairs} if a.videos_only else None)
            selected_lines = ({(p["ad_id"], p["scope_id"]) for p in wp.pairs if p["case_id"] == cid}
                              if a.videos_only else None)
            res = apply_creative_verdicts(ctx, facts, judge, client, m, m, ads=selected_ads,
                                          line_keys=selected_lines)
        except Exception as e:  # noqa: BLE001  stop on the first API error instead of retrying case after case
            print(f"[{i}/{len(wp.held_cases)}] {cid} stopped: {type(e).__name__}: {str(e)[:200]}", file=sys.stderr)
            stopped = True
            break
        verdicts[cid] = {f"{k[0]}|{k[1]}": v for k, v in res.items()}
        ctxs[cid] = ctx
        print(f"[{i}/{len(wp.held_cases)}] {cid} {({k: v['verdict'] for k, v in verdicts[cid].items()})} ${meter.run_usd:.4f}",
              file=sys.stderr)
    run_dir.mkdir(parents=True, exist_ok=True)
    mirror_report = []
    if not stopped:
        try:
            mirror_report = _mirror_pass(s, store, facts, client, ctxs, verdicts, m)
        except Exception as e:  # noqa: BLE001  a budget stop in the mirror step is a partial run too
            print(f"mirror step stopped: {type(e).__name__}: {str(e)[:200]}", file=sys.stderr)
            stopped = True
    final_payload = {"cost": meter.summary(), "verdicts": verdicts}
    if a.videos_only and base_payload:
        final_payload = json.loads(json.dumps(base_payload))
        final_payload.setdefault("verdicts", {})
        for cid, values in verdicts.items():
            final_payload["verdicts"].setdefault(cid, {}).update(values)
        final_payload["video_refresh_cost"] = meter.summary()
    if a.videos_only:
        staged_flat = {f"{cid}|{k}": v for cid, entries in final_payload["verdicts"].items() for k, v in entries.items()}
        changed = []
        for key, new in staged_flat.items():
            old = old_export.get(key)
            if old and new.get("verdict") != old.get("verdict"):
                changed.append((key, old.get("verdict"), new.get("verdict"), new.get("reason", "")))
        print("Staged verdict changes:")
        if changed:
            for key, before, after, why in sorted(set(changed)):
                print(f"  {key}: {before} -> {after}; {why}")
        else:
            print("  none")
    full = not ads and not a.videos_only and not a.cases and a.split == "scored"
    if full and (stopped or len(verdicts) != len(wp.held_cases)):
        # never export a mix: every line that did not finish keeps its previous exported verdict (the export is untouched)
        done = set(verdicts) if not stopped else set(verdicts)
        unfinished = sorted({f"{p['case_id']}|{p['ad_id']}|{p['scope_id']}" for p in wp.pairs}
                            - {f"{c}|{k}" for c in done for k in verdicts[c]},
                            key=lambda x: (int(x.split("|")[0].split("_")[1]), x))
        (run_dir / "unfinished_lines.json").write_text(json.dumps(unfinished, indent=1), encoding="utf-8", newline="\n")
        print(f"PARTIAL RUN: not exported; {len(unfinished)} lines unfinished, the previous export stays in force"
              + (" (the mirror step did not complete, so no line was exported)" if verdicts and len(verdicts) == len(wp.held_cases) else "")
              + f": {', '.join(unfinished[:20])}{' …' if len(unfinished) > 20 else ''}", file=sys.stderr)
    with open(run_dir / "votes.jsonl", "w", encoding="utf-8", newline="\n") as fh:
        for cid, vs in verdicts.items():
            for k, v in vs.items():
                if v.get("luna_votes"):
                    fh.write(json.dumps({"line": f"{cid}|{k}", "luna_votes": v["luna_votes"], "decided_by": v.get("decided_by"),
                                         "final": v["verdict"], "luna_reasons": v.get("luna_vote_reasons")}, ensure_ascii=False) + "\n")
    (run_dir / "mirror.json").write_text(json.dumps(mirror_report, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    (run_dir / "verdicts.json").write_text(json.dumps(final_payload, indent=1, ensure_ascii=False),
                                           encoding="utf-8", newline="\n")
    if full and not stopped and len(verdicts) == len(wp.held_cases) and not a.stage_only:
        from .creative.service import export_verdicts
        flat = {f"{cid}|{k}": v for cid, vs in verdicts.items() for k, v in vs.items()}
        p = export_verdicts(flat, {"run_id": run_dir.name, "model": m, "split": a.split, "held_cases": len(wp.held_cases),
                                   "run_usd": round(meter.run_usd, 6)})
        print(f"exported {len(flat)} verdicts to {p}", file=sys.stderr)
    elif full and not stopped and len(verdicts) == len(wp.held_cases) and a.stage_only:
        print(f"STAGED ONLY: {len(flat_verdicts(verdicts))} verdicts in {run_dir / 'verdicts.json'}; existing export untouched",
              file=sys.stderr)
    print(f"judged {len(verdicts)} cases; run cost ${meter.run_usd:.6f}; ledger lifetime ${meter.lifetime_usd:.6f}; "
          f"{run_dir / 'verdicts.json'}")
    return 0


def flat_verdicts(verdicts: dict) -> dict:
    return {f"{cid}|{key}": value for cid, case_verdicts in verdicts.items() for key, value in case_verdicts.items()}


def parse_approved_changes(path: Path) -> dict[str, tuple[str, str]]:
    changes = {}
    for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        match = re.fullmatch(r"([^\s:]+\|[^\s:]+\|[^\s:]+):\s*(pass|fail|unknown)\s*->\s*(pass|fail|unknown)", line)
        if not match:
            raise ValueError(f"invalid approved change at {path}:{line_no}: {raw}")
        key, old, new = match.groups()
        if key in changes:
            raise ValueError(f"duplicate approved change at {path}:{line_no}: {key}")
        changes[key] = (old, new)
    return changes


def approved_diff_matches(actual: dict[str, tuple[str | None, str | None]],
                          approved: dict[str, tuple[str, str]]) -> bool:
    return actual == approved


def cmd_export_creatives(a):
    """Promote a completed staged refresh only after the old/new verdict diff is reviewed."""
    run_dir = Path(a.run_dir)
    payload = json.loads((run_dir / "verdicts.json").read_text(encoding="utf-8"))
    nested = payload.get("verdicts", {})
    flat = flat_verdicts(nested)
    expected = int(a.expected_entries)
    if len(flat) != expected:
        raise SystemExit(f"refusing export: staged {len(flat)} verdicts, expected {expected}")
    s = load_settings()
    current = json.loads((CODE_DIR / "evaluation" / "creative_verdicts.json").read_text(encoding="utf-8"))["verdicts"]
    changes = {key: (current.get(key, {}).get("verdict"), flat.get(key, {}).get("verdict"))
               for key in set(current) | set(flat)
               if current.get(key, {}).get("verdict") != flat.get(key, {}).get("verdict")}
    try:
        approved = parse_approved_changes(Path(a.approved_changes))
    except (OSError, ValueError) as exc:
        print(f"STOP: cannot read approved verdict diff: {exc}; creative_verdicts.json was not modified.")
        return 4
    if not approved_diff_matches(changes, approved):
        print("STOP: verdict diff differs from the approved changes; creative_verdicts.json was not modified.")
        for key, (old, new) in sorted(changes.items()):
            why = flat.get(key, {}).get("reason", "verdict missing from staged refresh")
            print(f"{key}: {old} -> {new}; judge reason: {why}")
        missing = sorted(set(approved) - set(changes))
        extra = sorted(set(changes) - set(approved))
        if missing:
            print("Missing approved changes: " + ", ".join(missing))
        if extra:
            print("Unapproved changes: " + ", ".join(extra))
        return 4
    from .creative.service import export_verdicts
    path = export_verdicts(flat, {"run_id": run_dir.name, "model": s.cfg["models"]["creative"],
                                 "split_model": s.cfg["creative_judge"].get("split_model"),
                                 "split": "scored", "held_cases": len(nested),
                                 "run_usd": round(payload.get("cost", {}).get("total_usd", 0), 6)})
    print(f"exported {len(flat)} verdicts to {path}")
    return 0


def cmd_mirror_staged(a):
    """Check a staged label pair, then re-judge only its selected side on Terra."""
    from .creative.mirror import ad_verdicts, case_signature, no_pass_label_sides
    from .creative.service import facts_for_ad, played_window
    from .creative.judge import LabelJudge
    from .agent.model_client import ModelClient

    s = load_settings()
    store = Store(s.dataset_dir)
    base_path = Path(a.verdicts)
    base = json.loads(base_path.read_text(encoding="utf-8"))
    verdicts = base["verdicts"]
    left, right = a.pair
    ctxs = {cid: CaseContext.build(store, cid, s.cfg) for cid in (left, right)}
    sigs = {cid: case_signature(ctxs[cid], verdicts[cid]) for cid in (left, right)}
    sides = no_pass_label_sides(sigs[left], sigs[right], ad_verdicts(verdicts[left]), ad_verdicts(verdicts[right]))
    target = left if sides == ["A"] else right if sides == ["B"] else None
    print(f"mirror selection: pair={left}/{right}; selected={target or 'none'}")
    if (left, right, target) != ("case_61", "case_257", "case_61"):
        print("STOP: expected case_61 alone before Terra; no call made.")
        return 4

    run_dir = s.runs_dir / ("creative-mirror-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    run_dir.mkdir(parents=True, exist_ok=True)
    meter = _meter(s, run_dir)
    cap = float(a.run_cap_usd)
    meter.run_cap = min(meter.run_cap, cap)
    meter.case_cap = min(meter.case_cap, cap)
    facts = CreativeFacts(s.media_dir, s.creative_cache_dir, s.prompts_dir)
    client = ModelClient(meter, "low", int(s.cfg["creative_judge"].get("terra_max_output_tokens", 3000)), max_retries=1)
    ads = []
    for ad_id in sorted(sigs[target]["ads"], key=lambda x: int(x.split("_")[1])):
        scope_id = next(c.m.scope_id for c in ctxs[target].cands if c.m.ad_id == ad_id)
        ads.append({"ad": store.ad(ad_id), "facts": facts_for_ad(ctxs[target], facts, ad_id, client,
                      s.cfg["models"]["creative"], scope_id), "played_ms": played_window(ctxs[target], ad_id, scope_id)})
    out = LabelJudge(s.creative_cache_dir, s.prompts_dir).judge(ctxs[target].params.placement_requirement, ads,
             client, s.cfg["creative_judge"]["split_model"], target)
    for key, value in verdicts[target].items():
        ad_id = key.split("|")[0]
        if ad_id in out:
            value.update(out[ad_id])
    base.setdefault("cost", {})["mirror_terra"] = meter.summary()
    (run_dir / "mirror.json").write_text(json.dumps({"pair": [left, right], "selected": target, "terra": out},
                           ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    (run_dir / "verdicts.json").write_text(json.dumps(base, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"staged {run_dir / 'verdicts.json'}; Terra cost ${meter.run_usd:.6f}; lifetime ${meter.lifetime_usd:.6f}")
    return 0


def _mirror_pass(s, store, facts, client, ctxs: dict, verdicts: dict, model: str) -> list[dict]:
    """Mirror pairs among the judged cases; pairs where one ad passes both rules go to the split model."""
    from .creative.mirror import (MirrorJudge, ad_verdicts, apply_mirror, case_signature, double_passers,
                                  find_pairs, no_pass_label_sides)
    from .creative.service import facts_for_ad, played_window
    cj = s.cfg.get("creative_judge", {})
    split = cj.get("split_model")
    sigs = {cid: case_signature(ctxs[cid], verdicts[cid]) for cid in verdicts}
    mj = MirrorJudge(s.creative_cache_dir, s.prompts_dir, split, int(cj.get("terra_max_output_tokens", 3000))) if split else None
    report = []
    for ca, cb in find_pairs(sigs):
        va, vb = ad_verdicts(verdicts[ca]), ad_verdicts(verdicts[cb])
        before = {ca: {a: v["verdict"] for a, v in va.items()}, cb: {a: v["verdict"] for a, v in vb.items()}}
        flagged = double_passers(va, vb)
        no_pass_sides = no_pass_label_sides(sigs[ca], sigs[cb], va, vb)
        entry = {"pair": [ca, cb], "rules": {ca: sigs[ca]["rule"], cb: sigs[cb]["rule"]}, "label": sigs[ca]["label"],
                 "before": before, "double_pass": flagged, "no_pass_sides": no_pass_sides,
                 "sent_to_split_model": False, "changed": []}
        if no_pass_sides and split:
            # The label-v3 judge reconsiders only the side with no passing ad. Its answer is authoritative.
            from .creative.judge import LabelJudge
            side = no_pass_sides[0]
            target = ca if side == "A" else cb
            target_ctx = ctxs[target]
            ads = [{"ad": store.ad(a), "facts": facts_for_ad(target_ctx, facts, a, client, model,
                                                                 next(c.m.scope_id for c in target_ctx.cands if c.m.ad_id == a)),
                    "played_ms": played_window(target_ctx, a,
                                                next(c.m.scope_id for c in target_ctx.cands if c.m.ad_id == a))}
                   for a in sorted(sigs[target]["ads"], key=lambda x: int(x.split("_")[1]))]
            out = LabelJudge(s.creative_cache_dir, s.prompts_dir).judge(
                target_ctx.params.placement_requirement, ads, client, split, target)
            entry["label_v3_terra"] = out
            for key, result in verdicts[target].items():
                ad_id = key.split("|")[0]
                if ad_id in out:
                    result.update(out[ad_id])
            entry["sent_to_split_model"] = True
            entry["split_model"] = split
            entry["label_v3_rejudged_case"] = target
            entry["after"] = {c: {k.split("|")[0]: v["verdict"] for k, v in verdicts[c].items()} for c in (ca, cb)}
            entry["changed"] = [f"{target}|{a}" for a, old in before[target].items()
                                if entry["after"][target].get(a) != old]
        elif flagged and mj is not None:
            ads = [{"ad": store.ad(a), "facts": facts_for_ad(ctxs[ca], facts, a, client, model,
                                                                next(c.m.scope_id for c in ctxs[ca].cands if c.m.ad_id == a)),
                    "played_ms": sigs[ca]["ads"][a]}
                   for a in sorted(sigs[ca]["ads"], key=lambda x: int(x.split("_")[1]))]
            out = mj.judge(sigs[ca]["rule"], sigs[cb]["rule"], ads, client, ca)
            if out is not None:
                out["_model"] = split
                entry["sent_to_split_model"] = True
                entry["assessments"] = out["assessments"]
                entry["changed"] = [f"{ca}|{k}" for k in apply_mirror(out, ca, "A", sigs[ca], verdicts[ca], flagged, (ca, cb))] + \
                                   [f"{cb}|{k}" for k in apply_mirror(out, cb, "B", sigs[cb], verdicts[cb], flagged, (ca, cb))]
        entry["after"] = {c: {k.split("|")[0]: v["verdict"] for k, v in verdicts[c].items()} for c in (ca, cb)}
        report.append(entry)
        print(f"mirror {ca}/{cb} double_pass={flagged} changed={entry['changed']}", file=sys.stderr)
    return report


def _print_projection(proj: dict, pairs: list, limit: float) -> None:
    print(f"\nSelf-consistency projection (luna x{proj['votes']} per judgment, splits and mirror pairs to the split model):")
    for k in proj:
        if k != "votes":
            print(f"  {k:26} {proj[k]}")
    print(f"  mirror pairs: {', '.join(f'{a}/{b}' for a, b in pairs) or 'none'}")
    print(f"  stop rule: projected (expected) ${proj['expected_usd']:.4f} vs limit ${limit:.2f} -> "
          f"{'STOP' if proj['expected_usd'] > limit else 'OK to run'}; the run's hard cap is also set to ${limit:.2f}, "
          f"so the cost meter refuses any call that could take it past that")


def _print_work_plan(wp, est, model, s, cached, run_cap):
    ads = sorted({p["ad_id"] for p in wp.pairs}, key=lambda x: int(x.split("_")[1]))
    text_only = [a for a in ads if not wp_media_for(wp, a)]
    print(f"Held cases: {len(wp.held_cases)}   held (case, ad, scope, rule) rows: {len(wp.pairs)}")
    print(f"Distinct (ad, rule text) pairs: {len({(p['ad_id'], p['rule']) for p in wp.pairs})}   distinct ads: {len(ads)} "
          f"({len(text_only)} text-only: {', '.join(text_only) or 'none'})")
    src = {}
    for p in wp.pairs:
        k = "question" if p["source"] == "question" else "ad_limits"
        src.setdefault(k, set()).add(p["case_id"])
    print("Cases by rule source: " + ", ".join(f"{k} {len(v)}" for k, v in sorted(src.items())))
    print(f"Media windows/files to describe: {len(wp.media)} ({sum(1 for v in wp.media.values() if v['kind'] == 'video')} video windows, "
          f"{sum(1 for v in wp.media.values() if v['kind'] == 'image')} image; {len(cached)} already cached)")
    for key, media_row in sorted(wp.media.items()):
        if media_row["kind"] == "video":
            window = media_row.get("window")
            bounds = f"[{window[0]}, {window[1]}] ms" if window else "full file (no reported segment window)"
            state = "cached" if key in cached else "needs description"
            print(f"  video window: {Path(media_row['media_path']).name} {bounds}; {media_row['frames']} frames; {state}")
    print("\n(ad, rule) pairs:")
    seen = {}
    for p in wp.pairs:
        seen.setdefault((p["ad_id"], p["source"].split(":")[0], p["rule"]), []).append(p)
    for (ad, src, rule), ps in sorted(seen.items(), key=lambda kv: (int(kv[0][0].split("_")[1]), kv[0][1])):
        cases = sorted({p["case_id"] for p in ps}, key=lambda c: int(c.split("_")[1]))
        ids = sorted({p["source"].split(":")[1] for p in ps if ":" in p["source"]})
        media = ps[0]["media"]
        kind = "text-only" if not media else ", ".join(Path(x).name for x in media)[:60]
        flag = f" [CTA pre-check: {ps[0]['cta_precheck']}]" if ps[0]["cta_precheck"] else ""
        if ps[0].get("media_precheck"):
            flag += f" [media pre-check: {ps[0]['media_precheck']}]"
        print(f"  {ad:7} {src:9} {' '.join(cases):24} {' '.join(ids):27} {kind}{flag}")
        print(f"          rule: {_short(rule)}")
    fails = {}
    for p in wp.pairs:
        if p.get("code_fail") and p["source"] != "question":
            fails.setdefault((p["ad_id"], p["rule"]), (p, []))[1].append(p["case_id"])
    print(f"\nCode fails before any model call: {len(fails)} (ad, rule) pairs")
    print(f"  {'case':10}{'ad':8}{'check':42}{'regex':18}matched text -> evidence")
    for (ad, _), (p, cs) in sorted(fails.items(), key=lambda kv: int(kv[1][1][0].split("_")[1])):
        cf = p["code_fail"]
        print(f"  {','.join(sorted(set(cs))):10}{ad:8}{cf['check'][:41]:42}{str(cf['pattern']):18}\"{cf['matched']}\" -> {cf['evidence']}")
    print(f"\nDry-run cost on {model} (no call made):")
    print(f"  calls: {est['facts_calls']} media descriptions + {est['judge_calls']} rule judgments + "
          f"{est['label_calls']} label judgments")
    print(f"  input tokens (estimate): {est['input_tokens']:,}")
    print(f"  typical: {est['typical_output_tokens']:,} output tokens -> ${est['typical_usd']:.4f}")
    print(f"  worst case (every call uses max_output_tokens=4000, what the cost meter reserves): "
          f"{est['worst_output_tokens']:,} output tokens -> ${est['worst_usd']:.4f}")
    b = s.cfg["budget"]
    print(f"  caps: hard run ${run_cap}, lifetime ${b['total_cap_usd']}; worst case fits run cap: {est['worst_usd'] <= run_cap}")


def wp_media_for(wp, ad_id):
    return [rel for rel, m in wp.media.items() if ad_id in m["ads"]]


def _short(rule: str) -> str:
    import re as _re
    for boiler in ("Signed trafficking handoff for both trial variants in this placement. ", "Cross-check this unit against the same placement sign-off. ",
                   " The approved package uses the delivered ad and its associated asset, caption, and CTA.",
                   " Apply the limit to the footage that actually played in this placement.",
                   " Check the media as served. A preview master is available for production reference."):
        rule = rule.replace(boiler, "")
    return _re.sub(r"\s+", " ", rule)[:200]


def cmd_evaluate(a):
    from evaluation.main import main as eval_main
    argv = ["--output", a.output] + (["--run-dir", a.run_dir] if a.run_dir else [])
    return eval_main(argv)


def main(argv=None):
    p = argparse.ArgumentParser(prog="marketing_agent")
    sub = p.add_subparsers(dest="cmd")
    r = sub.add_parser("run", help="plan every request and write output.csv")
    r.add_argument("--rules-only", action="store_true", help="no model calls (deterministic planner)")
    r.add_argument("--split", default="scored", choices=["scored", "sample", "all"])
    r.add_argument("--cases", nargs="*")
    r.add_argument("--limit", type=int)
    r.add_argument("--concurrency", type=int)
    r.add_argument("--run-id")
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--no-publish", action="store_true", help="do not copy output.csv to the repository root")
    r.add_argument("--judge-creatives", action=argparse.BooleanOptionalAction, default=True,
                   help="let the model extract/judge creatives missing from the cache")
    e = sub.add_parser("extract-creatives", help="offline creative facts + rule verdicts (cached)")
    e.add_argument("--ads", nargs="*", help="only these ad ids (e.g. ad_13 ad_34)")
    e.add_argument("--split", default="all", choices=["scored", "sample", "all"])
    e.add_argument("--cases", nargs="*"); e.add_argument("--limit", type=int); e.add_argument("--dry-run", action="store_true")
    e.add_argument("--videos-only", action="store_true", help="refresh only held entries with video; keep image facts unchanged")
    e.add_argument("--run-cap-usd", type=float, help="hard USD cap for this creative extraction run")
    e.add_argument("--base-verdicts", help="merge refreshed entries onto this staged verdict file; never exports")
    e.add_argument("--stage-only", action="store_true", help="write a full scored refresh to its run folder without replacing creative_verdicts.json")
    x = sub.add_parser("export-creatives", help="promote a completed staged creative refresh after reviewing its verdict diff")
    x.add_argument("--run-dir", required=True); x.add_argument("--expected-entries", type=int, default=128)
    x.add_argument("--approved-changes", required=True, help="text file with exact case|ad|scope: old -> new changes")
    q = sub.add_parser("mirror-staged", help="select a mirror side from staged verdicts and re-judge only that side on Terra")
    q.add_argument("--verdicts", required=True); q.add_argument("--pair", nargs=2, required=True)
    q.add_argument("--run-cap-usd", type=float, default=0.05)
    v = sub.add_parser("evaluate", help="score an output.csv and write evaluation/evaluation.md")
    v.add_argument("--output", default=str(REPO_DIR / "output.csv")); v.add_argument("--run-dir")
    a = p.parse_args(argv if argv is not None else (sys.argv[1:] or ["run"]))
    return {"run": cmd_run, "extract-creatives": cmd_extract, "export-creatives": cmd_export_creatives,
            "mirror-staged": cmd_mirror_staged,
            "evaluate": cmd_evaluate}[a.cmd or "run"](a)


if __name__ == "__main__":
    sys.exit(main())
