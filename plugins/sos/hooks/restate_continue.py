#!/usr/bin/env python3
"""What a locked turn lets through for the sos-continue mod (docs/features/2026-12-27_auto-continue, _28_clear-keep).

`python3 <this plugin's scripts/sos_continue.py> request` asks the sos-continue mod to clear this session after the
turn. The script writes nothing: it prints a request line that only this session's mod acts on.

Only the whole command counts, judged before it is split into parts: the program `python3`, the exact absolute
path of this plugin's own script (as it resolves, so no `..`, no link elsewhere, no relative path a `cd` could
redirect) and the argument `request`, quoted or not, alone or with `--feature <folder>` (docs/features/
2026-12-28_run-to-done: the script reads that folder's documents and writes nothing; only with the option
run_to_done on). Anything else in the same call (`cd`, a variable, `&&`,
`;`, a pipe, a redirection, a substitution, a second line) keeps the turn locked.

The mod's own two calls for keep_on_clear pass too: a background `sleep <seconds>` and TaskStop. The engine numbers
a mod's call `toolu_plugin_…`; the model's calls never carry that, so the model's sleep and TaskStop stay locked.
Which task a mod stops is not judged: the lock is for the model, and a mod's own code already runs with the user's
rights outside this hook ($.process, $.fs).
"""

from __future__ import annotations

import re
import shlex
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sos_option import option  # noqa: E402  # sys.path above  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "sos_continue.py"
SHELL_CHARS = frozenset(";&|<>`$()\n\r\\*?[]{}~#")
ON = frozenset({"true", "1", "yes", "on"})
MOD_CALL = "toolu_plugin_"
SLEEP = re.compile(r"sleep [1-9][0-9]{0,6}")


def request_command(command: str) -> bool:
    """True when the whole command is `python3 <exact absolute script path> request [--feature <folder>]`."""
    if any(c in SHELL_CHARS for c in command):
        return False
    try:
        argv = shlex.split(command)
    except ValueError:
        return False
    if argv[:3] != ["python3", str(SCRIPT), "request"]:
        return False
    rest = argv[3:]
    if not rest:
        return True
    return (
        len(rest) == 2
        and rest[0] == "--feature"
        and rest[1] != ""
        and not rest[1].startswith("-")
        and option("run_to_done", "false").strip().lower() in ON
    )


def keep_call(data: dict[str, Any]) -> bool:
    """True for a mod's own background `sleep <seconds>` or TaskStop call."""
    if not str(data.get("tool_use_id") or "").startswith(MOD_CALL):
        return False
    if data.get("tool_name") == "TaskStop":
        return True
    given = data.get("tool_input")
    if data.get("tool_name") != "Bash" or not isinstance(given, dict):
        return False
    return given.get("run_in_background") is True and bool(
        SLEEP.fullmatch(str(given.get("command") or ""))
    )
