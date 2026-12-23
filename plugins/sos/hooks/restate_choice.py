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
# Words that pick options without naming one: "둘다", "둘 다", "모두", "전부".
CHOOSERS = frozenset({"둘다", "둘", "셋다", "셋", "다", "모두", "전부", "전부다", "모두다"})
OPTION_NUMBER = re.compile(r"[0-9]+번?|[A-Za-z]")  # "1번", "2", "a" once punctuation is split off


def offered_options(reply: str) -> list[str]:
    """The option bullets right under the decision block's head line, or [] when the reply has none."""
    lines = reply.splitlines()
    for i, line in enumerate(lines):
        if OPTIONS_HEAD not in line:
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

    The choice is a CHOOSERS word or an option number; the verb is one "~자" word whose stem ends an
    option as "~기" or "~자" ("고치자" for "버그 A 고치기"). Anything else on the line keeps it locked.
    """
    if not options:
        return False
    verbs = [t for t in tokens if t.endswith("자") and len(t) > 1]
    if len(verbs) != 1:
        return False
    stem = verbs[0][:-1]
    if not any(stem + "기" in o or stem + "자" in o for o in options):
        return False
    rest = [t for t in tokens if t != verbs[0]]
    chosen = [t for t in rest if t in CHOOSERS or OPTION_NUMBER.fullmatch(t)]
    return bool(chosen) and all(t in fillers or t in chosen for t in rest)
