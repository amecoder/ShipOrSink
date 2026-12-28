from __future__ import annotations

# Where a stealth run ends (docs/features/2026-12-28_one-switch): `until:` in the
# head of the approved SPEC.md, read once at start and kept in the state.
#   pr       the PR is opened and passes the merge gate; nothing is merged
#   merge    every task is merged through the merge gate
#   release  after that, the one tag named by `release_tag:` and its GitHub release
# `releases` reads one simple command and says whether it is that release and
# nothing else. Everything it does not know stays blocked by sos_stealth_cmds.

import re
from pathlib import Path
from typing import Any

UNTIL = ("pr", "merge", "release")
TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]*")
TAG_VALUES = frozenset({"-m", "--message", "-F", "--file"})
RELEASE_OTHER = ("-R", "--repo", "--target")


def head_values(spec: Path, key: str) -> list[str]:
    """Values of `key:` lines at the margin of the frontmatter."""
    try:
        lines = spec.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    if not lines or lines[0].strip() != "---":
        return []
    end = next((i for i, x in enumerate(lines[1:], 1) if x.strip() == "---"), 0)
    return [x.split(":", 1)[1].strip() for x in lines[1:end] if x.startswith(f"{key}:")]


def read(spec: Path, tasks: int) -> tuple[str, str, list[str]]:
    """(until, release tag, problems) of an approved SPEC.md for a run of that many tasks."""
    found = head_values(spec, "until")
    if len(found) != 1 or found[0] not in UNTIL:
        return (
            "",
            "",
            [
                "SPEC.md 머리에 끝나는 곳이 없어. `until: pr`, `until: merge`, `until: release` "
                "가운데 하나를 사람이 승인한 대로 적어."
            ],
        )
    until = found[0]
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
    tags = head_values(spec, "release_tag")
    if len(tags) != 1 or not TAG.fullmatch(tags[0]):
        return (
            until,
            "",
            [
                "until: release 면 SPEC.md 머리에 `release_tag: v1.2.0` 처럼 태그 이름 하나를 적어."
            ],
        )
    return until, tags[0], []


def all_merged(state: dict[str, Any]) -> bool:
    tasks = state.get("tasks") or []
    return bool(tasks) and all(t.get("status") == "merged" for t in tasks)


def open_tag(state: dict[str, Any]) -> str:
    """The tag this run may release now, or ""."""
    if state.get("until") != "release" or not all_merged(state):
        return ""
    return str(state.get("release_tag") or "")


def tags_it(args: list[str], tag: str, at: Path, ctx: Any) -> bool:
    """`git tag [-a] [-m text] TAG REV`, REV already on the remote's default branch."""
    pos: list[str] = []
    k = 0
    while k < len(args):
        a = args[k]
        if a in TAG_VALUES:
            k += 2
            continue
        if a.startswith("-") and a not in ("-a", "--annotate"):
            return False
        if not a.startswith("-"):
            pos.append(a)
        k += 1
    if not pos or pos[0] != tag or len(pos) > 2:
        return False
    return bool(ctx.on_default(at, pos[1] if len(pos) == 2 else "HEAD"))


def releases(
    name: str, args: list[str], state: dict[str, Any], at: Path, ctx: Any
) -> bool:
    """True when the command makes, pushes or publishes exactly the approved tag."""
    tag = open_tag(state)
    if not tag:
        return False
    if name == "git" and args[:1] == ["tag"]:
        return tags_it(args[1:], tag, at, ctx)
    if name == "git" and args[:1] == ["push"]:
        rest = [a for a in args[1:] if a not in ("-q", "--quiet")]
        return rest in (["origin", tag], ["origin", f"refs/tags/{tag}"])
    if name == "gh" and args[:3] == ["release", "create", tag]:
        return not any(a.startswith(RELEASE_OTHER) for a in args[3:])
    return False
