#!/usr/bin/env python3
from __future__ import annotations

# Stealth compaction (0.6.0 PR 5). Usage: stealth_compact.py pre|post
#   pre  — PreCompact: while this session owns a running stealth run, refresh the
#          snapshot <state dir>/COMPACT.md and the state file (compactions,
#          compacted_at), then print summary instructions. Claude Code uses a
#          PreCompact hook's stdout as instructions for the compaction summary.
#          The snapshot lives next to state.json, outside the worktree: writing
#          the tracked STATE.md here would leave an uncommitted change that the
#          merge gate (sos_stealth_merge) refuses.
#   post — SessionStart(compact): put STATE.md, the snapshot and the last
#          DECISIONS.md entry back into the context as additionalContext.
# Any other session, or no running stealth state: no output.
# Fail-open: an error is logged to stderr and compaction goes on.

import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sos_stealth import DONE_TASK, branch_of, git, load, locked, running, save  # noqa: E402  # pyright: ignore[reportMissingImports]
from stealth_loop import CLI, owns, task_line  # noqa: E402  # pyright: ignore[reportMissingImports]

SNAPSHOT = "COMPACT.md"
STATE_MD_MAX = 6000
DECISION_MAX = 2500
NOTE_MAX = 300
OUT_MAX = 9500  # Claude Code cuts PreCompact stdout at 10,000 characters


