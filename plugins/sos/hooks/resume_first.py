#!/usr/bin/env python3
"""UserPromptSubmit hook: on the first prompt of a session the desktop app made by clearing without the /clear
command, attach this device's saved open tasks so the session continues.

The app clears in process only while background work, a schedule or a /loop is alive; then SessionStart:clear comes
and the wake hook starts a turn. Otherwise it stops the session and starts a new one when the first prompt arrives:
no SessionStart:clear and nothing to wake. Two ways to recognise that first prompt:

- The transcript exists: it starts with derived-from via clear, has no SessionStart:clear record (the wake hook
  owns those) and no assistant reply yet.
- No transcript yet (the file usually appears after this hook ran): the session runs in the desktop app and
  HANDOFF.md holds a list of this device, saved by a session that ended without /clear, that no session has been
  handed yet (the shown record). A brand-new session looks the same, so the text says so.

What is attached goes into the shown record. Each decision on a derived session is one line in resume.log. Off with
the option resume_hooks; steps back while the personal clear-resume-first-prompt.sh is registered. Fail-open: any
error exits 0 with no output.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resume_lib as lib  # noqa: E402  # sys.path above

HEAD_LINES = 20
INTRO_CLEARED = (
    "[clear-resume] 앱에서 세션을 끄고 대화를 비운 뒤 받은 첫 글이다. 비울 때 시작 훅이 오지 않아 깨우기 "
    "훅이 돌지 못했고, 대신 이 글에 저장된 열린 작업을 붙였다."
)
INTRO_UNSEEN = (
    "[clear-resume] 앱 세션의 첫 글이고, /clear 없이 끝난 세션이 저장한 열린 작업을 아직 어느 세션에도 "
    "보여 주지 않았다. 앱이 세션을 끄고 대화를 비운 경우로 보고 그 목록을 붙였다. 새로 연 세션일 수도 있다."
)
FIRST_RULE = (
    "- 사용자 첫 글이 먼저다. 첫 글이 이어 가라는 뜻(이어서·진행해·계속 등)이거나 뜻이 분명하지 않으면 아래 "
    "규칙대로 이어 간다. 다른 요청이면 그 요청을 하고, 답 끝 열린 작업에 아래 목록을 합쳐 보여 준다."
)


def derived_by_clear(transcript: str) -> bool:
    with open(transcript, encoding="utf-8", errors="replace") as fh:
        for n, raw in enumerate(fh):
            if n >= HEAD_LINES:
                return False
            if '"derived-from"' not in raw:
                continue
            try:
                rec = json.loads(raw)
            except ValueError:
                continue
            sessions = rec.get("sessions") if isinstance(rec, dict) else None
            if isinstance(sessions, list) and any(
                isinstance(s, dict) and s.get("via") == "clear" for s in sessions
            ):
                return True
    return False


def holds(transcript: str, needle: str) -> bool:
    with open(transcript, encoding="utf-8", errors="replace") as fh:
        return any(needle in raw for raw in fh)


def unseen_closed(handoff: Path) -> tuple[lib.Section, ...]:
    """This device's lists saved by a session that ended without /clear and handed to no session yet: the only
    ones the no-transcript way attaches (an already shown or /clear-saved list is not attached again)."""
    seen = lib.shown_anywhere(handoff)
    if seen is None:
        return ()
    return tuple(
        s
        for s in lib.own_sections(handoff)
        if not s.loose
        and s.body
        and "(닫힘" in s.body[0]
        and s.has_items()
        and s.key not in seen
    )


def which(
    transcript: str, handoff: Path, sid: str
) -> tuple[str, str, tuple[lib.Section, ...]] | None:
    """(intro, decision, sections to attach) when this prompt gets a list, else None (logged on a derived session)."""
    if os.path.isfile(transcript):
        if not derived_by_clear(transcript) or holds(transcript, '"type":"assistant"'):
            return None  # an ordinary session, or a later prompt: no log line
        if holds(transcript, '"hookName":"SessionStart:clear"'):
            lib.log("first-prompt", sid, "skip clear-command")
            return None
        if not handoff.is_file():
            lib.log("first-prompt", sid, "skip no-handoff")
            return None
        return INTRO_CLEARED, "injected", lib.own_sections(handoff)
    unseen = unseen_closed(handoff) if handoff.is_file() else ()
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT") != "claude-desktop" or not unseen:
        lib.log("first-prompt", sid, "skip no-transcript")
        return None
    return INTRO_UNSEEN, "injected unseen-save", unseen


def late_wake_has(transcript: str, sid: str) -> bool:
    """Whether resume_late already woke this conversation with the list; else the claim is this prompt's, so it
    will not. Only the desktop app's cleared (or not yet written) conversations are claimed."""
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT") != "claude-desktop":
        return False
    if os.path.isfile(transcript) and (
        not derived_by_clear(transcript) or holds(transcript, '"type":"assistant"')
    ):
        return False
    claimed = lib.claim(sid, "first")
    return claimed is not None and claimed[0] == "late"


def main() -> None:
    data = lib.read_input()
    if data is None or not lib.enabled():
        return
    transcript = str(data.get("transcript_path") or "")
    # before stepping back: with the personal hook too, a prompt that came first keeps resume_late quiet
    if transcript and late_wake_has(transcript, str(data.get("session_id") or "")):
        lib.log("first-prompt", str(data.get("session_id") or ""), "skip late-wake")
        return
    if lib.personal("first"):
        return
    project = lib.project_of(data)
    if not transcript or project is None:
        return
    sid = str(data.get("session_id") or "")
    handoff = project / "HANDOFF.md"
    picked = which(transcript, handoff, sid)
    if picked is None:
        return
    framed = lib.list_message(handoff, picked[2])
    if framed is None:
        lib.log("first-prompt", sid, "skip empty-list")
        return
    text, whole = framed
    context = "\n".join((picked[0], FIRST_RULE, lib.RULES, text))
    out = {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context,
        }
    }
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    lib.record_shown(sid or "unknown", handoff, whole)
    lib.log("first-prompt", sid, picked[1])


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001  # fail-open: a broken hook must never block a prompt
        lib.log_error("first", exc)
    sys.exit(0)
