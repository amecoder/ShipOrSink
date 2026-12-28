#!/usr/bin/env python3
"""Whether a feature folder holds approved work (docs/features/2026-12-28_run-to-done). It only reads.

Approved: the folder is docs/features/<name> of this repository (any of its worktrees), its SPEC.md and MEASURE.md
both say `status: approved` in the frontmatter, `measure-check.py design` passes and the 「완료 기준요건」 table reads.
sos_continue.py asks before it lets run_to_done clear a conversation. refusal() gives the reason word, None to go on.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOCS = ("SPEC.md", "MEASURE.md")
# Read by position, not as YAML. A line at the margin sits inside another value only when a quote or a bracket opened
# above it, so the mark counts when no line above it starts a value with one (or with a YAML anchor, tag or alias).
KEY = re.compile(r"[^\W\d][\w-]*:(\s|$)|- |#")
OPENS = re.compile(r"\s*(- +)*([^\W\d][\w-]*:\s+)?[\"'{\[&!*?]")
MARK = re.compile(r"status:\s+(approved|\"approved\"|'approved')\s*")
STATUS = re.compile(r"[\"']?status[\"']?\s*:")
SECONDS = 20
REASONS = {
    "feature-path": "준 폴더가 이 저장소의 docs/features/<이름> 이 아니다",
    "feature-docs": "기능 폴더에 SPEC.md 나 MEASURE.md 가 없다",
    "feature-approval": "SPEC.md 와 MEASURE.md 머리에 모두 status: approved 가 있어야 한다(따옴표나 괄호로 시작하는 값보다 위에 쓴다)",
    "feature-design": "MEASURE.md 의 측정 설계가 모자라다(measure-check.py design)",
    "feature-criteria": "MEASURE.md 에 읽을 수 있는 「완료 기준요건」 표가 없다",
}


def git(folder: Path, what: str) -> Path | None:
    run = subprocess.run(
        ["git", "-C", str(folder), "rev-parse", "--path-format=absolute", what],
        capture_output=True,
        text=True,
        timeout=SECONDS,
        check=False,
    )
    return Path(run.stdout.rstrip("\n")).resolve() if run.returncode == 0 else None


def in_place(folder: Path) -> bool:
    """True for docs/features/<name> of the session's repository, whichever worktree holds it."""
    top = git(folder, "--show-toplevel")
    if top is None or folder.parent != top / "docs" / "features":
        return False
    # the session's project, not where its shell has moved to
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())
    return git(folder, "--git-common-dir") == git(project, "--git-common-dir")


def approved(doc: Path) -> bool:
    """The frontmatter says `status: approved` once, above any value that could run over several lines."""
    lines = doc.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    end = next((i for i, x in enumerate(lines[1:], 1) if x.strip() == "---"), 0)
    head = [x for x in lines[1:end] if x.strip()]
    at = next((i for i, x in enumerate(head) if STATUS.match(x)), None)
    if at is None or not MARK.fullmatch(head[at]):
        return False
    above = head[:at]
    if any(OPENS.match(x) for x in above):
        return False
    if not all(KEY.match(x) for x in above if not x[0].isspace()):
        return False
    below = head[at + 1 :]
    if below and below[0][0].isspace():
        return False  # an indented line right under the mark goes on with its value
    return not any(STATUS.match(x) for x in below)


def check(command: str, doc: Path) -> bool:
    run = subprocess.run(
        [sys.executable, str(HERE / "measure-check.py"), command, str(doc)],
        capture_output=True,
        timeout=SECONDS,
        check=False,
    )
    return run.returncode == 0


def refusal(given: str) -> str | None:
    """Why the folder is not approved work (a key of REASONS), or None when it is."""
    folder = Path(given).resolve()
    # as given too: resolving takes `missing/..` away
    if not Path(given).is_dir() or not in_place(folder):
        return "feature-path"
    docs = [folder / name for name in DOCS]
    # a linked document could be another feature's approval
    if any(doc.is_symlink() or not doc.is_file() for doc in docs):
        return "feature-docs"
    if not all(approved(doc) for doc in docs):
        return "feature-approval"
    measure = docs[1]
    if not check("design", measure):
        return "feature-design"
    # `design` lets a document without the table pass (older ones): `criteria` does not
    return None if check("criteria", measure) else "feature-criteria"
