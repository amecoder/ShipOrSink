#!/usr/bin/env python3
"""Whether a prompt approves what the previous reply asked for, for the restate gate: the words that approve or
refuse, the marks of a reply that asks for approval, and the state a prompt leads to (decide).

Split from restate_gate.py to keep that file under the 800-line limit. It calls nothing back in restate_gate.
"""

from __future__ import annotations

import re

from restate_app import (
    after_events,
    cut_short,
    from_app,
    users_words,
    without_events,
)
from restate_choice import offered_options, picks_offered, picks_one, restated
from restate_reply import last_reply
from sos_option import option  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

# also typed as one word, 「확인생략」. Refused right behind it ("확인 생략하지 마", "확인 생략은 안 됩니다") it does not
# count: 안·못 as a word of its own, whatever follows, or joined to 하다·되다 (not 안드로이드, 안내).
_NO = r"(?:안|못)(?:[ \t]|[돼되된될됨됩하할한함합해했])"
SKIP = re.compile(
    rf"확인[ \t]*생략(?![은을도]?[ \t]*(?:하지(?!만)|(?:하면|해선|해서는)[ \t]*{_NO}|말(?:고|아|자|라)|마(?:[ \t.!]|세요|$)"
    rf"|{_NO}|없이|금지))",
    re.M,
)
# English "확인 생략": the prompt starts with "skip restate" or "skip approval" as whole words, any case.
# Only at the start, so a sentence that mentions it ("do not skip restate", "explain how to skip approval")
# stays locked. Accepted limit: a prompt that opens with the phrase to talk about it ("skip approval step
# in the PR workflow …") unlocks too.
EN_SKIP = re.compile(r"skip\s+(?:restate|approval)(?![\w-])", re.I)
# The previous reply asked for approval when it has one of these
# (decision block, numbered question, restatement, "진행할까?").
MARKERS = ("내 추천은", "추천:", "이해했어", "이해한", "진행할까")
# The English markers, matched without case.
EN_MARKERS = re.compile(
    r"\b(?:i understand|i understood|my recommendation is|recommended:|shall i proceed)",
    re.I,
)
# Markers count only where an approval request sits: the first HEAD_LINES lines (a restatement opens
# the reply), the last TAIL_LINES lines (a decision block or "진행할까?" closes it), and open-task lines
# still waiting for a decision with the keyword lines indented right under them ("추천: 올린다"). A marker
# in the middle of a long report, or on any other open-task line, does not ask for approval. Lines are counted without blank lines and without the open-task list.
HEAD_LINES = 10
TAIL_LINES = 20
WAITING = "결정 대기"
# The list head is a line of its own: "열린 작업 (이 세션)", "열린 작업: 없음", "Open tasks (this session)",
# matched after dropping markdown emphasis and a heading mark ("**열린 작업** (이 세션)", "## 열린 작업").
OPEN_TASKS = re.compile(
    r"^(?:#+\s*)?(?:열린 작업|open tasks)\s*(?:\([^)]*\)|:\s*(?:없음|none)?)?\.?$", re.I
)
EMPHASIS = re.compile(r"[*_]")
# Lines of the list under the head: blank, indented, numbered or bulleted.
LIST_ITEM = re.compile(r"^(?:\s*$|\s+\S|\s*(?:\d+[.)]|[-*•])\s)")
# A numbered or bulleted item of the list, and a keyword line under one (the output style's 「열쇠말 줄」).
LIST_HEAD = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s")
KEY_LINE = re.compile(r"^\s+(?:정할 것|추천|왜|뒤|같은 일):")
# The item's own state paren, and a 추천 keyword at the head of a keyword line or after its ` / `·` · ` parting.
WAITING_PAREN = re.compile(r"\(\s*결정 대기\s*\)")
KEY_PICK = re.compile(r"(?:^\s+|\s[/·]\s)추천:")
TOKEN_SPLIT = re.compile(r"[\s.,!?~…·\"'“”‘’()\[\]{}<>:;/\\|*`-]+")
# ㅇㅇ, dmd (응) and tmddls (승인) are the same words typed with the keyboard left in the other layout.
# "~자" words are a fixed list, not any word ending in 하자: "중지하자", "생략하자", "롤백하자" or a negation
# written as one word ("진행안하자") are other instructions. One that is missing only keeps the turn locked.
APPROVAL = re.compile(
    r"(승인(해|할게|한다|이야|해요)?|진행해(줘|라|요|봐)?|진행하자|응+|맞[아어]요?|좋아요?|추천대로"
    r"|하자|시작하자|만들자|가자|ㅇㅇ+|dmd|tmddls|굿|어+|그래요?|그러자)"
)
NEGATION = re.compile(
    r"(^|\s)안(\s|$)|안\s?돼|아니|말고|하지\s?마|하지\s?말|없이|말아|멈춰|보류|취소"
)
# English approval: single words, and phrases as token tuples (the apostrophe of "let's" splits it).
# "go", "right" and "fine" alone are left out: they are as often a new instruction or a reaction.
EN_WORDS = frozenset(
    {
        "yes",
        "yep",
        "yeah",
        "ok",
        "okay",
        "sure",
        "good",
        "approve",
        "approved",
        "proceed",
        "lgtm",
        "agreed",
        "continue",
    }
)
EN_PHRASES = (
    ("go", "ahead"),
    ("sounds", "good"),
    ("looks", "good"),
    ("do", "it"),
    ("let", "s", "go"),
    ("lets", "go"),
    ("let", "s", "do", "it"),
    ("lets", "do", "it"),
    ("as", "recommended"),
)
# English words that turn an approval into a condition or a refusal: "yes but …", "no wait", "not yet".
EN_NEGATION = re.compile(
    r"\b(?:no|not|don[’']?t|wait|stop|hold|cancel|instead|but|without|never)\b", re.I
)
# Words that may stand next to an approval word without making the line a new instruction.
FILLERS = frozenset(
    {
        "그럼",
        "바로",
        "지금",
        "네",
        "예",
        "요",
        "너",
        "그렇게",
        "그대로",
        "해",
        "줘",
        "봐",
        "please",
        "then",
    }
)
OPTION_NAME = re.compile(
    r"[A-Za-z]|[0-9]+번?"
)  # "a", "(b)", "1번", "2)" once punctuation is split off
# Words naming which numbered item the line answers: "확인 1 맞어", "정할 것 1번 응", "질문 2 추천대로".
OPTION_LABELS = frozenset({"확인", "질문", "정할", "것"})
SPACED_WORD = re.compile(r"추천\s+대로")  # "추천 대로" is written both ways
GO = "진행"  # approves only as the whole line, or as the last word right after a "~대로" word or a GO_LEADS word
GO_LEADS = frozenset({"이어서", "계속", "이대로"})
# The only words a GO_LEADS word joins: "이대로 가자", "계속 하자", "이어서 만들자", "이어서 진행해"
GO_APPROVAL = re.compile(r"진행해(줘|라|요|봐)?|진행하자|하자|시작하자|가자|만들자")
# The list people see (lock notice, plugin.json, README). tests/test-restate-gate.sh S9 checks that every
# word in it unlocks and that plugin.json and README carry the same text.
BUILTIN_WORDS = (
    "승인·승인해·tmddls·진행해·진행하자·이대로 진행·이어서 진행·계속 진행·응·어·ㅇㅇ·dmd·그래·그러자·맞아·맞어·좋아·굿·추천대로·하자·시작하자·만들자·가자"
    "·yes·yep·yeah·ok·okay·sure·good·approve·approved·proceed·lgtm·agreed·continue"
    "·go ahead·sounds good·looks good·do it·let's go·let's do it·as recommended"
)


