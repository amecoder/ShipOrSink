#!/usr/bin/env python3
"""UserPromptSubmit: suggest /sos:cycle for a build request that looks big enough to plan first.

It is a suggestion, never a block. It speaks only when a build verb and a scale signal appear together
("로그인 기능 만들어 줘", "implement a payment feature"), or when the user names the cycle with a verb
("/sos:cycle …", "체계적으로 개발"). Questions, typo fixes, commits, reviews and research are excluded first:
an exclusion wins over every signal, because a suggestion that fires too often gets ignored.

Once per session (marker under $CLAUDE_PLUGIN_DATA), never while a stealth run of this repository is running,
and the prompt text is never echoed back. Always exit 0, silent on any error.
Off when the option cycle_suggest is false, 0, no or off.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sos_option import option  # noqa: E402  # sys.path above  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

OFF = {"false", "0", "no", "off"}
NOTIFICATION = (
    "<task-notification>"  # a background task's report, not something the user wrote
)
SAFE_ID = re.compile(
    r"[^A-Za-z0-9_-]"
)  # no "." either: "." or ".." would name a folder

EXCLUDE = [
    r"오타|타이포|typo",
    r"^\s*(이|그|저)?\s*(코드|함수|파일|에러|로그)?\s*(뭐|무엇|왜|어떻게|어디)",
    r"설명(해|좀|해줘|해봐)|알려\s?줘|가르쳐|뭐하는|무슨 뜻",
    r"\bexplain\b|\bwhat (is|does|are)\b|\bwhy\b|\bhow does\b",
    r"보여\s?줘|읽어\s?줘|출력해|확인해\s?줘|보여봐|열어\s?줘",
    r"커밋|푸시|머지|commit|push|merge|pr 만들|배포",
    r"문서로|문서화|정리해|리서치|조사해|요약",
    r"변수명|이름만|한 줄|한줄|only this line|rename",
    r"왜 나는지|원인|디버그|debug|고장|안 돼|안돼|\b(fail(ed|s|ing)?|broken|crash(ed|es|ing)?|fix)\b",
    r"비교|분석|검토|평가|장단점|트레이드오프|trade-?off",  # talking about a tool is not using it
    r"차이(가|는|점)?|어느 ?쪽|어떤 ?게|무엇이 (더|좋)|\bvs\b|대비해",
]
BUILD_VERB = [
    r"구현(해|하자|해\s?줘|까지)",
    r"만들어\s?(줘|자|봐)|새로 만들",
    r"추가해\s?(줘|자)|붙여\s?(줘|자)",
    r"개발해\s?(줘|자)",
    r"리팩터|리팩토링|refactor",
    r"마이그레이션|migrat",
    # build only as an order with an object: "the build broke", "check the build pipeline" are the noun
    r"\bimplement\b|^\s*(please )?build (a|an|the|new|me|our)\b|\badd (a|an|new)\b|\bcreate\b",
]
SCALE = [
    r"기능|\bfeatures?\b",
    r"\bapis?\b|엔드포인트|\bendpoints?\b",
    r"화면|페이지|컴포넌트|\bcomponents?\b|\bscreens?\b",
    r"시스템|모듈|서비스|아키텍처|\bsystems?\b|\bmodules?\b",
    r"플로우|\bflows?\b|파이프라인|\bpipelines?\b",
    r"전체|전부|모두|\bwhole\b|\bentire\b|\ball\b",
    r"설계|\bdesign\b|스펙|\bspecs?\b",
    r"인증|결제|알림|로그인|권한|\bauth(entication|orization)?\b|\bpayments?\b|\bnotifications?\b",
    r",.*,",  # three or more items listed
    r"리팩터|리팩토링|refactor|마이그레이션|migrat",  # these two are a scale signal by themselves
]
# A bare mention of the skill name is not a request ("sos:cycle 이 뭐야"): a slash command or a verb must follow.
EXPLICIT = re.compile(
    r"(?:^|\s)/sos:cycle\b"
    r"|sos:cycle\s*(?:로|으로|를|을)?\s*(?:모드\s*(?:로|으로)?\s*)?(?:돌려|실행|시작|진행|가자|해\s?줘|하자|해라|해봐|태워)"
    r"|체계적으로 개발|tdd 사이클|자동으로 구현"
)
NOTE = "\n".join(
    [
        "[sos 사이클 제안] 먼저 설계가 필요한 구현 요청으로 보인다.",
        "",
        "규모를 보고 고른다:",
        "- `/sos:cycle` 로 갈지 (setup → spec → tc → build → done → regress → ship)",
        "- 규모가 작으면 `quick` 모드, 먼저 설계가 필요하면 기본 `tdd` 모드",
        "- 바로 구현해도 되는 규모면 이 제안은 무시한다",
        "",
        "자동 감지 제안이며 강제가 아니다. 이 세션에서는 다시 내지 않는다.",
    ]
)


def wants_cycle(prompt: str) -> bool:
    p = prompt.lower()
    if any(re.search(rx, p) for rx in EXCLUDE):
        return False
    if EXPLICIT.search(p):
        return True
    return any(re.search(rx, p) for rx in BUILD_VERB) and any(
        re.search(rx, p) for rx in SCALE
    )


def stealth_running(cwd: str) -> bool:
    """True when a stealth run of the repository at cwd is running (sos_stealth state); False on any error."""
    try:
        scripts = str(Path(__file__).resolve().parent.parent / "scripts")
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        from sos_stealth import load, running  # pyright: ignore[reportMissingImports]

        found = load(Path(cwd).resolve())
        return found is not None and running(found[1])
    except Exception:  # noqa: BLE001  # no state readable: not a stealth run
        return False


def first_in_session(session_id: str) -> bool:
    """Leave a marker for this session; False when it was already there."""
    base = os.environ.get("CLAUDE_PLUGIN_DATA") or os.environ.get("TMPDIR") or "/tmp"
    marker = (
        Path(base) / "sos-cycle-suggest" / (SAFE_ID.sub("_", session_id) or "unknown")
    )
    if marker.exists():
        return False
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()
    return True


def suggestion(payload: dict[str, Any]) -> str | None:
    if payload.get("hook_event_name") != "UserPromptSubmit":
        return None
    prompt = payload.get("prompt")
    if (
        not isinstance(prompt, str)
        or not prompt.strip()
        or prompt.lstrip().startswith(NOTIFICATION)
    ):
        return None
    if not wants_cycle(prompt):
        return None
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and stealth_running(cwd):
        return None
    if not first_in_session(str(payload.get("session_id") or "")):
        return None
    return NOTE


def main() -> None:
    if option("cycle_suggest").strip().lower() in OFF:
        return
    try:
        payload = json.load(sys.stdin)
        note = suggestion(payload) if isinstance(payload, dict) else None
    except Exception:  # noqa: BLE001  # fail-open: never break the user's prompt
        return
    if note is not None:
        out = {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": note,
            }
        }
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
    sys.exit(0)
