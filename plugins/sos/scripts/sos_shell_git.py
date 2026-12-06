from __future__ import annotations

# git readers for sos_shell: the paths one git command may change.
#
# git rm / mv mark their operands as ancestors; checkout and restore from
# another revision mark their pathspecs; apply / am are read by
# sos_shell_patch. The forms that leave no trace in a commit diff are judged
# here too: reset --hard/--merge/--keep <rev> and read-tree -u reach the whole
# repository, clean -f its start directory or pathspecs, and worktree add,
# archive -o, format-patch -o and bundle create the paths they write. Forms
# a commit diff shows (merge, pull, rebase, stash, ...) stay open: the ship
# stage's test-diff-check reads them.

from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from sos_shell_cmds import (
    GIT_VALUE_OPTS,
    GLOB_CHARS,
    Call,
    Target,
    operands,
    option_values,
    short_flags,
    targets,
)
from sos_shell_patch import git_patch_targets

SAME_REVS = frozenset({"HEAD", "@"})
RESET_MOVES = frozenset({"--hard", "--merge", "--keep"})
CHECKOUT_BRANCH_OPTS = frozenset({"-b", "-B", "--orphan"})
CLEAN_VALUE_OPTS = frozenset({"-e", "--exclude"})
WORKTREE_VALUE_OPTS = frozenset({"-b", "-B", "--reason"})
RESET_HINT = "되돌리려면 `git revert` 를 쓰거나 사용자에게 요청해."
CLEAN_HINT = "지울 곳은 잠긴 테스트 밖 경로로 적어(`git clean -fd src`)."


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
        if (d / ".git").exists():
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
    """`git restore --source=<rev> <paths>`."""
    sources = option_values(rest, "-s", "--source")
    if not sources or set(sources) <= SAME_REVS:
        return []
    return pathspec_targets(operands(rest, frozenset({"-s", "--source"})), c)


def reset_targets(rest: Sequence[str], c: Call) -> list[Target]:
    """`git reset --hard|--merge|--keep <rev>`: the whole work tree moves."""
    if not RESET_MOVES & set(rest) or "--" in rest:
        return []
    ops = operands(rest)
    if not ops or ops[0] in SAME_REVS:
        return []  # back to the committed content
    return whole_repo(c, RESET_HINT)


def clean_targets(rest: Sequence[str], c: Call) -> list[Target]:
    """`git clean -f`: its start directory, or the pathspecs it names."""
    flags = short_flags(rest)
    if "n" in flags or "--dry-run" in rest:
        return []
    if "f" not in flags and "--force" not in rest:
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
    """`git worktree add <path>`: the new work tree."""
    if not rest or rest[0] != "add":
        return []
    return targets(operands(rest[1:], WORKTREE_VALUE_OPTS)[:1], c.bases)


def archive_targets(rest: Sequence[str], c: Call) -> list[Target]:
    """`git archive -o|--output <file>`."""
    return targets(option_values(rest, "-o", "--output"), c.bases)


def format_patch_targets(rest: Sequence[str], c: Call) -> list[Target]:
    """`git format-patch -o|--output-directory <dir>`."""
    return targets(option_values(rest, "-o", "--output-directory"), c.bases)


def bundle_targets(rest: Sequence[str], c: Call) -> list[Target]:
    """`git bundle create <file>`."""
    if not rest or rest[0] != "create":
        return []
    return targets(operands(rest[1:])[:1], c.bases)


def rm_mv_targets(sub: str, rest: Sequence[str], c: Call) -> list[Target]:
    """git rm / mv operands (the mv destination is left out), as ancestors."""
    ops = operands(rest)
    ops = ops[:-1] if sub == "mv" and len(ops) > 1 else ops
    return targets(ops, c.bases, ancestor=True)


READERS: dict[str, Callable[[Sequence[str], Call], list[Target]]] = {
    "checkout": checkout_targets,
    "restore": restore_targets,
    "reset": reset_targets,
    "clean": clean_targets,
    "read-tree": read_tree_targets,
    "worktree": worktree_targets,
    "archive": archive_targets,
    "format-patch": format_patch_targets,
    "bundle": bundle_targets,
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
    reader = READERS.get(sub)
    return reader(rest, c) if reader else []
