"""Deterministic checks that run before the model judge.

They settle clauses that depend only on what media the ad ships and how much of it played, from files and
video_segment_metrics, never from the model:
- a rule that needs video footage and an ad with no video file          -> FAIL
- a caption-only / no-media rule and an ad with an image or video file  -> FAIL
- "exactly one image" / a gallery or swipe rule, counted from image files -> FAIL when the count is wrong
- a rule that needs artwork / an image and an ad with no media at all    -> FAIL
- a maximum N-second slot and a played length (last reported segment end) above N s -> FAIL
Clauses that pass here are returned as met requirements so the verdict lists them; the model judges the rest."""
from __future__ import annotations

import re

VIDEO_EXT = (".mp4", ".mov", ".webm")

CAPTION_ONLY = re.compile(r"caption-only|text-only placement|(?:send|attach|with) no (?:attached )?(?:image|video|media)|"
                          r"no (?:attached )?image or video", re.I)
NEEDS_VIDEO = re.compile(r"\bvideo\b|footage|playback window|played portion|served window|\b(?:first|opening) second\b|"
                         r"\bsilent graphic cut\b|\bin the cut\b|\bon screen\b", re.I)
EXACTLY_ONE_IMAGE = re.compile(r"exactly one image|accepts (?:only )?one image|single[- ]image unit", re.I)
NEEDS_GALLERY = re.compile(r"\bgallery\b|\bswipe\b|\bcarousel\b", re.I)
NEEDS_ARTWORK = re.compile(r"\bartwork\b|\bthe (?:actual )?image\b|\bthe still\b|\bthe picture\b|\brender\b|\bphoto\b|"
                           r"\bvisible cover\b|\bvisible finish\b", re.I)
SLOT_SECONDS = re.compile(r"maximum (\d+(?:\.\d+)?)[- ]second|(\d+(?:\.\d+)?)[- ]second (?:video )?slot|"
                          r"up to (\d+(?:\.\d+)?) seconds", re.I)
LEGIBLE = re.compile(r"\blegible\b|\breadable\b|\bexplicitly labell?ed\b|\bon[- ]screen text\b", re.I)

# Sentences that describe paperwork or process, not the creative. They are removed before any check, so their
# words ("footage", "asset", "caption") can never trigger a media rule or become a clause for the judge.
PAPERWORK = [re.compile(p, re.I) for p in (
    r"^Signed trafficking handoff\b",
    r"^Cross-check this unit\b",
    r"^The approved package uses\b",
    r"^Apply the limit to the footage\b",
    r"^Check the media as served\.?$",
    r"^A preview master is available\b",
)]


def rule_core(rule: str) -> str:
    """The rule without its paperwork sentences."""
    sents = re.split(r"(?<=[.!?])\s+", (rule or "").strip())
    return " ".join(s for s in sents if s and not any(p.search(s) for p in PAPERWORK))


def is_legible_rule(rule: str) -> bool:
    return bool(LEGIBLE.search(rule_core(rule)))


FIRST_SECOND = re.compile(r"\b(?:first|opening) second\b|\bopening frame\b|\bin the first \d+(?:\.\d+)? ?s", re.I)


def is_first_second_rule(rule: str) -> bool:
    return bool(FIRST_SECOND.search(rule_core(rule)))


def slot_limit_ms(rule: str) -> int | None:
    m = SLOT_SECONDS.search(rule or "")
    if not m:
        return None
    return int(float(next(g for g in m.groups() if g)) * 1000)


def media_check(rule: str, media_paths: list[str], played_ms: int | None) -> tuple[str | None, list[dict]]:
    """-> (verdict or None, requirement rows). verdict 'fail' ends the judgment; None hands the rest to the model.
    Runs on rule_core(rule); each row records the regex name and the text it matched."""
    rule = rule_core(rule)
    videos = [p for p in media_paths if p.lower().endswith(VIDEO_EXT)]
    images = [p for p in media_paths if not p.lower().endswith(VIDEO_EXT)]
    rows: list[dict] = []

    def row(req, met, ev, name=None, rx=None):
        m = rx.search(rule) if rx is not None else None
        rows.append({"requirement": req, "checkable": "visible", "met": met, "evidence": ev, "method": "code",
                     "pattern": name, "matched": m.group(0) if m else None})

    caption_only = bool(CAPTION_ONLY.search(rule))
    if caption_only:
        if media_paths:
            row("caption-only: no attached image or video", "no", f"the ad ships {len(images)} image and {len(videos)} video file(s)", "CAPTION_ONLY", CAPTION_ONLY)
            return "fail", rows
        row("caption-only: no attached image or video", "yes", "the ad has no media files", "CAPTION_ONLY", CAPTION_ONLY)
    if not caption_only and NEEDS_VIDEO.search(rule):
        if not videos:
            row("the rule needs video footage", "no", f"the ad has no video file ({len(images)} image file(s))", "NEEDS_VIDEO", NEEDS_VIDEO)
            return "fail", rows
        row("the rule needs video footage", "yes", f"{len(videos)} video file(s)", "NEEDS_VIDEO", NEEDS_VIDEO)
    if EXACTLY_ONE_IMAGE.search(rule):
        ok = len(images) == 1 and not videos
        row("exactly one image", "yes" if ok else "no", f"{len(images)} image file(s), {len(videos)} video file(s)", "EXACTLY_ONE_IMAGE", EXACTLY_ONE_IMAGE)
        if not ok:
            return "fail", rows
    if NEEDS_GALLERY.search(rule):
        ok = len(images) >= 2
        row("a multi-image gallery (not a stand-alone tile)", "yes" if ok else "no", f"{len(images)} image file(s)", "NEEDS_GALLERY", NEEDS_GALLERY)
        if not ok:
            return "fail", rows
    if not caption_only and NEEDS_ARTWORK.search(rule) and not media_paths:
        row("the rule needs artwork / an image", "no", "the ad has no media files", "NEEDS_ARTWORK", NEEDS_ARTWORK)
        return "fail", rows
    lim = slot_limit_ms(rule)
    if lim is not None and videos:
        if played_ms is None:
            row(f"played length fits the {lim} ms slot", "cannot_tell", "no video_segment_metrics reported by as_of", "SLOT_SECONDS", SLOT_SECONDS)
        else:
            ok = played_ms <= lim
            row(f"played length fits the {lim} ms slot", "yes" if ok else "no",
                f"served window from first start to last end spans {played_ms} ms (video_segment_metrics)", "SLOT_SECONDS", SLOT_SECONDS)
            if not ok:
                return "fail", rows
    return None, rows
