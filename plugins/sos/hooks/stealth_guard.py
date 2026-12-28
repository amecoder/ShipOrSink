#!/usr/bin/env python3
from __future__ import annotations

# PreToolUse hook: while a stealth run is active (running, not paused) in the
# repository at the tool's cwd, keep two things locked (exit 2 blocks the tool):
# - The finish line (D4): SPEC.md, TC.md, done.sh(.frozen/.approved) of the
#   feature and docs/TEST-LEDGER.md in every worktree of the repository, and
#   the stealth state folder. Edit/Write/MultiEdit/NotebookEdit by path, Bash by
#   the paths sos_shell reads as written; removing or moving a folder that holds
#   one counts. The state changes only through scripts/sos_stealth.py.
# - Deploys (D6): read per simple command by sos_stealth_cmds (tags, tag/force/
#   default-branch pushes, releases, workflow runs, PR merges without the merge
#   gate, package and image publishes, cluster and infra applies), plus the
#   regexes of the plugin option stealth_deny (comma or newline separated,
#   searched in the whole command; an invalid one is skipped).
# A paused run (a person is here) locks nothing. Unparseable input passes; a
# crash while the run is active blocks.

import json
import os
import re
import sys
from functools import cache
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sos_fs import cand_exists, cand_isdir, fitting_prefix, relative  # noqa: E402  # pyright: ignore[reportMissingImports]  # scripts dir is added to sys.path above
from sos_shell import write_targets  # noqa: E402  # pyright: ignore[reportMissingImports]
from sos_stealth import (
    active,
    branch_of,
    default_branches,
    git,
    load,
    protected_files,
    state_root,
)  # noqa: E402  # pyright: ignore[reportMissingImports]
from sos_stealth_cmds import argvs, problem  # noqa: E402  # pyright: ignore[reportMissingImports]
from sos_stealth_until import releases, same_on_remote  # noqa: E402  # pyright: ignore[reportMissingImports]

FILE_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})


def block(msg: str) -> None:
    print(
        f"[sos stealth] {msg} 스텔스 중에는 막혀 있어. 끝난 뒤 보고의 「사람이 할 일」에 적어.",
        file=sys.stderr,
    )
    sys.exit(2)


class Ctx:
    """Cached git facts the deploy reader asks about, per directory."""

    @cache  # noqa: B019  # one hook run, a handful of directories
    def branch(self, at: Path) -> str:
        return branch_of(at) or ""

    @cache  # noqa: B019
    def tags(self, at: Path) -> frozenset[str]:
        return frozenset((git(at, "tag", "--list") or "").split())

    @cache  # noqa: B019
    def defaults(self, at: Path) -> frozenset[str]:
        return frozenset(default_branches(at))


def ships(at: Path, state: dict[str, Any], rev: str) -> bool:
    """The commit is on the remote's default branch as last fetched, and every merged task is in it."""

    def holds(old: str, new: str) -> bool:
        return git(at, "merge-base", "--is-ancestor", old, new) is not None

    commits = [str(t.get("commit") or "") for t in state.get("tasks", [])]
    return (
        any(holds(rev, f"refs/remotes/origin/{b}") for b in default_branches(at))
        and all(commits)
        and all(holds(c, rev) for c in commits)
    )


def extra_problem(command: str) -> str | None:
    extra = os.environ.get("CLAUDE_PLUGIN_OPTION_STEALTH_DENY", "")
    for pat in (p.strip() for p in re.split(r"[,\n]", extra)):
        try:
            if pat and re.search(pat, command):
                return f"stealth_deny 패턴 {pat}"
        except re.error:
            print(
                f"[sos stealth] stealth_deny 의 잘못된 정규식을 건너뜀: {pat}",
                file=sys.stderr,
            )
    return None


class Finish:
    """The locked paths of every worktree of the run's repository."""

    def __init__(self, state: dict[str, Any], state_dir: Path) -> None:
        self.state, self.state_dir = state, state_dir
        self.roots: dict[Path, set[Path]] = {}

    def locked(self, path: Path) -> set[Path]:
        d = fitting_prefix(path)
        d = d if cand_isdir(d) else d.parent
        while not cand_exists(d) and d.parent != d:
            d = d.parent
        top, sr = git(d, "rev-parse", "--show-toplevel"), state_root(d)
        if not top or sr is None or sr.resolve() != self.state_dir:
            return set()
        root = Path(top).resolve()
        if root not in self.roots:
            self.roots[root] = protected_files(root, self.state)
        return self.roots[root]

    def hit(self, path: Path, ancestor: bool) -> bool:
        p = path.resolve()
        locked = self.locked(p)
        if (
            p in locked
            or p == self.state_dir
            or relative(p, self.state_dir) is not None
        ):
            return True
        return ancestor and (
            self.state_dir.is_relative_to(p) or any(f.is_relative_to(p) for f in locked)
        )


def check(
    event: dict[str, Any], cwd: Path, state_file: Path, state: dict[str, Any]
) -> None:
    root = Path(git(cwd, "rev-parse", "--show-toplevel") or cwd)
    finish = Finish(state, state_file.parent.parent.resolve())
    tool = str(event.get("tool_name") or "")
    inp = event.get("tool_input") or {}
    if tool in FILE_TOOLS:
        raw = str(inp.get("file_path") or inp.get("notebook_path") or "")
        if raw and finish.hit(cwd / raw, ancestor=False):
            block(
                f"{raw} 는 완료 조건이나 스텔스 상태라 바꿀 수 없어. 이상해 보이면 보고에만 적어."
            )
        return
    if tool != "Bash":
        return
    command = str(inp.get("command") or "")
    ctx = Ctx()
    released = releases(
        command,
        state,
        lambda rev: ships(cwd, state, rev),
        lambda tag: same_on_remote(cwd, tag, git),
    )
    for argv in [] if released else argvs(command):
        why = problem(argv, cwd, state, ctx)
        if why:
            block(f"배포성 명령({why})이야.")
    why = extra_problem(command)
    if why:
        block(f"배포성 명령({why})이야.")
    for t in write_targets(command, cwd, root):
        if not t.source and finish.hit(t.path, t.ancestor):
            block(
                f"{t.path} 는 완료 조건이나 스텔스 상태라 셸 명령으로 바꿀 수 없어. "
                "done.sh 동결은 `python3 <sos>/scripts/sos_stealth.py freeze` 로 해."
            )


def judge(event: dict[str, Any]) -> None:
    try:
        cwd = Path(str(event.get("cwd") or ".")).resolve()
    except (OSError, RuntimeError, ValueError):
        cwd = Path(".").resolve()
    found = load(cwd)
    if found is None or not active(found[1]):
        return
    try:
        check(event, cwd, *found)
    except Exception as e:  # noqa: BLE001  # stealth is active: a crash must not open the lock
        block(f"잠금 훅이 이 입력을 판정하다 멈췄어({type(e).__name__}: {e}).")


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except (ValueError, OSError):
        sys.exit(0)
    if isinstance(event, dict):
        judge(event)
    sys.exit(0)


if __name__ == "__main__":
    main()
