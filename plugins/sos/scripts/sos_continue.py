#!/usr/bin/env python3
"""Ask the sos-continue mod to clear this session after the turn (docs/features/2026-12-27_auto-continue).

Usage: python3 sos_continue.py request [--feature <docs/features/name>]

Claude runs this through Bash when the context guard said usage is over the threshold and the turn's work is
verified, nothing waits on the user's decision and no background work or schedule runs. The script checks what it
can itself: the option auto_continue is on, open tasks get saved at session end (the option resume_hooks, or the
personal save hook), the session is interactive, its id is known and its transcript shows usage at or above the
option context_guard_pct. With --feature the option run_to_done takes auto_continue's place, and the folder must
hold approved work (sos_run_to_done). Then it prints the request line

    [sos-continue] request id=<hex> session=<session id>

which the sos-continue mod hears in this session's Bash result and answers with a 「mod 접수」 line. It writes no
file, so a locked turn of the restate gate lets it through (restate_continue). Exit 0 accepted, 3 refused (the line
`[sos-continue] refused reason=<word>`), 2 wrong usage. Never a traceback.
"""

from __future__ import annotations

import os
import re
import secrets
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE.parent / "hooks"))
import sos_run_to_done as approved_work  # noqa: E402  # sys.path above
from sos_option import option  # noqa: E402  # sys.path above

ON = frozenset({"true", "1", "yes", "on"})
SAFE_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
DEFAULT_PCT = 40
REASONS = {
    "off": "설정 auto_continue 가 꺼져 있다",
    "run-off": "설정 run_to_done 이 꺼져 있다",
    "no-save": "열린 작업을 저장할 훅이 없다(resume_hooks 꺼짐, 개인 저장 훅도 없음)",
    "headless": "claude -p·SDK 실행이다",
    "no-session": "세션 id(CLAUDE_CODE_SESSION_ID)를 모른다",
    "no-transcript": "이 세션의 대화 기록에서 사용량을 읽지 못했다",
    "below": "컨텍스트 사용량이 기준 아래다",
    "guard-off": "컨텍스트 가드가 꺼져 있다(context_guard_pct)",
    "error": "판정하다 오류가 났다",
    **approved_work.REASONS,
}
ACCEPTED = """자동 이어 가기를 요청했다(컨텍스트 {n}%, 기준 {m}%).
- 이 결과 뒤에 「[sos-continue] mod 접수」 줄이 붙었으면 sos-continue mod 가 이 턴이 끝난 뒤 /clear 를 한 번 실행한다. 사용자에게 /clear 를 부탁하지 않는다. 답 끝 「열린 작업」에 이어 할 일을 (진행 중) 과 「/clear 뒤에 시작」으로 적고 끝낸다.
- 그 줄이 없고 이 명령에 다른 명령이나 기호(`; echo`, 파이프, `cd`)를 붙여 실행했으면, 이 명령만 단독으로 한 번 더 실행한다. mod 는 단독으로 실행한 명령만 받는다.
- 단독으로 실행했는데도 그 줄이 없거나 「mod 거절」 줄이 붙었으면 mod 가 없거나 비울 수 없는 경우다. 지금처럼 사용자에게 /clear 를 부탁한다."""


def save_available() -> bool:
    import resume_lib  # the hooks' own reading of the option and of the personal hooks

    return resume_lib.enabled() or resume_lib.personal("save")


def threshold() -> int | None:
    raw = option("context_guard_pct", "").strip() or str(DEFAULT_PCT)
    if not raw.isdigit() or len(raw) > 3:
        return None
    value = int(raw)
    return value if 1 <= value <= 95 else None


def transcript_of(sid: str) -> Path | None:
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    hits = sorted((base / "projects").glob(f"*/{sid}.jsonl"))
    return hits[0] if hits else None


def usage(path: Path) -> int | None:
    """Context usage in percent of the window, as the context guard reads it, or None."""
    import context_guard as cg

    tokens = cg.last_usage(str(path))
    if tokens is None:
        return None
    user_settings, _ = cg.user_config()
    project = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    chain = cg.settings_chain(Path(project), user_settings)
    window = option("context_window", "auto").strip().lower()
    return int(tokens * 100 / cg.window_size(window, tokens, chain))


def is_on(name: str) -> bool:
    return option(name, "false").strip().lower() in ON


def judge(feature: str | None) -> tuple[str | None, tuple[int, int]]:
    """(refusal reason or None, (usage %, threshold %))."""
    if feature is None and not is_on("auto_continue"):
        return "off", (0, 0)
    if feature is not None and not is_on("run_to_done"):
        return "run-off", (0, 0)
    if not save_available():
        return "no-save", (0, 0)
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk-"):
        return "headless", (0, 0)
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if not SAFE_ID.fullmatch(sid):
        return "no-session", (0, 0)
    limit = threshold()
    if limit is None:
        return "guard-off", (0, 0)
    path = transcript_of(sid)
    percent = usage(path) if path else None
    if percent is None:
        return "no-transcript", (0, limit)
    if percent < limit:
        return "below", (percent, limit)
    return (approved_work.refusal(feature) if feature is not None else None), (
        percent,
        limit,
    )


def feature_of(argv: list[str]) -> tuple[bool, str | None]:
    """(the arguments are a request, the feature folder it names or None)."""
    if argv == ["request"]:
        return True, None
    named = len(argv) == 3 and argv[:2] == ["request", "--feature"]
    if not named or not argv[2] or argv[2].startswith("-"):
        return False, None
    return True, argv[2]


def main(argv: list[str]) -> int:
    known, feature = feature_of(argv)
    if not known:
        sys.stderr.write(
            "쓰는 법: python3 sos_continue.py request [--feature <기능 폴더>]\n"
        )
        return 2
    try:
        reason, (percent, limit) = judge(feature)
    except Exception:  # noqa: BLE001  # a refusal, never a traceback: Claude then asks for /clear as before
        reason, percent, limit = "error", 0, 0
    if reason is not None:
        print(f"[sos-continue] refused reason={reason}")
        print(
            f"자동 이어 가기를 하지 않는다: {REASONS[reason]}. 지금처럼 사용자에게 /clear 를 부탁한다."
        )
        return 3
    sid = os.environ["CLAUDE_CODE_SESSION_ID"]
    print(f"[sos-continue] request id={secrets.token_hex(8)} session={sid}")
    print(ACCEPTED.format(n=percent, m=limit))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
