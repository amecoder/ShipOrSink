#!/usr/bin/env python3
"""Choice answers for the restate gate: "둘다 고치자" after a decision block that offered "… 고치기", and "리눅스"
picking the one option "리눅스가 맡기" after a reply that restated the scope.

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
    "말",
    "미루",
    "보류하",
    "그만두",
    "취소하",
    "멈추",
    "중단하",
    "연기하",
    "건너뛰",
    "두",
    "놔두",
    "쉬",
    "빼",
)
# Words that turn "하자"/"두자" into putting it off: "나중에 하자", "그대로 두자".
PUT_OFF_WORDS = frozenset({"나중에", "나중", "그대로"})
CHOOSERS = frozenset(
    {"둘다", "둘", "셋다", "셋", "다", "모두", "전부", "전부다", "모두다"}
)


def offered_options(reply: str) -> list[str]:
    """The option bullets right under the decision block's head line, or [] when the reply has none."""
    lines = reply.splitlines()
    for i, line in enumerate(lines):
        if not line.lstrip().startswith(
            OPTIONS_HEAD
        ):  # not "아래는 지금 고를 수 있는 건 아니야"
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


def picks_offered(
    tokens: list[str], options: list[str], fillers: frozenset[str]
) -> bool:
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


# The restated scope ("내가 이해한 범위는 …") a single-option pick needs in the reply's marker zone.
SCOPE_MARKERS = ("이해한", "이해했어")
EN_SCOPE = re.compile(r"\bi underst(?:and|ood)\b", re.I)
# Parts of an option name that refuse, stop or put the work off whatever the verb: "보류", "나중에 하기",
# "배포하지 않기", "중단", "멈추기", "취소", "그만하기" (review 2026-12-27: these unlocked writes when picked).
# Matched at the start of a word only, so 「무중단 배포하기」 is a choice (second review); 「않」 anywhere, as it only
# ever negates ("배포하지 않기", "배포하지않기").
PUT_OFF_NAMES = ("보류", "나중", "미루", "중단", "멈추", "멈춤", "취소", "그만")
NEGATING = "않"
# Whole words that refuse: "안 함", "안함", "안".
REFUSE_WORDS = frozenset({"안", "안함", "안해", "안하기"})
# Around a typed answer or an option name: spaces, closing punctuation, quotes and markdown emphasis.
EDGES = " \t.!~\"'“”‘’*_`「」『』"
MIN_PREFIX = 2


def restated(zone: str) -> bool:
    """True when the reply's marker zone holds a restatement of the scope."""
    return any(m in zone for m in SCOPE_MARKERS) or bool(EN_SCOPE.search(zone))


def clean(text: str) -> str:
    return " ".join(text.strip().strip(EDGES).split())


def chosen(prompt: str, options: list[str]) -> str | None:
    """The one option the whole prompt names: its exact name, or the start of exactly one option's name."""
    text = clean(prompt)
    if not text or "\n" in prompt.strip():
        return None
    names = [clean(o) for o in options]
    exact = [n for n in names if n == text]
    if exact:
        return exact[0] if len(exact) == 1 else None
    starts = [n for n in names if n.startswith(text)] if len(text) >= MIN_PREFIX else []
    return starts[0] if len(starts) == 1 else None


def puts_off(name: str) -> bool:
    """True for an option that puts the work off: "지금은 두기", "보류", "미루기" (but "빼기" is a choice)."""
    words = name.split()
    last = words[-1] if words else ""
    stem = last[:-1] if last.endswith("기") and len(last) > 1 else last
    if stem == "빼":
        return False
    return (
        stem.endswith(PUT_OFF)
        or any(word.startswith(PUT_OFF_NAMES) for word in words)
        or NEGATING in name
        or bool(PUT_OFF_WORDS.intersection(words))
        or bool(REFUSE_WORDS.intersection(words))
    )


def picks_one(prompt: str, options: list[str], scope: bool) -> bool:
    """True when the prompt picks exactly one offered option that does not put the work off, after a restated scope.

    The caller has already ruled out a question mark and a negation word in the prompt.
    """
    if not scope or not options:
        return False
    name = chosen(prompt, options)
    return name is not None and not puts_off(name)
