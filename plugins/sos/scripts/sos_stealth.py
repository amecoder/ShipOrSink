#!/usr/bin/env python3
from __future__ import annotations

# Stealth ralph state: <common git dir>/sos/stealth/<percent-encoded branch>/state.json.
#
# The stealth run of sos:cycle keeps working without asking a person, from
# approved SPEC/TC/DESIGN to merged PRs. This module owns its state; hooks
# (stealth_loop.py, stealth_guard.py, restate_gate.py) read it and the model
# changes it only through this CLI (stealth_guard blocks direct writes).
#
#   (where the run ends is SPEC.md's `until:`, sos_stealth_until)
#   start  --feature-dir D --task ID:title:AC-01,AC-02 ... [--max-stops N] [--switch]
#                       start check + new state; every task names its ACs (sos_stealth_scope)
#                       and the feature's MEASURE.md passes `measure-check.py design` and `criteria`
#   status | path                                              print state JSON / its path
#   task ID [--status active|merged|draft|pr] [--pr N] [--note T] [--stage S] [--retried]
#   freeze                                                     done.sh -> done.sh.frozen, once
#                       (an equal frozen copy from an earlier task passes)
#   done-check          run done.sh, judge only merged + current task ACs (0 / 1 fail / 2 broken)
#   review-path --pr N  where to save the review of PR N at this HEAD (outside the worktree)
#   merge-ok --pr N [--wait]  the merge gate of sos_stealth_merge.py -> record the PR head;
#                       stealth_guard then allows only `gh pr merge N --match-head-commit <head>` (D6)
#   pause --reason R | finish
# Only the UserPromptSubmit hook (a person's 「이어서 진행」) resumes a paused run;
# there is no resume command, so the run cannot lift a person's pause itself.
# Every read-modify-write holds an flock on <state root>/.lock (`locked`).

import argparse
import contextlib
import fcntl
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from collections.abc import Generator
from typing import Any

import sos_stealth_until as ends  # pyright: ignore[reportMissingImports]  # a sibling in scripts/
from sos_option import option  # pyright: ignore[reportMissingImports]
from sos_run_to_done import approved  # pyright: ignore[reportMissingImports]
from sos_stealth_scope import (  # pyright: ignore[reportMissingImports]
    copies_match,
    done_acs,
    judge,
    parse_task_spec,
    required_acs,
    start_problems,
)

DOC_NAMES = ("SPEC.md", "TC.md", "DESIGN.md")
ON = frozenset({"true", "1", "yes", "on"})
DONE_TASK = frozenset({"merged", "draft", "pr"})
DEFAULT_MAX_STOPS = 300


