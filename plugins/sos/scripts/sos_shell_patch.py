from __future__ import annotations

# Patch readers for sos_shell: GNU patch, git apply and git am.
#
# A patch is judged by the paths inside it (---, +++, diff --git, rename and
# copy lines) at every -p strip level. A patch from stdin, a missing or
# unreadable file, or one larger than PATCH_MAX_BYTES cannot be read, so the
# command counts as changing unknown files. The patch file itself is returned
# as a `source` target: if the same command also writes it, the hook cannot
# trust what it read.

from collections.abc import Sequence
from pathlib import Path

from sos_fs import cand_isfile

from sos_shell_cmds import (
    GIT_AM_NOOP,
    GIT_AM_RESUME,
    GIT_APPLY_READONLY,
    PATCH_MAX_BYTES,
    PATCH_VALUE_OPTS,
    Call,
    Target,
    moved,
    operands,
    option_values,
    targets,
    unknown,
)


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
    """File paths named by ---, +++, diff --git, rename and copy lines."""
    out: list[str] = []
    for line in text.splitlines():
        if line.startswith(("+++ ", "--- ")):
            out.append(line[4:].split("\t")[0].strip().strip('"'))
        elif line.startswith("diff --git "):
            out += [p.strip('"') for p in line.split()[2:4]]
        elif line.startswith(("rename from ", "rename to ", "copy from ", "copy to ")):
            out.append(line.split(" ", 2)[2].strip().strip('"'))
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
) -> list[Target]:
    """Targets for every path in the patch files (unreadable file = unknown)."""
    out: list[Target] = []
    for name in files:
        found = read_patch(name, read_bases)
        if found is None:
            return out + unknown(apply_bases)
        out.append(Target(found[0].resolve(), source=True))
        for p in patch_paths(found[1]):
            joined = f"{prefix.rstrip('/')}/{p}" if prefix else p
            out += targets(strip_candidates(joined), apply_bases)
    return out


def patch_targets(c: Call) -> list[Target]:
    """GNU patch: the original file, -o/-r outputs and every path inside the patch."""
    bases = c.bases
    for d in option_values(c.args, "-d", "--directory"):
        bases = moved(bases, d, c.fallback)
    ops = operands(c.args, PATCH_VALUE_OPTS)
    outputs = option_values(c.args, "-o", "--output")
    outputs += option_values(c.args, "-r", "--reject-file")
    out = targets([*ops[:1], *outputs], bases)
    files = option_values(c.args, "-i", "--input")
    read_bases = bases
    if not files and len(ops) > 1:
        files = ops[1:2]
    if not files and c.stdin not in ("", "<<"):
        files, read_bases = [c.stdin], c.bases
    if not files:
        return out + unknown(bases)
    return out + patch_file_targets(files, read_bases, bases, "")


def git_patch_targets(sub: str, rest: Sequence[str], c: Call) -> list[Target]:
    """git apply / git am: paths inside the patch files (from the repo top)."""
    if sub == "apply" and GIT_APPLY_READONLY & set(rest) and "--apply" not in rest:
        return []
    if sub == "am" and GIT_AM_NOOP & set(rest):
        return []
    if sub == "am" and GIT_AM_RESUME & set(rest):
        return unknown(c.bases)  # applies patches stored earlier
    files = [a for a in rest if not a.startswith("-")]
    if not files and c.stdin not in ("", "<<"):
        files = [c.stdin]
    if not files:
        return unknown(c.bases)
    prefixes = [a[len("--directory=") :] for a in rest if a.startswith("--directory=")]
    apply_bases = tuple(dict.fromkeys((*c.bases, *c.fallback)))
    prefix = prefixes[-1] if prefixes else ""
    return patch_file_targets(files, c.bases, apply_bases, prefix)
