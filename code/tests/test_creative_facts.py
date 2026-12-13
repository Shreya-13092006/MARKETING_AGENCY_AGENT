"""Frame extraction and facts post-processing. Uses the real ffmpeg on a dataset video; the model is a fake."""
import shutil
import sys
from pathlib import Path

import pytest

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from marketing_agent.agent.model_client import OutputCutOff  # noqa: E402
from marketing_agent.creative import video_frames as VF  # noqa: E402
from marketing_agent.creative.creative_facts import CreativeFacts, thin  # noqa: E402

MEDIA = CODE.parent / "dataset"
VIDEO = "media/starbucks/scheduled-pickup-1094349916323568.mp4"
needs_ffmpeg = pytest.mark.skipif(not VF.have_ffmpeg() or not (MEDIA / VIDEO).exists(), reason="ffmpeg or media missing")


@needs_ffmpeg
def test_frame_jpeg_returns_decoded_time():
    jpeg, t = VF.frame_jpeg(MEDIA / VIDEO, 2501)
    assert jpeg[:2] == b"\xff\xd8" and t == 2533        # 30 fps: the next frame after 2501 ms
    assert VF.frame_jpeg(MEDIA / VIDEO, 0)[1] == 0
    assert VF.frame_jpeg(MEDIA / VIDEO, 9990) is None      # past the last frame


def test_thin_keeps_required():
    ts = [0, 250, 500, 833, 1000, 2501, 3250, 4168, 5836, 7503, 8050, 9171, 9705]
    out = thin(ts, [0, 500, 1000], 8)
    assert len(out) == 8 and {0, 500, 1000} <= set(out)


class Fake:
    def __init__(self, cut_first=False):
        self.calls, self.cut_first, self.sent = 0, cut_first, []

    def json(self, model, prompt, schema, **kw):
        self.calls += 1
        content = prompt[0]["content"]
        ts = [int(c["text"].split("=")[1]) for c in content if c["type"] == "input_text" and c["text"].startswith("t_ms=")]
        self.sent.append(ts)
        if self.cut_first and self.calls == 1:
            raise OutputCutOff("max_output_tokens")
        frames = [{"t_ms": t, "description": "d", "visible_text": []} for t in ts] + [{"t_ms": 1234, "description": "made up", "visible_text": []}]
        return {"summary": "s", "visible_text": [], "people": "", "products_and_variants": "", "setting": "", "brand_marks": "",
                "addresses_or_locations_shown": [], "text_language": "", "frames": frames}, None


@needs_ffmpeg
def test_decoded_timestamps_stored_and_stray_frames_dropped(tmp_path):
    (tmp_path / "describe_creative.md").write_text("p", encoding="utf-8")
    cf = CreativeFacts(MEDIA, tmp_path, tmp_path)
    f = cf.extract(VIDEO, Fake(), "gpt-6-luna", [0, 3000, 4000, 7800, 10005], required_ts=[0, 500, 1000], detail="high")
    assert {0, 500, 1000} <= set(f["frame_timestamps_ms"]) and 2533 in f["frame_timestamps_ms"]
    assert [fr["t_ms"] for fr in f["frames"]] == f["frame_timestamps_ms"]
    assert f["provenance"]["dropped_stray_frames_t_ms"] == [1234] and f["frame_detail"] == "high"
    assert cf.covers(f, [0, 500, 1000], "high") and not cf.covers(dict(f, frame_detail="low"), [], "high")


@needs_ffmpeg
def test_cut_off_retries_with_8_frames(tmp_path):
    (tmp_path / "describe_creative.md").write_text("p", encoding="utf-8")
    fake = Fake(cut_first=True)
    f = CreativeFacts(MEDIA, tmp_path, tmp_path).extract(VIDEO, fake, "gpt-6-luna", [0, 3000, 4000, 7800, 10005], required_ts=[0, 500, 1000])
    assert fake.calls == 2 and len(fake.sent[0]) > 8 and len(fake.sent[1]) == 8
    assert {0, 500, 1000} <= set(fake.sent[1]) and "cut off" in f["provenance"]["retry"]
