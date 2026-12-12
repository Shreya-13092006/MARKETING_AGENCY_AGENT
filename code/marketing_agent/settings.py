"""Paths and configuration. Environment variables win; defaults are repository-relative."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

CODE_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = CODE_DIR.parent


KEY_SOURCE = "unset"


def _load_dotenv():
    """code/.env wins over a key already in the shell (a stale shell key must not shadow the rotated one);
    a repo-root .env only fills gaps. Records where OPENAI_API_KEY came from, never its value."""
    global KEY_SOURCE
    if os.environ.get("OPENAI_API_KEY"):
        KEY_SOURCE = "environment"
    try:
        from dotenv import dotenv_values
    except ImportError:
        return
    for p, override in ((CODE_DIR / ".env", True), (REPO_DIR / ".env", False)):
        if not p.exists():
            continue
        for k, v in dotenv_values(p).items():
            if v and (override or not os.environ.get(k)):
                os.environ[k] = v
                if k == "OPENAI_API_KEY":
                    KEY_SOURCE = f"{p.parent.name}/{p.name}"


@dataclass
class Settings:
    dataset_dir: Path
    media_dir: Path
    creative_cache_dir: Path
    runs_dir: Path
    cfg: dict = field(default_factory=dict)

    @property
    def prompts_dir(self) -> Path:
        return Path(__file__).resolve().parent / "prompts"


def load_settings(config_path: Path | None = None) -> Settings:
    _load_dotenv()
    env = lambda k, d: Path(os.environ[k]).expanduser() if os.environ.get(k) else d  # noqa: E731
    dataset = env("DATASET_DIR", REPO_DIR / "dataset")
    s = Settings(
        dataset_dir=dataset,
        media_dir=env("MEDIA_DIR", dataset),  # ads.media_path already starts with media/
        creative_cache_dir=env("CREATIVE_CACHE_DIR", CODE_DIR / "creative_cache"),
        runs_dir=env("RUNS_DIR", CODE_DIR / "runs"),
    )
    missing = [n for n in ("ads.sqlite", "case_scopes.sqlite", "delivery_report.sqlite", "outcome_reports.sqlite",
                           "secondary_reports.sqlite", "ad_limits.sqlite", "ab_tests.sqlite",
                           "video_segment_metrics.sqlite", "marketing_requests.csv") if not (dataset / n).exists()]
    if missing:
        raise SystemExit(f"DATASET_DIR={dataset} is missing: {', '.join(missing)}")
    cfg_file = config_path or (CODE_DIR / "config.yaml")
    s.cfg = yaml.safe_load(cfg_file.read_text(encoding="utf-8"))
    if os.environ.get("RUN_BUDGET_USD"):
        s.cfg["budget"]["run_cap_usd"] = float(os.environ["RUN_BUDGET_USD"])
    return s
