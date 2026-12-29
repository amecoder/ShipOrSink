#!/usr/bin/env python3
"""UserPromptSubmit hook: check the measure lines of the previous reply.

The sos output style (output-styles/beginner-friendly.md) asks two things of a reply, with the template in
references/measure.md:
- a reply that asks approval for a small change carries three lines, 가설:·측정:·기준:
- a completion report puts 채택 or 기각 with the before and after numbers on the first line of 반영 후 결과
- a feature's completion report (it names MEASURE.md, done.sh or DONE n/m) shows the 「완료 기준요건」 table with
  its result column (a header row naming 기준요건 and 결과), or the `CRITERIA n/m` line of measure-check.py criteria
When one is missing, the model is told before its next reply. The previous reply is not rewritten and
nothing is blocked. Fenced code and the open-tasks list are left out: a line that only sits there does not count.
A grill round (numbered questions, each with 추천:) asks approval of nothing yet and is not checked.
Short replies count too: below MIN_REPLY_CHARS an approval reply needs the ask itself (진행할까), so a short
「이해했어」 stays silent. 채택·기각 is looked for only in the 반영 후 결과 part, or, without that heading, in
the paragraph that holds the 직접 확인: line.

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
SHORT_ASK = re.compile(r"진행할까")
GRILL_ANSWER = re.compile(r"^\s*추천:", re.M)
GRILL_QUESTION = re.compile(r"^\s*\d+[.)]\s", re.M)
LINE_NAMES = ("가설", "측정", "기준")
MEASURE_LINE = re.compile(r"^\s*(?:[-*]\s*)?\**(가설|측정|기준)\**\s*:", re.M)
REPORT = re.compile(r"반영 후 결과|직접 확인:")
RESULT_HEAD = "반영 후 결과"
CHECK_LINE = "직접 확인:"
# The next part of a report: a markdown heading, a bold-only line, or a numbered bold item (5. **개선안**).
NEXT_PART = re.compile(r"^\s*(?:#{1,6}\s|\*\*[^*\n]+\*\*\s*$|\d+[.)]\s+\*\*)")
VERDICT = re.compile(r"채택|기각")
FEATURE_REPORT = re.compile(r"MEASURE\.md|done\.sh|\bDONE \d+/\d+")
CRITERIA_LINE = re.compile(r"^\s*CRITERIA \d+/\d+", re.M)
TABLE_HEADER = re.compile(r"^\s*\|.*기준요건.*\|", re.M)


def has_criteria_table(text: str) -> bool:
    """A criteria table with results: a header row naming 기준요건 and 결과, or the CRITERIA line."""
    if CRITERIA_LINE.search(text):
        return True
    return any("결과" in m.group(0) for m in TABLE_HEADER.finditer(text))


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


def result_part(text: str) -> str:
    """The 반영 후 결과 part up to the next part, else the paragraph holding 직접 확인:."""
    lines = text.splitlines()
    start = next((i for i, x in enumerate(lines) if RESULT_HEAD in x), None)
    if start is not None:
        # what follows the heading on its line, without the heading's own marks (`**`, `:`)
        part = [lines[start].split(RESULT_HEAD, 1)[1].strip(" *:#")]
        for line in lines[start + 1 :]:
            # a bold line right under the heading is its first line (「**채택 — 전 3 → 후 0**」), not the next part
            heading = line.lstrip().startswith("#")
            if NEXT_PART.match(line) and (heading or any(p.strip() for p in part)):
                break
            part.append(line)
        return "\n".join(part)
    blocks = re.split(r"\n\s*\n", text)
    return "\n".join(b for b in blocks if CHECK_LINE in b)


def asks_approval(text: str) -> bool:
    if not APPROVAL_ASK.search(text):
        return False
    if len(text) < MIN_REPLY_CHARS and not SHORT_ASK.search(text):
        return False  # a short 「이해했어」 acknowledges, it asks nothing
    return not (GRILL_ANSWER.search(text) and GRILL_QUESTION.search(text))


def measure_findings(text: str) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    if asks_approval(text):
        have = set(MEASURE_LINE.findall(text))
        missing = [f"{n}:" for n in LINE_NAMES if n not in have]
        if missing:
            why = (
                f"승인을 구하는 답인데 빠진 줄: {'·'.join(missing)}. 바꾸기 전에 승인을 구하는 답에는 "
                "`가설:`(무엇이 어떻게 바뀌는지)·`측정:`(전후 같은 명령)·`기준:`(채택·기각을 가르는 값) 세 줄을 쓴다"
            )
            found.append({"rule": "measureLines", "why": why})
    if REPORT.search(text) and not VERDICT.search(result_part(text)):
        why = (
            "완료 보고인데 「반영 후 결과」에 채택·기각이 없다. 그 절 첫 줄에 `채택` 또는 `기각` 과 "
            "전후 수치를 쓴다(예: 채택 — FAIL 전 3 → 후 0)"
        )
        found.append({"rule": "measureVerdict", "why": why})
    if (
        REPORT.search(text)
        and FEATURE_REPORT.search(text)
        and not has_criteria_table(text)
    ):
        why = (
            "기능의 완료 보고인데 「완료 기준요건」 표가 없다. 「반영 후 결과」에 "
            "`measure-check.py criteria <MEASURE.md> --run` 이 낸 표(기준요건마다 결과 칸)를 그대로 붙인다"
        )
        found.append({"rule": "criteriaTable", "why": why})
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
    if not HANGUL.search(text):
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
