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

PROFILE = "com.anthropic.claudecode.plist"
PLUGIN_ID = "sos@shiporsink"
MANAGED = (
    Path("/Library/Application Support/ClaudeCode/managed-settings.json"),
    Path("/Library/Application Support/ClaudeCode/managed-settings.d"),
    Path("/Library/Managed Preferences", PROFILE),
    Path("/etc/claude-code/managed-settings.json"),
    Path("/etc/claude-code/managed-settings.d"),
)


def account() -> str:
    """The account's name, as option.sh finds it: USER, else what `id -un` says."""
    if os.environ.get("USER"):
        return os.environ["USER"]
    import pwd  # not on Windows: saved() then leaves the environment's value

    return pwd.getpwuid(os.geteuid()).pw_name


def saved(name: str) -> str | None:
    """The option in the user's settings.json, spelled as the environment spells it."""
    config = os.environ.get("CLAUDE_CONFIG_DIR", "")
    if shutil.which("jq") is None:
        return None
    try:
        base = Path(config) if config else Path.home() / ".claude"
        own = Path("/Library/Managed Preferences", account(), PROFILE)
        remote = base / "remote-settings.json"
        # Claude Code leaves an empty object there for an account without an organization policy.
        if remote.exists() and json.loads(remote.read_text(encoding="utf-8")) != {}:
            return None
        if any(p.exists() for p in (own, *MANAGED)):
            return None
        settings = json.loads((base / "settings.json").read_text(encoding="utf-8"))
        value = settings["pluginConfigs"][PLUGIN_ID]["options"][name]
    except (OSError, ValueError, RuntimeError, LookupError, TypeError, ImportError):
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    return None if value is None or isinstance(value, (dict, list)) else str(value)


def option(name: str, default: str = "") -> str:
    value = saved(name)
    if value is not None:
        return value
    return os.environ.get(f"CLAUDE_PLUGIN_OPTION_{name.upper()}", default)
