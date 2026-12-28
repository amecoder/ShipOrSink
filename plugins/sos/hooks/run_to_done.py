#!/usr/bin/env python3
"""UserPromptSubmit / SessionStart(clear) hook: with the option run_to_done on, tell Claude to start a stealth run
for approved work without asking again (docs/features/2026-12-28_one-switch).

It only speaks. The restate gate still locks a turn on a new prompt, and the start check judges the documents by
itself. Silent when the option is off, in a session a run drives, in a subagent, on any other start and on any error.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sos_option import option  # noqa: E402  # sys.path above  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

ON = frozenset({"true", "1", "yes", "on"})
CLI = Path(__file__).resolve().parent.parent / "scripts" / "sos_stealth.py"
RULE = (
    "[sos 승인된 일은 끝까지] run_to_done 이 켜져 있다. 승인된 일은 기능 폴더 docs/features/<이름>/ 의 SPEC.md·TC.md·"
    "DESIGN.md·MEASURE.md 머리에 모두 status: approved 가 있고, SPEC.md 머리에 끝나는 곳 until: (pr·merge·release)이 있고, "
    "done.sh.approved 가 있는 일이다. 사람이 이 문서들을 승인했으면 할지 다시 묻지 않고 sos:cycle 「스텔스」 절차로 "
    f'시작한다: `python3 "{CLI}" start --switch --feature-dir docs/features/<이름> --task T1:<제목>:AC-01,AC-02 …`. 시작 점검이 '
    "실패하면 빠진 것을 말하고 멈춘다. 시작한 뒤에는 묻지 않고 until 에 적힌 데까지 가고, 대화가 차면 스텔스가 비우고 "
    "이어 간다. until 은 문서를 승인받기 전에 어디까지 갈지 보이고 적는다. status 를 스스로 approved 로 바꾸지 않는다. "
    "문서가 없는 일은 평소대로 하고, 되짚기 장치가 이 턴을 잠갔으면 그 장치를 따른다."
)


def in_run(data: dict[str, Any]) -> bool:
    """A stealth run drives this session already: its own hooks speak."""
    from sos_stealth import active, load  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

    found = load(Path(str(data.get("cwd") or ".")).resolve())
    return (
        found is not None
        and active(found[1])
        and found[1].get("session_id") == data.get("session_id")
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
    return option("run_to_done", "false").strip().lower() in ON and not in_run(data)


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
