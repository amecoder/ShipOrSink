from __future__ import annotations

# Playwright side of the evidence step (sos_evidence.py): run a command in its
# own process group with a time limit, read AC IDs from test titles, and turn a
# Playwright JSON report into per-AC entries. No git, no result files here.
#
# An AC ID is `AC-<digits>` cut at word edges, so `AC-1` never matches inside
# `AC-10`. A title may name several ACs; its files then belong to each of them.
#
# Output goes to temporary files, not pipes: a child that outlives the runner
# (a web server in its own session) cannot keep the read open past the limit.
# A file only counts as evidence when it lies inside this run's output folder
# and starts the way a PNG screenshot or a WebM recording does.

import os
import re
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

AC_RE = re.compile(r"(?<![A-Za-z0-9_-])AC-[0-9]+(?![A-Za-z0-9_])")
PASSED = "passed"
NOT_FAILED = frozenset({"passed", "skipped"})
KINDS = {"screenshot": "screenshot", "video": "video"}
MAGIC = {"screenshot": b"\x89PNG\r\n\x1a\n", "video": b"\x1a\x45\xdf\xa3"}
KILL_GRACE = 1.0
BROWSER_GONE = "Executable doesn't exist"
GAP_NOT_RUN = "실행 안 됨"
GAP_SHOT = "스크린샷 없음"
GAP_VIDEO = "영상 없음"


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


def _group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _kill_group(proc: subprocess.Popen[bytes]) -> None:
    """TERM the whole group, then KILL whatever is left of it after a grace."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            return
        end = time.monotonic() + KILL_GRACE
        while time.monotonic() < end:
            proc.poll()  # reap the leader: a zombie still counts as a member
            if not _group_alive(proc.pid):
                return
            time.sleep(0.05)


def _read(f: IO[bytes]) -> str:
    f.seek(0)
    return f.read().decode("utf-8", errors="replace")


def run_proc(argv: list[str], cwd: Path, env: dict[str, str], timeout: float) -> Proc:
    """Run argv in a new process group; the group goes when it ends or times out."""
    if timeout <= 0:
        return Proc(124, "", "", timed_out=True)
    with tempfile.TemporaryFile() as out_f, tempfile.TemporaryFile() as err_f:
        try:
            proc = subprocess.Popen(
                argv,
                cwd=cwd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out_f,
                stderr=err_f,
                start_new_session=True,
            )
        except OSError as e:
            return Proc(127, "", str(e))
        timed_out = False
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
        # a test runner may leave children behind (web servers): the group goes too
        _kill_group(proc)
        rc = proc.poll()
        return Proc(-9 if rc is None else rc, _read(out_f), _read(err_f), timed_out)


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


def _dicts(value: Any) -> list[dict[str, Any]]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _specs(report: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """(full title, spec) for every spec; file-level suite titles are left out."""
    found: list[tuple[str, dict[str, Any]]] = []
    todo = [([], s) for s in _dicts(report.get("suites"))]
    while todo:
        path, suite = todo.pop(0)
        for spec in _dicts(suite.get("specs")):
            found.append((" ".join([*path, str(spec.get("title", ""))]), spec))
        for child in _dicts(suite.get("suites")):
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


def _last_result(test: dict[str, Any]) -> dict[str, Any]:
    results = _dicts(test.get("results"))
    return results[-1] if results else {}


def _status(test: dict[str, Any]) -> str:
    return str(_last_result(test).get("status", "skipped"))


def _failed(report: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    return [
        (title, test)
        for title, spec in _specs(report)
        for test in _dicts(spec.get("tests"))
        if _status(test) not in NOT_FAILED
    ]


def report_failures(report: dict[str, Any]) -> list[str]:
    """Titles of the tests that did not pass (skipped ones aside)."""
    return [title for title, _ in _failed(report)]


def browser_missing(report: dict[str, Any] | None, output: str) -> bool:
    """The browser is not installed, and that is the only reason tests failed."""
    if report is None:
        return BROWSER_GONE in output
    failed = _failed(report)
    texts = [
        " ".join(
            str(e.get("message", "")) for e in _dicts(_last_result(t).get("errors"))
        )
        for _, t in failed
    ]
    return bool(texts) and all(BROWSER_GONE in t for t in texts)


def dropped(report: dict[str, Any], picked: tuple[Scenario, ...]) -> list[str]:
    """Titles of chosen scenarios the run left out of its report."""
    ran = {title for title, spec in _specs(report) if _dicts(spec.get("tests"))}
    return [s.title for s in picked if s.title not in ran]


def _evidence_file(kind: str, path: Any, out_dir: Path) -> bool:
    """A file of this run's output folder that starts as a screenshot or video does."""
    if not isinstance(path, str):
        return False
    try:
        real = Path(path).resolve(strict=True)
        inside = real.is_relative_to(out_dir.resolve())
        with real.open("rb") as fh:
            head = fh.read(len(MAGIC[kind]) + 1)
    except OSError:
        return False
    return inside and head.startswith(MAGIC[kind]) and len(head) > len(MAGIC[kind])


