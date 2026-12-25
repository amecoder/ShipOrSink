from __future__ import annotations

# Playwright side of the evidence step (sos_evidence.py): run a command in its
# own process group with a time limit, read AC IDs from test titles, and turn a
# Playwright JSON report into per-AC entries. No git, no result files here.
#
# An AC ID is `AC-<digits>` cut at word edges, so `AC-1` never matches inside
# `AC-10`. A title may name several ACs; its files then belong to each of them.
#
# Output goes to scratch files, not pipes: a child that outlives the runner
# (a web server in its own session) cannot keep the read open past the limit.
# A file only counts as evidence when Playwright itself captured it in this run:
# `screenshot: "on"` saves test-finished-N.png (test-failed-N.png on failure)
# and `video: "on"` saves video.webm (video-N.webm for later pages), straight
# into the test's folder under the config's outputDir (<out>/results). The
# folder is new for every run, so anything there was made during it.
# testInfo.attach copies a file into <test folder>/attachments/ under a
# <name>-<sha1> name, so a file the test brought along never matches.
# The file must also start the way a PNG or a WebM does.

import base64
import binascii
import json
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
# the evidence config's outputDir, under its SOS_EVIDENCE_OUT
RESULTS_DIR = "results"
OWN = {
    "screenshot": ("image/png", re.compile(r"test-(?:finished|failed)-[0-9]+\.png")),
    "video": ("video/webm", re.compile(r"video(?:-[0-9]+)?\.webm")),
}
MAGIC = {"screenshot": b"\x89PNG\r\n\x1a\n", "video": b"\x1a\x45\xdf\xa3"}
KILL_GRACE = 1.0
BROWSER_GONE = "Executable doesn't exist"
GAP_NOT_RUN = "실행 안 됨"
GAP_SHOT = "스크린샷 없음"
GAP_VIDEO = "영상 없음"
NOTE_VIDEO_CUT = "영상 뺌: 가림 실패"
# what evidence-fixture.ts attaches: the masked screenshot and its marker
MASKED_SHOT = "sos-evidence"
MASK_MARKER = "sos-mask"
MASKED_NAME = re.compile(r"sos-evidence-[0-9a-f]{40}\.png")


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


def _own_capture(kind: str, att: dict[str, Any], real: Path, out_dir: Path) -> bool:
    """Playwright's own capture: its type, its file name, in a test's own folder."""
    content_type, name = OWN[kind]
    return (
        att.get("contentType") == content_type
        and name.fullmatch(Path(str(att.get("path"))).name) is not None
        and name.fullmatch(real.name) is not None
        and real.parent.parent == (out_dir / RESULTS_DIR).resolve()
    )


def _evidence_file(kind: str, att: dict[str, Any], out_dir: Path) -> bool:
    """A screenshot or recording Playwright captured in this run, with real content."""
    path = att.get("path")
    if not isinstance(path, str):
        return False
    try:
        real = Path(path).resolve(strict=True)
        if not _own_capture(kind, att, real, out_dir):
            return False
        with real.open("rb") as fh:
            head = fh.read(len(MAGIC[kind]) + 1)
    except OSError:
        return False
    return head.startswith(MAGIC[kind]) and len(head) > len(MAGIC[kind])


def _files(test: dict[str, Any], out_dir: Path) -> list[dict[str, str]]:
    files = []
    for att in _dicts(_last_result(test).get("attachments")):
        kind = KINDS.get(str(att.get("name")))
        if kind and _evidence_file(kind, att, out_dir):
            files.append({"kind": kind, "path": str(att["path"])})
    return files


def _masked_shot(att: dict[str, Any], out_dir: Path) -> bool:
    """The fixture's masked screenshot, as testInfo.attach copies it:
    <test folder>/attachments/sos-evidence-<sha1>.png, a real PNG."""
    path = att.get("path")
    if att.get("contentType") != "image/png" or not isinstance(path, str):
        return False
    try:
        real = Path(path).resolve(strict=True)
        if (
            MASKED_NAME.fullmatch(real.name) is None
            or real.parent.name != "attachments"
            or real.parent.parent.parent != (out_dir / RESULTS_DIR).resolve()
        ):
            return False
        with real.open("rb") as fh:
            head = fh.read(len(MAGIC["screenshot"]) + 1)
    except OSError:
        return False
    return head.startswith(MAGIC["screenshot"]) and len(head) > len(MAGIC["screenshot"])


