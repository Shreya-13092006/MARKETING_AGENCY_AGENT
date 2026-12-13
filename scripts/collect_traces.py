"""Stage coding-agent session traces for agent-trace.zip (see agent_trace_instructions.md).

- Claude Code: every *.jsonl in this repo's project folder under ~/.claude/projects/ (all sessions, all dates),
  plus subagent files (<session>/subagents/**/*.jsonl)       -> agent-trace/claude-code/
- Codex: every rollout-*.jsonl under ~/.codex/sessions/ whose session cwd is this repo -> agent-trace/codex/
- Redacts API keys (sk- followed by 20+ key characters) and the email addresses listed in
  scripts/redact_emails.local (one per line, git-ignored) or $TRACE_REDACT_EMAILS (comma-separated),
  in the copies only. The originals are never written.
- Prints counts only, never matched text.

Run from anywhere:  python scripts/collect_traces.py
Re-run after closing the coding session so the copy includes its final messages."""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "agent-trace"
HOME = Path(os.environ.get("USERPROFILE") or Path.home())
KEY = re.compile(r"sk-[A-Za-z0-9_-]{20,}")


def emails() -> list[str]:
    found = [e.strip() for e in os.environ.get("TRACE_REDACT_EMAILS", "").split(",") if e.strip()]
    local = REPO / "scripts" / "redact_emails.local"
    if local.exists():
        found += [l.strip() for l in local.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    return sorted(set(found), key=len, reverse=True)


def claude_project_dir() -> Path:
    """Claude Code names the project folder after the checkout path with every non-alphanumeric character as '-'."""
    return HOME / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(REPO))


def claude_files(proj: Path) -> list[Path]:
    if not proj.is_dir():
        return []
    return sorted(set(proj.glob("*.jsonl")) | set(proj.glob("*/subagents/**/*.jsonl")))


def norm(p: str) -> str:
    return os.path.normcase(os.path.normpath(p)).rstrip("\\/")


def codex_files() -> list[Path]:
    """Rollouts whose session_meta (or any early turn) records this repo as its cwd."""
    root = HOME / ".codex" / "sessions"
    if not root.is_dir():
        return []
    repo, out = norm(str(REPO)), []
    for f in sorted(root.rglob("rollout-*.jsonl")):
        try:
            with open(f, encoding="utf-8") as fh:
                for i, line in enumerate(fh):
                    if i > 50:
                        break
                    try:
                        cwd = (json.loads(line).get("payload") or {}).get("cwd")
                    except (json.JSONDecodeError, AttributeError):
                        continue
                    if cwd and (norm(cwd) == repo or norm(cwd).startswith(repo + os.sep)):
                        out.append(f)
                        break
        except OSError:
            continue
    return out


def stage(files: list[Path], base: Path, dest: Path, mails: list[str]) -> tuple[int, int, int, int]:
    """Fresh copy of files under dest (relative to base), redacted. -> (files, keys, emails, invalid json lines)"""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    pats = [re.compile(re.escape(m), re.I) for m in mails]
    nk = ne = bad = 0
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        text, k = KEY.subn("sk-REDACTED", text)
        nk += k
        for p in pats:
            text, e = p.subn("[REDACTED_EMAIL]", text)
            ne += e
        for line in text.splitlines():
            if line.strip():
                try:
                    json.loads(line)
                except json.JSONDecodeError:
                    bad += 1
        target = dest / f.relative_to(base)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="")
        assert not KEY.search(target.read_text(encoding="utf-8")), "a key survived redaction"
    return len(files), nk, ne, bad


def main() -> int:
    mails = emails()
    proj = claude_project_dir()
    c = stage(claude_files(proj), proj, OUT / "claude-code", mails)
    cx = codex_files()
    x = stage(cx, HOME / ".codex" / "sessions", OUT / "codex", mails) if cx else (0, 0, 0, 0)
    if not cx and (OUT / "codex").exists():
        shutil.rmtree(OUT / "codex")
    print(f"claude-code: {c[0]} files; {c[1]} keys redacted; {c[2]} emails redacted; {c[3]} invalid JSON lines")
    print(f"codex:       {x[0]} files; {x[1]} keys redacted; {x[2]} emails redacted; {x[3]} invalid JSON lines")
    print(f"emails configured for redaction: {len(mails)}")
    if not mails:
        print("warning: no email configured (scripts/redact_emails.local or TRACE_REDACT_EMAILS)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