def marker_zone(reply: str) -> str:
    """The parts of the reply where an approval marker counts (see HEAD_LINES)."""
    body: list[str] = []
    waiting: list[str] = []
    in_list = False
    under_waiting = False  # the last item of the list waits for a decision
    for line in reply.splitlines():
        if OPEN_TASKS.match(EMPHASIS.sub("", line).strip()):
            in_list = True
            under_waiting = False
            continue
        if in_list and LIST_ITEM.match(line):
            if not line.strip():
                under_waiting = (
                    False  # a blank line ends the item, as the board reads the list
                )
            elif LIST_HEAD.match(line):
                under_waiting = bool(WAITING_PAREN.search(line))
            # Under a waiting item only a keyword line's 추천 counts, not other marker words in its values.
            keyed = (
                under_waiting
                and bool(KEY_LINE.match(line))
                and bool(KEY_PICK.search(line))
            )
            waiting = (
                [*waiting, line]
                if WAITING in line
                else [*waiting, "추천:"]
                if keyed
                else waiting
            )
            continue
        in_list = False
        under_waiting = False
        body = [*body, line]
    lines = [line for line in body if line.strip()]
    return "\n".join(lines[:HEAD_LINES] + lines[HEAD_LINES:][-TAIL_LINES:] + waiting)


def asks_approval(reply: str) -> bool:
    zone = marker_zone(reply)
    return any(marker in zone for marker in MARKERS) or bool(EN_MARKERS.search(zone))


def tokens_of(text: str) -> list[str]:
    return [token for token in TOKEN_SPLIT.split(text) if token]


def custom_words() -> list[list[str]]:
    """Approval words from the plugin option approval_words, each as its tokens. Empty means built-in."""
    raw = option("approval_words")
    return [
        words
        for words in (tokens_of(entry.lower()) for entry in re.split(r"[,\n]", raw))
        if words
    ]


