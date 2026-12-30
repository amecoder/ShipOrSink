#!/usr/bin/env python3
"""The time a prompt may be judged for, and a record of prompts that took long, for the restate gate.

Claude Code kills the hook at the timeout in hooks.json and blocks the prompt without a reason. So the gate
stops itself earlier (Overrun): the turn stays locked, the session is told why, and a signed ticket that was
not fully checked is not used up. It calls nothing back in restate_gate.
"""

from __future__ import annotations

import json
import os
import signal
import time

from restate_state import data_path

# hooks.json gives the prompt hook 30 s: the rest is for the shell and Python to start and to write the result
PROMPT_SECONDS = 20.0
SLOW_SECONDS = (
    2.0  # a prompt that took this long is recorded; the usual one takes 0.1 s
)
LOG_BYTES = 256 * 1024
STARTED = time.monotonic()
STEPS: dict[str, float] = {}


class Overrun(Exception):
    """Judging took too long. Not an OSError like TimeoutError, which the readers on the way take for a file error."""


def limit() -> float:
    """Seconds a prompt may be judged for; SOS_GATE_SECONDS (tests) can only shorten it."""
    try:
        wanted = float(os.environ.get("SOS_GATE_SECONDS", PROMPT_SECONDS))
    except ValueError:
        return PROMPT_SECONDS
    return wanted if 0 < wanted < PROMPT_SECONDS else PROMPT_SECONDS


def overrun(signum: int, frame: object) -> None:
    raise Overrun(f"judging took over {limit()} s")


def start_clock() -> None:
    if hasattr(signal, "setitimer"):  # not on Windows
        signal.signal(signal.SIGALRM, overrun)
        signal.setitimer(signal.ITIMER_REAL, limit())


def stop_clock() -> None:
    """From here on the work is finished whatever it takes: a used ticket must leave an unlocked turn."""
    if hasattr(signal, "setitimer"):
        signal.setitimer(signal.ITIMER_REAL, 0)


def mark(step: str) -> None:
    """Note when a step was reached, in seconds since Python started."""
    STEPS[step] = round(time.monotonic() - STARTED, 2)


def launch_seconds() -> float | None:
    """Seconds from the wrapper's start to Python's; None when unknown. SOS_GATE_START holds whole seconds, so
    this may say up to one second too much."""
    try:
        began = float(os.environ["SOS_GATE_START"])
    except (KeyError, ValueError):
        return None
    return max(0.0, round(time.time() - began - (time.monotonic() - STARTED), 2))


def log_slow(reason: str) -> None:
    """One line about a prompt that took long: when, how long each step took and the machine's load, never its text."""
    try:
        judged = round(time.monotonic() - STARTED, 2)
        launch = launch_seconds()
        total = round(judged + (launch or 0.0), 2)
        if total < SLOW_SECONDS and reason != "slow":
            return
        row = {
            "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "reason": reason,
            "total": total,
            "launch": launch,
            "steps": STEPS,
            "load": [round(n, 1) for n in os.getloadavg()]
            if hasattr(os, "getloadavg")
            else [],
            "cores": os.cpu_count(),
        }
        path = data_path("restate-gate.slow.log")
        full = os.path.exists(path) and os.path.getsize(path) > LOG_BYTES
        with open(path, "w" if full else "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
    except Exception:  # a record that cannot be written changes nothing
        pass
