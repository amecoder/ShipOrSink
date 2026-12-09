#!/usr/bin/env python3
"""PostToolUse(Bash): after `gh pr merge`, remind to update HANDOFF.md and CHANGELOG.md.

Speaks only when the command runs `gh pr merge` (not text that mentions it: quoted strings are dropped
first, and only a command at the start of a part split by ; & | ( counts), the run was not interrupted,
and the repository root of cwd has HANDOFF.md or CHANGELOG.md. The note names the files that exist, the
PR number when the command has one, and how to read the squash hash. `--help` and `--disable-auto`
merge nothing and stay silent.

Never blocks: always exit 0, silent on any error. Off when the option merge_docs_reminder is false, 0, no or off.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

OFF = {"false", "0", "no", "off"}
QUOTED = re.compile(r"\"(?:[^\"\\]|\\.)*\"|'[^']*'")
PARTS = re.compile(r"[;&|(\n]")
LEAD = re.compile(r"^\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*(?:command\s+)?gh\s+pr\s+merge\b(.*)$")
NO_MERGE = re.compile(r"(^|\s)(--help|-h|--disable-auto)(\s|$)")
PR_REF = re.compile(r"(?:^|\s)(?:\S*/pull/)?(\d+)(?:\s|$)")
DOCS = ("HANDOFF.md", "CHANGELOG.md")


def merge_args(command: str) -> str | None:
    """The arguments after `gh pr merge` when the command runs it, else None."""
    for part in PARTS.split(QUOTED.sub(" ", command)):
        m = LEAD.match(part)
        if m and not NO_MERGE.search(m.group(1)):
            return m.group(1)
    return None


def repo_root(cwd: str) -> Path | None:
    try:
        top = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return Path(top.stdout.strip()) if top.returncode == 0 and top.stdout.strip() else None


def reminder(payload: dict[str, Any]) -> str | None:
    if payload.get("hook_event_name") != "PostToolUse" or payload.get("tool_name") != "Bash":
        return None
    response = payload.get("tool_response")
    if isinstance(response, dict) and response.get("interrupted"):
        return None
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    cwd = payload.get("cwd")
    if not isinstance(command, str) or not isinstance(cwd, str):
        return None
    args = merge_args(command)
    if args is None:
        return None
    root = repo_root(cwd)
    if root is None:
        return None
    present = [name for name in DOCS if (root / name).is_file()]
    if not present:
        return None
    ref = PR_REF.search(args)
    pr = f"PR #{ref.group(1)}" if ref else "머지한 PR"
    files = "·".join(f"`{name}`" for name in present)
    return (
        f"[sos 머지 뒤 기록] {pr} 를 머지했다. 이어서 {files} 를 갱신한다. "
        "PR 번호와 squash 해시(`gh pr view <번호> --json mergeCommit --jq .mergeCommit.oid`), 후속 일과 주의할 점을 적는다. "
        "저장소에 머지 뒤 기록 규칙이 있으면 그 규칙을 따른다."
    )


def main() -> None:
    if os.environ.get("CLAUDE_PLUGIN_OPTION_MERGE_DOCS_REMINDER", "").strip().lower() in OFF:
        return
    try:
        payload = json.load(sys.stdin)
        note = reminder(payload) if isinstance(payload, dict) else None
    except Exception:  # noqa: BLE001  # fail-open: a reminder must never break the tool run
        return
    if note is not None:
        out = {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": note}}
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
    sys.exit(0)
