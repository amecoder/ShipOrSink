#!/usr/bin/env python3
"""SessionEnd hook (every end reason): save the ending session's last 「열린 작업」 block into HANDOFF.md.

One section per session between <!-- open-tasks:start/end -->, right before the first "## " heading, each opened
by <!-- open-tasks:session id=… saved=… device=… -->. The ending session replaces its own section and the sections
it was handed at start (the shown record, resume_lib), since their tasks are carried in its own list. Sections it
was not handed stay, whenever they were saved, and so do another device's sections, always. A shown record that
cannot be read replaces nothing but the session's own section. A session with no block leaves the file untouched.

Done tasks: an answer marks one with a line "끝냄: <task>". The section ends with "끝난 일 (이 세션) N" and the
newest DONE_SHOWN names. Off with the option resume_hooks; steps back when the personal handoff-open-tasks.sh is
registered. Fail-open: any error exits 0 with no output.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import re
import sys
import tempfile
from datetime import datetime
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resume_lib as lib  # noqa: E402  # sys.path above
from resume_transcript import Found, last_block  # noqa: E402

OLD_SESSION = re.compile(
    r"^#### 세션 "
)  # sections saved before the heading levels moved up one
DONE_SHOWN = 5
DONE_TITLE = "끝난 일 (이 세션)"


def is_own(section: lib.Section, sid: str, dev: str) -> bool:
    """This session's own section: the same full id on this device (or unmarked). Never by an id prefix."""
    return section.sid == sid and section.device in (None, dev)


def kept(
    sections: tuple[lib.Section, ...],
    sid: str,
    dev: str,
    shown: set[tuple[str, str, str]] | None,
) -> tuple[lib.Section, ...]:
    """Sections that stay: loose content, another device's, and anything not this session's own or handed to it
    (by a shown record naming its id, saved value and device mark)."""

    def stays(s: lib.Section) -> bool:
        if s.loose or s.device not in (None, dev):
            return True
        if is_own(s, sid, dev):
            return False
        return shown is None or s.key not in shown

    return tuple(s for s in sections if stays(s))


def new_section(
    found: Found, sid: str, reason: str, now: datetime, dev: str
) -> lib.Section:
    how = "/clear" if reason == "clear" else f"닫힘: {reason}" if reason else "닫힘"
    written = (
        f"{found.written.strftime('%Y-%m-%d %H:%M')} 에 쓴 목록 · "
        if found.written
        else ""
    )
    heading = (
        f"### 세션 {sid[:8]} · {written}{now.strftime('%Y-%m-%d %H:%M')} 저장 ({how})"
    )
    names = tuple(f"  - {name}" for name in found.done[:DONE_SHOWN])
    done = ("", f"{DONE_TITLE} {len(found.done)}", *names) if found.done else ()
    saved = now.isoformat(timespec="seconds")
    marker = f"<!-- open-tasks:session id={sid} saved={saved} device={dev} -->"
    return lib.Section(sid, saved, dev, (heading, "", *found.lines, *done), marker)


def marker_of(section: lib.Section) -> str:
    if section.marker:
        return section.marker
    return f"<!-- open-tasks:session id={section.sid} saved={section.saved_raw} -->"


def render(sections: tuple[lib.Section, ...]) -> str:
    parts = [lib.START, lib.TITLE, ""]
    # loose content goes first, above every session marker, so the next read finds it as loose again
    for section in (
        *(s for s in sections if s.loose),
        *(s for s in sections if not s.loose),
    ):
        if section.loose:
            parts += ["\n".join(section.body).strip("\n"), ""]
            continue
        body = "\n".join(
            OLD_SESSION.sub("### 세션 ", line) for line in section.body
        ).strip("\n")
        parts += [marker_of(section), body, ""]
    return "\n".join((*parts, lib.END)) + "\n"


def merged(old: str, block: str) -> str:
    if lib.inner_of(old) is not None:
        head, rest = old.split(lib.START, 1)
        tail = rest.split(lib.END, 1)[1].lstrip("\n")
        return head + block + "\n" + tail
    lines = old.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith("## "):
            return "".join(lines[:i]) + block + "\n" + "".join(lines[i:])
    sep = "" if old.endswith("\n") or not old else "\n"
    return old + sep + "\n" + block


def updated(
    old: str,
    found: Found,
    sid: str,
    reason: str,
    shown: set[tuple[str, str, str]] | None,
) -> str:
    dev = lib.device()
    inner = lib.inner_of(old) or ""
    stay = kept(lib.sections_in(inner), sid, dev, shown)
    # other sessions still have work: no "없음" section of our own, unless it carries done tasks
    if found.is_none() and stay and not found.done:
        return merged(old, render(stay))
    now = datetime.now().astimezone()
    return merged(old, render((new_section(found, sid, reason, now, dev), *stay)))


def write_atomic(path: Path, text: str) -> None:
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".HANDOFF.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, mode)  # mkstemp creates 0600; keep the original mode
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


@contextlib.contextmanager
def locked(path: Path) -> Iterator[None]:
    """Serialize read-modify-write: closing several sessions at once ends them together."""
    name = (
        "sos-resume-save-" + hashlib.sha1(str(path).encode()).hexdigest()[:12] + ".lock"
    )
    try:
        handle = open(os.path.join(tempfile.gettempdir(), name), "w")
    except OSError:  # no lock file: still save rather than lose the list
        yield
        return
    with handle:
        lib.flock(handle)
        yield


def main() -> None:
    data = lib.read_input()
    if data is None or not lib.enabled() or lib.personal("save"):
        return
    transcript = str(data.get("transcript_path") or "")
    project = lib.project_of(data)
    if project is None or not os.path.isfile(transcript):
        return
    found = last_block(transcript)
    if not found:
        return
    sid = str(data.get("session_id") or "unknown")
    path = project / "HANDOFF.md"
    with locked(path.resolve()):
        old = path.read_text(encoding="utf-8") if path.exists() else "# HANDOFF\n"
        new = updated(
            old, found, sid, str(data.get("reason") or ""), lib.shown_to(sid, path)
        )
        write_atomic(path, new)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001  # fail-open: losing this note must never block the session end
        lib.log_error("save", exc)
    sys.exit(0)
