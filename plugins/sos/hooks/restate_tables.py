#!/usr/bin/env python3
"""Fixed tables of the restate gate: tools a locked turn may use, commands that only read, and the gh and find
words those readers know. Data only; nothing here calls back into restate_gate.

Split from restate_gate.py to keep that file under the 800-line limit.
"""

from __future__ import annotations

import re

READ_TOOLS = frozenset(
    {
        "Read",
        "Grep",
        "Glob",
        "LSP",
        "ToolSearch",
        "WebSearch",
        "WebFetch",
        "Skill",
        "Agent",
        "ListAgents",
        "CronList",  # lists scheduled prompts; CronCreate and CronDelete stay locked
        # the desktop app's task list and next-step box: they only draw on screen. Exact names,
        # not the mcp__ccd_turn__ prefix, so a tool added there later is not opened unseen
        "mcp__ccd_turn__update_plan",
        "mcp__ccd_turn__wrap_up",
    }
)
READ_TOOL_PREFIXES = ("mcp__context7__",)
PLAIN_COMMANDS = frozenset(
    {
        "cat",
        "head",
        "tail",
        "grep",
        "ls",
        "wc",
        "jq",
        "diff",
        "cmp",
        "stat",
        "cd",
        "pwd",
        "echo",
        "true",
        "cut",
        "tr",
        "od",
        "test",
        "[",
        "readlink",
        "realpath",
        "basename",
        "dirname",
        "which",
        "pgrep",
        "ps",
    }
)
# An absolute path into these folders names the same program as its bare name ("/usr/bin/grep").
SYSTEM_BIN = re.compile(r"/(?:usr/)?bin/([\w.+-]+)")
# Known tools that only print their version for a lone --version (-V for python).
VERSION_COMMANDS = frozenset(
    {
        "python3",
        "python",
        "node",
        "npm",
        "git",
        "gh",
        "uv",
        "bats",
        "rg",
        "fd",
        "jq",
        "yq",
        "ruff",
        "shellcheck",
        "bash",
        "claude",
    }
)
GH_READ = (
    ("pr", "view"),
    ("pr", "list"),
    ("pr", "checks"),
    ("pr", "diff"),
    ("repo", "view"),
    ("release", "view"),
    ("release", "list"),
    ("issue", "view"),
    ("issue", "list"),
    ("run", "view"),
    ("run", "list"),
)
FIND_ACTIONS = frozenset(
    {
        "-exec",
        "-execdir",
        "-ok",
        "-okdir",
        "-delete",
        "-fprint",
        "-fprint0",
        "-fprintf",
        "-fls",
    }
)
