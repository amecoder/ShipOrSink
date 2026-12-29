from __future__ import annotations

# Readers for single commands, used by sos_shell.command_targets.
#
# Removal and moves (rm -r, rmdir, mv, find actions, rsync) mark their
# operands as ancestors; copies into a directory name the file they create
# there. Archive extraction marks the directory it extracts into. Patches are
# read for the paths they touch (sos_shell_patch), git commands by
# sos_shell_git, and writers named by position or inside sed / awk programs
# by sos_shell_writers. Interpreter code (python -c, node -e, perl -e, ruby
# -e, or a here-doc fed to them) counts every path-like fragment as a target.

import re
import shlex
from collections.abc import Sequence
from pathlib import Path

from sos_fs import cand_isdir

from sos_shell_cmds import (
    BRACE_RE,
    COPY_VALUE_OPTS,
    COPY_WORDS,
    FIND_ACTIONS,
    FIND_EXEC,
    FIND_FILE_OUT,
    GLOB_CHARS,
    INPLACE_BUNDLE_RE,
    INPLACE_TOOLS,
    INTERP_RE,
    fragments,
    OUTPUT_OPTS,
    READONLY_WORDS,
    SEGMENT_MUTATING,
    SEVEN_ZIP,
    SHELL_VALUE_OPTS,
    shell_name,
    SU_VALUE_OPTS,
    TAR_WORDS,
    UNZIP_READONLY,
    Call,
    Target,
    dir_targets,
    expand,
    operands,
    option_values,
    short_flags,
    short_values,
    targets,
    VALUE_LETTERS,
)
from sos_shell_data import PYTHON_FLAGS, writer_paths
from sos_shell_git import git_targets
from sos_shell_patch import patch_targets
from sos_shell_pytext import joined_fragments
from sos_shell_writers import writer_targets

# interpreter options that take the next token as their value
INTERP_VALUE_OPTS = {
    "python": frozenset({"-W", "-X", "--check-hash-based-pycs"}),
    "node": frozenset(
        {"-r", "--require", "--import", "--loader", "-C", "--conditions"}
    ),
    "perl": frozenset({"-I", "-M", "-m"}),
    "ruby": frozenset({"-I", "-r"}),
}

# python options ending in -c, with the code glued on or in the next token
CODE_FLAG_RE = re.compile(r"^-[A-Za-z]*?c(.*)$", re.DOTALL)


def inner_script(name: str, args: Sequence[str]) -> str | None:
    """Script string run by `bash -c <s>`, `su -c <s>` or `eval <s>`, else None."""
    if name == "eval":
        return " ".join(args) or None
    if not shell_name(name):
        return None
    su = name in ("su", "runuser")
    value_opts = SU_VALUE_OPTS if su else SHELL_VALUE_OPTS
    k = 0
    while k < len(args):
        a = args[k]
        if a in value_opts:
            k += 2
            continue
        if a.startswith("--") and a in ("--command",):
            return args[k + 1] if k + 1 < len(args) else None
        if su and not a.startswith("-"):
            k += 1  # the user to switch to
            continue
        if not a.startswith(("-", "+")) or a in ("-", "--"):
            return None  # a script file: not read here
        if not a.startswith("--") and "c" in a[1:]:
            rest = [x for x in args[k + 1 :] if not x.startswith("-")]
            return rest[0] if rest else None
        k += 1
    return None


def remove_targets(c: Call) -> list[Target]:
    """rm -r / rmdir / mv / rsync operands, judged with everything below them."""
    if c.name == "rm":
        if not ({"r", "R"} & short_flags(c.args) or "--recursive" in c.args):
            return []
        return targets(operands(c.args), c.bases, ancestor=True)
    ops = operands(c.args, COPY_VALUE_OPTS if c.name == "mv" else frozenset())
    if c.name == "mv":
        ops = ops[:-1] or ops
    return targets(ops, c.bases, ancestor=True)


def copy_targets(c: Call) -> list[Target]:
    """cp / mv / install / ln into a directory: the file each source becomes there."""
    ops = operands(c.args, COPY_VALUE_OPTS)
    dests = option_values(c.args, "-t", "--target-directory")
    srcs = ops
    if not dests:
        if len(ops) < 2:
            return []
        srcs, dests = ops[:-1], ops[-1:]
        if not (
            dests[0].endswith("/") or any(cand_isdir(b / dests[0]) for b in c.bases)
        ):
            return []  # the destination is a file: already a target
    merge = "T" in short_flags(c.args) or "--no-target-directory" in c.args
    out: list[Target] = []
    for d in dests:
        for s in srcs:
            out += copied_into(d, s, c, merge)
    return out


