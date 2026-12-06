from __future__ import annotations

# Writers named by position or inside a program, used by sos_shell_readers.
#
# tar in a create or update mode writes its -f archive; uniq its second
# operand; split files next to its prefix; 7z a/u/d/rn its archive; scp its
# last operand. sed scripts and awk programs are scanned for path-like
# fragments like inline interpreter code (a locked path read with
# `getline < "tests/x"` is blocked too); `awk -i inplace` rewrites its file
# operands.

import os
from collections.abc import Sequence

from sos_shell_cmds import (
    SEVEN_ZIP,
    TAR_WORDS,
    Call,
    Target,
    fragments,
    operands,
    option_values,
    targets,
)

TAR_MODES = frozenset("cruA")  # create, append, update, concatenate
TAR_MODES_LONG = frozenset(
    {"--create", "--append", "--update", "--concatenate", "--catenate"}
)
TAR_VALUE_LETTERS = frozenset("CTXbgHKLNVFf")
UNIQ_VALUE_OPTS = frozenset({"-f", "-s", "-w"})
SPLIT_VALUE_OPTS = frozenset({"-a", "-b", "-C", "-l", "-n", "-t"})
SCP_VALUE_OPTS = frozenset({"-c", "-D", "-F", "-i", "-J", "-l", "-o", "-P", "-S", "-X"})
SEVEN_ZIP_WRITES = frozenset({"a", "u", "d", "rn"})
SED_WORDS = frozenset({"sed", "gsed"})
SED_VALUE_OPTS = frozenset(
    {"-e", "-f", "-l", "--expression", "--file", "--line-length"}
)
AWK_WORDS = frozenset({"awk", "gawk", "mawk", "nawk"})
AWK_VALUE_OPTS = frozenset(
    {"-F", "-v", "-f", "-i", "-l", "-E"}
    | {"--field-separator", "--assign", "--file", "--include", "--load", "--exec"}
)


def arg_at(args: Sequence[str], k: int) -> str:
    return args[k] if k < len(args) else ""


def tar_bundle(args: Sequence[str], k: int) -> tuple[set[str], list[str]]:
    """(mode letters, -f values) of one tar option bundle at args[k].

    The first word without a dash is the old style (`tar czf out.tgz`): each
    value letter takes the next word in turn. In a dashed bundle the first
    value letter takes the rest of the bundle or the next word.
    """
    a = args[k]
    old = k == 0 and a.isalpha()
    body = a if old else a[1:]
    letters: set[str] = set()
    files: list[str] = []
    taken = 0
    for n, ch in enumerate(body):
        if ch not in TAR_VALUE_LETTERS:
            letters.add(ch)
        elif old:
            taken += 1
            files += [arg_at(args, taken)] if ch == "f" else []
        else:
            files += [body[n + 1 :] or arg_at(args, k + 1)] if ch == "f" else []
            break
    return letters, files


def tar_targets(c: Call) -> list[Target]:
    """The archive a tar in create, append or update mode writes."""
    letters: set[str] = set()
    files = option_values(c.args, "", "--file")
    for k, a in enumerate(c.args):
        if a == "--":
            break
        if (k == 0 and a.isalpha()) or (a.startswith("-") and a[1:2] not in "-"):
            more, found = tar_bundle(c.args, k)
            letters |= more
            files += found
    if not (TAR_MODES & letters or TAR_MODES_LONG & set(c.args)):
        return []
    return targets(files, c.bases)


def position_targets(c: Call) -> list[Target]:
    """uniq's output, split's prefix directory, 7z's archive, scp's destination."""
    if c.name == "uniq":
        return targets(operands(c.args, UNIQ_VALUE_OPTS)[1:2], c.bases)
    if c.name == "split":
        prefix = operands(c.args, SPLIT_VALUE_OPTS)[1:2]
        return targets([os.path.dirname(p) or "." for p in prefix], c.bases)
    if c.name in SEVEN_ZIP:
        ops = operands(c.args)
        return (
            targets(ops[1:2], c.bases)
            if ops[:1] in (["a"], ["u"], ["d"], ["rn"])
            else []
        )
    if c.name == "scp":
        ops = operands(c.args, SCP_VALUE_OPTS)
        return targets(ops[-1:], c.bases) if len(ops) > 1 else []
    return []


def sed_targets(c: Call) -> list[Target]:
    """Fragments of a sed script (`w file`, `s/a/b/w file`)."""
    scripts = option_values(c.args, "-e", "--expression")
    if not scripts and not option_values(c.args, "-f", "--file"):
        scripts = operands(c.args, SED_VALUE_OPTS)[:1]
    return fragments(scripts, c.bases)


def awk_targets(c: Call) -> list[Target]:
    """Fragments of an awk program, and the files `-i inplace` rewrites."""
    ops = operands(c.args, AWK_VALUE_OPTS)
    from_file = option_values(c.args, "-f", "--file") or option_values(
        c.args, "-E", "--exec"
    )
    program, files = ([], ops) if from_file else (ops[:1], ops[1:])
    out = fragments(program, c.bases)
    includes = option_values(c.args, "-i", "--include")
    if {"inplace", "inplace.awk"} & set(includes):
        out += targets(files, c.bases)
    return out


def writer_targets(c: Call) -> list[Target]:
    """Targets of the writers this module reads."""
    if c.name in TAR_WORDS:
        return tar_targets(c)
    if c.name in SED_WORDS:
        return sed_targets(c)
    if c.name in AWK_WORDS:
        return awk_targets(c)
    return position_targets(c)
