"""Plugin options as they stand now, read each time a hook runs.

Claude Code hands a hook its options as environment variables, and a window that is already open keeps
the ones it started with. So the user's settings.json is read first; the environment's value is used when
the file is missing, broken or silent on the option, when there is no jq (the shell reader needs it, and
two hooks must not disagree), or when managed settings exist (an organization may
own the option). hooks/option.sh reads the same way for the shell wrappers. The stealth options are not
read here: a run can write that file, so they come from the environment alone.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

PLUGIN_ID = "sos@shiporsink"
MANAGED = (
    Path("/Library/Application Support/ClaudeCode/managed-settings.json"),
    Path("/Library/Application Support/ClaudeCode/managed-settings.d"),
    Path("/Library/Managed Preferences/com.anthropic.claudecode.plist"),
    Path(
        "/Library/Managed Preferences",
        os.environ.get("USER", ""),
        "com.anthropic.claudecode.plist",
    ),
    Path("/etc/claude-code/managed-settings.json"),
    Path("/etc/claude-code/managed-settings.d"),
)


def saved(name: str) -> str | None:
    """The option in the user's settings.json, spelled as the environment spells it."""
    config = os.environ.get("CLAUDE_CONFIG_DIR", "")
    if shutil.which("jq") is None:
        return None
    try:
        base = Path(config) if config else Path.home() / ".claude"
        if any(p.exists() for p in (base / "remote-settings.json", *MANAGED)):
            return None
        settings = json.loads((base / "settings.json").read_text(encoding="utf-8"))
        value = settings["pluginConfigs"][PLUGIN_ID]["options"][name]
    except (OSError, ValueError, RuntimeError, LookupError, TypeError):
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    return None if value is None or isinstance(value, (dict, list)) else str(value)


def option(name: str, default: str = "") -> str:
    value = saved(name)
    if value is not None:
        return value
    return os.environ.get(f"CLAUDE_PLUGIN_OPTION_{name.upper()}", default)
