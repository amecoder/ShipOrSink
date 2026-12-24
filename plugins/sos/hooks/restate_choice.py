#!/usr/bin/env python3
"""Choice answers for the restate gate: "둘다 고치자" after a decision block that offered "… 고치기".

Split from restate_gate.py to keep that file from growing. It reads only the prompt and the text of the
previous reply, and calls nothing back in restate_gate.
"""

from __future__ import annotations

import re

# The decision block of the output style: this line, then the options as "- " bullets.
OPTIONS_HEAD = "고를 수 있는 건"
BULLET = re.compile(r"^\s*[-*•]\s+(.+)$")
# Words that pick all the options: "둘다", "둘 다", "모두", "전부". Not a number: "1번 변경하자" would have to
# match that option's own verb.
# Verb stems that refuse or put off the work: a choice with one of them is not a go-ahead.
PUT_OFF = (
    "말", "미루", "보류하", "그만두", "취소하", "멈추", "중단하", "연기하", "건너뛰", "두", "놔두", "쉬", "빼"
)
# Words that turn "하자"/"두자" into putting it off: "나중에 하자", "그대로 두자".
PUT_OFF_WORDS = frozenset({"나중에", "나중", "그대로"})
CHOOSERS = frozenset({"둘다", "둘", "셋다", "셋", "다", "모두", "전부", "전부다", "모두다"})


def offered_options(reply: str) -> list[str]:
    """The option bullets right under the decision block's head line, or [] when the reply has none."""
    lines = reply.splitlines()
    for i, line in enumerate(lines):
        if not line.lstrip().startswith(OPTIONS_HEAD):  # not "아래는 지금 고를 수 있는 건 아니야"
            continue
        options: list[str] = []
        for below in lines[i + 1 :]:
            match = BULLET.match(below)
            if match:
                options.append(match.group(1))
            elif below.strip() or options:
                break
        return options
    return []


def picks_offered(tokens: list[str], options: list[str], fillers: frozenset[str]) -> bool:
    """True when the tokens are only a choice of offered options and one verb those options offer.

    The choice is a CHOOSERS word; the verb is one "~자" word whose stem plus "기" or "자" is the last word
    of every option ("고치자" for "버그 A 고치기", not "말자" for "단말기 교체하기"). "말자" never picks.
    Anything else on the line keeps it locked.
    """
    if not options:
        return False
    verbs = [t for t in tokens if t.endswith("자") and len(t) > 1]
    if len(verbs) != 1:
        return False
    stem = verbs[0][:-1]
    # "둘다 말자", "둘 다 미루자", "나중에 하자" put the work off, whatever the options say
    if stem.endswith(PUT_OFF) or PUT_OFF_WORDS.intersection(tokens):
        return False
    # every option must end in this verb: "둘다 변경하자" does not pick "파일 삭제하기"
    last_words = [o.split()[-1].strip("\"'.!") if o.split() else "" for o in options]
    if not all(w in (stem + "기", stem + "자") for w in last_words):
        return False
    rest = [t for t in tokens if t != verbs[0]]
    chosen = [t for t in rest if t in CHOOSERS]
    return bool(chosen) and all(t in fillers or t in chosen for t in rest)
