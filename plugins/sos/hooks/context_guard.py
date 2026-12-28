#!/usr/bin/env python3
"""UserPromptSubmit / PostToolUse hook: tell Claude when the context window is filling up.

Usage is input + cache_creation + cache_read tokens of the last main-thread assistant message in the
transcript, divided by the context window (option `context_window`: auto|200k|1m). At or above the
option `context_guard_pct` the model gets `additionalContext`: on every UserPromptSubmit, and once
per session on PostToolUse (a marker file, removed again when usage drops below the threshold).

Off unless `context_guard_pct` is an integer 1..95 (context-guard.sh checks it before Python starts).
Silent while this session drives an unpaused stealth run: auto-compaction (stealth_compact.py) takes over.
Fails open: any error ends with exit 0 and no output.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sos_option import option  # noqa: E402  # sys.path above  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

TAIL_BYTES = 256 * 1024  # the last assistant message is near the end of the transcript
WINDOW_200K = 200_000
WINDOW_1M = 1_000_000
WINDOWS = {"200k": WINDOW_200K, "1m": WINDOW_1M}
USAGE_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
SAFE_ID = re.compile(r"[^A-Za-z0-9_-]")

MSG_COMPACT_OFF = (
    "컨텍스트 {n}%(기준 {m}%). 지금 작업 하나만 검증까지 끝내고, 답 끝 「열린 작업」에 이어서 할 일을 "
    "남긴 뒤 사용자에게 /clear 를 요청한다. /clear 는 직접 실행할 수 없다(자동 이어 가기 auto_continue 가 꺼져 "
    "있거나 열린 작업 저장 훅이 없다)."
)
# auto_continue on and the open tasks get saved: Claude may ask the sos-continue mod to clear (sos_continue.py).
MSG_AUTO = (
    "컨텍스트 {n}%(기준 {m}%). 자동 이어 가기가 켜져 있다. 지금 작업 하나만 검증까지 끝내고, 답 끝 「열린 작업」에 "
    "이어서 할 일을 (진행 중) 과 「/clear 뒤에 시작」으로 남긴다. 하던 일이 검증까지 끝났고, 사용자의 결정을 "
    "기다리지 않으며, 백그라운드 작업·예약이 돌지 않으면([clear-keepalive] 예약과 [sos-keep] 작업은 세지 않는다) Bash 로 `{cmd}` 를 "
    "실행해 자동 비우기를 요청한다. 결과에 「[sos-continue] mod 접수」 줄이 있으면 /clear 를 부탁하지 않고 답을 끝낸다. "
    "턴이 끝나면 mod 가 비우고 새 대화가 저장된 목록으로 이어 간다. 그 줄이 없거나 거절 줄이 있거나 조건을 못 채우면 "
    "{fallback}"
)
# run_to_done on: the command that names the approved feature's folder (sos_run_to_done.py judges the documents).
MSG_RUN = (
    "컨텍스트 {n}%(기준 {m}%). 승인된 일은 끝까지(run_to_done)가 켜져 있다. 지금 작업 하나만 검증까지 끝내고, 답 끝 "
    "「열린 작업」에 이어서 할 일을 (진행 중) 과 「/clear 뒤에 시작」으로 남긴다. 승인된 기능 문서(docs/features/<이름>/ 의 "
    "SPEC.md 와 MEASURE.md 모두 status: approved)를 따르는 일이고, 하던 일이 검증까지 끝났고, 사용자의 결정을 기다리지 "
    "않으며, 백그라운드 작업·예약이 돌지 않으면([clear-keepalive] 예약과 [sos-keep] 작업은 세지 않는다) Bash 로 "
    "`{cmd} --feature /절대/경로/docs/features/이름` 을 그 기능 폴더의 경로로 바꿔 실행해 자동 비우기를 요청한다. "
    "이어서 할 일마다 그 기능 폴더 경로를 함께 적고, 다른 기능 폴더는 적지 않는다. 새 대화가 시작할 다른 일이 섞여 있으면 mod 가 비우지 않는다. {plain}"
    "결과에 「[sos-continue] mod 접수」 줄이 있으면 /clear 를 부탁하지 않고 답을 끝낸다. 턴이 끝나면 mod 가 비우고 새 "
    "대화가 저장된 목록으로 이어 간다. 그 줄이 없거나 거절 줄이 있거나 조건을 못 채우면 {fallback}"
)
PLAIN_AUTO = "승인된 문서가 없는 일이면 자동 이어 가기(auto_continue)도 켜져 있으니 `{cmd}` 를 실행한다. "
PLAIN_NONE = "승인된 문서가 없는 일이면 요청하지 않는다. "
FALLBACK_ASK = "지금처럼 사용자에게 /clear 를 요청한다."
# auto compact on as well: it shrinks the conversation when no clear comes, so nobody is asked for /clear
FALLBACK_COMPACT = (
    "자동 compact 도 켜져 있으니 /clear 를 부탁하지 않고, 답 끝 「열린 작업」 목록을 최신으로 유지해 compact 뒤에도 "
    "남게 한다."
)
# The sos-continue mod adds this notice to every conversation when its /sos-clear is there.
WHICH_CLEAR = " 대화에 「[sos-continue] /sos-clear 를 쓸 수 있다」 안내가 있으면 /clear 대신 /sos-clear 를 부탁한다."
CONTINUE_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "sos_continue.py"
ON = frozenset({"true", "1", "yes", "on"})
MSG_COMPACT_ON = (
    "컨텍스트 {n}%(기준 {m}%). 자동 compact 가 켜져 있다. 답 끝 「열린 작업」 목록을 최신으로 "
    "유지해 compact 뒤에도 남게 한다."
)


def read_json(path: Path) -> dict[str, Any]:
    """Parsed JSON object at path, or an empty dict when missing or unreadable."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def user_config() -> tuple[Path, Path]:
    """User settings.json and global .claude.json; CLAUDE_CONFIG_DIR replaces ~/.claude and holds both."""
    config_dir = os.environ.get("CLAUDE_CONFIG_DIR", "")
    if config_dir:
        base = Path(config_dir).expanduser()
        return base / "settings.json", base / ".claude.json"
    home = Path.home()
    return home / ".claude" / "settings.json", home / ".claude.json"


