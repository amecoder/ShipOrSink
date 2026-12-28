#!/usr/bin/env python3
"""The previous reply, read from the transcript, for the restate gate. Split from restate_gate.py."""

from __future__ import annotations

import json
import os
from typing import Any

TAIL_BYTES = 4 * 1024 * 1024  # the previous reply is near the end of the transcript


def last_reply(transcript: str) -> str:
    """Text of the last assistant message that has text, joined across its streamed parts."""
    if not transcript or not os.path.isfile(transcript):
        return ""
    size = os.path.getsize(transcript)
    with open(transcript, "rb") as fh:
        fh.seek(max(0, size - TAIL_BYTES))
        raw = fh.read().decode("utf-8", errors="ignore")
    last_id: Any = None
    texts: list[str] = []
    for line in raw.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue  # the first line of the tail may be cut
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
        mid = msg.get("id")
        if mid is None or mid != last_id:
            last_id, texts = mid, []
        texts = [*texts, *parts]
    return "".join(texts)
