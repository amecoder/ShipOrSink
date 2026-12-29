from __future__ import annotations

# Merge gate of a stealth run (D6): `sos_stealth.py merge-ok --pr N`.
#
# Passes only when, for one pinned local HEAD:
# - the worktree is clean (what was checked is what the PR holds),
# - done.sh equals done.sh.approved (and done.sh.frozen when it exists),
# - done.sh passes for this task (SOS_STEALTH_DONE_TIMEOUT seconds, default 540):
#   the ACs of merged tasks and of the current task PASS, later tasks' FAIL
#   aside (sos_stealth_scope); a state without task ACs needs exit 0,
# - `gh pr checks N` passes (--wait: wait for them), or the PR has no checks
#   while the repository has no active workflow: recorded as merge_no_ci, and
#   the hook lets such a merge through only with option stealth_wait_ci,
# - the PR head is that HEAD,
# - the saved review has no [필수] finding and ends its count with a
#   「[필수] 0건」 line (a review without the count line is no review),
# - the comment check and the overlap check, run here by the gate itself on
#   that HEAD against the default base, leave a PASS (or N/A) result for that
#   HEAD and base (sos_results): a result file written by hand is overwritten,
# - the screen evidence (sos_evidence.py gate): N/A when no screen changed,
#   else a PASS result whose files are intact and whose PR region matches; it
#   compares and never takes the evidence again (done.sh runs the tests),
# - the backend evidence (sos_effects.py gate): N/A when no backend file
#   changed, else a PASS result (or 「건너뜀: effects.sh 없음」 when HEAD has no
#   recorder) whose section in the PR body matches; it never records again,
# - the feature's MEASURE.md passes `measure-check.py result`: the re-measured
#   value and a 판정 line are written (measure_problems; start checks design
#   and that the 「완료 기준요건」 table is readable),
# - `measure-check.py criteria --run` passes: every check command of the
#   criteria table, run here on that HEAD, meets its 통과 기준; rows of later
#   tasks (their ACs not yet required) are left out (criteria_gate_problems).
# Reviews live outside the worktree, in <common git dir>/sos/stealth-reviews/
# (`sos_stealth.py review-path --pr N`), so saving one changes no commit. The
# file name carries the reviewed HEAD: after a new push the old review no longer
# counts. Anything the gate cannot read (git failing, done.sh hanging) refuses.

import contextlib
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from sos_results import (  # pyright: ignore[reportMissingImports]  # a sibling in scripts/
    default_base,
    result_path,
    result_problem,
    review_path,
    sos_root,
)
from sos_stealth_scope import copies_match, done_acs, judge  # pyright: ignore[reportMissingImports]
from sos_tree import own_changes  # pyright: ignore[reportMissingImports]

HERE = Path(__file__).resolve().parent
GATE_CHECKS = ("comment-check", "lint-rules", "stale-branch", "evidence", "effects")
# checks that read the PR body and judge by their own exit code: (script, what the reason names)
PR_GATES = {
    "evidence": ("sos_evidence.py", "증거"),
    "effects": ("sos_effects.py", "백엔드 증거"),
}
CHECK_TIMEOUT = 60  # each; they read git history (lint-rules: an exported tree) and finish in seconds

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
FINDING_RE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+|#+\s+)?\[필수\]")
COUNT_RE = re.compile(
    r"^\s*(?:[-*+]\s+|#+\s+)?(?:총\s*)?\[필수\]\s*(?:개수|건수|합계|count)?\s*[:：]?\s*(\d+)\s*(?:건|개)?\s*\.?\s*$",
    re.IGNORECASE,
)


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


MEASURE_WHAT = {
    "design": "측정 설계",
    "result": "측정 결과",
    "criteria": "완료 기준요건",
}


