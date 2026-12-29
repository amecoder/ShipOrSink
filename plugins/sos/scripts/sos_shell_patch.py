from __future__ import annotations

# Patch readers for sos_shell: GNU patch, git apply and git am.
#
# A patch is judged by the paths inside it (---, +++, diff --git, rename and
# copy lines) at every -p strip level. A patch written in the command (a
# here-doc or here-string) is read the same way. One from a pipe, a missing or
# unreadable file, or one larger than PATCH_MAX_BYTES cannot be read, so the
# command counts as changing unknown files. The patch file itself is returned
# as a `source` target: if the same command also writes it, the hook cannot
# trust what it read.

import re
from collections.abc import Sequence
from pathlib import Path

from sos_fs import cand_isfile

from sos_shell_cmds import (
    GIT_AM_NOOP,
    GIT_AM_RESUME,
    GIT_APPLY_READONLY,
    GIT_PATCH_VALUE_OPTS,
    PATCH_MAX_BYTES,
    PATCH_VALUE_OPTS,
    Call,
    Target,
    moved,
    operands,
    option_values,
    short_values,
    targets,
)

# a file name line; GNU patch also reads one that is indented or dash-escaped
NAME_LINE_RE = re.compile(r"^(?:- |\s)*(?:\+\+\+|---|\*\*\*|Index:)\s+(.*)$")
QUOTED_RE = re.compile(r'"((?:[^"\\]|\\.)*)"')
WORD_RE = re.compile(r'"(?:[^"\\]|\\.)*"|\S+')
ESCAPE_RE = re.compile(rb"\\([0-7]{3}|.)")


def unread(bases: Sequence[Path]) -> list[Target]:
    """Targets saying a patch the reader cannot see changes files under `bases`."""
    return [Target(b, unknown=True, patch=True) for b in bases]


def unquoted(name: str) -> str:
    """`"a/\\355\\225\\234"` -> a/한: git quotes a name that is not ASCII."""
    m = QUOTED_RE.match(name)
    if not m:
        return name.strip('"')

    def plain(e: re.Match[bytes]) -> bytes:
        code = e.group(1)
        return bytes([int(code, 8) & 255]) if len(code) == 3 else code

    return ESCAPE_RE.sub(plain, m.group(1).encode()).decode("utf-8", "replace")


def read_patch(name: str, bases: Sequence[Path]) -> tuple[Path, str] | None:
    """(path, text) of patch file `name` from the first base that has it."""
    for b in bases:
        p = b / name
        try:
            if cand_isfile(p):
                with p.open("rb") as f:
                    data = f.read(PATCH_MAX_BYTES + 1)
                if len(data) > PATCH_MAX_BYTES:
                    return None  # too large to read whole: unknown
                return p, data.decode("utf-8", "replace")
        except (OSError, ValueError):
            return None
    return None


def patch_paths(text: str) -> list[str]:
    """File paths named by ---, +++, ***, Index:, diff --git, rename and copy lines."""
    out: list[str] = []
    for line in text.splitlines():
        if m := NAME_LINE_RE.match(line):
            name = m.group(1).split("\t")[0].strip()
            # a date may follow the name after a plain space
            out += [unquoted(name), *name.split()[:1]]
        elif line.startswith("diff --git "):
            out += [unquoted(p) for p in WORD_RE.findall(line)[2:4]]
        elif line.startswith(("rename from ", "rename to ", "copy from ", "copy to ")):
            out.append(unquoted(line.split(" ", 2)[2].strip()))
    return [p for p in dict.fromkeys(out) if p and p != "/dev/null"]


def strip_candidates(path: str) -> list[str]:
    """`a/b/c` -> [`a/b/c`, `b/c`, `c`]: every -p strip level."""
    parts = path.split("/")
    return ["/".join(parts[k:]) for k in range(len(parts)) if parts[k:] != [""]]


def patch_file_targets(
    files: Sequence[str],
    read_bases: Sequence[Path],
    apply_bases: Sequence[Path],
    prefix: str,
    strip: int = 1,
) -> list[Target]:
    """Targets for every path in the patch files (unreadable file = unknown)."""
    out: list[Target] = []
    for name in files:
        found = read_patch(name, read_bases)
        if found is None:
            return out + unread(apply_bases)
        out.append(Target(found[0].resolve(), source=True))
        out += patch_text_targets(found[1], apply_bases, prefix, strip)
    return out


