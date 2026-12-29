#!/usr/bin/env python3
"""The uncommitted changes that are the user's own, for the checks that refuse a dirty work tree
(sos_evidence, sos_effects, the stealth merge gate).

Hooks write records into the work tree when a session ends or is cleared, so a run that clears its
conversation would always find the tree dirty. Two records do not count:
- HANDOFF.md at the repository root, not staged, when it is what a save hook writes: only its open-tasks block
  differs from the committed file, or a new file holds "# HANDOFF" and the block.
- untracked session records under .claude/sessions/ (.gitignore, *.md, raw/*.jsonl).
Anything else is reported, a HANDOFF.md the user edited outside the block included.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

HANDOFF = "HANDOFF.md"
START = "<!-- open-tasks:start -->"
END = "<!-- open-tasks:end -->"
NEW_FILE = "# HANDOFF\n\n"  # what stands before the block in a file a hook made
SESSION_RECORD = re.compile(
    r"\.claude/sessions/(?:\.gitignore|[^/]+\.md|raw/[^/]+\.jsonl)"
)


def _git(root: Path, *args: str) -> str | None:
    """Raw stdout: a porcelain status line may start with a blank, which must stay."""
    try:
        out = subprocess.run(
            ("git", "-C", str(root), *args), capture_output=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.decode("utf-8", "surrogateescape")


def _split(text: str) -> tuple[str, str] | None:
    """(the text before the open-tasks block, the text after it), or None without one whole block."""
    lines = text.splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines) if line.rstrip("\n") == START]
    ends = [i for i, line in enumerate(lines) if line.rstrip("\n") == END]
    if len(starts) != 1 or len(ends) != 1 or ends[0] < starts[0]:
        return None
    return "".join(lines[: starts[0]]), "".join(lines[ends[0] + 1 :])


def _ending(sides: tuple[str, str]) -> tuple[str, str]:
    """With nothing but blank lines after the block, how many there are is the hooks' own: a first
    save ends the file with the block, a second one adds a blank line."""
    head, tail = sides
    return head, tail if tail.strip("\n") else ""


def _saved(committed: str) -> list[tuple[str, str]]:
    """What stands before and after the block once a save hook has written into `committed`: the
    block replaced, put ahead of the first "## " heading, or appended. The hooks write one blank line
    between the block and what follows it; everything else is kept to the letter."""
    there = _split(committed)
    if there:
        return [(there[0], "\n" + there[1].lstrip("\n"))]
    lines = committed.splitlines(keepends=True)
    head = next((i for i, line in enumerate(lines) if line.startswith("## ")), None)
    if head is not None:
        return [("".join(lines[:head]), "\n" + "".join(lines[head:]))]
    end = "" if committed.endswith("\n") or not committed else "\n"
    return [(committed + end + "\n", "")]


def _saved_list_only(root: Path, state: str) -> bool:
    path = root / HANDOFF
    if state not in ("??", " M") or path.is_symlink():
        return False
    try:
        now = _split(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError):
        return False
    if now is None:
        return False
    if state == "??":
        return _ending(now) == (NEW_FILE, "")
    committed = _git(root, "show", f"HEAD:{HANDOFF}")
    # read_text gives LF for CRLF, so the committed side does too
    if committed is None:
        return False
    return _ending(now) in map(_ending, _saved(committed.replace("\r\n", "\n")))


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
