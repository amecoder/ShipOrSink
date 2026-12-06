from __future__ import annotations

# Writers named by position, by mode or by the directory they run in, used by
# sos_shell_readers.
#
# tar in a create, append, update or delete mode writes its -f archive, and
# --remove-files removes its operands; zip writes its archive (-m also
# removes the files); 7z a/u/d/rn its archive (-sdel removes the files);
# uniq its second operand; split and csplit files next to their prefix (the
# directory they run in without one); curl -O and wget without an output
# option the directory they run in; scp its last operand. sqlite3 writes its
# database unless -readonly, and the paths named in its SQL and dot commands;
# vim/ex commands given with -c, --cmd or +cmd are scanned for paths. sed and
# awk programs are read by sos_shell_progs.

import os
from collections.abc import Sequence

from sos_shell_cmds import (
    FRAGMENT_RE,
    SEVEN_ZIP,
    TAR_WORDS,
    VALUE_LETTERS,
    Call,
    Target,
    fragments,
    has_long,
    has_short,
    long_values,
    operands,
    option_values,
    short_flags,
    short_values,
    targets,
)
from sos_shell_progs import awk_targets, sed_targets

TAR_MODES = frozenset("cruA")  # create, append, update, concatenate
# (long option, shortest prefix GNU tar accepts for it)
TAR_MODES_LONG = (
    ("--create", "--cr"),
    ("--append", "--ap"),
    ("--update", "--up"),
    ("--catenate", "--ca"),
    ("--concatenate", "--conc"),
    ("--delete", "--dele"),
)
TAR_REMOVE = ("--remove-files", "--rem")
TAR_VALUE_LETTERS = frozenset("CTXbgHKLNVFf")
UNIQ_VALUE_OPTS = frozenset({"-f", "-s", "-w"})
SPLIT_VALUE_OPTS = frozenset({"-a", "-b", "-C", "-l", "-n", "-t"})
CSPLIT_VALUE_OPTS = frozenset({"-b", "-f", "-n", "--prefix", "--suffix-format"})
SCP_VALUE_OPTS = frozenset({"-c", "-D", "-F", "-i", "-J", "-l", "-o", "-P", "-S", "-X"})
SEVEN_ZIP_WRITES = frozenset({"a", "u", "d", "rn"})
ZIP_VALUE_OPTS = frozenset({"-b", "-n", "-t", "-tt", "-P", "-O", "-Z", "-s"})
ZIP_LIST_OPTS = frozenset({"-x", "-i", "--exclude", "--include"})
# vim short options that take a value: a bundle like `-esc cmd` ends at `c`
VIM_VALUE_LETTERS = frozenset("cuUiTtqwW")
SQLITE_VALUE_OPTS = frozenset(
    {"-cmd", "-separator", "-nullvalue", "-newline", "-init", "-vfs", "-escape"}
)
SQLITE_READONLY = frozenset({"-readonly", "--readonly"})
SED_WORDS = frozenset({"sed", "gsed"})
AWK_WORDS = frozenset({"awk", "gawk", "mawk", "nawk"})
VIM_WORDS = frozenset({"vi", "vim", "nvim", "ex", "view", "gvim"})
CURL_REMOTE = (
    ("--remote-name", "--remote-name"),
    ("--remote-name-all", "--remote-name-all"),
)


def arg_at(args: Sequence[str], k: int) -> str:
    return args[k] if k < len(args) else ""


def here(c: Call) -> list[Target]:
    """The directories the command runs in, where it writes unnamed files."""
    return [Target(b) for b in c.bases]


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
    """The archive a writing tar mode changes; operands --remove-files deletes."""
    letters: set[str] = set()
    files = option_values(c.args, "", "--file")
    for k, a in enumerate(c.args):
        if a == "--":
            break
        if (k == 0 and a.isalpha()) or (a.startswith("-") and a[1:2] not in "-"):
            more, found = tar_bundle(c.args, k)
            letters |= more
            files += found
    out: list[Target] = []
    if TAR_MODES & letters or any(has_long(c.args, *m) for m in TAR_MODES_LONG):
        out += targets(files, c.bases)
    if has_long(c.args, *TAR_REMOVE):
        out += targets(operands(c.args), c.bases, ancestor=True)
    return out