def git(cwd: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", "-C", str(cwd), *args],
            capture_output=True,
            text=True,
            errors="replace",  # a non-UTF-8 file in `git diff` must not crash the hooks
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def branch_of(cwd: Path) -> str | None:
    b = git(cwd, "rev-parse", "--abbrev-ref", "HEAD")
    return None if b in (None, "HEAD") else b


def default_branches(cwd: Path) -> set[str]:
    out = {"main", "master"}
    head = git(cwd, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if head and "/" in head:
        out.add(head.split("/", 1)[1])
    return out


def state_root(cwd: Path) -> Path | None:
    """<common git dir>/sos/stealth: shared by every worktree of the repository."""
    gd = git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(gd) / "sos" / "stealth" if gd else None


def branch_state(root: Path, branch: str) -> Path:
    return root / branch.replace("%", "%25").replace("/", "%2F") / "state.json"


def state_path(cwd: Path) -> Path | None:
    """Where the state of the branch checked out at `cwd` lives (None outside git)."""
    root, b = state_root(cwd), branch_of(cwd)
    return branch_state(root, b) if root is not None and b else None


def read_state(p: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def load(cwd: Path) -> tuple[Path, dict[str, Any]] | None:
    """The running state of this branch, else a running one of another branch,
    else this branch's state (finished or paused-out).

    The fallback keeps the locks on when the run checks out another branch,
    including one whose earlier run has finished.
    """
    root = state_root(cwd)
    if root is None:
        return None
    b = branch_of(cwd)
    p = branch_state(root, b) if b else None
    own = read_state(p) if p is not None and p.is_file() else None
    if p is not None and own is not None and running(own):
        return p, own
    found: list[tuple[float, Path]] = []
    for q in root.glob("*/state.json") if root.is_dir() else []:
        with contextlib.suppress(OSError):
            found.append((q.stat().st_mtime, q))
    for _, q in sorted(found, reverse=True):
        other = read_state(q)
        if other is not None and running(other):
            return q, other
    return (p, own) if p is not None and own is not None else None


@contextlib.contextmanager
def locked(cwd: Path) -> Generator[None, None, None]:
    """Serialize read-modify-write of the states of this repository."""
    root = state_root(cwd)
    if root is None:
        yield
        return
    root.mkdir(parents=True, exist_ok=True)
    with open(root / ".lock", "w", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def save(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def running(state: dict[str, Any]) -> bool:
    return state.get("status") == "running"


def active(state: dict[str, Any]) -> bool:
    """Running and not paused: the run that may go on without a person."""
    return running(state) and not state.get("paused")


def protected_files(root: Path, state: dict[str, Any]) -> set[Path]:
    """The finish line stealth must not change (D4), as absolute paths.

    sos:build freezes done.sh at the RED commit inside the run: that goes
    through `sos_stealth.py freeze`, which copies only when no frozen copy exists.
    """
    fd = root / str(state.get("feature_dir") or "")
    names = ("SPEC.md", "TC.md", "done.sh", "done.sh.frozen", "done.sh.approved")
    return {(fd / n).resolve() for n in names} | {
        (root / "docs/TEST-LEDGER.md").resolve()
    }


def next_task(state: dict[str, Any]) -> str | None:
    for t in state.get("tasks", []):
        if t.get("status") not in DONE_TASK:
            return str(t["id"])
    return None


def approval_problems(root: Path, feature_dir: str, switch: bool) -> list[str]:
    fd = root / feature_dir
    out = []
    # with run_to_done on, the start asks nobody: the measure document needs its own approval too
    for name in (*DOC_NAMES, "MEASURE.md") if switch else DOC_NAMES:
        p = fd / name
        if not p.is_file():
            out.append(f"{feature_dir}/{name} 가 없어.")
            continue
        if not approved(p):
            out.append(
                f"{feature_dir}/{name} 머리에 `status: approved` 가 없어(사람 승인 기록). 여러 줄 값이나 따옴표가 있는 줄보다 위에 써."
            )
    if not (fd / "done.sh.approved").is_file():
        out.append(f"{feature_dir}/done.sh.approved 가 없어(DESIGN 승인 때 만든다).")
    return out


def doctor_missing() -> list[str]:
    doctor = Path(__file__).resolve().parent / "sos-doctor.py"
    try:
        raw = subprocess.run(
            [sys.executable, str(doctor), "--json"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        ).stdout
        return [str(x) for x in json.loads(raw).get("required_missing", [])]
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError) as e:
        return [f"sos-doctor 를 읽지 못함({type(e).__name__})"]


def parse_task(spec: str) -> dict[str, Any]:
    tid, title, acs, problem = parse_task_spec(spec)
    return {
        "problem": problem,
        "id": tid,
        "title": title,
        "acs": acs,
        "status": "pending",
        "stage": "",
        "retried": False,
        "pr": None,
        "note": "",
    }


def cmd_start(cwd: Path, a: argparse.Namespace) -> int:
    root_s = git(cwd, "rev-parse", "--show-toplevel")
    path = state_path(cwd)
    if not root_s or path is None:
        print("[sos stealth] git 저장소의 브랜치 안에서 시작해.", file=sys.stderr)
        return 1
    root = Path(root_s).resolve()
    fd = (root / a.feature_dir).resolve()
    if not fd.is_relative_to(root) or fd == root:
        print(
            f"[sos stealth] 기능 폴더는 저장소 안이어야 해: {a.feature_dir}",
            file=sys.stderr,
        )
        return 1
    a.feature_dir = fd.relative_to(root).as_posix()
    from sos_stealth_merge import measure_problems  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

    # the option reaches hooks for certain and this script only from the user's settings: the hook's command says it
    switch = a.switch or option("run_to_done", "false").strip().lower() in ON
    problems = approval_problems(root, a.feature_dir, switch)
    problems += measure_problems(root / a.feature_dir, "design")
    problems += measure_problems(root / a.feature_dir, "criteria")
    b = branch_of(cwd) or ""
    if b in default_branches(cwd):
        problems.append(f"기본 브랜치({b})야. 기능 브랜치에서 시작해.")
    problems += [f"필수 도구 없음: {t} (/sos:doctor)" for t in doctor_missing()]
    if not a.task:
        problems.append("작업이 하나도 없어(--task ID:제목:AC-01,AC-02).")
    tasks = [parse_task(t) for t in a.task]
    problems += [str(t.pop("problem")) for t in tasks if t.get("problem")]
    for t in tasks:
        t.pop("problem", None)
    ids = [t["id"] for t in tasks]
    if len(set(ids)) != len(ids):
        problems.append(f"작업 번호가 겹쳐: {ids}")
    approved = root / a.feature_dir / "done.sh.approved"
    if tasks and approved.is_file():
        problems += start_problems(
            tasks, approved.read_text(encoding="utf-8", errors="replace")
        )
    until, tag, why = ends.read(root / a.feature_dir / "SPEC.md", len(tasks))
    if until == "release" and ends.default_ref(cwd, git) is None:
        why.append(
            "릴리스까지 가려면 원격의 기본 브랜치 기록이 있어야 해. `git remote set-head origin -a` 를 돌리고 다시 시작해."
        )
    problems += why
    if a.max_stops < 1:
        problems.append("--max-stops 는 1 이상이야.")
    if problems:
        print(
            "[sos stealth] 시작 점검 실패:\n- " + "\n- ".join(problems), file=sys.stderr
        )
        return 1
    tasks[0]["status"] = "active"
    state = {
        "version": 1,
        "status": "running",
        "paused": False,
        "pause_reason": "",
        "session_id": "",
        "feature_dir": a.feature_dir,
        "branch": b,
        "until": until,
        "release_tag": tag,
        "tasks": tasks,
        "current": tasks[0]["id"],
        "stops": 0,
        "max_stops": a.max_stops,
        "fingerprint": "",
        "same_count": 0,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    with locked(cwd):  # two starts at once must not leave two running states
        old = load(cwd)
        if old and running(old[1]):
            print(
                f"[sos stealth] 이미 스텔스가 돌고 있어({old[0]}). 이어 가려면 「이어서 진행」.",
                file=sys.stderr,
            )
            return 1
        save(path, state)
    print(path)
    return 0


def gh(cwd: Path, *args: str) -> str:
    """Output of a gh command, "" when it fails."""
    from sos_stealth_merge import run  # pyright: ignore[reportMissingImports]

    if os.environ.get("GH_REPO"):
        return ""  # the answer would be about another repository
    rc, out = run(["gh", *args], cwd, 60, merge_err=False)
    return out.strip() if rc == 0 else ""


def status_problem(
    cwd: Path, state: dict[str, Any], tid: str, status: str | None, pr: str
) -> str:
    """Why a task may not end this way in a run that ends at `until`, or ""."""
    only_pr = state.get("until") == "pr"
    if status == "merged" and only_pr:
        return "이 스텔스는 PR 까지야(until: pr). 머지하지 않고 --status pr 로 적어."
    if status == "pr" and not only_pr:
        return "--status pr 은 until: pr 일 때만 써."
    head = git(cwd, "rev-parse", "HEAD")
    if status == "pr" and (not head or (state.get("pr_ok") or {}).get(pr) != head):
        return (
            f"지금 커밋이 관문을 통과해야 해: sos_stealth.py merge-ok --pr {pr or 'N'}"
        )
    if status == "merged" and state.get("until") == "release":
        if pr not in (state.get("merge_ok") or {}):
            return f"릴리스까지 가는 스텔스는 관문을 통과한 PR 만 머지로 적어: sos_stealth.py merge-ok --pr {pr or 'N'}"
        if any(str(t.get("pr") or "") == pr for t in state["tasks"] if t["id"] != tid):
            return f"PR {pr} 는 다른 작업의 것이야. 이 작업의 PR 번호를 적어."
    return ""


def merge_commit(cwd: Path, pr: str) -> str:
    """The commit the merged PR left on the default branch, "" when it is not merged."""
    query = 'select(.state == "MERGED") | .mergeCommit.oid'
    return gh(cwd, "pr", "view", pr, "--json", "state,mergeCommit", "--jq", query)


def finish_problem(cwd: Path, state: dict[str, Any]) -> str:
    """A run that ends with a release is not finished before that release is published."""
    if state.get("until") == "release" and next_task(state) is not None:
        return "아직 끝나지 않은 작업이 있어. 머지하거나 초안으로 넘긴 뒤 끝내."
    tag = ends.open_tag(state)
    query = "select(.isDraft | not) | .tagName"
    if not tag or tag == gh(
        cwd, "release", "view", tag, "--json", "tagName,isDraft", "--jq", query
    ):
        if not tag:
            return ""
        if not ends.ships(cwd, state, f"refs/tags/{tag}", git):
            return f"릴리스 {tag} 에 이번에 머지한 작업이 들어 있지 않아(전에 쓴 태그일 수 있어). 사람이 봐야 하니 `pause --reason <이유>` 로 멈춰."
        if ends.same_on_remote(cwd, tag, git):
            return ""
        return f"원격의 태그 {tag} 를 읽지 못했거나 여기의 태그와 다른 커밋이야. 한 번 더 해 보고, 같으면 `pause --reason <이유>` 로 멈춰."
    return f"GitHub 릴리스 {tag} 가 없어. 릴리스를 낸 뒤 끝내. 낼 수 없으면 `pause --reason <이유>` 로 멈춰."


def cmd_task(
    cwd: Path, path: Path, state: dict[str, Any], a: argparse.Namespace
) -> int:
    hit = [t for t in state["tasks"] if t["id"] == a.id]
    if not hit:
        print(f"[sos stealth] 그런 작업이 없어: {a.id}", file=sys.stderr)
        return 1
    t = hit[0]
    pr = str(a.pr or t.get("pr") or "")
    why = status_problem(cwd, state, a.id, a.status, pr)
    if why:
        print(f"[sos stealth] {why}", file=sys.stderr)
        return 1
    if a.status == "merged" and state.get("until") == "release":
        t["commit"] = merge_commit(cwd, pr)
        if not t["commit"]:
            print(
                f"[sos stealth] PR {pr} 가 GitHub 에서 머지된 것을 확인하지 못했어.",
                file=sys.stderr,
            )
            return 1
    for key in ("status", "stage", "note"):
        if getattr(a, key) is not None:
            t[key] = getattr(a, key)
    if a.pr is not None:
        t["pr"] = a.pr
    if a.retried:
        t["retried"] = True
    if t["status"] in DONE_TASK and state.get("current") == t["id"]:
        nxt = next_task(state)
        state["current"] = nxt
        if nxt:
            [n for n in state["tasks"] if n["id"] == nxt][0]["status"] = "active"
    save(path, state)
    return 0


def cmd_freeze(cwd: Path, state: dict[str, Any]) -> int:
    """sos:build's freeze (`cp done.sh done.sh.frozen`) for a stealth run: never overwrites.

    The second task starts from a default branch that already holds the first
    task's frozen copy: an equal copy passes, a different one refuses.
    """
    fd = Path(git(cwd, "rev-parse", "--show-toplevel") or cwd) / str(
        state["feature_dir"]
    )
    frozen = fd / "done.sh.frozen"
    if not (fd / "done.sh").is_file():
        print(f"[sos stealth] {fd / 'done.sh'} 가 없어.", file=sys.stderr)
        return 1
    if os.path.lexists(frozen):
        if frozen.is_file() and not frozen.is_symlink() and copies_match(fd):
            print(
                f"[sos stealth] {frozen} 가 이미 같은 내용이야. 그대로 써.",
                file=sys.stderr,
            )
            print(frozen)
            return 0
        print(
            f"[sos stealth] {frozen} 가 이미 있어. 다시 동결하지 않아.", file=sys.stderr
        )
        return 1
    shutil.copy2(fd / "done.sh", frozen)
    print(frozen)
    return 0


def cmd_done_check(cwd: Path, state: dict[str, Any]) -> int:
    """done.sh judged for this task: merged tasks' + current task's ACs (sos_stealth_scope)."""
    from sos_stealth_merge import done_timeout, run  # pyright: ignore[reportMissingImports]

    root = Path(git(cwd, "rev-parse", "--show-toplevel") or cwd)
    fd = root / str(state["feature_dir"])
    if not copies_match(fd):
        print("[sos stealth] done.sh 가 승인·동결 사본과 달라. 실행하지 않았어.")
        return 2
    rc, out = run(["bash", str(fd / "done.sh")], root, done_timeout(), tail=None)
    print(out.rstrip())
    req = required_acs(state)
    code, problems, later = judge(
        rc,
        out,
        req,
        done_acs((fd / "done.sh").read_text(encoding="utf-8", errors="replace"))[0],
    )
    scope = ", ".join(sorted(req)) if req is not None else "done.sh 전체"
    print(f"SCOPE {state.get('current')}: {scope}")
    if later:
        print(
            f"아직 하지 않았거나 초안으로 넘긴 작업의 AC 라 이번 판정에서 뺐어(나중·초안): {', '.join(later)}"
        )
    for p in problems:
        print(p)
    print(f"SCOPE-RESULT {('PASS', 'FAIL', 'BROKEN')[code]}")
    return code


def cmd_merge_ok(cwd: Path, state: dict[str, Any], pr: int, wait: bool) -> int:
    from sos_stealth_merge import gate  # pyright: ignore[reportMissingImports]

    root = Path(git(cwd, "rev-parse", "--show-toplevel") or cwd)
    sr = state_root(cwd)
    if sr is None:
        return 1
    head, problems, no_ci = gate(
        root, root / str(state["feature_dir"]), pr, sr, git, wait, required_acs(state)
    )
    if problems:
        print(
            "[sos stealth] 머지 관문 실패:\n- " + "\n- ".join(problems), file=sys.stderr
        )
        return 1
    with locked(cwd):
        found = load(cwd)
        if found is None or not running(found[1]):
            print("[sos stealth] 돌고 있는 스텔스가 없어.", file=sys.stderr)
            return 1
        path, fresh = found
        if fresh.get("until") == "pr":
            fresh.setdefault("pr_ok", {})[str(pr)] = head
            save(path, fresh)
            print(
                f"관문을 통과했어. 이 스텔스는 PR 까지라 머지하지 않아. "
                f"`task {fresh.get('current')} --status pr --pr {pr}` 로 적어."
            )
            return 0
        fresh.setdefault("merge_ok", {})[str(pr)] = head
        no_ci_heads = fresh.setdefault("merge_no_ci", {})
        if no_ci:
            no_ci_heads[str(pr)] = head
        else:
            no_ci_heads.pop(str(pr), None)
        save(path, fresh)
    if no_ci:
        print(
            f"[sos stealth] PR {pr} 에는 CI 검사가 없어(켜진 워크플로 0개). 플러그인 설정 "
            "stealth_wait_ci 가 켜져 있을 때만 머지 훅이 이 머지를 통과시켜.",
            file=sys.stderr,
        )
    print(f"gh pr merge {pr} --squash --match-head-commit {head}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sos_stealth")
    ap.add_argument("--cwd", default=".")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start")
    s.add_argument("--feature-dir", required=True)
    s.add_argument("--task", action="append", default=[])
    s.add_argument("--switch", action="store_true")
    s.add_argument("--max-stops", type=int, default=DEFAULT_MAX_STOPS)
    sub.add_parser("status")
    sub.add_parser("path")
    t = sub.add_parser("task")
    t.add_argument("id")
    t.add_argument("--status", choices=["pending", "active", "merged", "draft", "pr"])
    t.add_argument("--stage")
    t.add_argument("--note")
    t.add_argument("--pr", type=int)
    t.add_argument("--retried", action="store_true")
    p = sub.add_parser("pause")
    p.add_argument("--reason", default="manual")
    sub.add_parser("finish")
    sub.add_parser("freeze")
    sub.add_parser("done-check")
    m = sub.add_parser("merge-ok")
    m.add_argument("--pr", type=int, required=True)
    m.add_argument("--wait", action="store_true")
    rp = sub.add_parser("review-path")
    rp.add_argument("--pr", type=int, required=True)
    a = ap.parse_args(argv)
    cwd = Path(a.cwd).resolve()
    if a.cmd == "start":
        return cmd_start(cwd, a)
    if a.cmd == "review-path":
        from sos_results import review_path  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

        sr = state_root(cwd)
        head = git(cwd, "rev-parse", "HEAD")
        if sr is None or not head:
            return 1
        rp_ = review_path(sr, a.pr, head)
        rp_.parent.mkdir(parents=True, exist_ok=True)
        print(rp_)
        return 0
    if a.cmd == "path":
        p_ = state_path(cwd)
        print(p_ or "")
        return 0 if p_ else 1
    found = load(cwd)
    if found is None:
        print("[sos stealth] 이 브랜치에 스텔스 상태가 없어.", file=sys.stderr)
        return 1
    path, state = found
    if a.cmd == "status":
        print(json.dumps(state, ensure_ascii=False))
        return 0
    if a.cmd == "done-check":  # read-only, runs outside the lock
        if not running(state):
            print("[sos stealth] 이미 끝난 스텔스야.", file=sys.stderr)
            return 2
        return cmd_done_check(cwd, state)
    if a.cmd == "merge-ok":  # long checks run outside the lock
        if not running(state):
            print("[sos stealth] 이미 끝난 스텔스야.", file=sys.stderr)
            return 1
        return cmd_merge_ok(cwd, state, a.pr, a.wait)
    with locked(cwd):
        reloaded = load(cwd)
        if reloaded is None:
            print("[sos stealth] 상태 파일이 사라졌어.", file=sys.stderr)
            return 1
        path, state = reloaded
        if not running(state):
            print("[sos stealth] 이미 끝난 스텔스야.", file=sys.stderr)
            return 1
        if a.cmd == "task":
            return cmd_task(cwd, path, state, a)
        if a.cmd == "freeze":
            return cmd_freeze(cwd, state)
        if a.cmd == "pause":
            state.update(paused=True, pause_reason=a.reason)
        elif a.cmd == "finish":
            why = finish_problem(cwd, state)
            if why:
                print(f"[sos stealth] {why}", file=sys.stderr)
                return 1
            state.update(status="finished", paused=False)
        save(path, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
