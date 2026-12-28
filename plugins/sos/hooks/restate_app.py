#!/usr/bin/env python3
"""Prompts the app sends, not the user, for the restate gate: they leave the turn's lock as it is.

A background task's report (<task-notification>), a linked session ending its turn (<side-sessions-event>), CI news
(<ci-monitor-event>), a message from another session (<cross-session-message from=… from-name=…>) and a teammate's
message (<teammate-message teammate_id=…>). The tagged ones count only when the whole prompt is one or more such
"<tag …>…</tag>" blocks, so a user line written next to one is judged as usual. A locked turn stays locked and an
approved turn stays approved: the sender's words are not the user's, and they cancel no approval either.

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
)
_TAGS = "|".join(APP_TAGS)
# one block: the opening tag (attributes allowed), no other opening app tag inside, and its own closing tag
_BLOCK = rf"<({_TAGS})(?:\s[^>]*)?>(?:(?!<(?:{_TAGS})[\s>]).)*</\1>"
APP_EVENT = re.compile(rf"\s*(?:{_BLOCK}\s*)+", re.S)


def from_app(prompt: str) -> bool:
    """True when the app, not the user, wrote this prompt."""
    return prompt.lstrip().startswith(NOTIFICATION) or bool(APP_EVENT.fullmatch(prompt))