def _files(test: dict[str, Any], out_dir: Path) -> list[dict[str, str]]:
    files = []
    for att in _dicts(_last_result(test).get("attachments")):
        kind, path = KINDS.get(str(att.get("name"))), att.get("path")
        if kind and _evidence_file(kind, path, out_dir):
            files.append({"kind": kind, "path": str(path)})
    return files


def _gaps(title: str, spec: dict[str, Any], status: str, files: list) -> list[str]:
    """What a test leaves missing for its AC: a run, a screenshot, a recording."""
    tags = spec.get("tags") if isinstance(spec.get("tags"), list) else []
    gaps = [] if status == PASSED else [GAP_NOT_RUN]
    if not any(f["kind"] == "screenshot" for f in files):
        gaps.append(GAP_SHOT)
    wants_video = "@video" in title or "@video" in tags
    if wants_video and not any(f["kind"] == "video" for f in files):
        gaps.append(GAP_VIDEO)
    return gaps


def _merge(
    entry: dict[str, Any] | None, title: str, got: dict[str, Any]
) -> dict[str, Any]:
    if entry is None:
        entry = {
            "id": "",
            "title": title,
            "result": PASSED,
            "files": [],
            "notes": [],
            "gaps": [],
        }
    result = entry["result"] if entry["result"] != PASSED else got["status"]
    notes = entry["notes"] + [n for n in got["notes"] if n not in entry["notes"]]
    gaps = entry["gaps"] + [g for g in got["gaps"] if g not in entry["gaps"]]
    return {
        **entry,
        "result": result,
        "files": entry["files"] + got["files"],
        "notes": notes,
        "gaps": gaps,
    }


def ac_entries(
    report: dict[str, Any],
    scope: set[str] | None,
    masked: bool,
    mask_note: str,
    out_dir: Path,
) -> list[dict[str, Any]]:
    """Per AC: id, title, result, files (absolute paths), notes and gaps, by AC.

    With a mask list no file is kept: the evidence fixture's marker is what
    proves a file was masked, and an unmarked file must not reach a PR.
    """
    by_ac: dict[str, dict[str, Any]] = {}
    for title, spec in _specs(report):
        ids = [a for a in ac_ids(title) if scope is None or a in scope]
        for test in _dicts(spec.get("tests")):
            status, files = _status(test), _files(test, out_dir)
            got = {
                "status": status,
                "files": [] if masked else files,
                "notes": [mask_note] if masked else [],
                "gaps": _gaps(title, spec, status, files),
            }
            for ac in ids:
                by_ac[ac] = {**_merge(by_ac.get(ac), title, got), "id": ac}
    return [by_ac[a] for a in sorted(by_ac, key=ac_key)]
