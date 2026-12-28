from __future__ import annotations

# Where a stealth run ends (docs/features/2026-12-28_one-switch): `until:` in the
# head of the approved SPEC.md, read once at start and kept in the state.
#   pr       the PR is opened and passes the merge gate; nothing is merged
#   merge    every task is merged through the merge gate
#   release  after that, the one tag named by `release_tag:` and its GitHub release
# `releases` reads a Bash command and says whether it is that release and
# nothing else. Everything it does not know stays blocked by sos_stealth_cmds.

import os
import re
import shlex
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sos_run_to_done import head_value  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

UNTIL = ("pr", "merge", "release")
USUAL = ("main", "master")
TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]*")
TAG_VALUES = frozenset({"-m", "--message", "-F", "--file"})
SHELL_CHARS = frozenset(";&|<>`$()\n\r\\*?[]{}~#")
RELEASE_OTHER = ("-R", "--repo", "--target")


def read(spec: Path, tasks: int) -> tuple[str, str, list[str]]:
    """(until, release tag, problems) of an approved SPEC.md for a run of that many tasks."""
    until = head_value(spec, "until")
    if until not in UNTIL:
        return (
            "",
            "",
            [
                "SPEC.md 머리에 끝나는 곳이 없어. `until: pr`, `until: merge`, `until: release` "
                "가운데 하나를 사람이 승인한 대로 적어."
            ],
        )
    if until == "pr" and tasks > 1:
        return (
            until,
            "",
            [
                "until: pr 은 작업이 하나일 때만 돼. 머지하지 않으면 다음 작업이 앞 작업 위에서 시작할 수 없어."
            ],
        )
    if until != "release":
        return until, "", []
    tag = head_value(spec, "release_tag") or ""
    if not TAG.fullmatch(tag):
        return (
            until,
            "",
            [
                "until: release 면 SPEC.md 머리에 `release_tag: v1.2.0` 처럼 태그 이름 하나를 적어."
            ],
        )
    return until, tag, []


def all_merged(state: dict[str, Any]) -> bool:
    tasks = state.get("tasks") or []
    return bool(tasks) and all(t.get("status") == "merged" for t in tasks)


def open_tag(state: dict[str, Any]) -> str:
    """The tag this run may release now, or ""."""
    if state.get("until") != "release" or not all_merged(state):
        return ""
    return str(state.get("release_tag") or "")


def tagged(args: list[str], tag: str) -> str | None:
    """The commit `git tag [-a] [-m text] TAG [REV]` names, or None for any other form."""
    pos: list[str] = []
    k = 0
    while k < len(args):
        a = args[k]
        if a in TAG_VALUES:
            k += 2
            continue
        if a.startswith("-") and a not in ("-a", "--annotate"):
            return None
        if not a.startswith("-"):
            pos.append(a)
        k += 1
    if not pos or pos[0] != tag or len(pos) > 2:
        return None
    return pos[1] if len(pos) == 2 else "HEAD"


def default_refs(at: Path, git: Callable[..., str | None]) -> list[str]:
    """The remote's default branch: as recorded here, else as the remote says, else every usual name that exists."""
    named = git(at, "symbolic-ref", "-q", "refs/remotes/origin/HEAD")
    if named:
        return [named]
    said = (git(at, "ls-remote", "--symref", "origin", "HEAD") or "").split()
    if said[:1] == ["ref:"] and said[1].startswith("refs/heads/"):
        return ["refs/remotes/origin/" + said[1].removeprefix("refs/heads/")]
    refs = [f"refs/remotes/origin/{b}" for b in USUAL]
    return [r for r in refs if git(at, "rev-parse", "--verify", "-q", r)]


def ships(
    at: Path, state: dict[str, Any], rev: str, git: Callable[..., str | None]
) -> bool:
    """The commit is on the remote's default branch as last fetched, and every merged task is in it."""

    def holds(old: str, new: str) -> bool:
        return git(at, "merge-base", "--is-ancestor", old, new) is not None

    bases = default_refs(at, git)
    commits = [str(t.get("commit") or "") for t in state.get("tasks", [])]
    return (
        bool(bases)
        and all(holds(rev, b) for b in bases)
        and all(commits)
        and all(holds(c, rev) for c in commits)
    )


def same_on_remote(at: Path, tag: str, git: Callable[..., str | None]) -> bool:
    """The remote's tag is the very tag that stands here (a push that was refused leaves another one there)."""
    there = git(at, "ls-remote", "--tags", "origin", f"refs/tags/{tag}") or ""
    here = git(at, "rev-parse", "--verify", "-q", f"refs/tags/{tag}")
    return bool(here) and there.split()[:1] == [here]


def releases(
    command: str,
    state: dict[str, Any],
    ships: Callable[[str], bool],
    pushed: Callable[[str], bool],
) -> bool:
    """True when the whole Bash command is one step of exactly the approved release.

    One plain command and nothing beside it: no `cd`, no variable in front, no second command, so it runs in this
    repository. `ships(rev)` says whether the commit is on the default branch with every merged task in it,
    `pushed(tag)` whether the remote holds the same tag.
    """
    tag = open_tag(state)
    if not tag or os.environ.get("GH_REPO") or any(c in SHELL_CHARS for c in command):
        return False
    try:
        argv = shlex.split(command)
    except ValueError:
        return False
    if argv[:2] == ["git", "tag"]:
        rev = tagged(argv[2:], tag)
        return rev is not None and ships(rev)
    if argv[:2] == ["git", "push"]:
        rest = [a for a in argv[2:] if a not in ("-q", "--quiet")]
        named = rest in (["origin", tag], ["origin", f"refs/tags/{tag}"])
        return named and ships(f"refs/tags/{tag}")
    if argv[:4] == ["gh", "release", "create", tag]:
        plain = not any(a.startswith(RELEASE_OTHER) for a in argv[4:])
        return plain and ships(f"refs/tags/{tag}") and pushed(tag)
    return False
