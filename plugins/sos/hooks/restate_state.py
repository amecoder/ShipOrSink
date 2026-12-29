#!/usr/bin/env python3
"""State and output helpers for the restate gate: where the per-session state lives, how it is written,
how hook output is printed and where errors are logged. None of them calls back into restate_gate.

Split from restate_gate.py to keep that file under the 800-line limit.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from typing import Any

UNSAFE = re.compile(r"[^\w.-]")


def data_path(name: str) -> str:
    """A path under ${CLAUDE_PLUGIN_DATA}, the plugin's own data folder."""
    root = os.environ.get("CLAUDE_PLUGIN_DATA")
    if not root:
        raise RuntimeError("CLAUDE_PLUGIN_DATA is not set")
    return os.path.join(root, name)


def state_path(session: str) -> str:
    return os.path.join(data_path("restate-gate"), f"{UNSAFE.sub('_', session)}.json")


def session_of(data: dict[str, Any]) -> str:
    """The session id as the wrapper reads it (jq -r): 0 is "0", not "unknown"."""
    sid = data.get("session_id")
    return "unknown" if sid is None or sid == "" else str(sid)


def emit(payload: dict[str, Any]) -> None:
    """Hook output as UTF-8 bytes with ASCII escapes, whatever the locale's encoding. A lone surrogate is
    escaped too, so the JSON stays valid."""
    sys.stdout.buffer.write((json.dumps(payload) + "\n").encode("ascii"))
    sys.stdout.buffer.flush()


def write_state(path: str, state: str, reason: str) -> None:
    """Write the state through a temporary file and a rename. When the folder refuses new files but the old
    state file is writable, overwrite it in place, so a locked turn never keeps the previous approval."""
    record = {
        "state": state,
        "reason": reason,
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(record, fh)
        os.replace(tmp, path)
    except OSError:
        if not os.path.isfile(path):
            raise
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(record, fh)


def is_unlocked(path: str) -> bool:
    try:
        with open(path, encoding="utf-8") as fh:
            return bool(json.load(fh).get("state") == "unlocked")
    except (OSError, ValueError, AttributeError):
        return False


def log_error(mode: str, exc: Exception) -> None:
    try:
        err = data_path("restate-gate.err")
        os.makedirs(os.path.dirname(err) or ".", exist_ok=True)
        with open(err, "a", encoding="utf-8") as fh:
            fh.write(
                f"{time.strftime('%Y-%m-%dT%H:%M:%S%z')} {mode or '?'}: {type(exc).__name__}: {exc}\n"
            )
    except Exception:  # nowhere to write: stay silent, the hook still passes
        pass
