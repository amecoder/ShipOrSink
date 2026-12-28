#!/usr/bin/env python3
"""PreToolUse(Bash): the sos danger guard, in every repo — also where sos:setup never ran.

Judged by standards/common/hooks/danger.py, the same analyzer the standard guard uses:
remote exec (asks while a person watches, denies otherwise), protected branch delete, recursive delete
of a protected folder, attaching the ai-ready label and wiping a disk (denied in every mode). The standard guard's
other rules (main push, force push, the test receipt) run only in repos where sos:setup ran.

Prints a PreToolUse decision as JSON, or nothing to allow. Input it cannot read is denied; the wrapper
danger-guard.sh also denies when this script fails, so a crash never lets a command through.
"""

from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "standards", "common", "hooks"))
from danger import analyze, decide  # noqa: E402


def emit(decision: str, reason: str) -> None:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": decision,
                    "permissionDecisionReason": "sos danger guard: " + reason,
                }
            }
        )
    )


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        emit(
            "deny", "could not read the hook input, so the command could not be judged"
        )
        return 0
    if data.get("tool_name", "Bash") != "Bash":
        return 0
    tool_input = data.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or not command.strip():
        return 0
    found = analyze(command, str(data.get("cwd") or ""), os.environ.get("HOME", ""))
    decision, reason = decide(found, str(data.get("permission_mode") or "default"))
    if decision:
        emit(decision, reason)
    return 0


if __name__ == "__main__":
    sys.exit(main())
