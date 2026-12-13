"""Attach creative verdicts to a CaseContext (cache-first; model only when a client is given)."""
from __future__ import annotations

from pathlib import Path

from ..agent.case_context import CaseContext
from .creative_facts import CreativeFacts
from .judge import CreativeJudge


def played_window(ctx: CaseContext, ad_id: str, scope_id: str) -> tuple[int, int] | None:
    c = ctx.cand(ad_id, scope_id)
    segments = [s for d in (c.m.delivery_ids if c else []) for s in ctx.store.segments(d, ctx.req["as_of"])]
    return (min(s["segment_start_ms"] for s in segments), max(s["segment_end_ms"] for s in segments)) if segments else None


def boundaries(ctx: CaseContext, ad_id: str) -> list[int]:
    b = set()
    for c in ctx.cands:
        if c.m.ad_id == ad_id:
            for d in c.m.delivery_ids:
                for s in ctx.store.segments(d, ctx.req["as_of"]):
                    b |= {s["segment_start_ms"], s["segment_end_ms"]}
    return sorted(b)


OPENING_FRAMES_MS = [0, 500, 1000]


def required_frames(ctx: CaseContext, ad_id: str, scope_id: str | None = None,
                    window: tuple[int, int] | None = None) -> list[int]:
    """Frames that must be described for this ad in this case: 0, 500 and 1000 ms when any of its rules is
    about the first (opening) second."""
    from .media_check import is_first_second_rule
    rules = [c.creative_rule for c in ctx.cands if c.m.ad_id == ad_id and c.creative_rule
             and (scope_id is None or c.m.scope_id == scope_id)]
    if not any(is_first_second_rule(r) for r in rules):
        return []
    start, end = window if window is not None else (0, 1000)
    return sorted({min(start + offset, end) for offset in OPENING_FRAMES_MS if start + offset <= end})


def frame_detail(ctx: CaseContext, ad_id: str, scope_id: str | None = None) -> str:
    """'high' when any rule on this ad needs legible text or is about the first second; else 'low'."""
    from .media_check import is_first_second_rule, is_legible_rule
    rules = [c.creative_rule for c in ctx.cands if c.m.ad_id == ad_id and c.creative_rule
             and (scope_id is None or c.m.scope_id == scope_id)]
    return "high" if any(is_first_second_rule(r) or is_legible_rule(r) for r in rules) else "low"


MEDIA_NEEDS: dict[str, dict] = {}   # window-specific media key -> {"required": [...], "detail": "low|high"}
VIDEO_WINDOWS_ONLY = False


def facts_for_ad(ctx: CaseContext, facts: CreativeFacts, ad_id: str, client=None, model: str | None = None,
                 scope_id: str | None = None) -> list[dict]:
    out = []
    scopes = sorted({c.m.scope_id for c in ctx.cands if c.m.ad_id == ad_id
                     and (scope_id is None or c.m.scope_id == scope_id)})
    windows = list(dict.fromkeys(played_window(ctx, ad_id, sid) for sid in scopes)) or [None]
    for rel in ctx.store.media_paths(ad_id):
        is_video = facts.is_video(rel)
        rel_windows = windows if is_video else [None]
        for window in rel_windows:
            cache_key = facts.window_key(rel, window)
            plan = MEDIA_NEEDS.get(cache_key, {})
            req0 = required_frames(ctx, ad_id, scope_id, window)
            det0 = frame_detail(ctx, ad_id, scope_id)
            req = sorted(set(req0) | set(plan.get("required", [])))
            det = "high" if "high" in (det0, plan.get("detail")) else "low"
            f = facts.get(rel, window)
            if VIDEO_WINDOWS_ONLY and not is_video:
                if f is None:
                    f = {"media_path": rel, "error": "image facts left unchanged during video-window refresh"}
                out.append(f)
                continue
            if not facts.covers(f, req, det, window):
                if client is not None:
                    old = f if f and not f.get("error") else {}
                    r2 = sorted(set(req) | {t for t in (old.get("required_timestamps_ms") or [])
                                             if window is None or window[0] <= t <= window[1]})
                    d2 = "high" if "high" in (det, old.get("frame_detail")) else "low"
                    f = facts.extract(rel, client, model, force=True, required_ts=r2, detail=d2, window=window)
                elif f is not None and not f.get("error") and f.get("kind") == "video":
                    f = dict(f, error="cached facts lack required frames or detail for this served window")
            out.append(f)
    return out


def is_label_rule(ctx: CaseContext, c) -> bool:
    """The rule on this line comes only from the question's 'Placement approval requires ... to use <label>'."""
    return bool(ctx.params.placement_requirement) and c.limit_class != "creative_requirement"


EXPORT_PATH = Path(__file__).resolve().parents[2] / "evaluation" / "creative_verdicts.json"
NO_RESULT = {"no_model", "missing_facts"}
_exported: dict | None = None


def current_version(v: dict) -> str | None:
    """The prompt version that would produce this kind of verdict today (None for code checks: no prompt)."""
    from .judge import JUDGE_VERSION, LABEL_VERSION
    from .mirror import MIRROR_VERSION
    m = v.get("method", "")
    if m.startswith("exported:"):
        m = m.split(":", 1)[1]
    if m.startswith("code"):
        return None
    if m.startswith("mirror"):
        return MIRROR_VERSION
    if "choice" in v:
        return LABEL_VERSION
    return JUDGE_VERSION


def _vnum(s: str | None) -> int:
    import re
    m = re.search(r"-v(\d+)$", s or "")
    return int(m.group(1)) if m else -1


