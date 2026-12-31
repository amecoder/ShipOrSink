#!/usr/bin/env python3
from __future__ import annotations

# A stealth run that clears its conversation and goes on in the next one
# (docs/features/2026-12-28_one-switch), only with the option run_to_done on.
#   clear_step()  called by the Stop hook (stealth_loop): when usage reaches
#                 context_guard_pct it has the model ask the sos-continue mod for
#                 a clear, once per task stage, and lets the turn end when the
#                 mod took it. The mod clears after the turn; when it does not,
#                 it sends a prompt (RUN_NOTE) and the run goes on.
#   end           SessionEnd(clear): the session that drives the run leaves a
#                 mark in the state: who, which worktree, when.
#   start         SessionStart(clear): a session that starts in that worktree
#                 right after, under the same Claude Code process, takes the
#                 run over and reads where it stands.
#   wake          SessionStart(clear), asyncRewake: the wake hook of the open
#                 tasks starts the first turn. When it did not (nothing was
#                 saved), this one does.
# Fail-open: an error is logged; the run stays bound to the old session, and a
# person can take it over with 「이어서 진행」 as before.

import json
import os
import shlex
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(1, str(Path(__file__).resolve().parent))
from sos_option import option  # noqa: E402  # pyright: ignore[reportMissingImports]  # a sibling in scripts/
from sos_stealth import active, git, load, locked, save  # noqa: E402  # pyright: ignore[reportMissingImports]

ON = frozenset({"true", "1", "yes", "on"})
APP = "claude-desktop"
ACCEPTED = "[sos-continue] mod 접수: 이 턴이"
RUN_NOTE = "[sos-continue] 스텔스 이어 가기:"
HANDOFF_SECONDS = 60
WAKE_SECONDS = 15.0
PARENTS = 6
SHELLS = frozenset({"sh", "bash", "zsh", "dash", "fish", "ksh"})
TAIL_BYTES = 1024 * 1024
REQUEST = Path(__file__).resolve().parent.parent / "scripts" / "sos_continue.py"
ASK = (
    "[sos 스텔스] 컨텍스트 {n}%(기준 {m}%). 다음 단계로 가기 전에 대화를 비운다. 지금 한 일을 커밋하고, 기능 폴더의 "
    "STATE.md 에 단계와 바로 다음 할 일을 적는다. 백그라운드 작업이 돌고 있으면 끝날 때까지 기다린다. 그다음 Bash 로 "
    "`{cmd}` 만 실행한다. 결과에 mod 가 접수했다는 줄이 붙으면 답을 아래 두 줄로 끝내고 턴을 마친다.\n"
    "열린 작업 (이 세션)\n"
    "  1. 지금 — {task} 이어 하기 (진행 중) — `/clear` 뒤에 시작, {fd}/STATE.md\n"
    "「mod 재시도」 줄이 붙으면 그 명령만 단독으로 한 번 더 실행한다. 그래도 접수 줄이 없거나 거절되면 비우지 않고 다음 단계를 이어서 진행한다. 사람에게 비워 달라고 부탁하지 않는다."
)


def switched_on() -> bool:
    return option("run_to_done", "false").strip().lower() in ON


def moment(value: object) -> float:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def accepted(transcript: str, since: float) -> bool:
    """The mod's own line was added to a tool result after `since`. The same words in a file the model read, or in
    its answer, are another kind of record."""
    for entry in tail(transcript):
        note = entry.get("attachment")
        if (
            isinstance(note, dict)
            and note.get("type") == "hook_additional_context"
            and moment(entry.get("timestamp")) >= since
            and any(str(x).startswith(ACCEPTED) for x in note.get("content") or [] if x)
        ):
            return True
    return False


def tail(transcript: str) -> list[dict[str, Any]]:
    """The last records of a transcript; none when it is not there yet."""
    try:
        with open(transcript, "rb") as fh:
            fh.seek(max(0, os.path.getsize(transcript) - TAIL_BYTES))
            raw = fh.read().decode("utf-8", errors="ignore")
    except OSError:
        return []
    out = []
    for line in raw.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            out.append(entry)
    return out


def fullness(transcript: str) -> tuple[int, int] | None:
    """(usage %, threshold %) when the conversation is at or above the threshold, else None."""
    import sos_continue as sc  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

    limit = sc.threshold()
    used = sc.usage(Path(transcript)) if limit is not None else None
    if limit is None or used is None or used < limit:
        return None
    return used, limit


def clear_step(
    data: dict[str, Any], root: Path, state: dict[str, Any], task: str
) -> tuple[bool, str] | None:
    """(the turn may end, what to tell the model) while a clear is on its way; None for the usual next step.

    Changes state["clear"]; the caller saves. Never raises: without an answer the run just goes on.
    """
    try:
        if (
            not switched_on()
            or os.environ.get("CLAUDE_CODE_ENTRYPOINT") != APP
            or not isinstance(data.get("transcript_path"), str)
        ):
            return None
        transcript = str(data["transcript_path"])
        clear = dict(state.get("clear") or {})
        asked = float(clear.pop("asked", 0) or 0)
        state["clear"] = clear
        if asked and accepted(transcript, asked):
            return True, ""
        key = f"{state.get('current')}:{task}"
        full = None if asked or clear.get("tried") == key else fullness(transcript)
        if full is None:
            return None
        state["clear"] = {"tried": key, "asked": time.time()}
        fd = str(state.get("feature_dir") or "")
        command = (
            f"python3 {shlex.quote(str(REQUEST))} request "
            f"--feature {shlex.quote(str(root / fd))}"
        )
        return False, ASK.format(
            n=full[0], m=full[1], cmd=command, task=state.get("current"), fd=fd
        )
    except Exception as exc:  # noqa: BLE001  # the run goes on without a clear
        print(f"[sos stealth] clear: {type(exc).__name__}: {exc}", file=sys.stderr)
        return None


