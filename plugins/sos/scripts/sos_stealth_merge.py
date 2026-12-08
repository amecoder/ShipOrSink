from __future__ import annotations

# Merge gate of a stealth run (D6): `sos_stealth.py merge-ok --pr N`.
#
# Passes only when, for one pinned local HEAD:
# - the worktree is clean (what was checked is what the PR holds),
# - done.sh equals done.sh.approved (and done.sh.frozen when it exists),
# - done.sh exits 0 (SOS_STEALTH_DONE_TIMEOUT seconds, default 540),
# - `gh pr checks N` passes and the PR head is that HEAD,
# - the saved review has no [필수] finding and ends its count with a
#   「[필수] 0건」 line (a review without the count line is no review).
# Reviews live outside the worktree, in <common git dir>/sos/stealth-reviews/
# (`sos_stealth.py review-path --pr N`), so saving one changes no commit. The
# file name carries the reviewed HEAD: after a new push the old review no longer
# counts. Anything the gate cannot read (git failing, done.sh hanging) refuses.

import contextlib
import filecmp
import os
import re
import signal
import subprocess
from pathlib import Path
from typing import Any

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
FINDING_RE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+|#+\s+)?\[필수\]")
COUNT_RE = re.compile(
    r"^\s*(?:[-*+]\s+|#+\s+)?(?:총\s*)?\[필수\]\s*(?:개수|건수|합계|count)?\s*[:：]?\s*(\d+)\s*(?:건|개)?\s*\.?\s*$",
    re.IGNORECASE,
)


def review_path(state_root: Path, pr: int, head: str) -> Path:
    return state_root.parent / "stealth-reviews" / f"pr-{pr}-{head[:12]}.md"


def review_problem(review: Path) -> str | None:
    """Why the saved review does not allow the merge, or None."""
    if not review.is_file():
        return f"독립 리뷰 결과 {review} 가 없어."
    findings, count, fence = 0, None, ""
    for raw in review.read_text(encoding="utf-8", errors="replace").splitlines():
        f = FENCE_RE.match(raw)
        if fence:
            # Only a bare fence of the same char, at least as long, closes it.
            if f and f.group(1)[0] == fence[0] and len(f.group(1)) >= len(fence):
                if not f.group(2).strip():
                    fence = ""
            continue
        # A backtick run with a backtick after it is inline code, not a fence (CommonMark).
        if f and not (f.group(1)[0] == "`" and "`" in f.group(2)):
            fence = f.group(1)
            continue
        line = raw.replace("**", "")
        m = COUNT_RE.match(line)
        if m:
            count = int(m.group(1))
        elif FINDING_RE.match(line):
            findings += 1
    if count is None:
        return "리뷰 끝에 「[필수] N건」 줄이 없어(리뷰가 끝나지 않았거나 형식이 달라)."
    if findings or count:
        return f"리뷰에 [필수] {max(findings, count)}건이 남았어."
    return None


def done_timeout() -> int:
    try:
        return max(30, int(os.environ.get("SOS_STEALTH_DONE_TIMEOUT", "540")))
    except ValueError:
        return 540


def run(argv: list[str], cwd: Path, limit: int) -> tuple[int, str]:
    """(exit code, output tail); on timeout the whole process group is killed."""
    try:
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    except (OSError, subprocess.SubprocessError) as e:
        return -1, type(e).__name__
    try:
        out, _ = proc.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        # A child that left the group may hold the pipe open: stop waiting.
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.communicate(timeout=5)
        return -1, f"{limit}초 안에 끝나지 않았어"
    return proc.returncode, out.decode("utf-8", "replace")[-800:]


def gate(
    root: Path, fd: Path, pr: int, state_root: Path, git: Any
) -> tuple[str, list[str]]:
    """(the PR head that passed, problems); the head is "" when anything failed."""
    problems: list[str] = []
    head = git(root, "rev-parse", "HEAD") or ""
    status = git(root, "status", "--porcelain")
    if status is None:
        problems.append("`git status` 를 읽지 못했어.")
    elif status != "":
        problems.append(
            "작업 트리에 커밋하지 않은 변경이 있어. 커밋·푸시한 것만 검사한다."
        )
    done = fd / "done.sh"
    copies = [fd / "done.sh.approved"] + [
        p for p in [fd / "done.sh.frozen"] if p.exists()
    ]
    if not done.is_file() or not all(
        c.is_file() and filecmp.cmp(done, c, shallow=False) for c in copies
    ):
        problems.append("done.sh 가 승인·동결 사본과 달라. 실행하지 않았어.")
    else:
        rc, out = run(["bash", str(done)], root, done_timeout())
        if rc != 0:
            problems.append(f"done.sh 가 exit 0 이 아니야({rc}). 끝부분:\n{out}")
    rc, out = run(["gh", "pr", "checks", str(pr)], root, 120)
    if rc != 0:
        problems.append(
            f"PR {pr} 의 CI 가 모두 통과하지 않았어(`gh pr checks {pr}` exit {rc})."
        )
    why = (
        review_problem(review_path(state_root, pr, head))
        if head
        else "HEAD 를 읽지 못했어."
    )
    if why:
        problems.append(why)
    rc, out = run(
        ["gh", "pr", "view", str(pr), "--json", "headRefOid", "--jq", ".headRefOid"],
        root,
        60,
    )
    pr_head = out.strip() if rc == 0 else ""
    if not head or pr_head != head or git(root, "rev-parse", "HEAD") != head:
        problems.append(
            f"PR {pr} 머리({pr_head or '?'})가 검사한 로컬 HEAD({head[:12] or '?'})와 달라."
        )
    return ("" if problems else head), problems