def zip_operands(args: Sequence[str]) -> list[str]:
    """Operands of zip; -x / -i take pattern lists up to the next option."""
    out: list[str] = []
    k, only, listing = 0, False, False
    while k < len(args):
        a = args[k]
        if only:
            out.append(a)
        elif a == "--":
            only = True
        elif a in ZIP_LIST_OPTS:
            listing = True
        elif a.startswith("-") and a != "-":
            listing = False
            k += 1 if a in ZIP_VALUE_OPTS else 0
        elif not listing:
            out.append(a)
        k += 1
    return out


def zip_targets(c: Call) -> list[Target]:
    """The archive zip writes; with -m / --move the files it removes too."""
    ops = zip_operands(c.args)
    out = targets(ops[:1] + option_values(c.args, "-O", "--output-file"), c.bases)
    if "m" in short_flags(c.args) or "--move" in c.args:
        out += targets(ops[1:], c.bases, ancestor=True)
    return out


def seven_zip_targets(c: Call) -> list[Target]:
    """The archive of 7z a/u/d/rn; with -sdel the files it removes too."""
    ops = operands(c.args)
    if not ops or ops[0] not in SEVEN_ZIP_WRITES:
        return []
    out = targets(ops[1:2], c.bases)
    if "-sdel" in c.args:
        out += targets(ops[2:], c.bases, ancestor=True)
    return out


def split_targets(c: Call) -> list[Target]:
    """split and csplit write next to their prefix, or where they run."""
    if c.name == "split":
        prefix = operands(c.args, SPLIT_VALUE_OPTS)[1:2] or ["x"]
        return targets([os.path.dirname(p) or "." for p in prefix], c.bases)
    named = short_values(c.args, "f", VALUE_LETTERS["csplit"])
    named += option_values(c.args, "", "--prefix")
    return [] if named else here(c)


def download_targets(c: Call) -> list[Target]:
    """curl -O and wget without an output option write where they run."""
    letters = VALUE_LETTERS[c.name]
    if c.name == "curl":
        remote = has_short(c.args, "O", letters) or any(
            has_long(c.args, *r) for r in CURL_REMOTE
        )
        return (
            here(c)
            if remote and not long_values(c.args, "--output-dir", "--output-dir")
            else []
        )
    if "--spider" in c.args or short_values(c.args, "O", letters):
        return []
    if short_values(c.args, "P", letters) or option_values(
        c.args, "", "--directory-prefix"
    ):
        return []
    named = option_values(c.args, "", "--output-document")
    return [] if named or not operands(c.args) else here(c)


def sqlite_targets(c: Call) -> list[Target]:
    """The database unless -readonly, and paths named in the SQL / dot commands."""
    ops = operands(c.args, SQLITE_VALUE_OPTS)
    out = [] if SQLITE_READONLY & set(c.args) else targets(ops[:1], c.bases)
    texts = [*ops[1:], *option_values(c.args, "-cmd", "--cmd")]
    # only fragments that look like paths: a table named `tests` is not one
    frags = [f for t in texts for f in FRAGMENT_RE.findall(t) if "/" in f or "." in f]
    return out + targets(dict.fromkeys(frags), c.bases)


def editor_targets(c: Call) -> list[Target]:
    """Paths in commands given to vim / ex with -c (also in `-esc`), --cmd or +cmd."""
    cmds = short_values(c.args, "c", VIM_VALUE_LETTERS)
    cmds += option_values(c.args, "", "--cmd")
    cmds += [a[1:] for a in c.args if a.startswith("+")]
    return fragments(cmds, c.bases)


def position_targets(c: Call) -> list[Target]:
    """uniq's output and scp's destination."""
    if c.name == "uniq":
        return targets(operands(c.args, UNIQ_VALUE_OPTS)[1:2], c.bases)
    if c.name == "scp":
        ops = operands(c.args, SCP_VALUE_OPTS)
        return targets(ops[-1:], c.bases) if len(ops) > 1 else []
    return []


WRITERS = {
    "zip": zip_targets,
    "split": split_targets,
    "csplit": split_targets,
    "curl": download_targets,
    "wget": download_targets,
    "sqlite3": sqlite_targets,
    **{w: tar_targets for w in TAR_WORDS},
    **{w: seven_zip_targets for w in SEVEN_ZIP},
    **{w: sed_targets for w in SED_WORDS},
    **{w: awk_targets for w in AWK_WORDS},
    **{w: editor_targets for w in VIM_WORDS},
}


def writer_targets(c: Call) -> list[Target]:
    """Targets of the writers this module and sos_shell_progs read."""
    reader = WRITERS.get(c.name)
    return reader(c) if reader else position_targets(c)
