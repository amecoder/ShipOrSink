from __future__ import annotations

# File system questions for the lock hooks, in two kinds.
#
# A candidate path comes from the text of a command or a tool input, so it may
# be anything: too long to be a file name, a loop of links, a path through a
# file. Those mean "not there". A state file (the lock, the ledger) is one the
# hook must read to judge: only "not there" means no lock, and any other error
# (permission, I/O) is raised so the hook blocks instead of opening the lock.
# os.path.exists and isfile turn every OSError into False, and Path.is_file
# differs between Python versions, so neither is used directly.

import errno
import os
import stat
from pathlib import Path

NAME_MAX = 255  # bytes in one path component
PATH_MAX = 4096  # bytes in a whole path

_GONE = {errno.ENOENT, errno.ENOTDIR}
_NOT_A_PATH = _GONE | {errno.ENAMETOOLONG, errno.ELOOP}


def _mode(p: Path | str, ignore: set[int]) -> int | None:
    try:
        return os.stat(p).st_mode
    except OSError as e:
        if e.errno in ignore:
            return None
        raise
    except ValueError:  # embedded NUL: no file can have this name
        return None


def cand_exists(p: Path | str) -> bool:
    """`p` exists. Raises on errors other than "no such path"."""
    return _mode(p, _NOT_A_PATH) is not None


def cand_isdir(p: Path | str) -> bool:
    m = _mode(p, _NOT_A_PATH)
    return m is not None and stat.S_ISDIR(m)


def cand_isfile(p: Path | str) -> bool:
    m = _mode(p, _NOT_A_PATH)
    return m is not None and stat.S_ISREG(m)


def state_isfile(p: Path | str) -> bool:
    """A state file the hook must read. Only "not there" is False."""
    m = _mode(p, _GONE)
    return m is not None and stat.S_ISREG(m)


def fitting_prefix(path: Path) -> Path:
    """The longest leading part of `path` that a file system could hold.

    A component over NAME_MAX bytes cannot exist, nor can anything below it,
    so a walk up to the nearest existing directory can start above it. This
    keeps that walk short for a word with tens of thousands of slashes.
    """
    parts = path.parts
    total, keep = 0, 0
    for i, part in enumerate(parts):
        n = len(os.fsencode(part))
        total += n + 1
        if n > NAME_MAX or total > PATH_MAX:
            break
        keep = i + 1
    if keep == len(parts):
        return path
    return Path(*parts[:keep]) if keep else Path(path.anchor or ".")


def relative(path: Path, root: Path) -> Path | None:
    """`path` relative to `root`, or None when it lies outside.

    Path.relative_to walks every parent of `path` when `root` is not one of
    them, which is quadratic in the number of parts. Comparing the parts is
    linear.
    """
    n = len(root.parts)
    if path.parts[:n] != root.parts:
        return None
    return Path(*path.parts[n:])
