"""Offline creative fact extraction (vision model), cached by file sha256 + prompt version.

Facts are descriptive only (what is visible / readable at which timestamp). Judging a placement rule
against them is a separate step (judge.py) so a cache hit never hides a rule."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ..agent.model_client import ModelClient, strict_schema
from . import video_frames as VF

PROMPT_VERSION = "facts-v1"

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


class CreativeFacts:
    def __init__(self, media_root: Path, cache_dir: Path, prompts_dir: Path):
        self.root, self.cache = Path(media_root), Path(cache_dir)
        self.prompt = (Path(prompts_dir) / "describe_creative.md").read_text(encoding="utf-8")

    def cache_path(self, rel: str) -> Path:
        return self.cache / f"{sha256(self.root / rel)[:24]}_{PROMPT_VERSION}.json"

    def get(self, rel: str) -> dict | None:
        p = self.root / rel
        if not p.exists():
            return {"media_path": rel, "error": "file missing"}
        cp = self.cache_path(rel)
        return json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else None

    def extract(self, rel: str, client: ModelClient, model: str, boundaries: list[int] | None = None, force=False) -> dict:
        if not force and (hit := self.get(rel)) is not None:
            return hit
        p = self.root / rel
        content = []
        meta = {"media_path": rel, "sha256": sha256(p), "prompt_version": PROMPT_VERSION, "model": model}
        if p.suffix.lower() in (".mp4", ".mov", ".webm"):
            info = VF.probe(p); meta.update(info, kind="video")
            ts = VF.pick_timestamps(info["duration_ms"], boundaries or [])
            content.append({"type": "input_text", "text": f"Video, {info['duration_ms']} ms long. Frames follow, each preceded by its timestamp."})
            for t in ts:
                content.append({"type": "input_text", "text": f"t_ms={t}"})
                content.append({"type": "input_image", "image_url": VF.data_url(VF.frame_jpeg(p, t)), "detail": "low"})
        else:
            meta["kind"] = "image"
            content.append({"type": "input_text", "text": "Still image (t_ms=0)."})
            content.append({"type": "input_image", "image_url": VF.data_url(VF.image_jpeg(p)), "detail": "high"})
        facts, _ = client.json(model, [{"role": "user", "content": content}], FACTS_SCHEMA, instructions=self.prompt,
                               purpose="creative_facts")
        facts.update(meta)
        cp = self.cache_path(rel); cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        return facts
