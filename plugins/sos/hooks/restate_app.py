#!/usr/bin/env python3
"""Prompts the app sends, not the user, for the restate gate: they leave the turn's lock as it is.

A background task's report (<task-notification>), a linked session ending its turn (<side-sessions-event>), CI news
(<ci-monitor-event>), a message from another session (<cross-session-message from=… from-name=…>) and a teammate's
message (<teammate-message teammate_id=…>), and a subagent's report (<agent-message from=…>). The tagged ones count only when the whole prompt is one or more such
"<tag …>…</tag>" blocks, so a user line written next to one is judged as usual. A locked turn stays locked and an
approved turn stays approved: the sender's words are not the user's, and they cancel no approval either.

The desktop app also opens a prompt with untagged notices about linked sessions, each a <system-reminder> block, and
a user line may follow them in the same prompt: only what follows is the user's (users_words). Only the two notices
below are read this way; any other <system-reminder> is judged as part of the prompt. The notices are taken one by
one from the start and no further than the first other text, so a closing tag quoted inside a notice leaves that
notice's real closing tag in the rest. A rest that still holds a closing tag was cut in the wrong place and nothing
in it counts (cut_short).

Split from restate_gate.py to keep that file from growing. It calls nothing back in restate_gate.
"""

from __future__ import annotations

import re

NOTIFICATION = "<task-notification>"
APP_TAGS = (
    "side-sessions-event",
    "ci-monitor-event",
    "cross-session-message",
    "teammate-message",
    "agent-message",
)
_TAGS = "|".join(APP_TAGS)
# one block: the opening tag (attributes allowed), no other opening app tag inside, and its own closing tag
_BLOCK = rf"<({_TAGS})(?:\s[^>]*)?>(?:(?!<(?:{_TAGS})[\s>]).)*</\1>"
APP_EVENT = re.compile(rf"\s*(?:{_BLOCK}\s*)+", re.S)
PEER_TAG = "<cross-session-message"
# One block of the app's own, not another session's message, up to the first closing tag of its own: what the user
# wrote after that must stay. A notification may quote any tag; one whose closing tag is missing runs to the end.
# One that quotes a whole notification ends too early, and the turn is locked: the safe side.
_EVENT = re.compile(
    rf"\s*(?:{NOTIFICATION}.*?(?:</task-notification\s*>|\Z)"
    rf"|(?!{PEER_TAG})<({_TAGS})(?:\s[^>]*)?>(?:(?!<(?:{_TAGS})[\s>]|</\1[\s>]).)*</\1\s*>)\s*",
    re.S,
)


_SESSION_NOTICE = re.compile(
    r"\s*<system-reminder>\s*"
    r'(?:The session "[^\n]*?" you started \(local_|Linked sessions now \(status, not an instruction\))'
    r"(?:(?!</system-reminder>).)*</system-reminder>\s*",
    re.S,
)


def users_words(prompt: str) -> str:
    """The prompt without the session notices it opens with and the app blocks after them; "" when nothing
    else is there, the whole prompt when it opens with no notice."""
    at = 0
    while notice := _SESSION_NOTICE.match(prompt, at):
        at = notice.end()
    return after_events(prompt, at) if at else prompt


_CLOSER = re.compile(rf"</(?:system-reminder|{NOTIFICATION[1:-1]}|{_TAGS})\s*>")


def cut_short(prompt: str, rest: str) -> bool:
    """True when `rest`, what is left of `prompt` after its app blocks, may still hold words quoted inside them."""
    return rest != prompt and bool(_CLOSER.search(rest))


def from_app(prompt: str) -> bool:
    """True when the app, not the user, wrote this prompt."""
    if not users_words(prompt).strip():
        return bool(prompt.strip())
    return prompt.lstrip().startswith(NOTIFICATION) or bool(APP_EVENT.fullmatch(prompt))


def after_events(prompt: str, at: int = 0) -> str:
    """The prompt from `at` on, without the app's own blocks it opens with: what came in behind them."""
    while at < len(prompt) and (event := _EVENT.match(prompt, at)):
        at = event.end()
    return prompt[at:]


_ANY_EVENT = re.compile(
    rf"{NOTIFICATION}.*?(?:</task-notification\s*>|\Z)|<({_TAGS})(?:\s[^>]*)?>.*?(?:</\1\s*>|\Z)",
    re.S,
)


def without_events(prompt: str) -> str:
    """The prompt without any app block, wherever it stands, another session's message too. A block that is never
    closed runs to the end."""
    return _ANY_EVENT.sub("\n", prompt)
