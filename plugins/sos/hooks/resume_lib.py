"""Shared by the open-task save and resume hooks (resume_save, resume_wake, resume_first, resume_recover).

One reading of HANDOFF.md's open-tasks block for all four, so they cannot drift apart: the per-session sections
between <!-- open-tasks:start --> and <!-- open-tasks:end -->, the device mark on each, which sections this device
may see, the clipped list a new conversation gets, the rules text that comes with it, and the shown record that
says which sections a session was handed (the save hook replaces only those).

Every function fails safe: a read error gives "nothing" (no list, no record) and never raises to the hook.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sos_option import option  # noqa: E402  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

START = "<!-- open-tasks:start -->"
END = "<!-- open-tasks:end -->"
TITLE = (
    "## 직전 세션 열린 작업 — 세션이 끝날 때 자동 저장 (세션별 · 새로 저장한 목록이 위)"
)
BLOCK_TITLE = re.compile(r"^#{2,4} 직전 세션 열린 작업")
SECTION = re.compile(
    r"^<!-- open-tasks:session id=(\S+) saved=(\S+?)(?: device=([A-Za-z0-9_-]{1,32}))? -->$"
)
LEGACY = re.compile(r"\((\d{4}-\d{2}-\d{2} \d{2}:\d{2}) · 세션 ([0-9a-f]{8})\)\s*$")
NUMBERED = re.compile(r"^\s*\d+\.\s")
DEVICE_OK = re.compile(r"[A-Za-z0-9_-]{1,32}")
PLATFORMS = (("darwin", "mac"), ("win", "windows"), ("cygwin", "windows"))
CAP = 6000
SHOWN_KEEP = 1000
CLAIM_DAYS = 7
OFF = frozenset({"false", "0", "no", "off"})
# The personal hooks this plugin's hooks stand in for, by the job they share.
PERSONAL = {
    "save": "handoff-open-tasks.sh",
    "wake": "clear-resume-wake.sh",
    "first": "clear-resume-first-prompt.sh",
    "recover": "session-compact-recover.sh",
}
RULES = """아래 「저장된 열린 작업」은 훅이 HANDOFF.md 의 open-tasks 표식 사이에서 이 기기의 목록만 골라 그대로 붙인 것이다. HANDOFF.md 를 다시 읽지 않고 이 목록으로 이어서 진행한다.
- (진행 중) 인 일을 위에서부터 이어서 한다. 무엇을 시작하는지 답 첫머리에 밝힌다.
- (예정) 은 목록에 "/clear 뒤"나 "새 세션"에서 할 일이라고 적힌 것만 시작한다. 날짜를 기다리는 (예정) 은 시작하지 않는다.
- 줄에 "/clear 뒤에 시작"이 적힌 일은 표시와 상관없이 시작한다. "지금 할까, /clear 뒤에 할까"를 물은 뒤 사용자가 /clear 로 답한 경우다.
- 그 밖의 (결정 대기)·(사용자)·(보류) 와 다른 표시는 시작하지 않는다.
- 바로 이어서 할 일이 없으면 열린 작업 목록을 그대로 보여 주고 멈춘다.
- 세션별 목록이 여럿이면 모두 읽어 이 세션의 열린 작업 목록 하나로 합쳐 보여 준다. 같은 일이 겹치면 새로 저장한 목록의 것을 쓴다. 이 세션이 끝나면 지금 받은 세션별 목록은 이 세션의 목록으로 바뀐다. 그래서 합친 목록에서 빠진 일은 사라진다.
- 저장된 목록에 없는 항목을 더하지 않는다. 다른 문서에 남아 있어도 목록에서 빠진 일은 사용자가 닫은 것일 수 있다.
- 다른 기기가 저장한 목록은 붙이지 않았다. 그 기기의 세션이 이어 간다.
- 멈추고 묻는 기준(되돌리기 어려운 행동, 커밋, 라이브 반영)은 평소 규칙 그대로다."""


@dataclass(frozen=True)
class Section:
    """One session's saved list. `marker` is the raw marker line ('' for the legacy single block)."""

    sid: str
    saved_raw: str
    device: str | None
    body: tuple[str, ...]
    marker: str = ""

    @property
    def key(self) -> tuple[str, str, str]:
        """What the shown record names: session id, saved value and device mark ('' for none)."""
        return (self.sid, self.saved_raw, self.device or "")

    @property
    def loose(self) -> bool:
        """Content between the markers that no session marker owns: kept on every save, never recorded."""
        return not self.sid

    def lines(self) -> tuple[str, ...]:
        return ((self.marker,) if self.marker else ()) + self.body

    def has_items(self) -> bool:
        return any(NUMBERED.match(line) for line in self.body)


def parse_time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    with contextlib.suppress(ValueError):
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone()
    return None