def prefixed(path: str, prefix: str, strip: int) -> list[str]:
    """Where `--directory=<prefix> -p<strip>` puts `path`.

    Rename and copy lines have no `a/`, so git strips one part less from them.
    """
    parts = path.split("/")
    names = ["/".join(parts[n:]) for n in sorted({strip, max(strip - 1, 0)})]
    return [f"{prefix.rstrip('/')}/{name}" for name in names if name]


def patch_text_targets(
    text: str, apply_bases: Sequence[Path], prefix: str, strip: int = 1
) -> list[Target]:
    """Targets for every path a patch names: at every strip level, or below --directory."""
    out: list[Target] = []
    for p in patch_paths(text):
        names = prefixed(p, prefix, strip) if prefix else strip_candidates(p)
        out += targets(names, apply_bases)
    return out


def input_patch_targets(
    c: Call, apply_bases: Sequence[Path], prefix: str, strip: int = 1
) -> list[Target]:
    """Targets of the patch on the command's input: a file, text in the command, or unseen."""
    if c.stdin not in ("", "<<"):
        return patch_file_targets([c.stdin], c.bases, apply_bases, prefix, strip)
    if c.stdin == "<<" and c.text and not set(c.text) & set("$`"):
        return patch_text_targets(c.text, apply_bases, prefix, strip) or unread(
            apply_bases
        )
    return unread(apply_bases)


def patch_note(body: str, quoted: bool) -> str | None:
    """The lines naming files of a here-doc patch, or None when the shell may change them."""
    if not quoted and set(body) & set("$`\\"):
        return None
    paths = patch_paths(body)
    if not paths or any(set(p) & set("$`") for p in paths):
        return None
    return "\n".join(f"+++ {p}" for p in paths)


def takes_patch(words: Sequence[str]) -> bool:
    """True for a plain `patch`, `git apply` or `git am` command."""
    if words[:1] == ("patch",):
        return True
    return words[:1] == ("git",) and bool({"apply", "am"} & set(words[1:]))


def dry_run(args: Sequence[str]) -> bool:
    """True when --dry-run is an option of `patch`, not the value of the one before."""
    k = 0
    while k < len(args) and args[k] != "--":
        if args[k] == "--dry-run":
            return True
        k += 2 if args[k] in PATCH_VALUE_OPTS else 1
    return False


def patch_targets(c: Call) -> list[Target]:
    """GNU patch: the original file, -o/-r outputs and every path inside the patch."""
    if dry_run(c.args):
        return []
    bases = c.bases
    for d in option_values(c.args, "-d", "--directory"):
        bases = moved(bases, d, c.fallback)
    ops = operands(c.args, PATCH_VALUE_OPTS)
    outputs = option_values(c.args, "-o", "--output")
    outputs += option_values(c.args, "-r", "--reject-file")
    out = targets([*ops[:1], *outputs], bases)
    files = option_values(c.args, "-i", "--input")
    if not files and len(ops) > 1:
        files = ops[1:2]
    if not files:
        return out + input_patch_targets(c, bases, "")
    return out + patch_file_targets(files, bases, bases, "")


def git_patch_targets(sub: str, rest: Sequence[str], c: Call) -> list[Target]:
    """git apply / git am: paths inside the patch files (from the repo top)."""
    if sub == "apply" and GIT_APPLY_READONLY & set(rest) and "--apply" not in rest:
        return []
    if sub == "am" and GIT_AM_NOOP & set(rest):
        return []
    if sub == "am" and GIT_AM_RESUME & set(rest):
        return unread(c.bases)  # applies patches stored earlier
    ops = operands(rest, GIT_PATCH_VALUE_OPTS)
    files = [a for a in ops if a != "-"]
    prefixes = option_values(rest, "", "--directory")
    apply_bases = tuple(dict.fromkeys((*c.bases, *c.fallback)))
    prefix = prefixes[-1] if prefixes else ""
    levels = [v for v in short_values(rest, "p", frozenset("pC")) if v.isdecimal()]
    strip = int(levels[-1]) if levels else 1
    out = patch_file_targets(files, c.bases, apply_bases, prefix, strip)
    if not files or "-" in ops:
        out += input_patch_targets(c, apply_bases, prefix, strip)
    return out
