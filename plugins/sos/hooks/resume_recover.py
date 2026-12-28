#!/usr/bin/env python3
"""SessionStart(compact|clear) hook: stdout goes into the fresh context — restore the working state.

It prints HANDOFF.md's current-state head (everything before the second "## " heading outside the open-tasks block,
at most HEAD_MAX lines) with the block narrowed to this device's sections, then the trailing sections a new
conversation needs most (Blocked / Next Actions / Key Decisions / 주의/함정, at most TAIL_MAX lines), then the git
branch, short status and last commits. Off with the option resume_hooks; steps back while the personal
session-compact-recover.sh is registered. Fail-open: any error exits 0 with no output.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resume_lib as lib  # noqa: E402  # sys.path above

SOURCES = frozenset({"compact", "clear"})
HEAD_MAX = 60
TAIL_MAX = 80
STATUS_MAX = 20
KEY_HEADING = re.compile(r"^## (Blocked|Next Actions|Key Decisions|주의/함정)")
GIT_SECONDS = 5
REMINDER = (
    "규칙 리마인더: HANDOFF.md 가 있으면 먼저 읽는다. 프로젝트 CLAUDE.md 규칙을 따른다."
)


def narrowed(text: str, dev: str) -> str:
    """The file with its open-tasks block holding only this device's and unmarked sections."""
    inner = lib.inner_of(text)
    if inner is None:
        return text
    kept = lib.visible(lib.sections_in(inner), dev)
    lines = [line for s in kept for line in (*s.lines(), "")]
    head, rest = text.split(lib.START, 1)
    tail = rest.split(lib.END, 1)[1]
    return head + "\n".join((lib.START, lib.TITLE, "", *lines, lib.END)) + tail


def head_of(lines: list[str]) -> list[str]:
    out: list[str] = []
    headings = 0
    in_block = False
    for n, line in enumerate(lines, 1):
        if lib.START in line:
            in_block = True
        if line.startswith("## ") and not in_block:
            headings += 1
        if headings >= 2 or n > HEAD_MAX:
            break
        out.append(line)
        if lib.END in line:
            in_block = False
    return out


def tail_of(lines: list[str]) -> list[str]:
    at = next((i for i, line in enumerate(lines) if KEY_HEADING.match(line)), None)
    return [] if at is None else lines[at : at + TAIL_MAX]


def git(project: Path, *args: str) -> str:
    try:
        run = subprocess.run(
            ["git", "-C", str(project), *args],
            capture_output=True,
            text=True,
            timeout=GIT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return run.stdout if run.returncode == 0 else ""


def report(project: Path) -> list[str]:
    out = ["[compact-recovery] 컴팩션이나 /clear 직후 자동으로 넣은 복구 정보:"]
    handoff = project / "HANDOFF.md"
    if handoff.is_file():
        lines = narrowed(
            handoff.read_text(encoding="utf-8", errors="replace"), lib.device()
        ).splitlines()
        out += ["--- HANDOFF.md 발췌 (기록 시점 기준) ---", *head_of(lines), ""]
        tail = tail_of(lines)
        if tail:
            out += [
                "--- HANDOFF.md 핵심 섹션 (Blocked / Next Actions / Key Decisions / 주의·함정) ---",
                *tail,
                "",
            ]
    if git(project, "rev-parse", "--is-inside-work-tree").strip() == "true":
        out.append(f"--- git: {git(project, 'branch', '--show-current').strip()} ---")
        out += git(project, "status", "--short").splitlines()[:STATUS_MAX]
        out += git(project, "log", "--oneline", "-5").splitlines()
    out.append(REMINDER)
    return out


def main() -> None:
    data = lib.read_input()
    if (
        data is None
        or data.get("source") not in SOURCES
        or not lib.enabled()
        or lib.personal("recover")
    ):
        return
    project = lib.project_of(data)
    if project is None:
        return
    sys.stdout.write("\n".join(report(project)) + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001  # fail-open: a broken recovery must never block the session start
        lib.log_error("recover", exc)
    sys.exit(0)
