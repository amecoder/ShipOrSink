#!/usr/bin/env python3
"""Check the command-line tools sos needs and print how to install the missing ones.

Required tools (exit 1 when one is missing): git, bash, python3, jq.
Optional tools (reported, exit 0): gh, codex, agy, playwright, ast-grep.
The script never installs anything; the sos:doctor skill shows the commands and runs them
only after the user approves. `--json` is read by the stealth start check.
SOS_DOCTOR_OS (darwin | linux-apt | linux-dnf | other) overrides OS detection, and SOS_DOCTOR_TIMEOUT
(seconds, default 5) the version-probe timeout; both exist for tests.
A tool found below its minimum version (gh 2.99.0: `--attach` for the ship evidence step, the
same value as sos_evidence.GH_MIN_ATTACH) gets an upgrade line; the exit code stays as it is.
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass

VERSION_TIMEOUT = 5


@dataclass(frozen=True)
class Tool:
    name: str
    required: bool
    used_by: tuple[str, ...]
    version_args: tuple[str, ...]
    docs: str
    brew: str = ""
    apt: str = ""
    dnf: str = ""
    any_os: str = ""
    min_version: tuple[int, ...] | None = None
    upgrade: str = ""


TOOLS: tuple[Tool, ...] = (
    Tool(
        "git",
        True,
        ("all",),
        ("--version",),
        "https://git-scm.com/downloads",
        brew="brew install git",
        apt="sudo apt-get install -y git",
        dnf="sudo dnf install -y git",
    ),
    Tool(
        "bash",
        True,
        ("hooks",),
        ("--version",),
        "https://www.gnu.org/software/bash/",
        brew="brew install bash",
        apt="sudo apt-get install -y bash",
        dnf="sudo dnf install -y bash",
    ),
    Tool(
        "python3",
        True,
        ("hooks", "scripts"),
        ("--version",),
        "https://www.python.org/downloads/",
        brew="brew install python",
        apt="sudo apt-get install -y python3",
        dnf="sudo dnf install -y python3",
    ),
    Tool(
        "jq",
        True,
        ("standards hooks",),
        ("--version",),
        "https://jqlang.org/download/",
        brew="brew install jq",
        apt="sudo apt-get install -y jq",
        dnf="sudo dnf install -y jq",
    ),
    Tool(
        "gh",
        False,
        ("ship", "ship evidence", "stealth merge"),
        ("--version",),
        "https://cli.github.com/",
        brew="brew install gh",
        min_version=(2, 99, 0),
        upgrade="brew upgrade gh (brew 가 아니면 https://github.com/cli/cli#installation)",
    ),
    Tool(
        "codex",
        False,
        ("stealth debate", "independent review"),
        ("--version",),
        "https://github.com/openai/codex",
        any_os="npm install -g @openai/codex  # needs Node.js and npm",
    ),
    Tool(
        "agy",
        False,
        ("stealth debate",),
        ("--version",),
        "the Antigravity CLI install guide from its publisher",
    ),
    Tool(
        "ast-grep",
        False,
        ("ship lint rules", "stealth merge"),
        ("--version",),
        "https://ast-grep.github.io/guide/quick-start.html",
        brew="brew install ast-grep",
        any_os="npm install -g @ast-grep/cli  # needs Node.js and npm; or: pipx install ast-grep-cli",
    ),
    Tool(
        "playwright",
        False,
        ("design preview screenshots", "ship evidence"),
        ("--version",),
        "https://playwright.dev/docs/intro",
        any_os="npm install -g playwright && playwright install chromium  # needs Node.js and npm",
    ),
)


def detect_os() -> str:
    if platform.system() == "Darwin":
        return "darwin"
    if platform.system() == "Linux":
        if shutil.which("apt-get"):
            return "linux-apt"
        if shutil.which("dnf"):
            return "linux-dnf"
    return "other"


def install_hint(tool: Tool, os_name: str) -> str:
    by_os = {"darwin": tool.brew, "linux-apt": tool.apt, "linux-dnf": tool.dnf}.get(
        os_name, ""
    )
    if by_os:
        return by_os
    if tool.any_os and os_name != "other":
        return tool.any_os
    return f"see {tool.docs}"


def version_of(path: str, args: tuple[str, ...]) -> str:
    """First line of the tool's version output, or a short reason when the probe fails."""
    timeout = float(os.environ.get("SOS_DOCTOR_TIMEOUT") or VERSION_TIMEOUT)
    try:
        done = subprocess.run(
            [path, *args],
            capture_output=True,
            text=True,
            errors="replace",
            stdin=subprocess.DEVNULL,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "(version unknown: no answer)"
    except (OSError, subprocess.SubprocessError) as exc:
        return f"(version unknown: {exc.__class__.__name__})"
    if done.returncode != 0:
        return f"(version unknown: exit {done.returncode})"
    lines = (done.stdout or done.stderr).strip().splitlines()
    return lines[0] if lines else "(version unknown)"


def below_minimum(tool: Tool, version: str) -> bool:
    """The version line names a version under the tool's minimum (unreadable: not below).

    The line must name the tool as it prints itself (`gh version 2.45.0`), so a
    wrapper's own version is not read as the tool's."""
    m = re.search(
        rf"(?:^|\s){re.escape(tool.name)} version (\d+)\.(\d+)\.(\d+)", version
    )
    if tool.min_version is None or not m:
        return False
    return tuple(int(x) for x in m.groups()) < tool.min_version


@dataclass(frozen=True)
class Result:
    name: str
    required: bool
    used_by: tuple[str, ...]
    found: bool
    path: str
    version: str
    install: str
    upgrade: str = ""


def check(os_name: str) -> tuple[Result, ...]:
    def one(tool: Tool) -> Result:
        path = shutil.which(tool.name)
        version = version_of(path, tool.version_args) if path else ""
        minimum = ".".join(str(n) for n in tool.min_version or ())
        return Result(
            name=tool.name,
            required=tool.required,
            used_by=tool.used_by,
            found=path is not None,
            path=path or "",
            version=version,
            install="" if path else install_hint(tool, os_name),
            upgrade=f"{minimum} 이상이 필요해: {tool.upgrade}"
            if path and below_minimum(tool, version)
            else "",
        )

    return tuple(one(tool) for tool in TOOLS)


def required_missing(results: tuple[Result, ...]) -> list[str]:
    return [r.name for r in results if r.required and not r.found]


def render(results: tuple[Result, ...], os_name: str) -> str:
    lines = [f"sos doctor (os: {os_name})", ""]
    for r in results:
        kind = "필수" if r.required else "선택"
        if r.found:
            lines.append(f"  있음  {r.name:<11} [{kind}] {r.version}")
            if r.upgrade:
                lines.append(f"        올리기: {r.upgrade}")
        else:
            lines.append(
                f"  없음  {r.name:<11} [{kind}] 쓰는 곳: {', '.join(r.used_by)}"
            )
            lines.append(f"        설치: {r.install}")
    missing = required_missing(results)
    lines.append("")
    lines.append(
        f"필수 도구 없음: {', '.join(missing)}" if missing else "필수 도구는 모두 있다"
    )
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    os_name = os.environ.get("SOS_DOCTOR_OS") or detect_os()
    results = check(os_name)
    missing = required_missing(results)
    if "--json" in argv:
        tools = [{**asdict(r), "used_by": list(r.used_by)} for r in results]
        print(
            json.dumps(
                {"os": os_name, "tools": tools, "required_missing": missing},
                ensure_ascii=False,
            )
        )
    else:
        print(render(results, os_name))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
