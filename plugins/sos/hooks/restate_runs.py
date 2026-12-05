#!/usr/bin/env python3
"""Run-only commands the restate gate lets through in a locked turn: pytest and sos setup status (E2).

Split from restate_gate.py to keep that file under the 800-line limit.
"""

from __future__ import annotations

import re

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


def pytest_reads(argv: list[str]) -> bool:
    """pytest, python -m pytest, a venv's bin/pytest, uv run --frozen|--no-sync pytest (E2)."""
    cmd, args = argv[0], argv[1:]
    if PYTEST_CMD.fullmatch(cmd):
        return pytest_args_safe(args)
    if PYTHON_CMD.fullmatch(cmd):
        return args[:2] == ["-m", "pytest"] and pytest_args_safe(args[2:])
    if cmd == "uv" and args[:1] == ["run"]:
        opts = []
        rest = args[1:]
        while rest and rest[0].startswith("-"):
            opts.append(rest.pop(0))
        return (
            bool(opts)
            and all(o in UV_NO_LOCK_WRITE for o in opts)
            and rest[:1] == ["pytest"]
            and pytest_args_safe(rest[1:])
        )
    return False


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