def stale_entries(verdicts: dict) -> list[tuple[str, str | None, str]]:
    """Export entries made by an older (or unrecorded) prompt version than the current code uses."""
    out = []
    for k, v in verdicts.items():
        cur = current_version(v)
        if cur is not None and _vnum(v.get("prompt_version")) < _vnum(cur):
            out.append((k, v.get("prompt_version"), cur))
    return out


def exported_verdicts(warn: bool = True) -> dict:
    """Final verdicts exported after the paid run (code/evaluation/creative_verdicts.json), keyed 'case|ad|scope'.
    The run path treats them as authoritative, so it warns once if any entry comes from an older prompt version
    than the current judge: a stale export must not quietly override newer verdicts."""
    global _exported
    if _exported is None:
        import json
        import sys
        _exported = json.loads(EXPORT_PATH.read_text(encoding="utf-8"))["verdicts"] if EXPORT_PATH.exists() else {}
        stale = stale_entries(_exported)
        if stale and warn:
            ex = ", ".join(f"{k} ({have or 'no version'} < {cur})" for k, have, cur in stale[:5])
            print(f"WARNING: {len(stale)} of {len(_exported)} entries in {EXPORT_PATH.name} come from an older prompt version "
                  f"than the current code and still override the cache: {ex}{' …' if len(stale) > 5 else ''}. "
                  f"Re-run extract-creatives to refresh them.", file=sys.stderr)
    return _exported


def export_verdicts(results: dict[str, dict], meta: dict, path: Path = EXPORT_PATH) -> Path:
    """results: {'case|ad|scope': verdict dict} -> the committed export (sorted, LF)."""
    import json
    keep = ("verdict", "reason", "method", "prompt_version", "rule_core", "requirements", "not_checked", "choice",
            "luna_votes", "decided_by", "mirror")
    results = {k: dict(v, prompt_version=v.get("prompt_version") or current_version(v) or "code") for k, v in results.items()}
    out = {"meta": meta, "verdicts": {k: {f: v[f] for f in keep if f in v}
                                      for k, v in sorted(results.items(), key=lambda kv: (int(kv[0].split("|")[0].split("_")[1]), kv[0]))}}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return path


def _settle(ctx: CaseContext, c, v: dict, results: dict, prefer_export: bool = False) -> None:
    """prefer_export (the run path): the committed export is authoritative, because it carries the cross-case
    mirror-pair decisions that a per-line cache lookup cannot reproduce. extract-creatives computes fresh."""
    if prefer_export or v.get("method") in NO_RESULT:
        e = exported_verdicts().get(f"{ctx.req['case_id']}|{c.m.ad_id}|{c.m.scope_id}")
        if e:
            v = dict(e, method=f"exported:{e.get('method')}")
    ctx.creative_verdicts[c.key] = v["verdict"]
    ctx.creative_notes[c.key] = v
    results[c.key] = v


def apply_creative_verdicts(ctx: CaseContext, facts: CreativeFacts, judge: CreativeJudge, client=None,
                            facts_model: str = "gpt-6-luna", judge_model: str = "gpt-6-luna", ads: set | None = None,
                            label_judge=None, prefer_export: bool = False,
                            line_keys: set[tuple[str, str]] | None = None) -> dict:
    """Judge every candidate that carries a content rule. Returns {(ad, scope): verdict dict}.

    Label rules (question text) are judged once per case for all candidate ads together, so at most one passes.
    `ads` limits the work to those ads (a label group is judged if any of its ads is in the filter)."""
    results = {}
    todo = []
    for c in list(ctx.cands):
        if line_keys is not None and c.key not in line_keys:
            continue
        if not c.creative_rule or ctx.creative_notes.get(c.key, {}).get("method") == "agent":
            continue
        if not c.m.eligible or c.m.outcome_status != "confirmed":
            continue   # verdict cannot change a decision; skip the cost
        todo.append(c)
    all_label = [c for c in todo if is_label_rule(ctx, c)]
    label = [c for c in all_label if ads is None or c.m.ad_id in ads]
    if ads is not None and len({c.m.ad_id for c in label}) != len({c.m.ad_id for c in all_label}):
        # A partial label group cannot be judged without changing non-video entries too.
        label = []
    single = [c for c in todo if not is_label_rule(ctx, c)]
    if label and (ads is None or any(c.m.ad_id in ads for c in label)):
        if label_judge is None:
            from .judge import LabelJudge
            label_judge = LabelJudge(judge.cache.parent, Path(judge.prompt_dir))
        by_ad = {}
        for c in label:
            by_ad.setdefault(c.m.ad_id, []).append(c)
        group = []
        for a, cs in by_ad.items():
            windows = list(dict.fromkeys(played_window(ctx, *c.key) for c in cs))
            group.append({"ad": ctx.store.ad(a), "facts": facts_for_ad(ctx, facts, a, client, facts_model),
                          "played_ms": windows[0] if len(windows) == 1 else None})
        if len(group) == 1:   # one candidate: an ordinary single-ad judgment of the label
            single += label
        else:
            vs = label_judge.judge(ctx.params.placement_requirement, group, client, judge_model, ctx.req["case_id"])
            for c in label:
                _settle(ctx, c, vs[c.m.ad_id], results, prefer_export)
    for c in single:
        if ads is not None and c.m.ad_id not in ads:
            continue
        ad = ctx.store.ad(c.m.ad_id)
        fl = facts_for_ad(ctx, facts, c.m.ad_id, client, facts_model, c.m.scope_id)
        v = judge.judge(c.creative_rule, ad, fl, played_window(ctx, *c.key), client, judge_model, ctx.req["case_id"],
                        media_paths=ctx.store.media_paths(c.m.ad_id))
        _settle(ctx, c, v, results, prefer_export)
    ctx.recompute()
    return results
