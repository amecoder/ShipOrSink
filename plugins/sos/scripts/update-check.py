#!/usr/bin/env python3
"""SessionStart hook: tell Claude when a newer stable sos release exists.

Compares ${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json with the highest
vX.Y.Z tag on the remote (git ls-remote, at most once per 24 hours, cached in
${CLAUDE_PLUGIN_DATA}/update-check.json). Prints SessionStart JSON only when
the remote is newer. Fails open: any error ends with exit 0 and no output.

Env: SOS_UPDATE_CHECK=off disables it · SOS_UPDATE_REMOTE overrides the remote.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_REMOTE = "https://github.com/amecoder/ShipOrSink.git"
CACHE_NAME = "update-check.json"
CACHE_TTL = 24 * 60 * 60
REMOTE_TIMEOUT = 2
STABLE_TAG = re.compile(r"refs/tags/v(\d+)\.(\d+)\.(\d+)$")
STABLE_VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")

Version = tuple[int, int, int]


def parse_version(text: str) -> Version | None:
    m = STABLE_VERSION.match(text.strip())
    return (int(m[1]), int(m[2]), int(m[3])) if m else None


def installed_version(root: Path) -> Version | None:
    data = json.loads(
        (root / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    return parse_version(str(data.get("version", "")))


def read_cache(path: Path) -> dict[str, object] | None:
    """Cached result if it is younger than CACHE_TTL; None when missing, corrupt or stale."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        checked = float(data["checked_at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return data if time.time() - checked < CACHE_TTL else None


def remote_latest(remote: str) -> Version | None:
    """Highest stable vX.Y.Z tag on the remote, or None when unreachable or tagless."""
    try:
        out = subprocess.run(
            ["git", "ls-remote", "--tags", "--refs", remote],
            capture_output=True,
            text=True,
            timeout=REMOTE_TIMEOUT,
            check=True,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    tags = [STABLE_TAG.search(line) for line in out.splitlines()]
    versions = [(int(m[1]), int(m[2]), int(m[3])) for m in tags if m]
    return max(versions) if versions else None


def latest_version(data_dir: Path, remote: str) -> Version | None:
    cache = data_dir / CACHE_NAME
    cached = read_cache(cache)
    if cached is not None:
        return parse_version(str(cached.get("latest") or ""))
    latest = remote_latest(remote)
    data_dir.mkdir(parents=True, exist_ok=True)
    text = ".".join(map(str, latest)) if latest else None
    cache.write_text(
        json.dumps({"checked_at": time.time(), "latest": text}) + "\n", encoding="utf-8"
    )
    return latest


def notice(latest: Version, installed: Version) -> str:
    new, old = ".".join(map(str, latest)), ".".join(map(str, installed))
    context = (
        f"sos 플러그인의 새 버전 {new} 이 나와 있다. 설치된 버전은 {old} 다. "
        "사용자가 /sos:update 로 올릴 수 있고, 올린 뒤에는 /reload-plugins 나 새 세션이 필요하다."
    )
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": context,
            }
        },
        ensure_ascii=False,
    )


def main() -> None:
    if os.environ.get("SOS_UPDATE_CHECK", "").lower() == "off":
        return
    root = Path(os.environ["CLAUDE_PLUGIN_ROOT"])
    data_dir = Path(os.environ["CLAUDE_PLUGIN_DATA"])
    installed = installed_version(root)
    if installed is None:
        return
    latest = latest_version(
        data_dir, os.environ.get("SOS_UPDATE_REMOTE") or DEFAULT_REMOTE
    )
    if latest is not None and latest > installed:
        print(notice(latest, installed))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 — a notice must never block session start
        pass
    sys.exit(0)