def enabled() -> bool:
    """The option resume_hooks: on unless false/0/no/off."""
    return option("resume_hooks", "true").strip().lower() not in OFF


def _commands(node: Any) -> list[str]:
    if isinstance(node, dict):
        found = [node["command"]] if isinstance(node.get("command"), str) else []
        return found + [c for v in node.values() for c in _commands(v)]
    if isinstance(node, list):
        return [c for v in node for c in _commands(v)]
    return []


def personal(kind: str) -> bool:
    """True when the user's settings.json registers the personal hook for this job (the sos hook steps back)."""
    base = os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude")
    try:
        settings = json.loads(
            (Path(base) / "settings.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return False
    hooks = settings.get("hooks") if isinstance(settings, dict) else None
    return any(PERSONAL[kind] in c for c in _commands(hooks))


def device() -> str:
    """SOS_DEVICE when it is a short plain word, else the operating system: mac, linux or windows."""
    own = os.environ.get("SOS_DEVICE", "")
    if DEVICE_OK.fullmatch(own):
        return own
    return next(
        (name for prefix, name in PLATFORMS if sys.platform.startswith(prefix)), "linux"
    )


def data_dir() -> Path | None:
    root = os.environ.get("CLAUDE_PLUGIN_DATA")
    return Path(root) / "resume" if root else None


def read_input() -> dict[str, Any] | None:
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def project_of(data: dict[str, Any]) -> Path | None:
    raw = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or ""
    path = Path(str(raw)) if raw else None
    return path if path is not None and path.is_dir() else None


def inner_of(text: str) -> str | None:
    if START not in text or END not in text.split(START, 1)[1]:
        return None
    return text.split(START, 1)[1].split(END, 1)[0]


def _legacy(lines: list[str]) -> tuple[Section, ...]:
    legacy = LEGACY.search(lines[0]) if lines else None
    if not legacy:  # unknown shape: nothing that can be attributed to a session
        return ()
    body = "\n".join(lines[1:]).strip("\n").splitlines()
    heading = f"### 세션 {legacy.group(2)} · {legacy.group(1)} 저장 (/clear)"
    return (
        Section(
            legacy.group(2),
            "legacy-" + legacy.group(1).replace(" ", "T"),
            None,
            (heading, "", *body),
        ),
    )


def _loose(lines: list[str]) -> tuple[Section, ...]:
    """Lines no session owns (a bare list, unknown text), less the block's own title: one section kept as it is."""
    body = "\n".join(line for line in lines if not BLOCK_TITLE.match(line)).strip("\n")
    return (Section("", "", None, tuple(body.splitlines())),) if body.strip() else ()


def sections_in(inner: str) -> tuple[Section, ...]:
    """Split the text between the markers into per-session sections; the block's own title is dropped.

    Text before the first session marker, or a block with no marker that is not the old single-list form, is kept
    as one loose section, so a save never wipes what it cannot attribute to a session.
    """
    lines = inner.strip("\n").splitlines()
    first = next((i for i, line in enumerate(lines) if SECTION.match(line)), None)
    if first is None:
        return _legacy(lines) if lines and LEGACY.search(lines[0]) else _loose(lines)
    out: list[Section] = list(_loose(lines[:first]))
    head: re.Match[str] | None = None
    body: list[str] = []
    for line in [*lines[first:], None]:
        mark = SECTION.match(line) if line is not None else None
        if line is None or mark:
            if head:
                out.append(
                    Section(
                        head.group(1),
                        head.group(2),
                        head.group(3),
                        tuple(body),
                        head.group(0),
                    )
                )
            head, body = mark, []
        elif head:
            body.append(line)
    return tuple(out)


def visible(sections: tuple[Section, ...], dev: str) -> tuple[Section, ...]:
    """Sections this device may be handed: its own and unmarked ones."""
    return tuple(s for s in sections if s.device in (None, dev))


def read_sections(handoff: Path) -> tuple[Section, ...]:
    try:
        inner = inner_of(handoff.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ()
    return sections_in(inner) if inner is not None else ()


def clipped(
    sections: tuple[Section, ...],
) -> tuple[list[str], tuple[Section, ...], bool]:
    """The sections' lines up to CAP bytes on whole lines, the sections that fit whole, and whether it was cut."""
    out: list[str] = []
    whole: list[Section] = []
    used = 0
    for section in sections:
        for line in section.lines():
            used += len(line.encode("utf-8")) + 1
            if used > CAP:
                return out, tuple(whole), True
            out.append(line)
        whole.append(section)
    return out, tuple(whole), False


def list_message(
    handoff: Path, sections: tuple[Section, ...]
) -> tuple[str, tuple[Section, ...]] | None:
    """The framed list a new conversation gets from these sections and the session sections it holds whole (loose
    content is shown but never recorded), or None when no section has a numbered item."""
    if not any(s.has_items() for s in sections):
        return None
    lines, whole, cut = clipped(sections)
    text = [
        "",
        "--- 저장된 열린 작업 (HANDOFF.md open-tasks 표식 사이, 이 기기 목록) ---",
        *lines,
    ]
    if cut:
        text.append(
            f"(목록이 길어 {CAP}바이트에서 잘렸다. 나머지는 {handoff} 의 open-tasks 표식 사이를 읽는다. "
            "세션 표시 줄 <!-- open-tasks:session … --> 은 목록의 끝이 아니다.)"
        )
    text.append("--- 목록 끝 ---")
    return "\n".join(text), tuple(s for s in whole if not s.loose)


def own_sections(handoff: Path) -> tuple[Section, ...]:
    """The sections this device may be handed from the file."""
    return visible(read_sections(handoff), device())


def _shown_file() -> Path | None:
    folder = data_dir()
    return folder / "shown.tsv" if folder else None


def _rows() -> list[list[str]] | None:
    """The shown record's rows; [] when there is none yet, None when it cannot be read."""
    path = _shown_file()
    if path is None or not path.exists():
        return [] if path is not None else None
    try:
        return [
            row.split("\t")
            for row in path.read_text(encoding="utf-8").splitlines()
            if row.count("\t") == 4
        ]
    except (OSError, ValueError):
        return None


def shown_to(sid: str, handoff: Path) -> set[tuple[str, str, str]] | None:
    """(section id, saved, device) of the sections this session was handed from this file; None when the record cannot be read."""
    rows = _rows()
    where = str(handoff.resolve())
    return (
        None
        if rows is None
        else {(r[2], r[3], r[4]) for r in rows if r[0] == sid and r[1] == where}
    )


def shown_anywhere(handoff: Path) -> set[tuple[str, str, str]] | None:
    rows = _rows()
    where = str(handoff.resolve())
    return None if rows is None else {(r[2], r[3], r[4]) for r in rows if r[1] == where}


def flock(handle: Any) -> None:
    """Hold an exclusive lock on an open file where the system has fcntl (not on native Windows: no lock)."""
    try:
        import fcntl
    except ImportError:
        return
    fcntl.flock(handle, fcntl.LOCK_EX)


def record_shown(sid: str, handoff: Path, sections: tuple[Section, ...]) -> None:
    """Append what this session was handed; keep the last SHOWN_KEEP rows. Best effort."""
    path = _shown_file()
    if path is None or not sections:
        return
    where = str(handoff.resolve())
    with contextlib.suppress(OSError, ValueError):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path.parent / ".shown.lock", "w") as lock:
            flock(lock)
            old = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
            new = [
                *old,
                *("\t".join((sid, where, *s.key)) for s in sections if not s.loose),
            ][-SHOWN_KEEP:]
            tmp = path.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text("\n".join(new) + "\n", encoding="utf-8")
            os.replace(tmp, path)


def claim(sid: str, who: str) -> tuple[str, bool] | None:
    """(who hands the saved list to this conversation, whether this call settled it): the first to ask has it. One
    file per session, made atomically, so of two hooks running side by side one wins. None when it cannot be told."""
    folder = data_dir()
    if folder is None or not sid:
        return None
    path = folder / "claims" / hashlib.sha256(sid.encode("utf-8")).hexdigest()
    new = False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(FileExistsError):
            tmp = path.with_name(f"{path.name}.{os.getpid()}")
            tmp.write_text(who, encoding="utf-8")
            try:
                os.link(tmp, path)  # fails when it is there: never seen half written
                new = True
            finally:
                tmp.unlink()
            for old in path.parent.iterdir():
                with contextlib.suppress(OSError):
                    if time.time() - old.stat().st_mtime > CLAIM_DAYS * 86400:
                        old.unlink()
        return path.read_text(encoding="utf-8"), new
    except (OSError, ValueError):
        return None


def log(hook: str, sid: str, decision: str) -> None:
    """One decision line in resume.log; no prompt text. Best effort."""
    folder = data_dir()
    if folder is None:
        return
    with contextlib.suppress(OSError):
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / "resume.log", "a", encoding="utf-8") as fh:
            fh.write(
                f"{time.strftime('%Y-%m-%dT%H:%M:%S%z')} {hook} {sid[:8]} {decision}\n"
            )


def log_error(hook: str, exc: BaseException) -> None:
    folder = data_dir()
    if folder is None:
        return
    with contextlib.suppress(OSError):
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / "errors.log", "a", encoding="utf-8") as fh:
            fh.write(
                f"{time.strftime('%Y-%m-%dT%H:%M:%S%z')} {hook}: {type(exc).__name__}: {exc}\n"
            )
