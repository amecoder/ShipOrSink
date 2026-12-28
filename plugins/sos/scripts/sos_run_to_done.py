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
# a line of the frontmatter that starts at the margin: a plain key, a list item or a comment. Anything else (a flow
# mapping's brace, a quoted key, `status :`) could say another status than a line reader sees, so it approves nothing.
PLAIN = re.compile(r"[^\W\d][\w-]*:(\s|$)|- |#")
OPENING = re.compile(
    r"^\s*(- +)*([^\W\d][\w-]*:(\s+|$))?"
)  # what stands before a line's value
COMMENT = re.compile(r"\s#.*$")
STATUS = re.compile(r"^status:\s*(.*?)\s*$")
APPROVED = frozenset({"approved", '"approved"', "'approved'"})
SECONDS = 20
REASONS = {
    "feature-path": "준 폴더가 이 저장소의 docs/features/<이름> 이 아니다",
    "feature-docs": "기능 폴더에 SPEC.md 나 MEASURE.md 가 없다",
    "feature-approval": "SPEC.md 와 MEASURE.md 머리에 모두 status: approved 가 있어야 한다",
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


def closes(line: str) -> bool:
    """A bracket or quote that opens the line's value closes on that line: what follows is not its content."""
    value = COMMENT.sub("", OPENING.sub("", line)).strip()
    if value[:1] in ("{", "["):
        return all(value.count(a) == value.count(b) for a, b in ("{}", "[]"))
    return value[:1] not in ("'", '"') or (len(value) > 1 and value[-1] == value[0])


def approved(doc: Path) -> bool:
    """The frontmatter says `status: approved`, and nothing else about the status."""
    lines = doc.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    end = next((i for i, x in enumerate(lines[1:], 1) if x.strip() == "---"), 0)
    filled = [x for x in lines[1:end] if x.strip()]
    head = [x for x in filled if not x[0].isspace()]
    if not all(map(PLAIN.match, head)) or not all(map(closes, filled)):
        return False
    said = [m.group(1) for m in map(STATUS.match, head) if m]
    return bool(said) and all(value in APPROVED for value in said)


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
