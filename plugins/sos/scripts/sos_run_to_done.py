#!/usr/bin/env python3
"""Approved work (docs/features/2026-12-28_run-to-done, 2026-12-28_one-switch). It only reads.

approved(): a document's frontmatter says `status: approved`; a stealth run starts only on documents that do
(sos_stealth.py). refusal(): sos_continue.py asks before a request that names a feature folder clears a conversation:
the folder is docs/features/<name> of this repository (any of its worktrees) and this session drives its stealth run,
whose start judged the documents and keeps them locked. It gives the reason word, None to go on.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

# Read by position, not as YAML. A line at the margin sits inside another value only when a quote or a bracket opened
# above it, so the mark counts when no word above it starts with one.
KEY = re.compile(r"[^\W\d][\w-]*:(\s|$)|- |#")
OPENS = re.compile(r"(^|\s)[\"'{\[]")
# a value that opens and closes on its own line: a simple quote, or a flow list or map with none of these or a comment inside
CLOSED = re.compile(
    r"""[^\W\d][\w-]*:\s+("[^"\\]*"|'[^']*'|\[(?:[^\[\]{}"'#]|(?<=[^\s\[,])#)*\]|\{(?:[^\[\]{}"'#]|(?<=[^\s{,])#)*\})\s*"""
)
SECONDS = 20
REASONS = {
    "feature-path": "준 폴더가 이 저장소의 docs/features/<이름> 이 아니다",
    "feature-run": "이 세션이 돌리는 스텔스의 기능 폴더가 아니다. 스텔스를 시작한 일만 이렇게 비운다",
}


def git(folder: Path, what: str) -> Path | None:
    run = subprocess.run(
        ["git", "-C", str(folder), "rev-parse", "--path-format=absolute", what],
        capture_output=True,
        text=True,
        timeout=SECONDS,
        check=False,
    )
    return Path(run.stdout.rstrip("\n")).resolve() if run.returncode == 0 else None


def in_place(folder: Path) -> bool:
    """True for docs/features/<name> of the session's repository, whichever worktree holds it."""
    top = git(folder, "--show-toplevel")
    if top is None or folder.parent != top / "docs" / "features":
        return False
    # the session's project, not where its shell has moved to
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())
    return git(folder, "--git-common-dir") == git(project, "--git-common-dir")


def head_value(doc: Path, key: str) -> str | None:
    """The value of `key:` in the frontmatter when it stands there once, above any value that could run over several
    lines and with nothing indented right under it. None otherwise."""
    try:
        lines = doc.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    if not lines or lines[0].strip() != "---":
        return None
    end = next((i for i, x in enumerate(lines[1:], 1) if x.strip() == "---"), 0)
    head = [x for x in lines[1:end] if x.strip()]
    any_spelling = re.compile(rf"[\"']?{re.escape(key)}[\"']?\s*:")
    at = next((i for i, x in enumerate(head) if any_spelling.match(x)), None)
    if at is None or not head[at].startswith(f"{key}: "):
        return None
    above, below = head[:at], head[at + 1 :]
    if any(
        OPENS.search(x)
        for x in above
        if not x.lstrip().startswith("#") and not CLOSED.fullmatch(x)
    ):
        return None
    if not all(KEY.match(x) for x in above if not x[0].isspace()):
        return None
    if below and below[0][0].isspace():
        return None  # an indented line right under it goes on with its value
    if any(any_spelling.match(x) for x in below):
        return None
    value = head[at].split(":", 1)[1].strip()
    return value[1:-1] if value[:1] in "\"'" and value[-1:] == value[:1] else value


def approved(doc: Path) -> bool:
    """The frontmatter says `status: approved`."""
    return head_value(doc, "status") == "approved"


def driven(folder: Path) -> bool:
    """This session drives an unpaused stealth run of that feature."""
    from sos_stealth import active, load  # pyright: ignore[reportMissingImports]  # it imports this module

    found = load(folder)
    top = git(folder, "--show-toplevel")
    if found is None or top is None or not active(found[1]):
        return False
    state = found[1]
    return (
        state.get("session_id") == os.environ.get("CLAUDE_CODE_SESSION_ID", "")
        and (top / str(state.get("feature_dir") or "")).resolve() == folder
    )


def refusal(given: str) -> str | None:
    """Why this folder's work may not clear the conversation (a key of REASONS), or None when it may."""
    folder = Path(given).resolve()
    # as given too: resolving takes `missing/..` away
    if not Path(given).is_dir() or not in_place(folder):
        return "feature-path"
    return None if driven(folder) else "feature-run"
