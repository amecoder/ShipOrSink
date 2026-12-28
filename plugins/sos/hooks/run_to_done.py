#!/usr/bin/env python3
"""UserPromptSubmit / SessionStart(clear) hook: with the option run_to_done on, tell Claude to carry approved work
through to its criteria without asking again (docs/features/2026-12-28_run-to-done).

It only speaks. The restate gate still locks a turn on a new prompt, and sos_continue.py judges by itself whether
the documents are approved. Silent when the option is off, in a subagent, on any other start and on any error.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sos_option import option  # noqa: E402  # sys.path above  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

ON = frozenset({"true", "1", "yes", "on"})
RULE = (
    "[sos 승인된 일은 끝까지] run_to_done 이 켜져 있다. 승인된 일은 기능 폴더 docs/features/<이름>/ 의 SPEC.md 와 "
    "MEASURE.md 머리에 모두 status: approved 가 있고, 측정 설계와 「완료 기준요건」 표가 있는 일이다. 승인된 일을 하는 "
    "중이면 다시 승인을 묻지 않고, 대화를 비운 뒤에도 완료 기준요건을 모두 통과할 때까지 이어 간다. 멈추고 묻는 때는 "
    "셋이다: 문서에 없는 결정이 필요할 때, 문서에 없는 되돌리기 어려운 행동이 필요할 때, 같은 실패가 진척 없이 세 번일 "
    "때. 커밋·PR·머지는 승인한 문서에 적힌 데까지만 한다. status 를 스스로 approved 로 바꾸지 않는다. 승인된 문서가 "
    "없는 일은 평소대로 하고, 되짚기 장치가 이 턴을 잠갔으면 그 장치를 따른다."
)


def speaks(data: object) -> bool:
    if not isinstance(data, dict) or data.get("agent_id"):
        return False
    event = data.get("hook_event_name")
    if event != "UserPromptSubmit" and (event, data.get("source")) != (
        "SessionStart",
        "clear",
    ):
        return False
    return option("run_to_done", "false").strip().lower() in ON


def main() -> None:
    data = json.load(sys.stdin)
    if not speaks(data):
        return
    out = {"hookEventName": data["hook_event_name"], "additionalContext": RULE}
    sys.stdout.write(json.dumps({"hookSpecificOutput": out}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001  # fail-open: a notice must never get in the way of a prompt or a start
        pass
    sys.exit(0)
