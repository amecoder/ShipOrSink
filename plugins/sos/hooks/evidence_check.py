#!/usr/bin/env python3
"""UserPromptSubmit hook: before a question that asks for a conclusion is answered, list the evidence to look at.

Without it, answers to hard questions rested on the settings and documents already read and missed the record that
overturned them. With it, hidden hard questions went from 33/48 right to 47/48 (Korean, made-up projects, judged by
two models). NOTE is the wording that was measured: a new wording has to be measured again.

It speaks on a question or a request for a recommendation, and stays silent when the prompt names a file (the
person already said where to look) or asks for research. Only the user's own words count, and nothing is stored.
Off when the plugin option `evidence_check` is false and in claude -p (evidence-check.sh checks both).
"""

from __future__ import annotations

import json
import re
import sys

from restate_app import cut_short, users_words, without_events

ASKS = re.compile(r"\?|？|추천|할까|될까|어때|뭐가 (?:좋|나)")
RESEARCH = re.compile(r"조사|알아봐|찾아봐|비교해")
# One character before the dot is enough and keeps a long unbroken paste fast. 「a.yaml에서」, a particle right behind
# the name, does not count as naming a file: the measured runs had the checklist on such questions too.
NAMED = re.compile(r"[\w./-]\.[A-Za-z]{1,5}\b")
NOTE = """결론을 내기 전에 한 번 점검한다. 아래에서 아직 직접 보지 않은 것이 있으면 지금 찾아서 연다.
- 앞 차례에 읽은 설정이나 문서만으로 답했다면, 그대로 되고 있는지 보여 주는 최근 실행 기록, 결과물, 현장 기록
- 이 대상에만 적용되는 예외, 바뀐 사항, 바깥 제한
- 찾은 원인을 고쳐도 같은 증상을 남기는 다른 원인
- 질문이 사실처럼 말한 것이 정말 그런지
찾아도 없는 값은 옛 값으로 채우지 말고 모른다고 쓴다.
점검을 마친 뒤에 답을 쓴다. 이 점검 이야기는 쓰지 않는다."""


def asks_for_conclusion(prompt: str) -> bool:
    words = without_events(users_words(prompt))
    if cut_short(prompt, words):
        return False
    return bool(ASKS.search(words)) and not (
        NAMED.search(words) or RESEARCH.search(words)
    )


def main() -> None:
    data = json.load(sys.stdin)
    if data.get("hook_event_name") != "UserPromptSubmit" or data.get("agent_id"):
        return
    if asks_for_conclusion(data["prompt"]):
        out = {"hookEventName": "UserPromptSubmit", "additionalContext": NOTE}
        sys.stdout.write(
            json.dumps({"hookSpecificOutput": out}, ensure_ascii=False) + "\n"
        )


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001  # fail-open: a checklist must never get in the way of a prompt
        pass
    sys.exit(0)
