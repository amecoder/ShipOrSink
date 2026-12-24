from __future__ import annotations

# Playwright side of the evidence step (sos_evidence.py): run a command in its
# own process group with a time limit, read AC IDs from test titles, and turn a
# Playwright JSON report into per-AC entries. No git, no result files here.
#
# An AC ID is `AC-<digits>` cut at word edges, so `AC-1` never matches inside
# `AC-10`. A title may name several ACs; its files then belong to each of them.

import os
import re
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

AC_RE = re.compile(r"(?<![A-Za-z0-9_-])AC-[0-9]+(?![A-Za-z0-9_])")
PASSED = "passed"
NOT_FAILED = frozenset({"passed", "skipped"})
KINDS = {"screenshot": "screenshot", "video": "video"}
KILL_GRACE = 1.0


@dataclass(frozen=True)
class Proc:
    rc: int
    stdout: str
    stderr: str
    timed_out: bool = False

    @property
    def out(self) -> str:
        return f"{self.stdout}\n{self.stderr}"


@dataclass(frozen=True)
class Scenario:
    title: str
    acs: tuple[str, ...]


def _kill_group(proc: subprocess.Popen[str]) -> None:
    for sig, wait in ((signal.SIGTERM, KILL_GRACE), (signal.SIGKILL, None)):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            return
        try:
            proc.wait(timeout=wait)
            return
        except subprocess.TimeoutExpired:
            continue


def run_proc(argv: list[str], cwd: Path, env: dict[str, str], timeout: float) -> Proc:
    """Run argv in a new process group; on timeout kill the whole group."""
    try:
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            start_new_session=True,
        )
    except OSError as e:
        return Proc(127, "", str(e))
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_group(proc)
        out, err = proc.communicate()
        return Proc(proc.returncode, out, err, timed_out=True)
    # a test runner may leave children behind (web servers): the group goes too
    _kill_group(proc)
    return Proc(proc.returncode, out, err)


def last_line(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def ac_ids(title: str) -> tuple[str, ...]:
    """AC IDs in a title, in order, each once."""
    return tuple(dict.fromkeys(AC_RE.findall(title)))


def ac_key(ac: str) -> tuple[int, str]:
    digits = ac.split("-", 1)[1]
    return (int(digits), ac) if digits.isdigit() else (1 << 30, ac)


def grep_for(ids: list[str]) -> str:
    """A --grep pattern (JavaScript RegExp) matching titles that name one of ids."""
    # IDs come from AC_RE (AC-<digits>), so they need no escaping
    alts = "|".join(sorted(ids, key=ac_key))
    return f"(?<![A-Za-z0-9_-])(?:{alts})(?![A-Za-z0-9_])"


def _specs(report: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """(full title, spec) for every spec; file-level suite titles are left out."""
    found: list[tuple[str, dict[str, Any]]] = []
    todo: list[tuple[list[str], dict[str, Any]]] = [
        ([], s) for s in report.get("suites") or []
    ]
    while todo:
        path, suite = todo.pop(0)
        for spec in suite.get("specs") or []:
            found.append((" ".join([*path, str(spec.get("title", ""))]), spec))
        for child in suite.get("suites") or []:
            todo.append(([*path, str(child.get("title", ""))], child))
    return found


def scenarios_of(listed: dict[str, Any]) -> list[Scenario]:
    """Scenarios whose title names an AC, from a `--list --reporter=json` report."""
    out = []
    for title, _ in _specs(listed):
        ids = ac_ids(title)
        if ids:
            out.append(Scenario(title, ids))
    return out


def _status(test: dict[str, Any]) -> str:
    results = test.get("results") or []
    return str(results[-1].get("status", "")) if results else "skipped"


def report_failures(report: dict[str, Any]) -> list[str]:
    """Titles of the tests that did not pass (skipped ones aside)."""
    return [
        title
        for title, spec in _specs(report)
        for test in spec.get("tests") or []
        if _status(test) not in NOT_FAILED
    ]


def _files(test: dict[str, Any]) -> list[dict[str, str]]:
    results = test.get("results") or []
    attachments = results[-1].get("attachments") or [] if results else []
    files = []
    for att in attachments:
        kind, path = KINDS.get(str(att.get("name"))), att.get("path")
        if kind and isinstance(path, str) and Path(path).is_file():
            files.append({"kind": kind, "path": path})
    return files


def _merge(
    entry: dict[str, Any] | None, title: str, status: str, files: list, note: str | None
) -> dict[str, Any]:
    if entry is None:
        entry = {"id": "", "title": title, "result": PASSED, "files": [], "notes": []}
    result = entry["result"] if entry["result"] != PASSED else status
    notes = entry["notes"] + ([note] if note and note not in entry["notes"] else [])
    return {**entry, "result": result, "files": entry["files"] + files, "notes": notes}


def ac_entries(
    report: dict[str, Any], scope: set[str] | None, masked: bool, mask_note: str
) -> list[dict[str, Any]]:
    """Per AC: id, title, result, files (absolute paths) and notes, sorted by AC.

    With a mask list no file is kept: the evidence fixture's marker is what
    proves a file was masked, and an unmarked file must not reach a PR.
    """
    by_ac: dict[str, dict[str, Any]] = {}
    for title, spec in _specs(report):
        ids = [a for a in ac_ids(title) if scope is None or a in scope]
        for test in spec.get("tests") or []:
            status, files = _status(test), _files(test)
            note = mask_note if masked else None
            kept = [] if masked else files
            for ac in ids:
                by_ac[ac] = {
                    **_merge(by_ac.get(ac), title, status, kept, note),
                    "id": ac,
                }
    return [by_ac[a] for a in sorted(by_ac, key=ac_key)]
