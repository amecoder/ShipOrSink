#!/usr/bin/env python3
"""Run-only commands the restate gate lets through in a locked turn: pytest and sos setup status (E2),
mypy, sos's own test-diff-check.py and a frozen quick done.sh (E3).

Split from restate_gate.py to keep that file under the 800-line limit.
"""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Callable

# sos setup status: apply.sh --check | --diff [--target DIR] only reads (E2)
APPLY_SCRIPT = re.compile(r"(^|/)standards/apply\.sh$")
APPLY_READ_MODES = frozenset({"--check", "--diff"})
# python / python3 / python3.12, bare or from a venv's bin/
PYTHON_CMD = re.compile(r"(?:(?:^|.*/)bin/)?python(?:3(?:\.\d+)?)?")
PYTEST_CMD = re.compile(r"(?:(?:^|.*/)bin/)?pytest")
# pytest options that load other code or config, or write/delete a chosen path
PYTEST_UNSAFE_SHORT = frozenset("pco")
# short options whose value may be glued on (-kEXPR, -mMARK, -rfE, -Werror, -n4)
PYTEST_VALUE_SHORT = frozenset("kmrWn")
PYTEST_UNSAFE_LONG = (
    "--rootdir",
    "--confcutdir",
    "--basetemp",
    "--junitxml",
    "--junit-xml",
    "--override-ini",
    "--debug",
    "--html",
    "--report-log",
    "--resultlog",
    "--cov-report",
    "--config-file",
    "--inifile",
)
# uv run options that keep uv.lock and the environment as they are
UV_NO_LOCK_WRITE = frozenset({"--frozen", "--no-sync"})
MYPY_CMD = re.compile(r"(?:(?:^|.*/)bin/)?mypy")
# mypy options that install packages, load another config, run another interpreter or write a chosen path.
# --python-executable runs the given program; it, --cache-map and @FILE (checked apart) are extra holes.
MYPY_UNSAFE_LONG = (
    "--install-types",
    "--config-file",
    "--junit-xml",
    "--cache-dir",
    "--cache-map",
    "--python-executable",
)
# every mypy 1.13 report option (mypy/report.py register_reporter), matched as a prefix too
MYPY_REPORTS = tuple(
    f"--{r}-report"
    for r in (
        "any-exprs",
        "cobertura-xml",
        "html",
        "linecount",
        "linecoverage",
        "lineprecision",
        "memory-xml",
        "txt",
        "xml",
        "xslt-html",
        "xslt-txt",
    )
)


def pytest_args_safe(args: list[str]) -> bool:
    """pytest arguments without a plugin, config or output-path option."""
    for a in args:
        if a.startswith("--"):
            if a.split("=", 1)[0].startswith(PYTEST_UNSAFE_LONG):
                return False
        elif a.startswith("-"):
            for ch in a[1:]:  # a cluster like -qp NAME is -q -p NAME
                if ch in PYTEST_UNSAFE_SHORT:
                    return False  # -p NAME / -pNAME, -c FILE, -o KEY=VALUE
                if ch in PYTEST_VALUE_SHORT:
                    break  # the rest is that option's value (-kfoo)
    return True


def tool_reads(
    argv: list[str],
    name: str,
    command: re.Pattern[str],
    args_safe: Callable[[list[str]], bool],
) -> bool:
    """<name>, python -m <name>, a venv's bin/<name>, uv run --frozen|--no-sync <name> (E2, E3)."""
    cmd, args = argv[0], argv[1:]
    if command.fullmatch(cmd):
        return args_safe(args)
    if PYTHON_CMD.fullmatch(cmd):
        return args[:2] == ["-m", name] and args_safe(args[2:])
    if cmd == "uv" and args[:1] == ["run"]:
        opts = []
        rest = args[1:]
        while rest and rest[0].startswith("-"):
            opts.append(rest.pop(0))
        return (
            bool(opts)
            and all(o in UV_NO_LOCK_WRITE for o in opts)
            and rest[:1] == [name]
            and args_safe(rest[1:])
        )
    return False


