#!/usr/bin/env python3
from __future__ import annotations

# Check results bound to a commit, kept outside the work tree.
#
# Each check run leaves <common git dir>/sos/results/<HEAD sha>/<check>@<base sha>.json:
#   {"check": ..., "head": <sha>, "base": <sha>, "status": ..., "details": [...], "at": ...}
# A check may append its own keys after these six (`extra`; evidence lists its files).
# The path carries the full commit and the base it was compared with, so a new
# commit has no result until the check runs again on it, and a run against a
# nearer base (a narrower diff) never stands in for the run a gate asks for. Status is one of PASS, FAIL, SKIP, ERROR, N/A:
#   PASS  the check ran and found nothing
#   FAIL  the check ran and blocked something
#   SKIP  the check applies but could not run (tool or base missing)
#   ERROR the check broke
#   N/A   the check does not apply to this change (no file it reads changed)
# Only PASS and N/A satisfy a gate. The stealth review file lives next to these
# (review_path), under the same rule: outside the tree, keyed by HEAD.
#
# CLI (shell checks record through it; failures never stop the caller):
#   sos_results.py [--cwd DIR] record <check> <STATUS> [--head REF] [--base REF] [--detail TEXT ...]
#   sos_results.py [--cwd DIR] path <check> [--head REF] [--base REF]
#   sos_results.py [--cwd DIR] base           the default base ref, as stale-branch.sh picks it

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STATUSES = ("PASS", "FAIL", "SKIP", "ERROR", "N/A")
GATE_OK = frozenset({"PASS", "N/A"})
CHECK_NAMES = frozenset(
    {"comment-check", "effects", "evidence", "lint-rules", "stale-branch"}
)


def git(cwd: Path, *args: str) -> str | None:
    """Run git and return stripped stdout, or None on failure."""
    try:
        out = subprocess.run(
            ("git", "-C", str(cwd), *args),
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip()


def sos_root(cwd: Path) -> Path | None:
    """<common git dir>/sos: shared by every worktree of the repository."""
    gd = git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(gd) / "sos" if gd else None


def review_path(state_root: Path, pr: int, head: str) -> Path:
    """Where the stealth review of PR `pr` at `head` is saved (state_root = <sos>/stealth)."""
    return state_root.parent / "stealth-reviews" / f"pr-{pr}-{head[:12]}.md"


NO_BASE = "none"  # the check could not settle a base (it was skipped before that)


def result_path(root: Path, check: str, head: str, base: str) -> Path:
    """<sos root>/results/<head>/<check>@<base>.json."""
    return root / "results" / head / f"{check}@{base}.json"


def write_result(
    root: Path,
    check: str,
    head: str,
    base: str,
    status: str,
    details: list[str],
    extra: dict[str, Any] | None = None,
) -> Path:
    """Write one result atomically and return its path.

    `extra` keys follow the six common ones and may not replace any of them.
    """
    if status not in STATUSES:
        raise ValueError(f"unknown status {status}")
    path = result_path(root, check, head, base)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "check": check,
        "head": head,
        "base": base,
        "status": status,
        "details": details,
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    clash = sorted(set(body) & set(extra or {}))
    if clash:
        raise ValueError(f"extra keys replace common ones: {', '.join(clash)}")
    body = {**body, **(extra or {})}
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{check}.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(body, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return path


def read_result(root: Path, check: str, head: str, base: str) -> dict[str, Any] | None:
    try:
        data = json.loads(
            result_path(root, check, head, base).read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def result_problem(root: Path, check: str, head: str, base: str) -> str | None:
    """Why the result of `check` at `head` against `base` does not satisfy a gate, or None."""
    data = read_result(root, check, head, base)
    if data is None:
        return f"{check} 결과가 이 커밋({head[:12]})과 기준({base[:12]})에 없어."
    status = data.get("status")
    if data.get("head") != head or data.get("base") != base or status not in STATUSES:
        return f"{check} 결과 파일의 형식이 맞지 않아."
    if status in GATE_OK:
        return None
    shown = "; ".join(str(d) for d in (data.get("details") or [])[:5])
    return f"{check} 결과가 {status} 야." + (f" {shown}" if shown else "")


def default_base(cwd: Path) -> str | None:
    """origin/HEAD, else origin/main, origin/master, main, master (as stale-branch.sh)."""
    head = git(cwd, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    if head and git(cwd, "rev-parse", "--verify", "--quiet", f"{head}^{{commit}}"):
        return head
    for b in ("origin/main", "origin/master", "main", "master"):
        if git(cwd, "rev-parse", "--verify", "--quiet", f"{b}^{{commit}}"):
            return b
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sos_results")
    ap.add_argument("--cwd", default=".")
    sub = ap.add_subparsers(dest="cmd", required=True)
    rec = sub.add_parser("record")
    rec.add_argument("check", choices=sorted(CHECK_NAMES))
    rec.add_argument("status", choices=STATUSES)
    rec.add_argument("--head")
    rec.add_argument("--base")
    rec.add_argument("--detail", action="append", default=[])
    pth = sub.add_parser("path")
    pth.add_argument("check", choices=sorted(CHECK_NAMES))
    pth.add_argument("--head")
    pth.add_argument("--base")
    sub.add_parser("base")
    a = ap.parse_args(argv)
    cwd = Path(a.cwd).resolve()
    if a.cmd == "base":
        base = default_base(cwd)
        print(base or "")
        return 0 if base else 1
    root = sos_root(cwd)
    head = git(
        cwd, "rev-parse", "--verify", "--quiet", f"{a.head or 'HEAD'}^{{commit}}"
    )
    base = (
        git(cwd, "rev-parse", "--verify", "--quiet", f"{a.base}^{{commit}}")
        if a.base
        else NO_BASE
    )
    if root is None or not head or not base:
        print("[sos results] git 저장소나 커밋을 찾지 못했어.", file=sys.stderr)
        return 1
    if a.cmd == "path":
        print(result_path(root, a.check, head, base))
        return 0
    print(write_result(root, a.check, head, base, a.status, list(a.detail)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