def engine() -> int:
    """The Claude Code process this hook runs under: one process ends the old conversation and starts the new one,
    so a session of another window cannot take the run. 0 when it cannot be told."""
    pid = os.getppid()
    for _ in range(PARENTS):
        try:
            got = subprocess.run(
                ["ps", "-o", "ppid=,comm=", "-p", str(pid)],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            ).stdout.split(None, 1)
        except (OSError, subprocess.SubprocessError):
            return 0
        if len(got) != 2:
            return 0
        if Path(got[1].strip()).name.lstrip("-") not in SHELLS:
            return pid
        pid = int(got[0])
    return 0


def worktree(cwd: Path) -> str:
    top = git(cwd, "rev-parse", "--show-toplevel")
    return str(Path(top).resolve()) if top else ""


def run_end(data: dict[str, Any]) -> None:
    sid = str(data.get("session_id") or "")
    cwd = Path(str(data.get("cwd") or ".")).resolve()
    if data.get("reason") != "clear" or not sid or not switched_on():
        return
    if load(cwd) is None:
        return
    with locked(cwd):
        found = load(cwd)
        if found is None or not active(found[1]) or found[1].get("session_id") != sid:
            return
        path, state = found
        state["handoff"] = {
            "from": sid,
            "worktree": worktree(cwd),
            "engine": engine(),
            "at": int(time.time()),
        }
        save(path, state)


def takes(state: dict[str, Any], cwd: Path) -> bool:
    """The run was left by a clear in this worktree a moment ago."""
    mark = state.get("handoff")
    return (
        isinstance(mark, dict)
        and active(state)
        and mark.get("from") == state.get("session_id")
        and bool(mark.get("worktree"))
        and mark.get("worktree") == worktree(cwd)
        and bool(mark.get("engine"))
        and mark.get("engine") == engine()
        and 0 <= time.time() - float(mark.get("at") or 0) <= HANDOFF_SECONDS
    )


def run_start(data: dict[str, Any]) -> dict[str, Any] | None:
    sid = str(data.get("session_id") or "")
    cwd = Path(str(data.get("cwd") or ".")).resolve()
    if data.get("source") != "clear" or not sid or not switched_on():
        return None
    if load(cwd) is None:
        return None
    with locked(cwd):
        found = load(cwd)
        if found is None or not takes(found[1], cwd):
            return None
        path, state = found
        state.pop("handoff")
        state.update(session_id=sid, clear={}, fingerprint="", same_count=0)
        state["clears"] = int(state.get("clears", 0)) + 1
        save(path, state)
    from stealth_compact import context  # pyright: ignore[reportMissingImports]  # a sibling module

    lead = (
        "[sos 스텔스] 대화를 비우고 이 세션이 스텔스를 넘겨받았다. 아래를 읽고 비우기 전의 작업·단계를 그대로 이어 간다. "
        "사람에게 묻지 않는다. 저장된 열린 작업 목록에 다른 일이 있어도 시작하지 않는다."
    )
    return context(cwd, path, state, lead)


def begun(transcript: str) -> bool:
    """The new conversation has a turn: a prompt that is not the /clear itself, or an answer."""
    for entry in tail(transcript):
        if entry.get("type") == "assistant":
            return True
        message = entry.get("message")
        text = str(message.get("content")) if isinstance(message, dict) else ""
        if entry.get("type") == "user" and not text.startswith(
            ("<command-name>", "<local-command")
        ):
            return True
    return False


def run_wake(data: dict[str, Any]) -> str | None:
    """What starts the first turn when nothing else has, or None."""
    sid = str(data.get("session_id") or "")
    cwd = Path(str(data.get("cwd") or ".")).resolve()
    if data.get("source") != "clear" or not sid or not switched_on():
        return None
    wait = float(os.environ.get("SOS_STEALTH_WAKE_SECONDS") or WAKE_SECONDS)
    end = time.monotonic() + wait
    while time.monotonic() < end:
        if begun(str(data.get("transcript_path") or "")):
            return None
        time.sleep(0.5)
    found = load(cwd)
    if (
        found is None
        or not active(found[1])
        or found[1].get("session_id") != sid
        or begun(str(data.get("transcript_path") or ""))
    ):
        return None
    return (
        "[sos 스텔스] 대화를 비운 뒤 저장된 열린 작업이 없어 이 훅이 턴을 시작했다. 사용자 입력은 없었다. "
        f"상태 파일 {found[0]} 와 기능 폴더의 STATE.md 를 읽고 같은 작업·단계를 이어 간다. 사람에게 묻지 않는다."
    )


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        data = json.loads(sys.stdin.read())
        if mode == "wake":
            text = run_wake(data)
            if text:
                print(text, file=sys.stderr)
                sys.exit(2)
            return
        out = {"end": run_end, "start": run_start}[mode](data)
    except Exception as exc:  # noqa: BLE001  # fail-open: never in the way of a clear
        print(
            f"[sos stealth] handoff {mode}: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return
    if out:
        print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