def settings_chain(project: Path | None, user_settings: Path) -> list[dict[str, Any]]:
    """Settings files from highest to lowest precedence: local, project, user."""
    files = []
    if project is not None:
        files += [
            project / ".claude" / "settings.local.json",
            project / ".claude" / "settings.json",
        ]
    files.append(user_settings)
    return [read_json(f) for f in files]


def first_value(key: str, chain: list[dict[str, Any]]) -> Any:
    return next((d[key] for d in chain if key in d), None)


def window_size(window: str, tokens: int, chain: list[dict[str, Any]]) -> int:
    if window in WINDOWS:
        return WINDOWS[window]
    if tokens > WINDOW_200K:
        return WINDOW_1M
    model = os.environ.get("ANTHROPIC_MODEL") or first_value("model", chain)
    return WINDOW_1M if isinstance(model, str) and "[1m]" in model else WINDOW_200K


def auto_compact_on(chain: list[dict[str, Any]], global_config: Path) -> bool:
    """autoCompactEnabled from the settings files, then .claude.json (older releases); default on."""
    value = first_value("autoCompactEnabled", [*chain, read_json(global_config)])
    return value is not False


def message_tokens(entry: Any) -> int | None:
    """Context tokens of a main-thread assistant entry, or None for any other entry."""
    if not isinstance(entry, dict) or entry.get("type") != "assistant":
        return None
    if entry.get("isSidechain") is True:
        return None
    msg = entry.get("message")
    if not isinstance(msg, dict) or msg.get("model") == "<synthetic>":
        return None
    usage = msg.get("usage")
    if not isinstance(usage, dict):
        return None
    values = [usage.get(k, 0) for k in USAGE_KEYS]
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in values):
        return None
    total = sum(values)
    return total if total > 0 else None


def last_usage(transcript: str) -> int | None:
    size = os.path.getsize(transcript)
    with open(transcript, "rb") as fh:
        fh.seek(max(0, size - TAIL_BYTES))
        raw = fh.read().decode("utf-8", errors="ignore")
    for line in reversed(raw.splitlines()):
        try:
            entry = json.loads(line)
        except ValueError:
            continue  # first line of the tail may be cut
        if compacted(entry):
            return None  # usage before a compaction is stale until the next reply
        tokens = message_tokens(entry)
        if tokens is not None:
            return tokens
    return None


def compacted(entry: Any) -> bool:
    """True for the boundary or summary entry a compaction writes."""
    if not isinstance(entry, dict):
        return False
    return (
        entry.get("subtype") == "compact_boundary"
        or entry.get("isCompactSummary") is True
    )


