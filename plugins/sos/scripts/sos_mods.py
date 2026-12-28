#!/usr/bin/env python3
"""List, install, turn on and turn off the sos mods (sos-board, sos-marks, sos-continue) through the claude plugin CLI.

Usage: sos_mods.py [list] | install <mod> | on <mod> | off <mod>
Exit codes: 0 done, 1 a claude command failed, 2 a wrong argument.
Settings files are never written here: the claude CLI does every change.
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass

MARKET = "shiporsink"
USAGE = "Usage: sos_mods.py [list] | install <mod> | on <mod> | off <mod>"


@dataclass(frozen=True)
class Mod:
    name: str  # what the person types: board, marks
    plugin: str  # the plugin it installs: sos-board
    about: str
    after: str  # what the person does for the change to take effect


MODS = (
    Mod(
        "board",
        "sos-board",
        "작업 현황 패널 (/fold)",
        "/reload-plugins 를 치거나 새 창을 열어",
    ),
    Mod(
        "marks",
        "sos-marks",
        "답의 글자 색칠",
        "/reload-plugins 를 친 다음 /clear 를 해. 표시 규칙은 대화마다 한 번 읽혀",
    ),
    Mod(
        "continue",
        "sos-continue",
        "대화 비우고 이어 가기 (/sos-clear, 설정 auto_continue·run_to_done·keep_on_clear)",
        "/reload-plugins 를 치거나 새 창을 열어. /sos-clear 는 바로 쓸 수 있고, 자동 비우기는 sos 설정 auto_continue 나 run_to_done 도 켜야 해",
    ),
)
ACTIONS = {
    "install": ("install", "설치했어"),
    "on": ("enable", "켰어"),
    "off": ("disable", "껐어. 쌓인 기록은 남아 있어"),
}


def claude(*args: str) -> subprocess.CompletedProcess[str]:
    """Run one claude CLI command; a missing CLI reads as a failed command."""
    try:
        return subprocess.run(
            ["claude", *args], capture_output=True, text=True, check=False
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(
            ["claude", *args], 127, "", "claude CLI not found"
        )


def states() -> dict[str, str] | None:
    """Each sos mod's state: 켜짐, 꺼짐 or 설치 안 됨. None when the installed list cannot be read."""
    r = claude("plugin", "list", "--json")
    if r.returncode != 0:
        print(
            f"설치 목록을 읽지 못했어: {(r.stderr or r.stdout).strip()}",
            file=sys.stderr,
        )
        return None
    try:
        # install, enable and disable work on the user scope, so its entry is the one shown.
        listed = sorted(json.loads(r.stdout), key=lambda p: p.get("scope") == "user")
        installed = {p["id"]: p for p in listed}
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"설치 목록의 모양을 읽지 못했어: {error}", file=sys.stderr)
        return None
    found = {m.name: installed.get(f"{m.plugin}@{MARKET}") for m in MODS}
    return {
        name: "설치 안 됨" if p is None else "켜짐" if p.get("enabled") else "꺼짐"
        for name, p in found.items()
    }


def show() -> int:
    now = states()
    if now is None:
        return 1
    for m in MODS:
        print(f"{m.name:6} {now[m.name]:6} {m.about}")
    print(
        "쓰는 법: /sos:mods install <이름> · /sos:mods on <이름> · /sos:mods off <이름>"
    )
    return 0


def act(action: str, name: str) -> int:
    mod = next((m for m in MODS if m.name == name), None)
    if mod is None:
        print(
            f"모르는 mod 야: {name}. 고를 수 있는 건 {', '.join(m.name for m in MODS)} 야.",
            file=sys.stderr,
        )
        return 2
    verb, done = ACTIONS[action]
    r = claude("plugin", verb, f"{mod.plugin}@{MARKET}")
    if r.returncode != 0:
        print(
            f"claude plugin {verb} {mod.plugin}@{MARKET} 가 실패했어: {(r.stderr or r.stdout).strip()}",
            file=sys.stderr,
        )
        return 1
    print(f"{mod.name}({mod.plugin}) 를 {done}. 적용하려면 {mod.after}.")
    return 0


def main(argv: list[str]) -> int:
    if argv in ([], ["list"]):
        return show()
    if len(argv) == 2 and argv[0] in ACTIONS:
        return act(argv[0], argv[1])
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
