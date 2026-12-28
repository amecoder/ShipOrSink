#!/usr/bin/env python3
"""The one write-free command a locked turn lets through for auto-continue (docs/features/2026-12-27_auto-continue).

`python3 <this plugin's scripts/sos_continue.py> request` asks the sos-continue mod to clear this session after the
turn. The script writes nothing: it prints a request line that only this session's mod acts on.

Only the whole command counts, judged before it is split into parts: the program `python3`, the exact absolute
path of this plugin's own script (as it resolves, so no `..`, no link elsewhere, no relative path a `cd` could
redirect) and the one argument `request`, quoted or not. Anything else in the same call (`cd`, a variable, `&&`,
`;`, a pipe, a redirection, a substitution, a second line) keeps the turn locked.
"""

from __future__ import annotations

import shlex
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "sos_continue.py"
SHELL_CHARS = frozenset(";&|<>`$()\n\r\\*?[]{}~#")


def request_command(command: str) -> bool:
    """True when the whole command is `python3 <exact absolute script path> request`."""
    if any(c in SHELL_CHARS for c in command):
        return False
    try:
        argv = shlex.split(command)
    except ValueError:
        return False
    return argv == ["python3", str(SCRIPT), "request"]
