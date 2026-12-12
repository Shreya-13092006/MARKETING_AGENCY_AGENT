"""ffmpeg/ffprobe helpers: duration, audio presence, and JPEG frames at chosen timestamps."""
from __future__ import annotations

import base64
import io
import json
import shutil
import subprocess
from pathlib import Path


def have_ffmpeg() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
    return {"duration_ms": int(float(j["format"]["duration"]) * 1000), "width": v.get("width"), "height": v.get("height"),
            "has_audio": any(s.get("codec_type") == "audio" for s in j.get("streams", []))}


def frame_jpeg(path: Path, t_ms: int, max_side: int = 768) -> bytes:
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{t_ms / 1000:.3f}", "-i", str(path), "-frames:v", "1",
           "-vf", f"scale='min({max_side},iw)':-2", "-f", "image2", "-vcodec", "mjpeg", "pipe:1"]
    return subprocess.run(cmd, capture_output=True, check=True).stdout


def image_jpeg(path: Path, max_side: int = 1024) -> bytes:
    from PIL import Image
    im = Image.open(path)
    im = im.convert("RGB")
    im.thumbnail((max_side, max_side))
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def data_url(jpeg: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()


def pick_timestamps(duration_ms: int, boundaries: list[int], n_even: int = 6) -> list[int]:
    ts = {min(250, duration_ms // 2)}
    ts |= {int(duration_ms * (i + 0.5) / n_even) for i in range(n_even)}
    ts |= {min(max(b + 250, 0), duration_ms - 100) for b in boundaries if b < duration_ms}
    ts.add(max(duration_ms - 300, 0))
    out = []
    for t in sorted(ts):
        if not out or t - out[-1] >= 400:
            out.append(t)
    return out[:14]