def approval_spans(tokens: list[str], custom: list[list[str]]) -> list[tuple[int, int]]:
    """(start, end) token spans that are approval words. With custom words only those count. Built-in:
    an approval word, or a bare "진행" that ends the line alone or after a "~대로" word ("이대로 진행").
    A GO_LEADS word right before "진행해"/"진행하자" is part of that approval. English words and phrases
    (EN_WORDS, EN_PHRASES) count too. Tokens come in lower case."""
    if custom:
        return [
            (i, i + len(words))
            for words in custom
            for i in range(len(tokens) - len(words) + 1)
            if tokens[i : i + len(words)] == words
        ]
    spans = [
        # "이어서 진행해", "계속 진행하자": the lead word belongs to the approval
        (
            i - 1
            if i and GO_APPROVAL.fullmatch(token) and tokens[i - 1] in GO_LEADS
            else i,
            i + 1,
        )
        for i, token in enumerate(tokens)
        if APPROVAL.fullmatch(token) or token in EN_WORDS
    ]
    spans = [
        *spans,
        *(
            (i, i + len(phrase))
            for phrase in EN_PHRASES
            for i in range(len(tokens) - len(phrase) + 1)
            if tuple(tokens[i : i + len(phrase)]) == phrase
        ),
    ]
    if tokens and tokens[-1] == GO:
        if len(tokens) == 1:
            spans = [*spans, (0, 1)]
        elif tokens[-2].endswith("대로") or tokens[-2] in GO_LEADS:
            spans = [*spans, (len(tokens) - 2, len(tokens))]
    return spans


def line_kind(line: str, custom: list[list[str]]) -> str:
    """ "full" when the line is only approval words, fillers, option names and their labels; "part" when it has an
    approval word next to other words; "none" when it has none or a negation."""
    if NEGATION.search(line) or EN_NEGATION.search(line):
        return "none"
    tokens = tokens_of(line.lower())
    spans = approval_spans(tokens, custom)
    if not spans:
        return "none"
    covered = {i for start, end in spans for i in range(start, end)}
    rest = [t for i, t in enumerate(tokens) if i not in covered]
    if any(t in OPTION_LABELS for t in rest) and not any(
        OPTION_NAME.fullmatch(t) for t in rest
    ):
        return "part"  # a label names a numbered item; "응 질문" alone is not an answer to one
    return (
        "full"
        if all(
            t in FILLERS or t in OPTION_LABELS or OPTION_NAME.fullmatch(t) for t in rest
        )
        else "part"
    )


def approval(prompt: str, custom: list[list[str]]) -> str:
    """ "all" when every non-empty line is only an approval, "mixed" when an approval stands next to
    other words or other lines, "none" otherwise."""
    lines = [
        SPACED_WORD.sub("추천대로", line)
        for line in prompt.splitlines()
        if line.strip()
    ]
    kinds = [line_kind(line, custom) for line in lines]
    if all(kind == "full" for kind in kinds) and kinds:
        return "all"
    return "none" if all(kind == "none" for kind in kinds) else "mixed"


def en_skip(prompt: str) -> bool:
    """True when the prompt opens with the English skip phrase."""
    return bool(EN_SKIP.match(prompt.lstrip()))


def skips(said: str) -> bool:
    """True when the user wrote the skip phrase; one inside an app block, wherever it stands, is not theirs."""
    own = without_events(said)
    # English is judged on the text as it came: taking a block out must not join "skip" and "approval"
    return not cut_short(said, own) and bool(SKIP.search(own) or en_skip(said))


def decide(
    prompt: str, transcript: str, custom: list[list[str]]
) -> tuple[str, str] | None:
    """(state, reason) for this prompt, or None when the prompt is not the user's words."""
    if from_app(prompt):
        return None
    words = users_words(prompt)
    said = after_events(words)  # words quoted in app blocks approve nothing
    if cut_short(prompt, said):
        return "locked", "mixed"
    if skips(said):
        return "unlocked", "skip"
    prompt = words
    kind = approval(prompt, custom)
    # "둘다 고치자?" asks, "둘 다 보류하자" refuses
    if (
        kind == "none"
        and not custom
        and "?" not in prompt
        and not NEGATION.search(prompt)
    ):
        # "둘다 고치자" after a decision block offering "… 고치기": a choice of the offered options
        # or "리눅스" picking the one option "리눅스가 맡기" after a reply that restated the scope
        reply = last_reply(transcript)
        options = offered_options(reply)
        if asks_approval(reply) and (
            picks_offered(tokens_of(prompt.lower()), options, FILLERS)
            or picks_one(prompt, options, restated(marker_zone(reply)))
        ):
            return "unlocked", "approved"
    if kind != "all":
        return "locked", "mixed" if kind == "mixed" else "new-prompt"
    if asks_approval(last_reply(transcript)):
        return "unlocked", "approved"
    return "locked", "no-marker"
