import json
import sys
from pathlib import Path
from types import SimpleNamespace

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from marketing_agent import __main__ as cli  # noqa: E402


def _setup_export(tmp_path, monkeypatch, approved_text, staged_changes):
    evaluation = tmp_path / "evaluation"
    evaluation.mkdir(parents=True)
    current = {
        "case_1|ad_1|scope_1": {"verdict": "fail", "method": "model:luna", "prompt_version": "judge-v5"},
        "case_2|ad_2|scope_2": {"verdict": "unknown", "method": "code:media"},
    }
    (evaluation / "creative_verdicts.json").write_text(json.dumps({"verdicts": current}), encoding="utf-8")

    staged = {}
    for key, item in current.items():
        case_id, line_key = key.split("|", 1)
        staged.setdefault(case_id, {})[line_key] = dict(item)
    for key, verdict in staged_changes.items():
        case_id, line_key = key.split("|", 1)
        staged[case_id][line_key]["verdict"] = verdict

    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "verdicts.json").write_text(json.dumps({"verdicts": staged, "cost": {"total_usd": 0}}), encoding="utf-8")
    approved_path = tmp_path / "approved.txt"
    approved_path.write_text(approved_text, encoding="utf-8")

    monkeypatch.setattr(cli, "CODE_DIR", tmp_path)
    monkeypatch.setattr(cli, "load_settings", lambda: SimpleNamespace(
        cfg={"models": {"creative": "luna"}, "creative_judge": {"split_model": "terra"}}))
    calls = []
    import marketing_agent.creative.service as service
    monkeypatch.setattr(service, "export_verdicts", lambda verdicts, meta: calls.append((verdicts, meta)) or "export.json")
    args = SimpleNamespace(run_dir=str(run_dir), expected_entries=2, approved_changes=str(approved_path))
    return args, calls


def test_matching_approved_diff_exports_and_allows_code_fail_without_prompt_version(monkeypatch, tmp_path):
    args, calls = _setup_export(tmp_path, monkeypatch,
                                "case_1|ad_1|scope_1: fail -> pass\n",
                                {"case_1|ad_1|scope_1": "pass"})
    assert cli.cmd_export_creatives(args) == 0
    assert len(calls) == 1


def test_export_stops_for_extra_or_missing_diff(monkeypatch, tmp_path):
    extra_args, extra_calls = _setup_export(tmp_path / "extra", monkeypatch,
                                            "case_1|ad_1|scope_1: fail -> pass\n",
                                            {"case_1|ad_1|scope_1": "pass",
                                             "case_2|ad_2|scope_2": "pass"})
    assert cli.cmd_export_creatives(extra_args) == 4
    assert extra_calls == []

    missing_args, missing_calls = _setup_export(tmp_path / "missing", monkeypatch,
                                                "case_1|ad_1|scope_1: fail -> pass\n"
                                                "case_2|ad_2|scope_2: unknown -> pass\n",
                                                {"case_1|ad_1|scope_1": "pass"})
    assert cli.cmd_export_creatives(missing_args) == 4
    assert missing_calls == []
