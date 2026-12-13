"""ffmpeg/ffprobe helpers: duration, audio presence, and JPEG frames at chosen timestamps."""
from __future__ import annotations

import base64
import io
import json
import re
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
    rate = v.get("avg_frame_rate") or v.get("r_frame_rate") or "25/1"
    try:
        num, den = (float(x) for x in rate.split("/", 1))
        frame_duration_ms = max(1, int(round(1000 * den / num))) if num else 40
    except (ValueError, ZeroDivisionError):
        frame_duration_ms = 40
    return {"duration_ms": int(float(j["format"]["duration"]) * 1000), "width": v.get("width"), "height": v.get("height"),
            "frame_duration_ms": frame_duration_ms,
            "has_audio": any(s.get("codec_type") == "audio" for s in j.get("streams", []))}


PTS = re.compile(r"pts_time:\s*(-?[0-9.]+)")


def frame_jpeg(path: Path, t_ms: int, max_side: int = 768) -> tuple[bytes, int] | None:
    """JPEG of the first frame decoded at or after t_ms, with that frame's actual timestamp in ms.

    -copyts keeps the file's own clock so showinfo's pts_time is the real position (a seek to 2501 ms
    decodes the 2533 ms frame at 30 fps). Returns None when no frame decodes (a seek past the last frame)."""
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-copyts", "-ss", f"{t_ms / 1000:.3f}", "-i", str(path), "-frames:v", "1",
           "-vf", f"showinfo,scale='min({max_side},iw)':-2", "-f", "image2", "-vcodec", "mjpeg", "pipe:1"]
    r = subprocess.run(cmd, capture_output=True)   # ffmpeg exits non-zero when nothing decodes past the end
    m = PTS.search(r.stderr.decode("utf-8", "replace"))
    if not r.stdout or not m:
        return None
    return r.stdout, int(round(float(m.group(1)) * 1000))


def image_jpeg(path: Path, max_side: int = 1024) -> bytes:
    from PIL import Image
    im = Image.open(path)
    im = im.convert("RGB")
    im.thumbnail((max_side, max_side))
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def data_url(jpeg: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()


def pick_timestamps(duration_ms: int, boundaries: list[int], n_even: int = 6, required: list[int] | None = None) -> list[int]:
    """Frames to describe: just after each segment boundary, evenly spaced points and the end.
    `required` timestamps (e.g. 0, 500, 1000 ms for first-second rules) are always kept."""
    ts = {min(250, duration_ms // 2)}
    ts |= {int(duration_ms * (i + 0.5) / n_even) for i in range(n_even)}
    ts |= {min(max(b + 250, 0), duration_ms - 100) for b in boundaries if b < duration_ms}
    ts.add(max(duration_ms - 300, 0))
    req = sorted({min(max(r, 0), max(duration_ms - 1, 0)) for r in (required or [])})
    out = []
    for t in sorted(ts):
        if all(abs(t - r) >= 250 for r in req) and (not out or t - out[-1] >= 400):
            out.append(t)
    out = out[:14 - len(req)]
    return sorted(set(out) | set(req))


def pick_window_timestamps(start_ms: int, end_ms: int, frame_duration_ms: int = 40,
                           step_ms: int = 1000) -> list[int]:
    """Sample only [start_ms, end_ms]: first frame, roughly one per second, and a near-final frame."""
    start_ms, end_ms = int(start_ms), int(end_ms)
    if start_ms < 0 or end_ms < start_ms:
        raise ValueError("served video window must have 0 <= start_ms <= end_ms")
    if start_ms == end_ms:
        return [start_ms]
    last = max(start_ms, end_ms - max(int(frame_duration_ms), 1))
    return sorted({start_ms, last, *range(start_ms + step_ms, end_ms, step_ms)})
