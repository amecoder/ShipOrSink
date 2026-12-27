#!/usr/bin/env python3
"""UserPromptSubmit hook: check the measure lines of the previous reply.

The sos output style (output-styles/beginner-friendly.md) asks two things of a reply, with the template in
references/measure.md:
- a reply that asks approval for a small change carries three lines, 가설:·측정:·기준:
- a completion report puts 채택 or 기각 with the before and after numbers on the first line of 반영 후 결과
When either is missing, the model is told before its next reply. The previous reply is not rewritten and
nothing is blocked. Fenced code and the open-tasks list are left out: a line that only sits there does not count.
A grill round (numbered questions, each with 추천:) asks approval of nothing yet and is not checked.

Off when the plugin option `measure_check` is false (measure-check.sh checks it).
Fails open: any error ends with exit 0 and no output.
"""

from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from decision_shape import (  # noqa: E402  # sys.path above  # pyright: ignore[reportMissingImports]  # a sibling in hooks/
    FENCE,
    HANGUL,
    MIN_REPLY_CHARS,
    OPEN_TASKS,
    last_reply,
)

APPROVAL_ASK = re.compile(r"이해한|이해했어|진행할까")
GRILL_ANSWER = re.compile(r"^\s*추천:", re.M)
LINE_NAMES = ("가설", "측정", "기준")
MEASURE_LINE = re.compile(r"^\s*(?:[-*]\s*)?\**(가설|측정|기준)\**\s*:", re.M)
REPORT = re.compile(r"반영 후 결과|직접 확인:")
VERDICT = re.compile(r"채택|기각")


def plain_text(text: str) -> str:
    """The reply without fenced code and without the open-tasks list (its header and indented items)."""
    kept: list[str] = []
    fenced = in_tasks = False
    for line in text.splitlines():
        if FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        if OPEN_TASKS.match(line):
            in_tasks = True
            continue
        if in_tasks:
            if line.startswith((" ", "\t")) or not line.strip():
                continue
            in_tasks = False
        kept.append(line)
    return "\n".join(kept)


def measure_findings(text: str) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    if APPROVAL_ASK.search(text) and not GRILL_ANSWER.search(text):
        have = set(MEASURE_LINE.findall(text))
        missing = [f"{n}:" for n in LINE_NAMES if n not in have]
        if missing:
            why = (
                f"승인을 구하는 답인데 빠진 줄: {'·'.join(missing)}. 바꾸기 전에 승인을 구하는 답에는 "
                "`가설:`(무엇이 어떻게 바뀌는지)·`측정:`(전후 같은 명령)·`기준:`(채택·기각을 가르는 값) 세 줄을 쓴다"
            )
            found.append({"rule": "measureLines", "why": why})
    if REPORT.search(text) and not VERDICT.search(text):
        why = (
            "완료 보고인데 「반영 후 결과」에 채택·기각이 없다. 그 절 첫 줄에 `채택` 또는 `기각` 과 "
            "전후 수치를 쓴다(예: 채택 — FAIL 전 3 → 후 0)"
        )
        found.append({"rule": "measureVerdict", "why": why})
    return found


def main() -> None:
    payload = json.load(sys.stdin)
    if (
        not isinstance(payload, dict)
        or payload.get("hook_event_name") != "UserPromptSubmit"
    ):
        return
    transcript = payload.get("transcript_path")
    if not isinstance(transcript, str) or not os.path.isfile(transcript):
        return
    text = plain_text(last_reply(transcript))
    if len(text) < MIN_REPLY_CHARS or not HANGUL.search(text):
        return
    findings = measure_findings(text)
    if not findings:
        return
    head = "[sos 측정 검사] 직전 답에서 찾은 것이다. 직전 답은 다시 쓰지 않고, 이번 답부터 지킨다."
    body = "\n".join(f"- [{f['rule']}] {f['why']}" for f in findings)
    out = {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": head + "\n" + body,
        }
    }
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # fail-open: a broken check must never block the user's prompt
        pass
    sys.exit(0)
