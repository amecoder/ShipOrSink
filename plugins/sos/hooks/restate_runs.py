#!/usr/bin/env python3
"""Run-only commands the restate gate lets through in a locked turn: pytest and sos setup status (E2),
mypy, sos's own test-diff-check.py, comment-check.py and lint-rules-check.py, ast-grep test and scan
without their rewriting options, and a frozen quick done.sh (E3).
comment-check.py and lint-rules-check.py also record their result under the git dir (sos_results),
outside the work tree; lint-rules-check.py reads the tree from a temporary export.

Split from restate_gate.py to keep that file under the 800-line limit.
"""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Callable

from restate_shell import OptSpec, operands

# sos setup status: apply.sh --check | --diff [--target DIR] only reads (E2)
APPLY_SCRIPT = re.compile(r"(^|/)standards/apply\.sh$")
APPLY_READ_MODES = frozenset({"--check", "--diff"})
# python / python3 / python3.12, bare or from a venv's bin/
PYTHON_CMD = re.compile(r"(?:(?:^|.*/)bin/)?python(?:3(?:\.\d+)?)?")
PYTEST_CMD = re.compile(r"(?:(?:^|.*/)bin/)?pytest")
# pytest runs only with options on this list: they pick tests and shape the output. Anything else is refused,
# including what loads code or config or writes a chosen path (-p, -c, -o, --rootdir, --basetemp, --junitxml,
# --log-file, --debug), sends results away (--pastebin) and options plugins add (xdist's --tx, --dist).
PYTEST = OptSpec(
    flags="qvxslh",
    values="kmrn",  # -n is xdist's worker count; -W is left out, its category imports any module
    long_flags=frozenset(
        {
            "--quiet",
            "--verbose",
            "--exitfirst",
            "--showlocals",
            "--lf",
            "--last-failed",
            "--ff",
            "--failed-first",
            "--nf",
            "--new-first",
            "--sw",
            "--stepwise",
            "--co",
            "--collect-only",
            "--no-header",
            "--no-summary",
            "--disable-warnings",
            "--strict-markers",
            "--runxfail",
            "--setup-show",
            "--version",
            "--help",
        }
    ),
    long_values=frozenset(
        {
            "--tb",
            "--maxfail",
            "--durations",
            "--durations-min",
            "--deselect",
            "--ignore",
            "--ignore-glob",
            "--color",
            "--capture",
            "--import-mode",
            "--verbosity",
            "--numprocesses",
        }
    ),
)
# uv run options that keep uv.lock and the environment as they are
# --no-sync is required: --frozen alone keeps uv.lock but still installs into the environment and builds.
UV_NO_LOCK_WRITE = frozenset({"--frozen", "--no-sync"})
MYPY_CMD = re.compile(r"(?:(?:^|.*/)bin/)?mypy")
# mypy runs only with options on this list: they change what is checked or how it is printed.
# Anything else (unknown options, abbreviations, --pdb, report or stats files, @FILE) is refused.
MYPY_FLAG_PREFIXES = (
    "--strict",
    "--warn-",
    "--no-warn-",
    "--disallow-",
    "--allow-",
    "--no-implicit-",
    "--show-",
    "--hide-",
)
MYPY_FLAGS = frozenset(
    {
        "--check-untyped-defs",
        "--ignore-missing-imports",
        "--pretty",
        "--no-error-summary",
        "--no-color-output",
        "--explicit-package-bases",
        "--namespace-packages",
        "--no-namespace-packages",
        "--no-incremental",
        "--no-site-packages",
        "--no-silence-site-packages",
        "--local-partial-types",
    }
)
MYPY_VALUE_OPTS = frozenset(
    {
        "--enable-error-code",
        "--disable-error-code",
        "--python-version",
        "--platform",
        "--follow-imports",
        "-p",
        "--package",
        "-m",
        "--module",
        "--exclude",
        "--cache-dir",
    }
)
# ast-grep test / scan: they pick rules and shape the output. Left out with every other option: -U and
# --update-all (rewrite files or snapshots), -i and --interactive, -c/--config, -r/--rule and --inline-rules
# (load a config or rule other than the project's), --snapshot-dir and --test-dir.
# not its short name sg: on Linux that is also shadow-utils' sg, which runs a command as another group
AST_GREP_CMD = re.compile(r"(?:(?:^|.*/)bin/)?ast-grep")
AST_GREP_TEST = OptSpec(
    long_flags=frozenset({"--skip-snapshot-tests", "--include-off", "--help"}),
    long_values=frozenset({"--filter", "--color"}),
    values="f",
    flags="h",
)
AST_GREP_SCAN = OptSpec(
    values="ABCj",
    flags="h",
    long_flags=frozenset(
        {
            "--error",
            "--warning",
            "--info",
            "--hint",
            "--off",
            "--json",
            "--include-metadata",
            "--help",
        }
    ),
    long_glued=frozenset(
        {"--error", "--warning", "--info", "--hint", "--off", "--json"}
    ),
    long_values=frozenset(
        {
            "--filter",
            "--color",
            "--report-style",
            "--format",
            "--globs",
            "--max-results",
            "--context",
            "--after",
            "--before",
            "--threads",
            "--inspect",
            "--no-ignore",
        }
    ),
)
# a command that changes the shell's directory: relative paths would no longer mean what the hook saw
DIR_CHANGE = frozenset({"cd", "pushd", "popd"})
# assignments that could stand in for the plugin's own location
PLUGIN_ENV = re.compile(r"SOS_\w*|CLAUDE_PLUGIN_\w*")


