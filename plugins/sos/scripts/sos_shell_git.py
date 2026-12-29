from __future__ import annotations

# git readers for sos_shell: the paths one git command may change.
#
# git rm / mv mark their operands as ancestors; checkout and restore from
# another revision mark their pathspecs; apply / am are read by
# sos_shell_patch. The forms that leave no trace in a commit diff are judged
# here too: reset --hard/--merge/--keep <rev> and read-tree -u reach the whole
# repository, clean -f its start directory or pathspecs, and worktree add,
# archive -o, format-patch -o, diff --output and bundle create the paths they write. Forms
# a commit diff shows (merge, pull, rebase, stash, ...) stay open: the ship
# stage's test-diff-check reads them.

import re
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from sos_fs import cand_exists

from sos_shell_cmds import (
    GIT_VALUE_OPTS,
    GLOB_CHARS,
    Call,
    Target,
    has_long,
    long_values,
    operands,
    option_values,
    short_flags,
    targets,
)
from sos_shell_patch import git_patch_targets

SAME_REVS = frozenset({"HEAD", "@"})
# (long option, shortest prefix git accepts for it)
RESET_MOVES = (("--hard", "--h"), ("--merge", "--me"), ("--keep", "--k"))
FROM_FILE = ("--pathspec-from-file", "--pathspec-fr")
SOURCE = ("--source", "--so")
CHECKOUT_BRANCH_OPTS = frozenset({"-b", "-B", "--orphan"})
CLEAN_VALUE_OPTS = frozenset({"-e", "--exclude"})
WORKTREE_VALUE_OPTS = frozenset({"-b", "-B", "--reason"})
RESET_HINT = "되돌리려면 `git revert` 를 쓰거나 사용자에게 요청해."
CLEAN_HINT = "지울 곳은 잠긴 테스트 밖 경로로 적어(`git clean -fd src`)."
FROM_FILE_HINT = "경로는 파일로 넘기지 말고 글자로 적어."
NO_FORCE_RE = re.compile(r"^clean\.requireforce=(false|no|off|0)$", re.IGNORECASE)


def git_sub_index(args: Sequence[str]) -> int | None:
    """Index of the git subcommand in `args`."""
    k = 0
    while k < len(args):
        a = args[k]
        if not a.startswith("-"):
            return k
        k += 2 if a in GIT_VALUE_OPTS else 1
    return None


def repo_top(path: Path) -> Path:
    """The nearest directory at or above `path` holding `.git`, else `path`."""
    for d in (path, *path.parents):
        if cand_exists(d / ".git"):
            return d
    return path


def whole_repo(c: Call, hint: str = "") -> list[Target]:
    """The repository of each base, judged with everything below it."""
    return [Target(repo_top(b), ancestor=True, hint=hint) for b in c.bases]


def pathspec_targets(specs: Sequence[str], c: Call) -> list[Target]:
    """Pathspecs as ancestors; glob or `:` magic pathspecs reach the whole repo."""
    out: list[Target] = []
    for s in specs:
        if s.startswith(":") or GLOB_CHARS & set(s):
            out.append(Target(c.fallback[-1], ancestor=True))
        else:
            out += targets([s], c.bases, ancestor=True)
    return out


def checkout_targets(rest: Sequence[str], c: Call) -> list[Target]:
    """`git checkout <rev> [--] <paths>`: old content back into the paths."""
    if has_long(rest, *FROM_FILE):
        ops = operands(rest)
        return (
            whole_repo(c, FROM_FILE_HINT) if ops[:1] and ops[0] not in SAME_REVS else []
        )
    if "--" in rest:
        k = list(rest).index("--")
        revs = [a for a in rest[:k] if not a.startswith("-")]
        if not revs or set(revs) <= SAME_REVS:
            return []  # from the index or HEAD: locked tests are unchanged there
        return pathspec_targets(rest[k + 1 :], c)
    if CHECKOUT_BRANCH_OPTS & set(rest):
        return []  # a new branch: its start point is not a path
    ops = operands(rest)
    if len(ops) < 2 or ops[0] in SAME_REVS:
        return []  # `git checkout <branch>` or from HEAD
    return pathspec_targets(ops[1:], c)


def restore_targets(rest: Sequence[str], c: Call) -> list[Target]:
    """`git restore --source=<rev> <paths>` (also `-s<rev>`, `--sour <rev>`)."""
    sources = option_values(rest, "-s") + long_values(rest, *SOURCE)
    if not sources or set(sources) <= SAME_REVS:
        return []
    if has_long(rest, *FROM_FILE):
        return whole_repo(c, FROM_FILE_HINT)
    specs: list[str] = []
    k = 0
    while k < len(rest):
        a = rest[k]
        takes = a == "-s" or (
            a.startswith("--") and "=" not in a and has_long([a], *SOURCE)
        )
        if takes:
            k += 1
        elif not a.startswith("-") or a == "-":
            specs.append(a)
        elif a == "--":
            specs += rest[k + 1 :]
            break
        k += 1
    return pathspec_targets(specs, c)