def copied_into(dest: str, src: str, c: Call, merge: bool) -> list[Target]:
    """Files `src` becomes inside directory `dest` (contents merges: the whole dir)."""
    if merge or src == "." or src.rstrip("/").endswith("/."):
        return targets([dest], c.bases, ancestor=True)  # `cp -r d/. dest`, `cp -T`
    out: list[Target] = []
    pattern = bool(GLOB_CHARS & set(src) or BRACE_RE.search(src))
    for b in c.bases:
        names = expand(src, b)
        if names is None:
            out += targets([dest], [b], ancestor=True)
            continue
        for n in names:
            if not (pattern and GLOB_CHARS & set(n)):
                out += targets([f"{dest.rstrip('/')}/{Path(n).name}"], [b])
    return out


def find_starts(args: Sequence[str]) -> list[str]:
    """Start paths of a find, past -H/-L/-P/-D/-O."""
    k = 0
    while (
        k < len(args)
        and args[k] in ("-H", "-L", "-P", "-D")
        or (k < len(args) and args[k].startswith("-O"))
    ):
        k += 2 if args[k] == "-D" else 1
    starts: list[str] = []
    for a in args[k:]:
        if a.startswith(("-", "(", "!")):
            break
        starts.append(a)
    return starts or ["."]


def find_exec_commands(args: Sequence[str]) -> list[list[str]]:
    """Commands run by -exec/-execdir/-ok/-okdir (the `{}` placeholders dropped)."""
    out: list[list[str]] = []
    k = 0
    while k < len(args):
        if args[k] in FIND_EXEC:
            cmd: list[str] = []
            k += 1
            while k < len(args) and args[k] not in ("+", ";", "\\;"):
                if args[k] != "{}":
                    cmd.append(args[k])
                k += 1
            out.append(cmd)
        k += 1
    return [c for c in out if c]


def find_exec_scripts(args: Sequence[str]) -> list[str]:
    """Shell strings of the commands a find runs, read like a nested command."""
    return [shlex.join(cmd) for cmd in find_exec_commands(args)]


def find_targets(c: Call) -> list[Target]:
    """Files a find writes (-fprint) and start paths it deletes or runs commands on."""
    out: list[Target] = []
    for k, a in enumerate(c.args[:-1]):
        if a in FIND_FILE_OUT:
            out += targets([c.args[k + 1]], c.bases)
    if not FIND_ACTIONS & set(c.args):
        return out
    readonly = "-delete" not in c.args and all(
        cmd[0].rsplit("/", 1)[-1] in READONLY_WORDS
        and not any(INPLACE_BUNDLE_RE.match(a) for a in cmd[1:])
        for cmd in find_exec_commands(c.args)
    )
    if readonly:
        return out
    return out + targets(find_starts(c.args), c.bases, ancestor=True)


def archive_targets(c: Call) -> list[Target]:
    """Directory an archive is extracted into (tar x, unzip, 7z x, cpio -i/-p)."""
    # `-dtests`, `-Csub`, `-Ddir`: a glued value is not a bundle of flags
    flags = short_flags([a for a in c.args if not a.startswith(("-d", "-C", "-D"))])
    if c.name in TAR_WORDS:
        first = c.args[0] if c.args else ""
        old_style = first.isalpha() and "x" in first
        if not (old_style or "x" in flags or {"--extract", "--get"} & set(c.args)):
            return []
        return dir_targets(option_values(c.args, "-C", "--directory"), c)
    if c.name == "unzip":
        if UNZIP_READONLY & flags:
            return []
        return dir_targets(option_values(c.args, "-d"), c)
    if c.name in SEVEN_ZIP:
        ops = operands(c.args)
        if not ops or ops[0] not in ("x", "e"):
            return []
        outs = [a[2:] for a in c.args if a.startswith("-o") and len(a) > 2]
        return dir_targets(outs, c)
    if c.name == "cpio":
        if "i" in flags or "--extract" in c.args:
            return dir_targets(option_values(c.args, "-D", "--directory"), c)
        if "p" in flags or "--pass-through" in c.args:
            dests = operands(c.args, frozenset({"-D", "-E", "-H", "-F"}))
            return dir_targets(dests, c)
    return []


