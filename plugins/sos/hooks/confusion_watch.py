#!/usr/bin/env python3
"""UserPromptSubmit: when the user says the last answer is hard to follow, ask for a re-explanation.

A prompt whose first 600 characters say the answer, a word or an explanation is hard ("이해가 안 돼",
"설명이 어려워", "더 쉽게 말해 줘", "your answer is confusing") gets a note: point at the hard part and explain it
again for a first-time reader. Talk about the world ("이 버그 왜 나는지 모르겠어", "수학이 어려워서") does
not match. The plugin option confusion_words adds phrases (comma or newline separated, matched as text).

Each match is appended to $CLAUDE_PLUGIN_DATA/confusion-watch.jsonl so a person can count them per week
(`--report`). Never blocks: always exit 0, and a logging failure still sends the note (fail-open).
Off when the option confusion_watch is false, 0, no or off.
"""

from __future__ import annotations

import collections
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sos_option import option  # noqa: E402  # sys.path above  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

SCAN_CHARS = 600  # long pastes: only the user's own opening words matter
# "the answer/word/explanation is hard": the subject, an optional particle and degree word, then 어렵/헷갈.
# A verb in between ("설명을 넣기 어려워서") or another subject ("변수명이 헷갈리니까") is not about the answer.
SUBJECT = r"(^|\s)(그\s|이\s|방금\s)?(말|단어|표현|설명|문장|답|답변)[이가은는도]?\s?(너무|좀|진짜|정말|많이|조금|꽤|잘)?\s?"
KO = (
    r"이해가? ?(잘 )?안\s?[돼되가감됨]|이해 ?못\s?(하|했|해)|무슨 (말|뜻|소리)(이야|인지|야)|뭔 (말|소리)|못 알아듣"
    r"|알아듣기 (어려|힘)|\A\s*헷갈(려|리네|린다|림|립니다)|"
    + SUBJECT
    + r"(어려[워운]|어렵다|헷갈)"
    r"|더 쉽게 (말|설명|써|풀어)|쉽게 다시|다시 (쉽게 )?설명해"
)
# "this/that/it is confusing" only as the whole line: "this is confusing for users, rename it" is about the product
EN = (
    r"\b(your |the |that )?(answer|explanation|reply)('s| is| was) (so |too |really |very )?"
    r"(confusing|hard to (understand|follow))\b"
    r"|\A\s*(this|that|it)('s| is| was) (so |too |really |very )?(confusing|hard to (understand|follow))\s*[.!?]*\s*\Z"
    r"|\bwhat do you mean\b|\b(in )?simpler terms\b"
    r"|\bexplain (it|that|this) (again|more simply)\b|\bi don'?t (understand|get) (this|that|it|your)\b"
)
PHRASES = re.compile(
    f"{KO}|{EN}", re.IGNORECASE
)  # \A·\Z: a pasted later line is not the user speaking
NOTIFICATION = "<task-notification>"  # a background task's report reaches UserPromptSubmit too; nobody wrote it
OFF = {"false", "0", "no", "off"}
NOTE = (
    "[sos 어려움 감지] 사용자가 직전 답이 이해하기 어렵다고 했다(표현: 「{phrase}」). "
    "먼저 직전 답의 어느 부분이 어려웠을지 한 문장으로 짚고, 그 부분을 처음 보는 사람 기준으로 다시 설명한다. "
    "처음 나온 용어는 풀고, 실제 값이나 명령으로 예시를 하나 들고, 문장은 짧게 쓴다. 이미 아는 내용은 되풀이하지 않는다."
)


def log_path() -> Path | None:
    base = os.environ.get("CLAUDE_PLUGIN_DATA")
    return Path(base) / "confusion-watch.jsonl" if base else None


def extra_words() -> list[str]:
    raw = option("confusion_words")
    return [w.strip() for w in re.split(r"[,\n]", raw) if w.strip()]


def find_phrase(prompt: str) -> str | None:
    head = prompt[:SCAN_CHARS]
    m = PHRASES.search(head)
    if m:
        return m.group(0).strip()
    lowered = head.lower()
    return next((w for w in extra_words() if w.lower() in lowered), None)


def log_event(payload: dict[str, Any], phrase: str) -> None:
    path = log_path()
    if path is None:
        return
    # the phrase only, never the prompt: a pasted error can carry tokens or private data
    row = {
        "ts": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "session_id": payload.get("session_id"),
        "phrase": phrase[:40],
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass  # the count is best effort; the note below still helps this answer


def on_prompt() -> None:
    payload = json.load(sys.stdin)
    if (
        not isinstance(payload, dict)
        or payload.get("hook_event_name") != "UserPromptSubmit"
    ):
        return
    prompt = payload.get("prompt")
    if not isinstance(prompt, str) or prompt.lstrip().startswith(NOTIFICATION):
        return
    phrase = find_phrase(prompt)
    if phrase is None:
        return
    log_event(payload, phrase)
    out = {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": NOTE.format(phrase=phrase[:40]),
        }
    }
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")


def report() -> None:
    weeks: collections.Counter[str] = collections.Counter()
    path = log_path()
    try:
        lines = path.read_text(encoding="utf-8").splitlines() if path else []
    except OSError:
        lines = []
    for line in lines:
        try:
            ts = dt.datetime.fromisoformat(json.loads(line)["ts"])
        except (ValueError, KeyError, TypeError):
            continue
        y, w, _ = ts.isocalendar()
        weeks[f"{y}-W{w:02d}"] += 1
    for week in sorted(weeks):
        print(f"{week}: {weeks[week]}건")
    print(f"합계: {sum(weeks.values())}건")


def main() -> None:
    if "--report" in sys.argv[1:]:  # counting past events works with the hook off too
        report()
        return
    if option("confusion_watch").strip().lower() in OFF:
        return
    try:
        on_prompt()
    except Exception:  # noqa: BLE001  # fail-open: never block or break the user's prompt
        pass


if __name__ == "__main__":
    main()
    sys.exit(0)
