#!/usr/bin/env python3
from __future__ import annotations

# PreToolUse hook: keep locked tests read-only during sos:build / sos:done.
#
# Lock file: <git dir>/sos/test-lock (one pattern per line, `dir/` or glob).
# Every path a tool may change is judged by the repository it lies in, so a
# shell outside the repo or a path into another repo is checked too.
# - No lock in that repo -> the path passes.
# - Locked test file edits (Edit/Write/MultiEdit/NotebookEdit or a Bash
#   command that writes it) -> exit 2, unless docs/TEST-LEDGER.md has a
#   human-approved row for that file whose `commit` cell is still empty.
#   Once `commit` is filled the approval is used and the file locks again.
# - Removing, moving or extracting into a directory that holds locked tests
#   (or the ledger, or the repo root) -> exit 2.
# - A command that changes files the reader cannot name (patch from stdin,
#   an unreadable patch file, an unknown extract directory) -> exit 2.
# - docs/COMMENT-LEDGER.md (comment-check.py exceptions), with or without a
#   lock: an Edit/Write that adds an approved row, or any shell write to it,
#   -> exit 2. While the ledger exists, removing, moving or extracting into a
#   folder above it, and writes the reader cannot name, are refused too.
#   A pending row (approval columns empty) may be added.
# - Any agent edit that adds an approved row to the ledger -> exit 2.
#   Approval columns are filled by a human outside the agent. The one
#   exception: filling only the empty `commit` cell of an approved row with
#   a commit hash.
# Unparseable input passes (nothing to judge).

import fnmatch
import json
import re
import sys
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sos_ledger import (  # noqa: E402  # pyright: ignore[reportMissingImports]
    COMMENT_HEADERS,
    COMMENT_LEDGER_REL,
    EMPTY_CELLS,
    LEDGER_REL,
    LedgerRow,
    approved_row_keys,
    approved_rows,
    git,
    lock_patterns,
    matches,
    open_approved_files,
    repo_paths,
)
from sos_fs import cand_exists, cand_isdir, fitting_prefix, relative, state_isfile  # noqa: E402  # pyright: ignore[reportMissingImports]  # scripts dir is added to sys.path above
from sos_shell import write_targets  # noqa: E402  # pyright: ignore[reportMissingImports]
from sos_shell_cmds import Target  # noqa: E402  # pyright: ignore[reportMissingImports]

FILE_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
COMMIT_HASH_RE = re.compile(r"^[0-9a-f]{7,40}$")
GLOB_CHARS = frozenset("*?[")


def block(msg: str) -> None:
    print(f"[sos test-lock] {msg}", file=sys.stderr)
    sys.exit(2)


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


@dataclass(frozen=True)
class Repo:
    """A locked repository: its root, lock patterns and open approvals."""

    root: Path
    patterns: tuple[str, ...]

    @property
    def ledger(self) -> Path:
        return self.root / LEDGER_REL

    @cached_property
    def allowed(self) -> frozenset[str]:
        return open_approved_files(read_text(self.ledger))

    @cached_property
    def pattern_dirs(self) -> frozenset[str]:
        """Directory part of each pattern: `tests/` and `sub/t/*.js` -> tests, sub/t."""
        out: set[str] = set()
        for p in self.patterns:
            cut = min((p.index(c) for c in GLOB_CHARS if c in p), default=len(p))
            head = p[:cut].rsplit("/", 1)[0] if "/" in p[:cut] else ""
            if head:
                out.add(head)
        return frozenset(out)

    def rel(self, path: Path) -> str | None:
        """Repo-relative POSIX path ("." for the root), or None when outside."""
        r = relative(path, self.root)
        return None if r is None else r.as_posix()

    def locked(self, rel: str) -> bool:
        """True when `rel` is a locked file or a locked directory itself."""
        if rel in self.allowed:
            return False
        return (
            matches(rel, self.patterns)
            or matches(rel + "/", self.patterns)
            or rel in self.pattern_dirs
        )

    def locked_file(self, rel: str) -> bool:
        """True when `rel` is a locked file (the 0.4.2 match, no directory names)."""
        return matches(rel, self.patterns) and rel not in self.allowed

    def holds_locked(self, rel: str, pattern: str = "") -> str | None:
        """Why removing directory `rel` would touch locked state, or None.

        With `pattern` (a glob too large to expand) only paths it matches count.
        """

        def hit(r: str) -> bool:
            return not pattern or fnmatch.fnmatch(str(self.root / r), pattern)

        if rel == "." and not pattern:
            return "저장소 맨 위"
        prefix = "" if rel == "." else rel + "/"
        if LEDGER_REL.startswith(prefix) and hit(LEDGER_REL):
            return LEDGER_REL
        for d in self.pattern_dirs:
            if (d + "/").startswith(prefix) and hit(d):
                return d
        files = git(self.root, "ls-files", "-co", "--exclude-standard", "--", rel)
        for f in (files or "").splitlines():
            if matches(f, self.patterns) and f not in self.allowed and hit(f):
                return f
        return None