def has_code_flag(kind: str, args: Sequence[str]) -> bool:
    """True when the interpreter options carry inline code (-c, -e, -p, --eval)."""
    value_opts = INTERP_VALUE_OPTS.get(kind, frozenset())
    k = 0
    while k < len(args):
        a = args[k]
        if (
            a == "--"
            or not a.startswith("-")
            or a == "-"
            or a == "-m"
            and kind == "python"
        ):
            return False
        if a in value_opts:
            k += 2
            continue
        k += 1
        if kind == "python" and not a.startswith(("-W", "-X", "--")) and "c" in a[1:]:
            return True
        if kind == "node" and (
            a.startswith(("--eval", "--print"))
            or not a.startswith("--")
            and {"e", "p"} & set(a[1:])
        ):
            return True
        if kind in ("perl", "ruby") and not a.startswith(
            ("--", "-I", "-M", "-m", "-r")
        ):
            if {"e", "E"} & set(a[1:]):
                return True
    return False


def inline_writer(c: Call) -> list[str] | None:
    """The paths `python -c <code>` writes when that is all it does (sos_shell_data).

    The code is read from the raw tokens, since `args` loses a closing `)`. A `$` or
    backtick in it may be expanded by the shell before Python reads it.
    """
    rest = [a for a in c.args if a not in PYTHON_FLAGS]
    if len(rest) != 2 or rest[0] != "-c" or "-c" not in c.rest[:-1]:
        return None
    code = c.rest[c.rest.index("-c") + 1]
    return None if set(code) & set("$`") else writer_paths(code)


def inline_code(tokens: Sequence[str]) -> list[str]:
    """The code after each `-c` (`-Ic code`, `-ccode`) among `tokens`."""
    out: list[str] = []
    for k, t in enumerate(tokens):
        if m := CODE_FLAG_RE.match(t):
            out += [m.group(1)] if m.group(1) else list(tokens[k + 1 : k + 2])
    return out


def interp_targets(c: Call) -> list[Target]:
    """Fragments of inline interpreter code (and its arguments)."""
    m = INTERP_RE.match(c.name)
    if not m:
        return []
    kind = "python" if m.group(1).startswith("python") else m.group(1)
    kind = "node" if kind == "nodejs" else kind
    if has_code_flag(kind, c.args):
        paths = inline_writer(c) if kind == "python" else None
        if paths is not None:
            return targets(paths, c.bases)
        codes = inline_code(c.rest) if kind == "python" else []
        built = [f for code in codes for f in joined_fragments(code)]
        return fragments([*c.args, *built], c.bases)
    if c.stdin == "<<":
        return fragments(c.rest, c.bases)
    return []


def output_targets(c: Call) -> list[Target]:
    """Files named by output options (sort -o, curl -o, wget -O, dd of=)."""
    names = [a[3:] for a in c.args if c.name == "dd" and a.startswith("of=")]
    letters = VALUE_LETTERS.get(c.name, frozenset())
    for short, long in OUTPUT_OPTS.get(c.name, ()):
        names += short_values(c.args, short[1:], letters) if short else []
        names += option_values(c.args, "", long)
    return targets(names, c.bases)


def segment_targets(c: Call) -> list[Target]:
    """Targets of a simple command beyond the redirects and the coarse word list."""
    out = output_targets(c)
    if c.name in SEGMENT_MUTATING:
        out += targets(c.args, c.bases)
    if c.name in INPLACE_TOOLS and any(INPLACE_BUNDLE_RE.match(a) for a in c.args):
        out += targets(c.args, c.bases)
    if c.name in COPY_WORDS:
        out += copy_targets(c)
    if c.name in ("rm", "rmdir", "mv", "rsync"):
        out += remove_targets(c)
    elif c.name == "find":
        out += find_targets(c)
    elif c.name == "git":
        out += git_targets(c)
    elif c.name == "patch":
        out += patch_targets(c)
    elif c.name in TAR_WORDS | SEVEN_ZIP | {"unzip", "cpio"}:
        out += archive_targets(c)
    return out + writer_targets(c) + interp_targets(c)