def remaining_acs(state: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for t in state.get("tasks", []):
        if t.get("status") not in DONE_TASK:
            out += [str(a) for a in t.get("acs") or []]
    return out


def task_rows(state: dict[str, Any]) -> list[str]:
    rows = []
    for t in state.get("tasks", []):
        acs = ",".join(str(a) for a in t.get("acs") or []) or "-"
        retry = " · 재시도 1회 씀" if t.get("retried") else ""
        pr = f" · PR #{t['pr']}" if t.get("pr") else ""
        note = f" · 메모: {str(t['note'])[:NOTE_MAX]}" if t.get("note") else ""
        stage = t.get("stage") or "시작 전"
        rows.append(
            f"  - {t.get('id')} {t.get('status')} · 단계 {stage} · AC {acs}{pr}{retry}{note}"
        )
    return rows


def last_decision(path: Path) -> str:
    """The last `## ` entry of DECISIONS.md with its `###` subsections (else the
    last `### `, else its last 30 lines), capped."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    heads = [i for i, line in enumerate(lines) if re.match(r"##\s", line)]
    heads = heads or [i for i, line in enumerate(lines) if re.match(r"###\s", line)]
    part = lines[heads[-1] :] if heads else lines[-30:]
    return "\n".join(part).strip()[:DECISION_MAX]


def snapshot(cwd: Path, path: Path, state: dict[str, Any]) -> str:
    fd = str(state.get("feature_dir") or "")
    head = git(cwd, "rev-parse", "--short", "HEAD") or "?"
    dirty = len((git(cwd, "status", "--porcelain") or "").splitlines())
    pause = f"멈춤({state.get('pause_reason')})" if state.get("paused") else "도는 중"
    left = ", ".join(remaining_acs(state)) or "없음"
    return "\n".join(
        [
            f"# sos 스텔스 압축 기록 ({time.strftime('%Y-%m-%dT%H:%M:%S%z')}, 훅이 씀)",
            f"- 상태 파일: {path}",
            f"- 압축 기록: {path.parent / SNAPSHOT}",
            f"- 기능 폴더: {fd} · 지금 브랜치: {branch_of(cwd) or '?'} · HEAD {head} · 커밋 안 한 파일 {dirty}개",
            f"- 진행: {pause} · {task_line(state)}",
            f"- 남은 AC: {left}",
            "- 작업 목록:",
            *task_rows(state),
            f"- 결정 기록: {fd}/DECISIONS.md · 작업 기록: {fd}/STATE.md",
            f'- 상태 보기: python3 "{CLI}" status',
        ]
    )


def instructions(snap: str, paused: bool) -> str:
    if paused:
        return (
            "[sos 스텔스 압축] 이 세션의 sos:cycle 스텔스는 멈춰 있고 사람과 평소처럼 대화하는 중이다. "
            "요약에 사람과 나눈 대화의 요점, 스텔스가 멈췄다는 것과 그 이유, 상태 파일 경로를 남겨라. "
            "사람이 「이어서 진행」이라고 쓰기 전에는 스텔스 작업을 스스로 이어 가지 않는다.\n\n"
            + snap
        )[:OUT_MAX]
    return (
        "[sos 스텔스 압축] 이 세션은 사람에게 묻지 않고 도는 sos:cycle 스텔스다. "
        "요약에 아래를 빠짐없이 남겨라.\n"
        "1. 현재 작업 ID 와 단계(build·done·ship·머지), 그 단계에서 마지막으로 한 일과 바로 다음 할 일\n"
        "2. 남은 AC 와, 지금 작업의 AC 가운데 done-check 에서 아직 FAIL 인 것\n"
        "3. 지금까지의 실패(done-check FAIL, 리뷰 [필수], CI 실패)와 이 작업이 재시도 1회를 이미 썼는지\n"
        "4. 결정 기록(DECISIONS.md) 경로와 마지막 결정, 열린 PR 번호와 브랜치\n"
        "5. 상태 파일과 압축 기록 경로. 압축 뒤에는 이 둘과 STATE.md 를 먼저 읽고 같은 작업·단계를 이어 간다\n"
        "6. 규칙: 사람에게 묻지 않는다, SPEC·TC·done.sh·TEST-LEDGER·배포는 잠겨 있다, "
        "머지는 merge-ok 가 낸 명령으로만 한다\n\n" + snap
    )[:OUT_MAX]


def read_capped(path: Path, cap: int) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return text if len(text) <= cap else "…(앞부분 줄임)\n" + text[-cap:]


def owned_run(data: dict[str, Any]) -> tuple[Path, Path, dict[str, Any]] | None:
    cwd = Path(str(data.get("cwd") or ".")).resolve()
    found = load(cwd)
    if found is None:
        return None
    path, state = found
    if not running(state) or not owns(cwd, state, str(data.get("session_id") or "")):
        return None
    return cwd, path, state


def run_pre(data: dict[str, Any]) -> str | None:
    cwd = Path(str(data.get("cwd") or ".")).resolve()
    with locked(cwd):
        hit = owned_run(data)
        if hit is None:
            return None
        cwd, path, state = hit
        state["compactions"] = int(state.get("compactions", 0)) + 1
        state["compacted_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        save(path, state)
        snap = snapshot(cwd, path, state)
        out = path.parent / SNAPSHOT
        tmp = out.with_name(f"{out.name}.{os.getpid()}.tmp")
        tmp.write_text(snap + "\n", encoding="utf-8")
        os.replace(tmp, out)  # atomic like save(): readers never see half a file
    return instructions(snap, bool(state.get("paused")))


def context(cwd: Path, path: Path, state: dict[str, Any], lead: str) -> dict[str, Any]:
    """What a conversation that lost its history reads first: the lead, the snapshot, STATE.md, the last decision."""
    root = Path(git(cwd, "rev-parse", "--show-toplevel") or cwd)
    fd = root / str(state.get("feature_dir") or "")
    parts = [lead, snapshot(cwd, path, state)]
    state_md = read_capped(fd / "STATE.md", STATE_MD_MAX)
    if state_md:
        parts.append(f"## {fd / 'STATE.md'}\n{state_md}")
    decision = last_decision(fd / "DECISIONS.md")
    if decision:
        parts.append(f"## {fd / 'DECISIONS.md'} 마지막 항목\n{decision}")
    return {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": "\n\n".join(parts),
        }
    }


def run_post(data: dict[str, Any]) -> dict[str, Any] | None:
    if data.get("source") != "compact":
        return None
    hit = owned_run(data)
    if hit is None:
        return None
    cwd, path, state = hit
    lead = (
        "[sos 스텔스] 방금 대화가 압축됐다. 스텔스는 멈춰 있다"
        f"({state.get('pause_reason')}). 평소처럼 사람과 대화하고, 사람이 「이어서 진행」이라고 "
        "쓰기 전에는 스텔스 작업을 스스로 이어 가지 않는다."
        if state.get("paused")
        else "[sos 스텔스] 방금 대화가 압축됐다. 아래를 읽고 압축 전의 작업·단계를 그대로 "
        "이어 간다. 사람에게 묻지 않는다."
    )
    return context(cwd, path, state, lead)


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        data = json.loads(sys.stdin.read())
        if mode == "pre":
            text = run_pre(data)
            if text:
                print(text)
            return
        out = {"post": run_post}[mode](data)
    except Exception as exc:  # noqa: BLE001  # fail-open: compaction goes on
        print(
            f"[sos stealth] compact {mode}: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return
    if out:
        print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
