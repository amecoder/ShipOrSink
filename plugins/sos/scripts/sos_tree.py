#!/usr/bin/env python3
"""The uncommitted changes that are the user's own, for the checks that refuse a dirty work tree
(sos_evidence, sos_effects, the stealth merge gate).

Hooks write records into the work tree when a session ends or is cleared, so a run that clears its
conversation would always find the tree dirty. Two records do not count:
- HANDOFF.md at the repository root, not staged, when only its open-tasks block differs: every non-blank line
  outside the block is the committed one, or "# HANDOFF" alone for a new file (what the save hooks write).
- untracked session records under .claude/sessions/ (.gitignore, *.md, raw/).
Anything else is reported, a HANDOFF.md the user edited outside the block included.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

HANDOFF = "HANDOFF.md"
START = "<!-- open-tasks:start -->"
END = "<!-- open-tasks:end -->"
NEW_FILE = ("# HANDOFF",)
SESSION_RECORD = re.compile(r"\.claude/sessions/(?:\.gitignore|[^/]+\.md|raw/.+)")


def _git(root: Path, *args: str) -> str | None:
    """Raw stdout: a porcelain status line may start with a blank, which must stay."""
    try:
        out = subprocess.run(
            ("git", "-C", str(root), *args), capture_output=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.decode("utf-8", "surrogateescape")


def _outside(text: str) -> tuple[tuple[str, ...], bool]:
    """(the non-blank lines outside the open-tasks block, whether there is one whole block)."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line == START]
    ends = [i for i, line in enumerate(lines) if line == END]
    block = len(starts) == 1 and len(ends) == 1 and starts[0] < ends[0]
    rest = lines[: starts[0]] + lines[ends[0] + 1 :] if block else lines
    return tuple(line for line in rest if line.strip()), block


def _saved_list_only(root: Path, state: str) -> bool:
    path = root / HANDOFF
    if state not in ("??", " M") or path.is_symlink():
        return False
    try:
        now, block = _outside(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError):
        return False
    if not block:
        return False
    if state == "??":
        return now == NEW_FILE
    committed = _git(root, "show", f"HEAD:{HANDOFF}")
    return committed is not None and now in (
        _outside(committed)[0],
        # the committed file had no list yet and the hook appended one
        tuple(line for line in committed.splitlines() if line.strip()),
    )


def own_changes(root: Path) -> list[str] | None:
    """The `git status` entries ("XY path") that are not hook records, or None when git status failed."""
    out = _git(root, "status", "--porcelain", "-z", "--untracked-files=all")
    if out is None:
        return None
    changes: list[str] = []
    fields = iter(out.split("\0"))
    for entry in fields:
        if not entry:
            continue
        state, path = entry[:2], entry[3:]
        if "R" in state or "C" in state:
            next(fields, None)  # the path it was renamed or copied from
        if state == "??" and SESSION_RECORD.fullmatch(path):
            continue
        if path == HANDOFF and _saved_list_only(root, state):
            continue
        changes.append(entry)
    return changes
