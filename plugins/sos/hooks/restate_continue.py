#!/usr/bin/env python3
"""The one write-free command a locked turn lets through for auto-continue (docs/features/2026-12-27_auto-continue).

`python3 <this plugin's scripts/sos_continue.py> request` asks the sos-continue mod to clear this session after the
turn. The script writes nothing: it prints a request line that only this session's mod acts on. The path must be
this plugin's own script (compared after resolving links), with exactly that one argument; the same file name
anywhere else, another argument or a plugin variable in the command stays locked.
"""

from __future__ import annotations

import os
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "sos_continue.py"


def request_reads(cmd: str, args: list[str], plugin_env: bool) -> bool:
    """True for `python3 <sos_continue.py> request` naming this plugin's script."""
    if cmd != "python3" or plugin_env or args[1:] != ["request"] or not args:
        return False
    try:
        return Path(os.path.realpath(args[0])) == SCRIPT
    except (OSError, ValueError):
        return False