class Repos:
    """Finds the locked repository of a path, caching by directory."""

    def __init__(self) -> None:
        self._tops: dict[Path, Path | None] = {}
        self._repos: dict[Path, Repo | None] = {}

    def _top(self, d: Path) -> Path | None:
        if d not in self._tops:
            if cand_exists(d / ".git"):
                self._tops[d] = d
            else:
                self._tops[d] = None if d.parent == d else self._top(d.parent)
        return self._tops[d]

    def root_of(self, path: Path) -> Path | None:
        """The work tree root that `path` lies in, locked or not."""
        d = fitting_prefix(path)
        while not cand_isdir(d) and d.parent != d:
            d = d.parent
        top = self._top(d)
        return top.resolve() if top else None

    def of(self, path: Path) -> Repo | None:
        """The locked repo that `path` lies in, or None (no repo or no lock)."""
        d = fitting_prefix(path)
        while not cand_isdir(d) and d.parent != d:
            d = d.parent
        top = self._top(d)
        if top is None:
            return None
        if top not in self._repos:
            found = repo_paths(top)
            patterns = lock_patterns(found[1]) if found else None
            self._repos[top] = (
                Repo(found[0].resolve(), patterns) if found and patterns else None
            )
        return self._repos[top]


def new_content(tool: str, inp: dict[str, Any], current: str) -> str:
    """Content of the file after the tool runs."""
    if tool == "Write":
        return str(inp.get("content", ""))
    edits = inp.get("edits") if tool == "MultiEdit" else [inp]
    text = current
    for e in edits or []:
        old, new = str(e.get("old_string", "")), str(e.get("new_string", ""))
        if e.get("replace_all"):
            text = text.replace(old, new)
        else:
            text = text.replace(old, new, 1)
    return text


def is_commit_fill(old: LedgerRow, new: LedgerRow) -> bool:
    """True when `new` differs from `old` only by filling `commit` with a hash."""
    if [k for k, _ in old.cells] != [k for k, _ in new.cells]:
        return False
    for (key, before), (_, after) in zip(old.cells, new.cells):
        if key == "commit":
            if before not in EMPTY_CELLS or not COMMIT_HASH_RE.match(after):
                return False
        elif before != after:
            return False
    return True


def check_ledger_edit(tool: str, inp: dict[str, Any], ledger: Path) -> None:
    current = read_text(ledger)
    after = new_content(tool, inp, current)
    added = approved_row_keys(after) - approved_row_keys(current)
    if not added:
        return
    before_rows = approved_rows(current)
    new_rows = [
        r for r in approved_rows(after) if tuple(v for _, v in r.cells) in added
    ]
    if not all(any(is_commit_fill(o, n) for o in before_rows) for n in new_rows):
        block(
            "TEST-LEDGER.md 의 approved_by·approved_at 칸은 사람이 채운다. "
            "승인 칸을 비운 채로 줄을 추가하고 사람에게 승인을 요청해. "
            "승인된 줄에 에이전트가 고칠 수 있는 것은 빈 commit 칸에 커밋 해시를 적는 것뿐이야."
        )


def is_comment_ledger(path: Path, repos: Repos) -> bool:
    top = repos.root_of(path)
    return top is not None and path == top / COMMENT_LEDGER_REL


def comment_ledger_below(t: Target, repos: Repos) -> Path | None:
    """The existing COMMENT-LEDGER that a folder-wide or unnamed write at `t` could change."""
    if not (t.ancestor or t.unknown):
        return None
    top = repos.root_of(t.path)
    if top is None:
        return None
    ledger = top / COMMENT_LEDGER_REL
    if not state_isfile(ledger) or not ledger.is_relative_to(t.path):
        return None
    if t.glob and not fnmatch.fnmatch(str(ledger), t.glob):
        return None
    return ledger


def check_comment_ledger_edit(
    tool: str, inp: dict[str, Any], cwd: Path, repos: Repos
) -> None:
    raw = str(inp.get("file_path") or inp.get("notebook_path") or "").split("\0", 1)[0]
    if not raw:
        return
    path = (Path(raw) if Path(raw).is_absolute() else cwd / raw).resolve()
    if not is_comment_ledger(path, repos):
        return
    current = read_text(path)
    after = new_content(tool, inp, current)
    if approved_row_keys(after, COMMENT_HEADERS) - approved_row_keys(
        current, COMMENT_HEADERS
    ):
        block(
            "COMMENT-LEDGER.md 의 approved_by·approved_at 칸은 사람이 채운다. "
            "승인 칸을 비운 채로 줄을 추가하고 사람에게 승인을 요청해."
        )