def pytest_args_safe(args: list[str]) -> bool:
    """pytest options from the PYTEST list and test paths. @FILE reads more arguments from a file (pytest 8.2+)."""
    paths = operands(args, PYTEST)
    return paths is not None and not any(p.startswith("@") for p in paths)


def tool_reads(
    argv: list[str],
    name: str,
    command: re.Pattern[str],
    args_safe: Callable[[list[str]], bool],
) -> bool:
    """<name>, python -m <name>, a venv's bin/<name>, uv run [--frozen] --no-sync <name> (E2, E3)."""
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
            and "--no-sync" in opts
            and rest[:1] == [name]
            and args_safe(rest[1:])
        )
    return False


def pytest_reads(argv: list[str]) -> bool:
    return tool_reads(argv, "pytest", PYTEST_CMD, pytest_args_safe)


def mypy_value_safe(name: str, value: str) -> bool:
    return name != "--cache-dir" or value == "/dev/null"


def mypy_args_safe(args: list[str]) -> bool:
    """mypy arguments from the read-only allowlist and paths (E3)."""
    if any(a.startswith("@") for a in args):
        return False  # @FILE reads more arguments from a file, wherever it stands
    rest = list(args)
    while rest:
        a = rest.pop(0)
        name, eq, value = a.partition("=")
        if not a.startswith("-"):
            continue  # a path
        if name in MYPY_VALUE_OPTS and name.startswith("--") and eq:
            ok = mypy_value_safe(name, value)
        elif a in MYPY_VALUE_OPTS and rest:
            ok = mypy_value_safe(a, rest.pop(0))
        else:
            ok = a in MYPY_FLAGS or a.startswith(MYPY_FLAG_PREFIXES)
        if not ok:
            return False
    return True


def mypy_reads(argv: list[str]) -> bool:
    return tool_reads(argv, "mypy", MYPY_CMD, mypy_args_safe)


SHA_RE = re.compile(r"[0-9a-fA-F]{7,40}")


def sos_script_reads(argv: list[str]) -> bool:
    """python|python3 <sos script> <base> ...: the real script of the plugin, found by realpath (E3).
    test-diff-check.py takes <base>; comment-check.py and lint-rules-check.py take <base> [--head <sha>]."""
    root = os.environ.get("CLAUDE_PLUGIN_ROOT", "")
    if argv[0] not in ("python", "python3") or len(argv) < 3 or not root:
        return False
    if any("$" in a for a in argv):
        return False  # the shell would expand it; the hook does not
    script, base, rest = argv[1], argv[2], argv[3:]
    # a base starting with "-" would reach git diff as an option (--output=FILE)
    if base.startswith("-"):
        return False
    real = os.path.realpath(script)
    if real == os.path.realpath(os.path.join(root, "scripts", "test-diff-check.py")):
        return not rest
    if real in (
        os.path.realpath(os.path.join(root, "scripts", "comment-check.py")),
        os.path.realpath(os.path.join(root, "scripts", "lint-rules-check.py")),
    ):
        return not rest or (
            len(rest) == 2 and rest[0] == "--head" and bool(SHA_RE.fullmatch(rest[1]))
        )
    return False


def ast_grep_reads(argv: list[str]) -> bool:
    """ast-grep test | scan with options from the read-only lists, and paths."""
    if not AST_GREP_CMD.fullmatch(argv[0]) or len(argv) < 2:
        return False
    spec = {"test": AST_GREP_TEST, "scan": AST_GREP_SCAN}.get(argv[1])
    if spec is None:
        return False
    paths = operands(argv[2:], spec)
    return paths is not None and (argv[1] == "scan" or not paths)


def git_out(*args: str) -> str:
    done = subprocess.run(
        ["git", *args], capture_output=True, text=True, timeout=1, check=True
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
    if "$" in argv[1]:
        return False  # the shell would expand it; the hook does not
    folder = done_dir()
    real = os.path.realpath(argv[1])
    if folder is None or real != os.path.join(folder, "done.sh"):
        return False
    frozen = real + ".frozen"
    return os.path.isfile(real) and os.path.isfile(frozen) and same_bytes(real, frozen)


def runs_only(argv: list[str], moved: bool = False, plugin_env: bool = False) -> bool:
    """A run-only command from this module: pytest (E2), mypy, ast-grep test | scan, test-diff-check.py,
    comment-check.py, lint-rules-check.py, done.sh (E3).
    moved: the command line changes directory, so relative paths cannot be resolved here.
    plugin_env: SOS_*= or CLAUDE_PLUGIN_*= stands before the command."""
    if pytest_reads(argv):
        return True
    if plugin_env:
        return False
    if mypy_reads(argv) or ast_grep_reads(argv):
        return True
    return not moved and (sos_script_reads(argv) or done_reads(argv))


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
