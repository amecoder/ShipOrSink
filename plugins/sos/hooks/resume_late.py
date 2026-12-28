#!/usr/bin/env python3
"""SessionStart(startup|resume) hook, registered with asyncRewake: hand over the saved open tasks when the first
input after the desktop app cleared a conversation is a command.

A typed /clear makes the app stop an idle session. The next input starts a new one: no SessionStart:clear, so the
wake hook (resume_wake) never runs, and UserPromptSubmit does not fire for a local command such as
/reload-plugins, so neither does the first-prompt hook (resume_first). The person then sees an empty conversation.

This hook runs beside that start and watches the transcript for a short while. It wakes the model (exit 2, the
list on stderr) only when the conversation derives from a clear and a local command ran in it since this start,
with no text prompt, no reply and no SessionStart:clear. A command that is itself a prompt (a skill) starts its own
turn and leaves no local_command record. /clear and /sos-clear bring their own new conversation. One conversation
is handed the list once: this hook and resume_first claim it (resume_lib.claim), and the first to do so wins.

No personal hook does this job, so it does not step back for them. A personal first-prompt hook knows no claim: a
prompt typed in the seconds between this wake and the first reply gets the list from it once more. Off with the
option resume_hooks. Quiet (exit 0, no output) in every other case and on any error.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resume_lib as lib  # noqa: E402  # sys.path above
from resume_first import derived_by_clear, holds  # noqa: E402  # sys.path above

WAIT = 60.0  # seconds a start is watched; hooks.json allows more
GRACE = 2.0  # after the command: a text typed right behind it goes first
STEP = 0.25
SLACK = 10.0  # the command may be recorded just before this hook starts
HEAD_ROWS = 5  # derived-from is among the first records: with this many and none, it is an ordinary session
COMMAND = re.compile(r"\s*<command-name>\s*(/[^<\s]+)")
OWN_CLEAR = frozenset({"/clear", "/sos-clear"})
INTRO = (
    "[clear-resume] 앱에서 세션을 끄고 대화를 비운 뒤 첫 입력이 명령이라 훅이 시작한 턴이다. 비울 때 시작 "
    "훅이 오지 않았고 명령에는 목록이 붙지 않아서, 저장된 열린 작업을 지금 붙였다. 사용자가 글을 보낸 것은 아니다."
)


def rows_of(transcript: str) -> list[dict[str, Any]] | None:
    """The transcript's records, or None while its last line is still being written."""
    out = []
    with open(transcript, encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            if not raw.endswith("\n"):
                return None
            try:
                row = json.loads(raw)
            except ValueError:
                continue
            if isinstance(row, dict):
                out.append(row)
    return out


def text_of(row: dict[str, Any]) -> str:
    message = row.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, list):
        parts = [p.get("text") for p in content if isinstance(p, dict)]
        return "\n".join(p for p in parts if isinstance(p, str))
    return content if isinstance(content, str) else ""


def verdict(transcript: str, started: float) -> bool | None:
    """True: only local commands ran. False: leave this conversation alone. None: nothing typed yet, or a command
    with no result yet (still running, or a prompt command whose turn has not answered)."""
    rows = rows_of(transcript) if os.path.isfile(transcript) else None
    if rows is None:
        return None
    if not derived_by_clear(transcript):
        return False if len(rows) >= HEAD_ROWS else None
    if holds(transcript, '"type":"assistant"') or holds(
        transcript, '"hookName":"SessionStart:clear"'
    ):
        return False
    ran, waiting = False, False
    for row in rows:
        if row.get("type") == "system" and row.get("subtype") == "local_command":
            at = lib.parse_time(row.get("timestamp"))
            ran = ran or (at is not None and at.timestamp() >= started - SLACK)
            waiting = False
        if row.get("type") != "user" or row.get("isMeta"):
            continue
        command = COMMAND.match(text_of(row))
        if command is None or command.group(1) in OWN_CLEAR:
            return False
        waiting = True
    return True if ran and not waiting else None


def command_first(transcript: str, wait: float) -> bool:
    started = time.time()
    end = time.monotonic() + wait
    while True:
        said = verdict(transcript, started)
        if said:
            time.sleep(min(GRACE, wait / 4))
            said = verdict(transcript, started)
            if said:
                return True
        if said is False or time.monotonic() >= end:
            return False
        time.sleep(STEP)


def main() -> int:
    data = lib.read_input()
    if (
        data is None
        or data.get("source") not in ("startup", "resume")
        or os.environ.get("CLAUDE_CODE_ENTRYPOINT") != "claude-desktop"
        or not lib.enabled()
    ):
        return 0
    transcript = str(data.get("transcript_path") or "")
    project = lib.project_of(data)
    handoff = project / "HANDOFF.md" if project else None
    if not transcript or handoff is None or not handoff.is_file():
        return 0
    framed = lib.list_message(handoff, lib.own_sections(handoff))
    if framed is None:
        return 0
    if not command_first(
        transcript, float(os.environ.get("SOS_RESUME_LATE_WAIT") or WAIT)
    ):
        return 0
    text, whole = framed
    sid = str(data.get("session_id") or "")
    if lib.claim(sid, "late") != ("late", True):
        return 0
    lib.record_shown(sid, handoff, whole)
    lib.log("late", sid, "woke command-first")
    sys.stderr.write("\n".join((INTRO, lib.RULES, text)) + "\n")
    return 2


if __name__ == "__main__":
    try:
        code = main()
    except Exception as exc:  # noqa: BLE001  # fail-open: a broken wake must never get in the way of a start
        lib.log_error("late", exc)
        code = 0
    sys.exit(code)
