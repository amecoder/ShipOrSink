#!/usr/bin/env python3
"""PostToolUse(Bash): after `gh pr merge`, remind to update HANDOFF.md and CHANGELOG.md.

Speaks only when the command runs `gh pr merge`, the run did not fail or get interrupted, and the repository
root of cwd has HANDOFF.md or CHANGELOG.md. The command is read the way the shell reads it, with the danger
guard's reader (standards/common/hooks/danger_read.py): comments, quoted text and heredoc bodies are data,
`env X=1`, `command` and `/usr/bin/gh` still run gh, and `if ...; then gh pr merge ...; fi` counts. The note
names the files that exist, the PR number when the command gives one, and how to read the squash hash.
`--help` and `--disable-auto` merge nothing and stay silent.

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

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sos_option import option  # noqa: E402  # sys.path above  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

OFF = {"false", "0", "no", "off"}
NO_MERGE = {"--help", "-h", "--disable-auto"}
PR_URL = re.compile(r"/pull/(\d+)/?$")
DOCS = ("HANDOFF.md", "CHANGELOG.md")
FAIL_CODES = ("exit_code", "exitCode", "returncode", "return_code")

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "standards", "common", "hooks"
    ),
)
from danger_read import Unsure, _scan, lift, plain, split_shell  # noqa: E402
from hooklib import basename_cmd, tokens_of  # noqa: E402


def merge_args(command: str) -> list[str] | None:
    """The arguments after `gh pr merge` when the command runs it, else None.

    When the reader is unsure what runs (a quote inside a comment, an unclosed heredoc) the danger guard reads
    the whole command to stay safe; a reminder stays silent instead, since a wrong "you merged" costs more.
    """
    try:
        text = _scan(command.replace("\r", "").replace("\x00", ""))
    except Unsure:
        return None
    masked, subs = lift(text)
    for body in (masked, *(b for _, b in subs)):
        for _, seg in split_shell(body):
            toks = plain(tokens_of(seg.strip("(){} ")))
            if (
                len(toks) >= 3
                and basename_cmd(toks[0]) == "gh"
                and toks[1:3] == ["pr", "merge"]
            ):
                if not NO_MERGE & set(toks[3:]):
                    return toks[3:]
    return None


def pr_number(args: list[str]) -> str | None:
    """gh takes the PR as the first argument, before the flags: a number or a pull URL."""
    if not args or args[0].startswith("-"):
        return None
    if args[0].isdigit():
        return args[0]
    m = PR_URL.search(args[0])
    return m.group(1) if m else None


def failed(response: Any) -> bool:
    if not isinstance(response, dict):
        return False
    if response.get("interrupted") or response.get("is_error"):
        return True
    return any(
        isinstance(response.get(k), int) and response.get(k) != 0 for k in FAIL_CODES
    )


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
    return (
        Path(top.stdout.strip()) if top.returncode == 0 and top.stdout.strip() else None
    )


def reminder(payload: dict[str, Any]) -> str | None:
    if (
        payload.get("hook_event_name") != "PostToolUse"
        or payload.get("tool_name") != "Bash"
    ):
        return None
    if failed(payload.get("tool_response")):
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
    number = pr_number(args)
    pr = f"PR #{number}" if number else "머지한 PR"
    files = "·".join(f"`{name}`" for name in present)
    return (
        f"[sos 머지 뒤 기록] {pr} 를 머지했다. 이어서 {files} 를 갱신한다. "
        "PR 번호와 squash 해시(`gh pr view <번호> --json mergeCommit --jq .mergeCommit.oid`), 후속 일과 주의할 점을 적는다. "
        "저장소에 머지 뒤 기록 규칙이 있으면 그 규칙을 따른다."
    )


def main() -> None:
    if option("merge_docs_reminder").strip().lower() in OFF:
        return
    try:
        payload = json.load(sys.stdin)
        note = reminder(payload) if isinstance(payload, dict) else None
    except Exception:  # noqa: BLE001  # fail-open: a reminder must never break the tool run
        return
    if note is not None:
        out = {
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": note,
            }
        }
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
    sys.exit(0)