def _marker(test: dict[str, Any]) -> dict[str, bool] | None:
    """The fixture's `sos-mask` marker of the test's last run, or None."""
    for att in _dicts(_last_result(test).get("attachments")):
        if att.get("name") != MASK_MARKER or not isinstance(att.get("body"), str):
            continue
        try:
            value = json.loads(base64.b64decode(att["body"], validate=True))
        except (binascii.Error, ValueError):
            return None
        if isinstance(value, dict) and all(
            isinstance(value.get(k), bool) for k in ("screenshot", "video")
        ):
            return {"screenshot": value["screenshot"], "video": value["video"]}
        return None
    return None


def _masked_files(
    test: dict[str, Any], out_dir: Path, marker: dict[str, bool]
) -> list[dict[str, str]]:
    """With a mask list: the masked screenshot, and the recording when the
    marker trusts it. Playwright's own screenshot is never masked."""
    files = []
    for att in _dicts(_last_result(test).get("attachments")):
        name = str(att.get("name"))
        if name == MASKED_SHOT and marker["screenshot"] and _masked_shot(att, out_dir):
            files.append({"kind": "screenshot", "path": str(att["path"])})
        elif (
            name == "video"
            and marker["video"]
            and _evidence_file("video", att, out_dir)
        ):
            files.append({"kind": "video", "path": str(att["path"])})
    # the screenshot first, as Playwright's own captures come
    return sorted(files, key=lambda f: f["kind"] != "screenshot")


def _masked_entry(
    test: dict[str, Any], out_dir: Path, mask_note: str
) -> tuple[list[dict[str, str]], list[str], bool]:
    """Files, notes and whether a missing recording is excused, for one test."""
    marker = _marker(test)
    if marker is None:
        return [], [mask_note], False
    files = _masked_files(test, out_dir, marker)
    cut = not marker["video"] and any(
        str(a.get("name")) == "video"
        for a in _dicts(_last_result(test).get("attachments"))
    )
    return files, [NOTE_VIDEO_CUT] if cut else [], cut


def _wants_video(title: str, spec: dict[str, Any]) -> bool:
    """Tagged @video, in the title or as a tag option (the report drops the `@`)."""
    tags = spec.get("tags") if isinstance(spec.get("tags"), list) else []
    return "@video" in title or "video" in {str(t).lstrip("@") for t in tags}


def _gaps(
    title: str, spec: dict[str, Any], status: str, files: list, video_cut: bool = False
) -> list[str]:
    """What a test leaves missing for its AC: a run, a screenshot, a recording.
    A recording cut because masking failed is noted, not a gap."""
    gaps = [] if status == PASSED else [GAP_NOT_RUN]
    if not any(f["kind"] == "screenshot" for f in files):
        gaps.append(GAP_SHOT)
    wants = _wants_video(title, spec) and not video_cut
    if wants and not any(f["kind"] == "video" for f in files):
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

    With a mask list only what the evidence fixture's marker vouches for is
    kept: its masked screenshot, and the recording when masking held. A test
    without the marker keeps nothing; an unmarked file must not reach a PR.
    """
    by_ac: dict[str, dict[str, Any]] = {}
    for title, spec in _specs(report):
        ids = [a for a in ac_ids(title) if scope is None or a in scope]
        for test in _dicts(spec.get("tests")):
            status = _status(test)
            if masked:
                files, notes, cut = _masked_entry(test, out_dir, mask_note)
            else:
                files, notes, cut = _files(test, out_dir), [], False
            got = {
                "status": status,
                "files": files,
                "notes": notes,
                "gaps": _gaps(title, spec, status, files, cut),
            }
            for ac in ids:
                by_ac[ac] = {**_merge(by_ac.get(ac), title, got), "id": ac}
    return [by_ac[a] for a in sorted(by_ac, key=ac_key)]