def where(repo: Repo, rel: str, home: Repo | None) -> str:
    """`rel`, prefixed with the repo root when it is not the shell's repo."""
    return rel if home is not None and repo.root == home.root else f"{repo.root}/{rel}"


def check_file_tool(tool: str, inp: dict[str, Any], cwd: Path, repos: Repos) -> None:
    raw = str(inp.get("file_path") or inp.get("notebook_path") or "").split("\0", 1)[0]
    if not raw:
        return
    path = Path(raw) if Path(raw).is_absolute() else cwd / raw
    path = path.resolve()
    repo = repos.of(path)
    rel = repo.rel(path) if repo else None
    if repo is None or rel is None:
        return
    if rel == LEDGER_REL:
        check_ledger_edit(tool, inp, repo.ledger)
    elif matches(rel, repo.patterns) and rel not in repo.allowed:
        block(
            f"{where(repo, rel, repos.of(cwd))} 는 잠긴 테스트야. 스펙이 바뀌어 고쳐야 하면 sos:regress 로 "
            "TEST-LEDGER.md 에 줄을 추가하고 사람 승인을 받아. 테스트가 틀렸다고 보이면 멈추고 물어봐."
        )


def check_shell_target(t: Target, repos: Repos, home: Repo | None) -> None:
    def deny(msg: str) -> None:
        block(f"{msg} {t.hint}" if t.hint else msg)

    if t.source:
        return  # a file the command only reads (sos_shell flags it when also written)
    if is_comment_ledger(t.path, repos):
        deny(
            "COMMENT-LEDGER.md 는 셸 명령으로 고치지 않는다. Edit 도구로 승인 칸을 비운 채 줄을 추가해."
        )
    covered = comment_ledger_below(t, repos)
    if covered:
        deny(
            f"{t.path} 를 통째로 바꾸거나 바꿀 파일을 알 수 없는 명령은 {covered} 까지 바꿀 수 있어. "
            "승인 칸은 사람이 채우니, 그 파일을 비켜 가는 명령으로 바꿔."
        )
    if t.ancestor and home is not None and home.root.is_relative_to(t.path):
        if t.path != home.root:
            deny(f"{t.path} 는 잠긴 테스트가 있는 저장소를 품고 있어 지울 수 없어.")
    repo = repos.of(t.path)
    rel = repo.rel(t.path) if repo else None
    if repo is None or rel is None:
        return
    shown = where(repo, rel, home)
    if t.unknown:
        deny(
            f"이 명령이 {shown} 아래에서 바꿀 파일을 알 수 없어. 테스트가 잠겨 있으니 "
            "패치는 파일로 저장해 `patch -i <파일>` 처럼 넘기고, 푸는 폴더는 글자로 적어."
        )
    if rel == LEDGER_REL:
        deny(
            "TEST-LEDGER.md 는 셸 명령으로 고치지 않는다. Edit 도구로 승인 칸을 비운 채 줄을 추가해."
        )
    if repo.locked(rel) if not t.file_only else repo.locked_file(rel):
        deny(f"{shown} 는 잠긴 테스트라 셸 명령으로 바꿀 수 없어.")
    reason = repo.holds_locked(rel, t.glob) if t.ancestor else None
    if reason:
        deny(
            f"{shown} 를 통째로 지우거나 옮기거나 그 안에 풀면 {reason} 까지 바뀌어. 잠긴 동안은 안 돼."
        )


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except (ValueError, OSError):
        sys.exit(0)
    try:
        judge(event)
    except Exception as e:  # noqa: BLE001  # a crash exits 1, which does not block
        block(
            f"잠금 훅이 이 입력을 판정하다 멈췄어({type(e).__name__}: {e}). 테스트 잠금 중이라 막았어."
        )
    sys.exit(0)


def judge(event: dict[str, Any]) -> None:
    tool = event.get("tool_name", "")
    inp = event.get("tool_input") or {}
    cwd = Path(event.get("cwd") or ".").resolve()
    repos = Repos()
    if tool in FILE_TOOLS:
        check_comment_ledger_edit(tool, inp, cwd, repos)
        check_file_tool(tool, inp, cwd, repos)
    elif tool == "Bash":
        found = repo_paths(cwd)
        floor = found[0].resolve() if found else cwd
        home = repos.of(cwd)
        for t in write_targets(str(inp.get("command", "")), cwd, floor):
            check_shell_target(t, repos, home)


if __name__ == "__main__":
    main()
