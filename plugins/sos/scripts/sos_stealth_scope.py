from __future__ import annotations

# Task-scoped finish line of a stealth run with several tasks.
#
# done.sh stays one file for the whole feature, but each task ships as its own
# PR. A task is done when the ACs of the merged tasks and of this task all
# PASS; ACs of later tasks may still FAIL (their code is not written yet), and
# ACs of drafted tasks no longer count (their change lives only in the draft).
# Anything that makes done.sh unreadable still refuses: exit other than 0/1,
# an ERROR line, no DONE line, exit 1 without a FAIL line, or one of the
# required ACs missing from the output.
#
# A task names its ACs at start: `--task T1:<title>:AC-01,AC-02`. Every
# `check AC-xx` line of done.sh.approved must belong to some task, so no AC is
# left out of every finish line.

import filecmp
import re
from pathlib import Path
from typing import Any

AC = r"AC-[A-Za-z0-9_-]+"
_END = r"(?![A-Za-z0-9_-])"
TASK_RE = re.compile(
    rf"^(?P<id>[^:]+):(?P<title>.*?)(?::(?P<acs>{AC}(?:\s*,\s*{AC})*))?$"
)
CHECK_RE = re.compile(rf"^\s*check\s+({AC}){_END}", re.MULTILINE)
MANUAL_RE = re.compile(rf"\bMANUAL\s+({AC}){_END}")
LINE_RE = re.compile(rf"^\s*(PASS|FAIL|ERROR)\s+({AC}){_END}")
DONE_RE = re.compile(r"^\s*DONE\s+\d+/\d+\s*$", re.MULTILINE)


def parse_task_spec(spec: str) -> tuple[str, str, list[str]]:
    """`ID:title[:AC-01,AC-02]` -> (id, title, ACs); a colon may sit in the title."""
    m = TASK_RE.match(spec.strip())
    if not m or not m.group("id").strip():
        raise SystemExit(f"작업 형식은 ID:제목:AC-01,AC-02 야: {spec!r}")
    acs = [a.strip() for a in (m.group("acs") or "").split(",") if a.strip()]
    return m.group("id").strip(), m.group("title").strip(), acs


def done_acs(text: str) -> tuple[list[str], set[str]]:
    """(ACs with a `check` line in order, ACs marked MANUAL) of a done.sh."""
    checks: list[str] = []
    for ac in CHECK_RE.findall(text):
        if ac not in checks:
            checks.append(ac)
    return checks, set(MANUAL_RE.findall(text))


def start_problems(tasks: list[dict[str, Any]], done_text: str) -> list[str]:
    checks, manual = done_acs(done_text)
    known = set(checks) | manual
    out = [
        f"작업 {t['id']} 이 맡을 AC 가 없어(--task {t['id']}:제목:AC-01,AC-02)."
        for t in tasks
        if not t["acs"]
    ]
    unknown = sorted({a for t in tasks for a in t["acs"]} - known)
    if unknown:
        out.append(f"done.sh.approved 에 없는 AC 야: {', '.join(unknown)}")
    owned = {a for t in tasks for a in t["acs"]}
    orphan = [a for a in checks if a not in owned]
    if orphan:
        out.append(f"어느 작업도 맡지 않은 AC 가 있어: {', '.join(orphan)}")
    return out


def required_acs(state: dict[str, Any]) -> set[str] | None:
    """ACs that must PASS now: merged tasks + the current task.

    None for a state made before tasks carried ACs: then all of done.sh counts.
    """
    tasks = state.get("tasks", [])
    if not tasks or any("acs" not in t for t in tasks):
        return None
    cur = state.get("current")
    return {
        a
        for t in tasks
        if t.get("status") == "merged" or t.get("id") == cur
        for a in t["acs"]
    }


def copies_match(fd: Path) -> bool:
    """done.sh equals done.sh.approved and, when it exists, done.sh.frozen."""
    done = fd / "done.sh"
    copies = [fd / "done.sh.approved"] + [
        p for p in [fd / "done.sh.frozen"] if p.exists()
    ]
    return done.is_file() and all(
        c.is_file() and filecmp.cmp(done, c, shallow=False) for c in copies
    )


def judge(
    rc: int, out: str, required: set[str] | None, checks: list[str]
) -> tuple[int, list[str], list[str]]:
    """(0 pass · 1 a required AC fails · 2 done.sh unreadable, problems, later FAILs)."""
    if required is None:
        if rc == 0:
            return 0, [], []
        return (1 if rc == 1 else 2), [f"done.sh 가 exit 0 이 아니야({rc})."], []
    status: dict[str, str] = {}
    for line in out.splitlines():
        m = LINE_RE.match(line)
        if m:
            status[m.group(2)] = m.group(1)
    broken: list[str] = []
    if rc not in (0, 1):
        broken.append(f"done.sh 가 exit {rc} 로 끝났어(판정 장치 고장).")
    if not DONE_RE.search(out):
        broken.append("done.sh 출력에 DONE 줄이 없어.")
    errors = sorted(a for a, s in status.items() if s == "ERROR")
    if errors:
        broken.append(f"실행하지 못한 AC 가 있어: {', '.join(errors)}")
    fails = [a for a, s in status.items() if s == "FAIL"]
    if rc == 1 and not fails:
        broken.append("done.sh 가 exit 1 인데 FAIL 줄이 없어.")
    want = [a for a in checks if a in required]
    absent = [a for a in want if a not in status]
    if absent:
        broken.append(f"done.sh 출력에 이 작업의 AC 가 없어: {', '.join(absent)}")
    if broken:
        return 2, broken, []
    own = [a for a in want if status[a] != "PASS"]
    later = [a for a in fails if a not in required]
    if own:
        return 1, [f"이 작업이 통과해야 할 AC 가 FAIL 이야: {', '.join(own)}"], later
    return 0, [], later