def pytest_reads(argv: list[str]) -> bool:
    return tool_reads(argv, "pytest", PYTEST_CMD, pytest_args_safe)


def mypy_option_safe(name: str, value: str | None) -> bool:
    """One long mypy option. argparse takes any unambiguous prefix (--install-typ), so a name that
    starts a blocked option is blocked too."""
    if name.endswith("-report") or any(b.startswith(name) for b in MYPY_REPORTS):
        return False
    if "--cache-dir".startswith(name) and len(name) > len("--cache-"):
        return value == "/dev/null"
    return not any(b.startswith(name) for b in MYPY_UNSAFE_LONG)


def mypy_args_safe(args: list[str]) -> bool:
    """mypy arguments without an install, config, report, cache path or interpreter option (E3)."""
    for i, a in enumerate(args):
        if a.startswith("@"):
            return False  # @FILE reads more arguments from a file
        if not a.startswith("--") or a == "--":
            continue
        name, eq, value = a.partition("=")
        nxt = args[i + 1] if i + 1 < len(args) else None
        if not mypy_option_safe(name, value if eq else nxt):
            return False
    return True


def mypy_reads(argv: list[str]) -> bool:
    return tool_reads(argv, "mypy", MYPY_CMD, mypy_args_safe)


def diff_check_reads(argv: list[str]) -> bool:
    """python|python3 <sos test-diff-check.py> <base>: the real script, found by realpath (E3)."""
    root = os.environ.get("CLAUDE_PLUGIN_ROOT", "")
    if argv[0] not in ("python", "python3") or len(argv) != 3 or not root:
        return False
    script, base = argv[1], argv[2]
    real = os.path.realpath(os.path.join(root, "scripts", "test-diff-check.py"))
    # a base starting with "-" would reach git diff as an option (--output=FILE)
    return os.path.realpath(script) == real and not base.startswith("-")


def git_out(*args: str) -> str:
    done = subprocess.run(
        ["git", *args], capture_output=True, text=True, timeout=5, check=True
    )
    return done.stdout.strip()


def done_dir() -> str | None:
    """<git dir>/sos/done/<branch with % and / encoded>, as the done skill computes it, or None."""
    try:
        branch = git_out("branch", "--show-current")
        git_dir = git_out("rev-parse", "--absolute-git-dir")
    except (OSError, subprocess.SubprocessError):
        return None
    if not branch or not git_dir:
        return None
    name = branch.replace("%", "%25").replace("/", "%2F")
    return os.path.realpath(os.path.join(git_dir, "sos", "done", name))


def same_bytes(a: str, b: str) -> bool:
    with open(a, "rb") as fa, open(b, "rb") as fb:
        return fa.read() == fb.read()


def done_reads(argv: list[str]) -> bool:
    """bash <path>/done.sh: this branch's quick done.sh, byte-identical to its done.sh.frozen (E3).
    Both files can only be written in an unlocked turn, so equal means the content from before the lock."""
    if argv[0] != "bash" or len(argv) != 2 or os.path.basename(argv[1]) != "done.sh":
        return False
    folder = done_dir()
    real = os.path.realpath(argv[1])
    if folder is None or real != os.path.join(folder, "done.sh"):
        return False
    frozen = real + ".frozen"
    return os.path.isfile(real) and os.path.isfile(frozen) and same_bytes(real, frozen)


def runs_only(argv: list[str]) -> bool:
    """A run-only command from this module: pytest (E2), mypy, test-diff-check.py, done.sh (E3)."""
    return (
        pytest_reads(argv)
        or mypy_reads(argv)
        or diff_check_reads(argv)
        or done_reads(argv)
    )


def apply_reads(args: list[str]) -> bool:
    """apply.sh --check | --diff [--target DIR]: compares the manifest, writes nothing (E2)."""
    rest = list(args)
    modes = 0
    while rest:
        a = rest.pop(0)
        if a in APPLY_READ_MODES:
            modes += 1
        elif a == "--target" and rest:
            rest.pop(0)
        else:
            return False
    return modes >= 1
