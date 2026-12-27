"""Read an ending session's transcript for the save hook: its last 「열린 작업」 block and its 「끝냄:」 lines.

Only the main thread's assistant text counts (no sidechain), fenced code is ignored, and a record that is not
JSON is skipped. Ported from the personal handoff-open-tasks.sh.
"""

from __future__ import annotations

import contextlib
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from resume_lib import parse_time

HEADING = re.compile(r"^열린 작업(\s*\(이 세션\))?\s*$")
INLINE = re.compile(r"^열린 작업\s*:\s*\S")
FENCE = re.compile(r"^\s*(```|~~~)")
DONE_LINE = re.compile(r"^\s*(?:[-*]\s+)?끝냄\s*:\s*(\S.*?)\s*$")
FLUSH_ITEM = re.compile(r"^\d+\.\s")
ITEM_INDENT = "  "


@dataclass(frozen=True)
class Found:
    """The last open-tasks block of a transcript, when that answer was written, and the done marks (newest first)."""

    lines: tuple[str, ...]
    written: datetime | None
    done: tuple[str, ...] = ()

    def is_none(self) -> bool:
        return len(self.lines) == 1 and bool(INLINE.match(self.lines[0]))


def unfenced(text: str) -> tuple[str, ...]:
    """The lines of one message with fenced code (and the fences) blanked out."""
    out: list[str] = []
    in_fence = False
    for line in text.splitlines():
        fence = bool(FENCE.match(line))
        out.append("" if fence or in_fence else line)
        in_fence = in_fence != fence
    return tuple(out)


def done_in(text: str) -> tuple[str, ...]:
    """Tasks one message marks as finished, in the order written."""
    return tuple(
        hit.group(1) for line in unfenced(text) if (hit := DONE_LINE.match(line))
    )


def _items_below(lines: tuple[str, ...]) -> tuple[str, ...]:
    items: list[str] = []
    for nxt in lines:
        flush = bool(FLUSH_ITEM.match(nxt))  # a list written without the usual indent
        if not nxt.strip() or not (flush or nxt[:1].isspace()):
            break
        items.append((ITEM_INDENT if flush else "") + nxt.rstrip())
    return tuple(items)


def block_in(text: str) -> tuple[str, ...] | None:
    """The last open-tasks block in one message, ignoring fenced code."""
    found: tuple[str, ...] | None = None
    lines = unfenced(text)
    for i, line in enumerate(lines):
        if INLINE.match(line):
            found = (line.rstrip(),)
        elif HEADING.match(line):
            found = (line.rstrip(), *_items_below(lines[i + 1 :]))
    return found


def records(transcript: str) -> Iterator[dict[str, Any]]:
    with open(transcript, encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            with contextlib.suppress(ValueError):
                rec = json.loads(raw)
                if isinstance(rec, dict):
                    yield rec


def _texts(rec: dict[str, Any]) -> list[str]:
    if rec.get("type") != "assistant" or rec.get("isSidechain"):
        return []
    message = rec.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return []
    return [
        str(p.get("text") or "")
        for p in content
        if isinstance(p, dict) and p.get("type") == "text"
    ]


def last_block(transcript: str) -> Found | None:
    found: Found | None = None
    done: list[str] = []
    for rec in records(transcript):
        for text in _texts(rec):
            done += done_in(text)
            hit = block_in(text)
            if hit:
                found = Found(hit, parse_time(rec.get("timestamp")))
    # newest mark first, each name once
    return replace(found, done=tuple(dict.fromkeys(reversed(done)))) if found else None
