#!/usr/bin/env python3
"""SessionStart(clear) hook, registered with asyncRewake: start a turn right after /clear with no user input.

A hook with asyncRewake that exits 2 wakes the model with its stderr. That text is the rules and the saved open
tasks of this device (resume_lib.list_message), and the sections handed over whole go into the shown record, so
the save hook later replaces exactly those. Quiet (exit 0, no output) when there is nothing to continue, on any
start that is not a clear, with the option resume_hooks off, while the personal clear-resume-wake.sh is
registered, and on any error.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resume_lib as lib  # noqa: E402  # sys.path above

INTRO = "[clear-resume] /clear 직후 훅이 시작한 턴이다. 사용자 입력은 없었다."


def message(data: dict[str, Any]) -> tuple[str, Path, tuple[lib.Section, ...]] | None:
    if data.get("source") != "clear" or not lib.enabled() or lib.personal("wake"):
        return None
    project = lib.project_of(data)
    handoff = project / "HANDOFF.md" if project else None
    if handoff is None or not handoff.is_file():
        return None
    framed = lib.list_message(handoff, lib.own_sections(handoff))
    if framed is None:
        return None
    text, whole = framed
    return "\n".join((INTRO, lib.RULES, text)), handoff, whole


def main() -> int:
    data = lib.read_input()
    if data is None:
        return 0
    found = message(data)
    if found is None:
        return 0
    text, handoff, whole = found
    lib.record_shown(str(data.get("session_id") or "unknown"), handoff, whole)
    sys.stderr.write(text + "\n")
    return 2


if __name__ == "__main__":
    try:
        code = main()
    except Exception as exc:  # noqa: BLE001  # fail-open: a broken wake must never get in the way of /clear
        lib.log_error("wake", exc)
        code = 0
    sys.exit(code)
