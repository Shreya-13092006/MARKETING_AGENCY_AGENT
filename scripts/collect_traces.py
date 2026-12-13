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
# Additional Claude Code sessions: copy only matching root-level JSONL files. Memory folders are excluded.
EXTRA_CLAUDE_PROJECTS = ["C--Users-shoer"]
MARKERS = ("hackerrank-orchestrate", "marketing_agent")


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
    files = set(proj.glob("*.jsonl")) | set(proj.glob("*/subagents/**/*.jsonl"))
    return sorted(f for f in files if "memory" not in {part.lower() for part in f.relative_to(proj).parts})


def mentions_repo(f: Path) -> bool:
    with open(f, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            lowered = line.lower()
            if any(m in lowered for m in MARKERS):
                return True
    return False


def extra_claude_files() -> tuple[list[tuple[Path, Path]], int]:
    """Return only matching root-level session JSONLs and the number of matching sessions."""
    out, sessions = [], 0
    for name in EXTRA_CLAUDE_PROJECTS:
        proj = HOME / ".claude" / "projects" / name
        if not proj.is_dir() or proj == claude_project_dir():
            continue
        for s in sorted(proj.glob("*.jsonl")):
            if "memory" in {part.lower() for part in s.relative_to(proj).parts}:
                continue
            if mentions_repo(s):
                sessions += 1
                out.append((s, proj.parent))
                subagents = (proj / s.stem / "subagents")
                if subagents.is_dir():
                    out += [
                        (f, proj.parent)
                        for f in sorted(subagents.rglob("*.jsonl"))
                        if "memory" not in {part.lower() for part in f.relative_to(proj).parts}
                    ]
    return out, sessions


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


def stage(files: list, base: Path | None, dest: Path, mails: list[str]) -> tuple[int, int, int, int]:
    """Fresh copy of files under dest, redacted. files: paths (relative to base) or (path, base) pairs.
    -> (files, keys, emails, invalid json lines)"""
    files = [f if isinstance(f, tuple) else (f, base) for f in files]
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    pats = [re.compile(re.escape(m), re.I) for m in mails]
    nk = ne = bad = 0
    for f, fbase in files:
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
        target = dest / f.relative_to(fbase)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="")
        assert not KEY.search(target.read_text(encoding="utf-8")), "a key survived redaction"
    return len(files), nk, ne, bad


def main() -> int:
    mails = emails()
    proj = claude_project_dir()
    extra, n_extra = extra_claude_files()
    # this repo's own project folder at the top of claude-code/; other project folders keep their folder name
    c = stage([(f, proj) for f in claude_files(proj)] + extra, None, OUT / "claude-code", mails)
    cx = codex_files()
    x = stage(cx, HOME / ".codex" / "sessions", OUT / "codex", mails) if cx else (0, 0, 0, 0)
    if not cx and (OUT / "codex").exists():
        shutil.rmtree(OUT / "codex")
    print(f"claude-code: {c[0]} files; {c[1]} keys redacted; {c[2]} emails redacted; {c[3]} invalid JSON lines")
    print(f"codex:       {x[0]} files; {x[1]} keys redacted; {x[2]} emails redacted; {x[3]} invalid JSON lines")
    print(f"extra Claude Code sessions matched ({', '.join(EXTRA_CLAUDE_PROJECTS)}, markers {', '.join(MARKERS)}): "
          f"{n_extra} sessions, {len(extra)} files")
    print(f"emails configured for redaction: {len(mails)}")
    if not mails:
        print("warning: no email configured (scripts/redact_emails.local or TRACE_REDACT_EMAILS)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