def reset_targets(rest: Sequence[str], c: Call) -> list[Target]:
    """`git reset --hard|--merge|--keep <rev>`: the whole work tree moves."""
    if not any(has_long(rest, *m) for m in RESET_MOVES) or "--" in rest:
        return []
    ops = operands(rest)
    if not ops or ops[0] in SAME_REVS:
        return []  # back to the committed content
    return whole_repo(c, RESET_HINT)


def clean_targets(rest: Sequence[str], c: Call, no_force: bool) -> list[Target]:
    """`git clean -f` (or -i, or requireForce off): its start directory or pathspecs."""
    flags = short_flags(rest)
    if "n" in flags or has_long(rest, "--dry-run", "--d"):
        return []
    force = bool({"f", "i"} & flags) or no_force
    force |= has_long(rest, "--force", "--f") or has_long(rest, "--interactive", "--i")
    if not force:
        return []
    specs = operands(rest, CLEAN_VALUE_OPTS)
    found = (
        pathspec_targets(specs, c)
        if specs
        else [Target(b, ancestor=True) for b in c.bases]
    )
    return [replace(t, hint=CLEAN_HINT) for t in found]


def read_tree_targets(rest: Sequence[str], c: Call) -> list[Target]:
    """`git read-tree -u`: the work tree follows the tree read."""
    return whole_repo(c) if "u" in short_flags(rest) else []


def worktree_targets(rest: Sequence[str], c: Call) -> list[Target]:
    """`git worktree add <path>` and `move <wt> <path>`: the new work tree."""
    if tuple(rest[:1]) == ("add",):
        return targets(operands(rest[1:], WORKTREE_VALUE_OPTS)[:1], c.bases)
    if tuple(rest[:1]) == ("move",):
        return targets(operands(rest[1:])[1:2], c.bases)
    return []


def archive_targets(rest: Sequence[str], c: Call) -> list[Target]:
    """`git archive -o|--output <file>`."""
    names = option_values(rest, "-o") + long_values(rest, "--output", "--o")
    return targets(names, c.bases)


def format_patch_targets(rest: Sequence[str], c: Call) -> list[Target]:
    """`git format-patch -o|--output-directory <dir>`."""
    names = option_values(rest, "-o") + long_values(
        rest, "--output-directory", "--output-d"
    )
    return targets(names, c.bases)


def bundle_targets(rest: Sequence[str], c: Call) -> list[Target]:
    """`git bundle create <file>`."""
    if not rest or rest[0] != "create":
        return []
    return targets(operands(rest[1:])[:1], c.bases)


def diff_targets(rest: Sequence[str], c: Call) -> list[Target]:
    """`git diff --output <file>`, the same for show and log."""
    return targets(long_values(rest, "--output", "--ou"), c.bases)


def rm_mv_targets(sub: str, rest: Sequence[str], c: Call) -> list[Target]:
    """git rm / mv operands (the mv destination is left out), as ancestors."""
    ops = operands(rest)
    ops = ops[:-1] if sub == "mv" and len(ops) > 1 else ops
    return targets(ops, c.bases, ancestor=True)


READERS: dict[str, Callable[[Sequence[str], Call], list[Target]]] = {
    "checkout": checkout_targets,
    "restore": restore_targets,
    "reset": reset_targets,
    "read-tree": read_tree_targets,
    "worktree": worktree_targets,
    "archive": archive_targets,
    "format-patch": format_patch_targets,
    "bundle": bundle_targets,
    "diff": diff_targets,
    "show": diff_targets,
    "log": diff_targets,
}


def git_targets(c: Call) -> list[Target]:
    """Paths one git command may change (see the module comment)."""
    i = git_sub_index(c.args)
    if i is None:
        return []
    sub, rest = c.args[i], c.args[i + 1 :]
    if sub in ("rm", "mv"):
        return rm_mv_targets(sub, rest, c)
    if sub in ("apply", "am"):
        return git_patch_targets(sub, rest, c)
    if sub == "clean":
        configs = option_values(c.args[:i], "-c")
        return clean_targets(rest, c, any(NO_FORCE_RE.match(v) for v in configs))
    reader = READERS.get(sub)
    return reader(rest, c) if reader else []
