#!/usr/bin/env python3
"""UserPromptSubmit hook: check the shape of the previous reply when it asked the user to decide.

The sos output style (output-styles/beginner-friendly.md, 「정할 것을 물을 때」) ends such a reply with a
decision block: each lead line below followed by a bullet list. When a part is missing, or a bold
sub-heading follows the block, the model is told before its next reply. The previous reply is not rewritten.
With the plugin option `decision_mode` at one (the default), a reply with two or more decision blocks is
reported too: that mode asks one decision per reply (decision-mode.sh tells the model).

Off unless the user turned on the plugin option `decision_shape` (decision-shape.sh checks it).
Fails open: any error ends with exit 0 and no output.
"""

from __future__ import annotations

import json
import os
import re
import sys
from typing import Any

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
)
from sos_option import option  # noqa: E402  # sys.path above  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

TAIL_BYTES = (
    4 * 1024 * 1024
)  # transcripts reach tens of MB; the last reply is near the end
MIN_REPLY_CHARS = 40
HANGUL = re.compile(r"[가-힣]")
# Output-style lines that are short by design; the open-tasks list may say "정해 줘" without asking.
STRUCT_LINE = re.compile(r"^\s*(▶ |상태: |직접 확인: |확인 범위: )")
OPEN_TASKS = re.compile(r"^열린 작업")

DECISION_ASK = re.compile(r"(?:정해|골라|선택해|결정해)\s?(?:줘|주면|줄래)|정해야\s?해")
BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+\S")
# Numbered clarifying questions, each with a `추천:` answer, are another form and are not checked.
GRILL_ANSWER = re.compile(r"^\s*추천:", re.M)
# (name, lead line, minimum bullets, words the bullets must hold)
DECISION_PARTS = (
    ("선택지 목록", re.compile(r"고를 수 있는|선택지는"), 2, ()),
    ("추천과 사유", re.compile(r"추천은"), 1, ()),
    (
        "다른 선택지의 장단점",
        re.compile(r"다른 (?:걸|것을|선택지를|대안을) 고르면"),
        1,
        ("장점", "단점"),
    ),
)
# The block ends the reply: after it only the status line and the open-tasks list follow.
SUBHEAD = re.compile(r"^\s*\*\*[^*\n]+\*\*\s*$")
# The lead line of a decision block starts with it; a quote in prose or in a code block is not a block.
RECOMMEND = re.compile(r"^\s*내 추천은")
FENCE = re.compile(r"^\s*(?:```|~~~)")


def last_reply(transcript: str) -> str:
    """Text of the last assistant message that has text, joined across its streamed parts."""
    size = os.path.getsize(transcript)
    with open(transcript, "rb") as fh:
        fh.seek(max(0, size - TAIL_BYTES))
        raw = fh.read().decode("utf-8", errors="ignore")
    order: list[str] = []
    texts: dict[str, list[str]] = {}
    for line in raw.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue  # first line of the tail may be cut
        if not isinstance(entry, dict) or entry.get("type") != "assistant":
            continue
        msg = entry.get("message") or {}
        parts = [
            c.get("text", "")
            for c in msg.get("content") or []
            if isinstance(c, dict) and c.get("type") == "text"
        ]
        if not any(p.strip() for p in parts):
            continue
        mid = msg.get("id") or str(len(order))
        if mid not in texts:
            order.append(mid)
            texts[mid] = []
        texts[mid].extend(parts)
    return "".join(texts[order[-1]]) if order else ""


def prose_only(text: str) -> str:
    kept: list[str] = []
    in_tasks = False
    for line in text.splitlines():
        if OPEN_TASKS.match(line):
            in_tasks = True
            continue
        if in_tasks:
            if line.startswith((" ", "\t")):
                continue  # indented task items under the header
            in_tasks = False
        if not STRUCT_LINE.match(line):
            kept.append(line)
    return "\n".join(kept)