def measure_problems(fd: Path, mode: str) -> list[str]:
    """Why `measure-check.py <mode>` refuses the feature's MEASURE.md (design and criteria at start, result at merge)."""
    measure = fd / "MEASURE.md"
    try:
        proc = subprocess.run(
            [sys.executable, str(HERE / "measure-check.py"), mode, str(measure)],
            capture_output=True,
            text=True,
            timeout=CHECK_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as e:
        return [f"measure-check.py {mode} 를 돌리지 못했어({type(e).__name__})."]
    if proc.returncode == 0:
        return []
    why = [
        x for x in proc.stderr.splitlines() if x.strip() and not x.startswith("[sos")
    ]
    return [
        f"MEASURE.md {MEASURE_WHAT[mode]} 검사(measure-check.py {mode}) 실패: "
        + ("; ".join(why) or f"exit {proc.returncode}")
    ]


def criteria_gate_problems(
    root: Path, fd: Path, required: set[str] | None, spent: float, clean: bool
) -> tuple[list[str], float]:
    """(why `measure-check.py criteria --run` does not pass, seconds spent so far including it).

    Runs only on a clean tree and on the committed MEASURE.md (`git show HEAD:<path>`): a command added
    without a commit must never run here."""
    if not clean:
        return [
            "완료 기준요건 명령은 돌리지 않았어 — 작업 트리가 깨끗할 때 커밋한 MEASURE.md 로만 돌린다."
        ], spent
    started = time.monotonic()
    rel = (fd / "MEASURE.md").resolve().relative_to(root.resolve()).as_posix()
    rc, text = run(["git", "show", f"HEAD:{rel}"], root, 30, merge_err=False, tail=None)
    if rc != 0:
        return [
            f"커밋한 MEASURE.md({rel})를 읽지 못해 완료 기준요건을 돌리지 않았어."
        ], spent
    with tempfile.TemporaryDirectory(prefix="sos-criteria-") as tmp:
        doc = Path(tmp) / "MEASURE.md"
        doc.write_text(text, encoding="utf-8")
        budget = max(30, int(BASH_BUDGET - spent))
        argv = [
            sys.executable,
            str(HERE / "measure-check.py"),
            "criteria",
            str(doc),
            "--run",
            "--root",
            str(root),
            "--total",
            str(budget),
        ]
        argv += ["--acs", ",".join(sorted(required))] if required else []
        rc, out = run(argv, root, budget + 30, tail=None)
    spent += time.monotonic() - started
    return ([] if rc == 0 else [criteria_why(rc, out)]), spent


def criteria_why(rc: int, out: str) -> str:
    lines = out.splitlines()
    failed = [
        ln.split("|")[1].strip()
        for ln in lines
        if ln.startswith("| K") and "| FAIL" in ln
    ]
    total = next((ln for ln in reversed(lines) if ln.startswith("CRITERIA ")), "")
    why = (
        f"{total}, 실패한 줄: {', '.join(failed)}"
        if total
        else (lines[-1:] or [f"exit {rc}"])[0]
    )
    return f"MEASURE.md 완료 기준요건 검사(measure-check.py criteria --run) 실패: {why}"


def tree_problems(root: Path) -> list[str]:
    changes = own_changes(root)
    if changes is None:
        return ["`git status` 를 읽지 못했어."]
    if changes:
        return ["작업 트리에 커밋하지 않은 변경이 있어. 커밋·푸시한 것만 검사한다."]
    return []


def done_problems(
    root: Path, fd: Path, required: set[str] | None, spent: float
) -> tuple[list[str], float]:
    """(why done.sh does not pass for this task, seconds spent so far including it)."""
    done = fd / "done.sh"
    if not copies_match(fd):
        return ["done.sh 가 승인·동결 사본과 달라. 실행하지 않았어."], spent
    started = time.monotonic()
    rc, out = run(["bash", str(done)], root, done_limit(spent), tail=None)
    spent += time.monotonic() - started
    checks = done_acs(done.read_text(encoding="utf-8", errors="replace"))[0]
    code, why_done, _ = judge(rc, out, required, checks)
    return ([" ".join(why_done) + f" 끝부분:\n{out[-800:]}"] if code else []), spent


def check_problems(
    root: Path, head: str, git: Any, pr: int | None = None
) -> tuple[list[str], float]:
    """(why the comment, lint-rule, overlap, evidence and effects checks do not pass at `head`, seconds spent).

    The gate runs each check itself so its result is for this HEAD and the
    default base, then reads the results they recorded. The evidence and
    effects checks read PR `pr` and judge by their own exit code: their PASS
    comes from the run before the PR, so that result is not removed first."""
    started = time.monotonic()
    base_ref = default_base(root)
    base = (
        git(root, "rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}")
        if base_ref
        else None
    )
    store = sos_root(root)
    if not head or not base or store is None:
        return [
            "기준 브랜치를 찾지 못해 주석·린트 규칙·겹침 검사를 돌리지 못했어."
        ], 0.0
    runs = {
        "comment-check": [
            sys.executable,
            str(HERE / "comment-check.py"),
            base,
            "--head",
            head,
        ],
        "lint-rules": [
            sys.executable,
            str(HERE / "lint-rules-check.py"),
            base,
            "--head",
            head,
        ],
        "stale-branch": [
            "bash",
            str(HERE / "stale-branch.sh"),
            "--repo",
            str(root),
            "--base",
            base,
        ],
    }
    problems: list[str] = []
    for check in GATE_CHECKS:
        if check in PR_GATES:
            problems += pr_gate_problems(check, root, head, base, pr)
            continue
        # an earlier result must not stand in for this run when this run breaks
        result_path(store, check, head, base).unlink(missing_ok=True)
        rc, out = run(runs[check], root, CHECK_TIMEOUT)
        if rc not in (0, 1):
            tail = out.strip().splitlines()[-1:] or [""]
            problems.append(
                f"{check} 가 끝나지 않았거나 실행 오류야(exit {rc}: {tail[0]})."
            )
            continue
        why = result_problem(store, check, head, base)
        if why:
            problems.append(why)
    return problems, time.monotonic() - started


def pr_gate_problems(
    check: str, root: Path, head: str, base: str, pr: int | None
) -> list[str]:
    script, what = PR_GATES[check]
    argv = [
        sys.executable,
        str(HERE / script),
        "--cwd",
        str(root),
        "gate",
        base,
        "--head",
        head,
    ]
    # without a PR number the gate still passes a change its check does not read
    rc, out = run(
        [*argv, *(["--pr", str(pr)] if pr is not None else [])], root, CHECK_TIMEOUT
    )
    if rc == 0:
        return []
    lines = [ln for ln in out.strip().splitlines() if ln.strip()]
    if rc == 1:
        return lines or [f"{check}: {what} 관문이 이유 없이 막았어."]
    return [
        f"{check} 가 끝나지 않았거나 실행 오류야(exit {rc}: {(lines or [''])[-1]})."
    ]


def done_timeout() -> int:
    try:
        return max(30, int(os.environ.get("SOS_STEALTH_DONE_TIMEOUT", "540")))
    except ValueError:
        return 540


# The model runs merge-ok in the foreground under the Bash tool's 600 s cap.
BASH_BUDGET = 570


def done_limit(spent: float) -> int:
    """Seconds done.sh may take: done_timeout(), cut to what the checks before it left of the budget."""
    return max(30, min(done_timeout(), int(BASH_BUDGET - spent)))


def ci_timeout(spent: float) -> int:
    """Seconds to wait for CI: SOS_STEALTH_CI_TIMEOUT when set, else 420 s cut to
    what is left of the Bash budget after done.sh (spent seconds); at least 30."""
    raw = os.environ.get("SOS_STEALTH_CI_TIMEOUT", "")
    try:
        if raw.strip():
            return max(30, int(raw))
    except ValueError:
        pass
    return max(30, min(420, int(BASH_BUDGET - spent)))


# null or a missing field must fail, not read as 0 checks (`null | length` is 0).
ROLLUP_JQ = (
    'if (.statusCheckRollup | type) == "array" '
    'then (.statusCheckRollup | length) else error("no check list") end'
)
ACTIVE_WF_JQ = '[.workflows[] | select(.state == "active")] | length'


def gh_count(argv: list[str], root: Path) -> int | None:
    """A count printed by a gh --jq query; None when gh fails or prints no number."""
    rc, out = run(argv, root, 60, merge_err=False)
    text = out.strip()
    return int(text) if rc == 0 and text.isdigit() else None


def ci_problem(
    root: Path, pr: int, wait: bool, spent: float = 0.0
) -> tuple[str | None, bool]:
    """(why the PR's CI does not allow the merge or None, the PR has no checks).

    No checks counts only when the repository has no active GitHub Actions
    workflow: right after a push the checks may not be attached yet. Only Actions
    is asked, so a repo whose CI is an outside app (commit statuses) can read as
    no CI right after a push; the option stays off by default for that reason.
    Whether a PR without checks may merge is the hook's call (option
    stealth_wait_ci), not this script's: the option reaches hooks only, and an
    env var given here could be forged.
    """
    view = ["gh", "pr", "view", str(pr), "--json", "statusCheckRollup", "--jq"]
    count = gh_count([*view, ROLLUP_JQ], root)
    if count is None:
        return f"PR {pr} 의 검사 목록을 읽지 못했어.", False
    if count == 0:
        wf = ["gh", "api", "repos/{owner}/{repo}/actions/workflows?per_page=100"]
        active = gh_count([*wf, "--jq", ACTIVE_WF_JQ], root)
        if active is None:
            return "저장소의 워크플로 목록을 읽지 못했어.", False
        if active:
            return (
                f"PR {pr} 에 아직 검사가 없는데 켜진 워크플로가 {active}개야. "
                "CI 가 붙기 전일 수 있으니 잠시 뒤 다시 돌려.",
                False,
            )
        return None, True
    limit = ci_timeout(spent) if wait else 120
    argv = ["gh", "pr", "checks", str(pr)]
    if wait:
        argv += ["--watch", "--interval", "30"]
    rc, out = run(argv, root, limit)
    if wait and rc == -1 and out.endswith("끝나지 않았어"):
        return (
            f"PR {pr} 의 CI 가 {limit}초 안에 끝나지 않았어. 같은 턴에서 다시 돌려.",
            False,
        )
    if rc != 0:
        tail = out.strip().splitlines()[-1:] or [""]
        return (
            f"PR {pr} 의 CI 가 모두 통과하지 않았어(`{' '.join(argv[:4])}` "
            f"exit {rc}: {tail[0]}).",
            False,
        )
    return None, False


def run(
    argv: list[str],
    cwd: Path,
    limit: int,
    merge_err: bool = True,
    tail: int | None = 800,
) -> tuple[int, str]:
    """(exit code, output: its last `tail` chars, all of it with None);
    on timeout the whole process group is killed."""
    try:
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT if merge_err else subprocess.DEVNULL,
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
    text = out.decode("utf-8", "replace")
    return proc.returncode, text if tail is None else text[-tail:]


def gate(
    root: Path,
    fd: Path,
    pr: int,
    state_root: Path,
    git: Any,
    wait: bool = False,
    required: set[str] | None = None,
) -> tuple[str, list[str], bool]:
    """(the PR head that passed, problems, the PR has no checks).

    The head is "" when anything failed. With wait the CI step runs last and
    only when everything else passed, then the PR head is read again.
    """
    head = git(root, "rev-parse", "HEAD") or ""
    problems = tree_problems(root)
    clean = not problems
    found, spent = check_problems(root, head, git, pr)
    problems += found + measure_problems(fd, "result")
    found, spent = done_problems(root, fd, required, spent)
    problems += found
    # done.sh may have changed the tree: look again right before the criteria commands run
    clean = clean and not tree_problems(root)
    found, spent = criteria_gate_problems(root, fd, required, spent, clean)
    problems += found
    no_ci = False
    if not wait:
        why, no_ci = ci_problem(root, pr, False)
        if why:
            problems.append(why)
    why = (
        review_problem(review_path(state_root, pr, head))
        if head
        else "HEAD 를 읽지 못했어."
    )
    if why:
        problems.append(why)
    problems += head_problems(root, pr, head, git)
    if wait:
        if problems:
            problems.append("다른 관문이 막혀서 CI 는 기다리지 않았어.")
        else:
            why, no_ci = ci_problem(root, pr, True, spent)
            problems += [why] if why else head_problems(root, pr, head, git)
    return ("" if problems else head), problems, no_ci


def head_problems(root: Path, pr: int, head: str, git: Any) -> list[str]:
    rc, out = run(
        ["gh", "pr", "view", str(pr), "--json", "headRefOid", "--jq", ".headRefOid"],
        root,
        60,
        merge_err=False,
    )
    pr_head = out.strip() if rc == 0 else ""
    if not head or pr_head != head or git(root, "rev-parse", "HEAD") != head:
        return [
            f"PR {pr} 머리({pr_head or '?'})가 검사한 로컬 HEAD({head[:12] or '?'})와 달라."
        ]
    return []