def marker_path(session_id: str) -> Path:
    base = os.environ.get("CLAUDE_PLUGIN_DATA") or os.environ.get("TMPDIR") or "/tmp"
    name = SAFE_ID.sub("_", session_id) or "unknown"
    return Path(base) / "sos-context-guard" / name


def should_notify(event: str, above: bool, marker: Path) -> bool:
    """UserPromptSubmit: every time above. PostToolUse: once until usage drops below again."""
    if not above:
        marker.unlink(missing_ok=True)
        return False
    if event == "UserPromptSubmit":
        return True
    if marker.exists():
        return False
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()
    return True


def stealth_drives(payload: dict[str, Any]) -> bool:
    """True while this session drives an unpaused stealth run (sos_stealth state); False on any error."""
    try:
        here = Path(__file__).resolve().parent
        for d in (here, here.parent / "scripts"):
            if str(d) not in sys.path:
                sys.path.insert(0, str(d))
        from sos_stealth import active, load  # pyright: ignore[reportMissingImports]
        from stealth_loop import owns  # pyright: ignore[reportMissingImports]

        cwd = Path(str(payload.get("cwd") or ".")).resolve()
        found = load(cwd)
        sid = str(payload.get("session_id") or "")
        return found is not None and active(found[1]) and owns(cwd, found[1], sid)
    except Exception:  # noqa: BLE001  # fail-open: the guard speaks as before
        return False


def guard(payload: dict[str, Any], threshold: int) -> str | None:
    """The message to show, or None."""
    event = payload.get("hook_event_name")
    transcript = payload.get("transcript_path")
    if event not in ("UserPromptSubmit", "PostToolUse") or payload.get("agent_id"):
        return None
    if not isinstance(transcript, str) or not os.path.isfile(transcript):
        return None
    tokens = last_usage(transcript)
    if tokens is None:
        return None
    user_settings, global_config = user_config()
    project = os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd")
    chain = settings_chain(
        Path(project) if isinstance(project, str) else None, user_settings
    )
    window = option("context_window", "auto").strip().lower()
    percent = tokens * 100 / window_size(window, tokens, chain)
    above = percent >= threshold
    if above and stealth_drives(payload):
        return None  # checked only above the threshold: git runs on every tool call otherwise
    marker = marker_path(str(payload.get("session_id") or ""))
    if not should_notify(event, above, marker):
        return None
    compact = auto_compact_on(chain, global_config)
    auto, run = clears_on("auto_continue"), clears_on("run_to_done")
    # offered with auto compact on too: the clear comes first when it can
    if auto or run:
        command = f"python3 {shlex.quote(str(CONTINUE_SCRIPT))} request"
        fallback = FALLBACK_COMPACT if compact else FALLBACK_ASK
        plain = (PLAIN_AUTO if auto else PLAIN_NONE).format(cmd=command)
        text = (MSG_RUN if run else MSG_AUTO).format(
            n=int(percent), m=threshold, cmd=command, fallback=fallback, plain=plain
        )
        return text if compact else text + WHICH_CLEAR
    text = MSG_COMPACT_ON if compact else MSG_COMPACT_OFF + WHICH_CLEAR
    return text.format(n=int(percent), m=threshold)


def clears_on(name: str) -> bool:
    """The option (auto_continue or run_to_done) on and the open tasks saved at session end (resume_hooks, or the personal save hook)."""
    if option(name, "false").strip().lower() not in ON:
        return False
    try:
        import resume_lib  # pyright: ignore[reportMissingImports]  # a sibling module

        return resume_lib.enabled() or resume_lib.personal("save")
    except Exception:  # noqa: BLE001  # unknown: speak as without auto-continue
        return False


def main() -> None:
    # context-guard.sh resolved it and hands it over here
    threshold = int(os.environ.get("CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT", ""))
    if not 1 <= threshold <= 95:
        return
    payload = json.load(sys.stdin)
    if not isinstance(payload, dict):
        return
    message = guard(payload, threshold)
    if message is None:
        return
    out = {
        "hookSpecificOutput": {
            "hookEventName": payload["hook_event_name"],
            "additionalContext": "[sos 컨텍스트 가드] " + message,
        }
    }
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    try:
        main()
    except (
        Exception
    ):  # fail-open: a broken guard must never block the prompt or the tool
        pass
    sys.exit(0)
