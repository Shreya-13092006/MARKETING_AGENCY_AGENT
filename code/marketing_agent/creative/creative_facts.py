"""Offline creative fact extraction (vision model), cached by file hash and served video window.

Facts are descriptive only (what is visible / readable at which timestamp). Judging a placement rule
against them is a separate step (judge.py) so a cache hit never hides a rule."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ..agent.model_client import ModelClient, strict_schema
from . import video_frames as VF

PROMPT_VERSION = "facts-v2"

FRAME = strict_schema({"t_ms": {"type": "integer"}, "description": {"type": "string"},
                       "visible_text": {"type": "array", "items": {"type": "string"}}}, title="frame")
FACTS_SCHEMA = strict_schema({
    "summary": {"type": "string"},
    "visible_text": {"type": "array", "items": {"type": "string"}},
    "people": {"type": "string"},
    "products_and_variants": {"type": "string"},
    "setting": {"type": "string"},
    "brand_marks": {"type": "string"},
    "addresses_or_locations_shown": {"type": "array", "items": {"type": "string"}},
    "text_language": {"type": "string"},
    "frames": {"type": "array", "items": FRAME},
}, title="creative_facts")


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def thin(ts: list[int], required: list[int], n: int) -> list[int]:
    """Keep every required timestamp, then evenly spaced others, n in total."""
    req = [t for t in ts if t in set(required)]
    rest = [t for t in ts if t not in set(required)]
    k = max(n - len(req), 0)
    if len(rest) > k:
        rest = [rest[round(i * (len(rest) - 1) / max(k - 1, 1))] for i in range(k)] if k else []
    return sorted(set(req) | set(rest))


class CreativeFacts:
    def __init__(self, media_root: Path, cache_dir: Path, prompts_dir: Path):
        self.root, self.cache = Path(media_root), Path(cache_dir)
        self.prompt = (Path(prompts_dir) / "describe_creative.md").read_text(encoding="utf-8")
        self.prompt_sha = hashlib.sha256(self.prompt.encode("utf-8")).hexdigest()[:12]

    @staticmethod
    def is_video(rel: str) -> bool:
        return Path(rel).suffix.lower() in (".mp4", ".mov", ".webm")

    @staticmethod
    def window_key(rel: str, window: tuple[int, int] | None = None) -> str:
        if window is None or not CreativeFacts.is_video(rel):
            return rel
        return f"{rel}|{int(window[0])}:{int(window[1])}"

    def cache_path(self, rel: str, window: tuple[int, int] | None = None) -> Path:
        key = f"{sha256(self.root / rel)[:24]}_{PROMPT_VERSION}_{self.prompt_sha}"
        if window is not None and self.is_video(rel):
            key += f"_{int(window[0])}_{int(window[1])}"
        return self.cache / f"{key}.json"

    @staticmethod
    def covers(facts: dict | None, required_ts: list[int] | None, detail: str = "low",
               window: tuple[int, int] | None = None) -> bool:
        """Cached facts are reusable only if they were asked for every required frame and at the needed detail."""
        if facts is None or facts.get("error"):
            return False
        if facts.get("kind") != "video":
            return True
        if window is not None and facts.get("served_window_ms") != [int(window[0]), int(window[1])]:
            return False
        if detail == "high" and facts.get("frame_detail") != "high":
            return False
        have = set(facts.get("requested_timestamps_ms") or [])
        dur = facts.get("duration_ms") or 0
        if window is not None:
            start, end = window
            if any(r < start or r > end for r in (required_ts or [])):
                return False
            return all(min(max(r, start), min(end, max(dur - 1, 0))) in have for r in (required_ts or []))
        return all(min(max(r, 0), max(dur - 1, 0)) in have for r in (required_ts or []))

    def get(self, rel: str, window: tuple[int, int] | None = None) -> dict | None:
        p = self.root / rel
        if not p.exists():
            return {"media_path": rel, "error": "file missing"}
        cp = self.cache_path(rel, window)
        return json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else None

    def _video_content(self, p: Path, duration_ms: int, ts: list[int], detail: str,
                       window: tuple[int, int] | None = None) -> tuple[list, list[int], list[int]]:
        """-> (content, requested ts actually decoded, decoded ts). Frames are labelled with the decoded time."""
        window_note = f" Served window: {window[0]}–{window[1]} ms; describe only this window." if window else ""
        content = [{"type": "input_text", "text": f"Video, {duration_ms} ms long.{window_note} Frames follow, each preceded by its timestamp."}]
        asked, decoded = [], []
        for t in ts:
            r = VF.frame_jpeg(p, t)
            if r is None or r[1] in decoded:      # past the last frame, or the same frame twice
                continue
            jpeg, dec = r
            if window is not None and not (window[0] <= dec <= window[1]):
                continue
            asked.append(t); decoded.append(dec)
            content.append({"type": "input_text", "text": f"t_ms={dec}"})
            content.append({"type": "input_image", "image_url": VF.data_url(jpeg), "detail": detail})
        return content, asked, decoded

    def extract(self, rel: str, client: ModelClient, model: str, boundaries: list[int] | None = None, force=False,
                required_ts: list[int] | None = None, detail: str = "low",
                window: tuple[int, int] | None = None) -> dict:
        hit = None if force else self.get(rel, window)
        if self.covers(hit, required_ts, detail, window):
            return hit
        from ..agent.model_client import OutputCutOff
        p = self.root / rel
        local = {"media_path": rel, "sha256": sha256(p), "prompt_version": PROMPT_VERSION, "prompt_sha": self.prompt_sha,
                 "model": model}
        probed, ffmpeg, pil = {}, {}, {}
        retried = None
        if p.suffix.lower() in (".mp4", ".mov", ".webm"):
            probed = VF.probe(p)                       # duration_ms, width, height, has_audio
            local["kind"] = "video"
            if window is not None:
                local["served_window_ms"] = [int(window[0]), int(window[1])]
                ts = VF.pick_window_timestamps(window[0], window[1], probed.get("frame_duration_ms", 40))
                ts = sorted(set(ts) | {int(t) for t in (required_ts or []) if window[0] <= t <= window[1]})
            else:
                ts = VF.pick_timestamps(probed["duration_ms"], boundaries or [], required=required_ts)
            attempts = [ts, thin(ts, required_ts or [], 8)]
        else:
            from PIL import Image
            with Image.open(p) as im:
                pil = {"width": im.width, "height": im.height}
            local["kind"] = "image"
            attempts = [None]
        facts = None
        for i, ts_try in enumerate(attempts):
            if ts_try is None:
                content = [{"type": "input_text", "text": "Still image (t_ms=0)."},
                           {"type": "input_image", "image_url": VF.data_url(VF.image_jpeg(p)), "detail": "high"}]
                decoded = [0]
            else:
                content, asked, decoded = self._video_content(p, probed["duration_ms"], ts_try, detail, window)
                ffmpeg = {"requested_timestamps_ms": asked, "frame_timestamps_ms": decoded, "frame_detail": detail,
                          "required_timestamps_ms": sorted(required_ts or [])}
            try:
                facts, _ = client.json(model, [{"role": "user", "content": content}], FACTS_SCHEMA, instructions=self.prompt,
                                       purpose="creative_facts")
                break
            except OutputCutOff as e:
                retried = f"attempt {i + 1} with {len(decoded)} frames cut off ({e})"
                if i + 1 == len(attempts) or len(attempts[i + 1] or []) >= len(ts_try or []):
                    return {"media_path": rel, "error": f"facts output cut off: {retried}"}
        model_keys = list(facts)
        sent = set(decoded)
        stray = [f.get("t_ms") for f in facts.get("frames", []) if f.get("t_ms") not in sent]
        facts["frames"] = [f for f in facts.get("frames", []) if f.get("t_ms") in sent]   # drop frames never sent
        facts.update(local); facts.update(probed); facts.update(pil); facts.update(ffmpeg)
        facts["provenance"] = {"model": model_keys, "ffprobe": list(probed), "ffmpeg": list(ffmpeg), "pil": list(pil),
                               "local": list(local), "dropped_stray_frames_t_ms": stray, "retry": retried}
        cp = self.cache_path(rel, window); cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        return facts