def bullets_after(lines: list[str], start: int) -> list[str]:
    items: list[str] = []
    for line in lines[start + 1 :]:
        if not line.strip():
            if items:
                break
            continue
        if not BULLET.match(line):
            break
        items.append(line)
    return items


def subhead_after_block(lines: list[str]) -> str | None:
    """Return the first bold sub-heading after the last 「다른 걸 고르면」 line, skipping fenced code."""
    lead = DECISION_PARTS[-1][1]
    last = max((i for i, line in enumerate(lines) if lead.search(line)), default=None)
    if last is None:
        return None
    fenced = False
    for line in lines[last + 1 :]:
        if FENCE.match(line):
            fenced = not fenced
        elif not fenced and SUBHEAD.match(line):
            return line.strip()
    return None


def decision_mode() -> str:
    """The plugin option decision_mode, read the way decision-mode.sh reads it."""
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk-"):
        return "batch"  # nobody can answer one question at a time
    # trim ASCII whitespace only, as decision-mode.sh does: "ba tch" or a no-break space stays unknown
    raw = option("decision_mode").strip(" \t\n\r\f\v").lower()
    return raw if raw in ("one", "batch") else "one"


def block_count(text: str, mode: str) -> list[dict[str, Any]]:
    """In mode one, report a reply that asks two or more decision blocks at once."""
    found: list[str] = []
    fenced = False
    for line in text.splitlines():
        if FENCE.match(line):
            fenced = not fenced
        elif not fenced and RECOMMEND.match(line):
            found.append(line.strip())
    if mode != "one" or len(found) < 2:
        return []
    why = (
        f"decision_mode 가 one 인데 한 답에 정할 것 묶음이 {len(found)}개다. 다음부터는 다른 결정을 가장 많이 "
        "여는 것 하나만 묶음으로 묻고, 남은 결정은 열린 작업에 (결정 대기)로 남긴다"
    )
    return [{"rule": "decisionCount", "quote": found[1], "why": why}]


def decision_shape(text: str, mode: str = "batch") -> list[dict[str, Any]]:
    return block_count(text, mode) + block_shape(text)


def block_shape(text: str) -> list[dict[str, Any]]:
    lines = text.splitlines()
    ask = next((line.strip() for line in lines if DECISION_ASK.search(line)), None)
    if ask is None or len(GRILL_ANSWER.findall(text)) >= 2:
        return []
    missing = []
    for name, lead, need, words in DECISION_PARTS:
        lists = [
            "\n".join(bullets_after(lines, i))
            for i, line in enumerate(lines)
            if lead.search(line)
        ]
        if not any(
            found.count("\n") + 1 >= need and found and all(w in found for w in words)
            for found in lists
        ):
            missing.append(name)
    if missing:
        why = (
            f"사용자에게 정해 달라는 답인데 {', '.join(missing)}이 없다. 답의 끝에 출력 스타일 "
            "「정할 것을 물을 때」 묶음을 그 순서대로 쓴다"
        )
        return [{"rule": "decisionShape", "quote": ask, "why": why}]
    tail = subhead_after_block(lines)
    if tail is None:
        return []
    why = (
        "정할 것 묶음 뒤에 소제목 절이 있다. 묶음으로 답을 끝내고 뒤에는 상태 줄과 열린 작업만 둔다. "
        "고르는 데 필요한 이유는 추천 사유에 넣고 그 밖의 배경은 다음 답으로 미룬다"
    )
    return [{"rule": "decisionTail", "quote": tail, "why": why}]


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
    text = prose_only(last_reply(transcript))
    if len(text) < MIN_REPLY_CHARS or not HANGUL.search(text):
        return
    findings = decision_shape(text, decision_mode())
    if not findings:
        return
    head = "[sos 묶음 모양 검사] 직전 답에서 찾은 것이다. 직전 답은 다시 쓰지 않고, 이번 답에서 같은 모양을 피한다."
    body = "\n".join(
        f"- [{f['rule']}] {' '.join(f['quote'].split())[:80]} — {f['why']}"
        for f in findings
    )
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
