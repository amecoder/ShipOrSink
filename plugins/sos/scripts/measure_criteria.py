"""The 「완료 기준요건」 table of a MEASURE.md: read it, check each row, run its commands, draw the result table.

Used by measure-check.py (`criteria`, and `design` for the row check). Template: references/measure.md.

Rows look like `| K3 (AC-05) | 기준요건 | `command` | exit 0 · 출력에 「DONE」 |`. A command runs without a shell,
split with POSIX shlex, from the git root of the MEASURE.md: shell syntax outside quotes makes the row a row
error and the row never runs. A bad row never stops the others. Output is streamed and never held whole: the
wanted texts are searched across chunk borders and only the tail is kept for the last line.
"""

from __future__ import annotations

import contextlib
import os
import re
import selectors
import shlex
import signal
import subprocess
import time
import unicodedata
from dataclasses import dataclass, field, replace
from pathlib import Path

REQUIRED = ("#", "기준요건", "확인 명령", "통과 기준")
RESULT_COL = "결과"
AC = r"AC-(?:[1-9]\d{2,}|\d\d)"  # AC-01 … AC-99, AC-100 and on; AC-010 is no number of a SPEC
ROW_ID = re.compile(rf"^K(\d+)(?:\s*\(\s*(전체|{AC}(?:\s*,\s*{AC})*)\s*\))?$")
WHOLE = "전체"  # a feature-wide row: counts only when every AC named in the table is in scope
AC_ID = re.compile(AC)
CODE = re.compile(r"^`([^`]+)`$")
EXIT_RULE = re.compile(r"^exit\s+(\d+)$")
# the searched text runs from the first 「 to the last 」 of the condition: it may hold 「 and 」 itself
OUT_RULE = re.compile(r"^출력에\s*「(.+)」$")
SEP_CELL = re.compile(r"^:?-+:?$")
NO_COMMAND = ("", "—", "-")
MANUAL = "수동"
ENV_PREFIX = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
OUTSIDE_QUOTES = set("|;&<>()$`*?[")
INSIDE_DOUBLE = set("$`")
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-_]")
CHUNK = 65536
TAIL = 8192
LAST_LINE_MAX = 120
GRACE = 1.0  # seconds to keep reading after the command exited (a child may still hold the pipe)
RULE_HELP = (
    "통과 기준은 `exit N`, `출력에 「글」`, 이것들을 ` · ` 로 이은 것, 또는 `수동` 이다"
)


class TableError(Exception):
    """The table cannot be read at all (exit 2)."""


@dataclass(frozen=True)
class Rule:
    exit: int | None = None
    texts: tuple[str, ...] = ()
    manual: bool = False


@dataclass(frozen=True)
class Row:
    cells: tuple[
        str, str, str, str, str
    ]  # 번호, 기준요건, 확인 명령, 통과 기준, 결과 — raw cell text
    rid: str = ""
    acs: tuple[str, ...] = ()
    argv: tuple[str, ...] = ()
    rule: Rule | None = None
    problem: str | None = None
    whole: bool = False


@dataclass
class Outcome:
    rc: int | None = None
    timed_out: bool = False
    error: str | None = None
    found: list[bool] = field(default_factory=list)
    last: str = ""


def split_cells(line: str) -> list[str]:
    """Cells of a table line; `\\|` is no border."""
    body = line.strip()
    body = body[1:] if body.startswith("|") else body
    body = body[:-1] if body.endswith("|") and not body.endswith("\\|") else body
    return [c.strip() for c in re.split(r"(?<!\\)\|", body)]


FENCE = re.compile(r"^\s*(`{3,}|~{3,})")


def table_lines(body: str) -> list[str]:
    """Every `|` line of the section outside fenced code: a blank line or a note between rows drops no row,
    and an example table inside ``` or ~~~ is no row. (HTML comments are gone before: measure-check.py
    strips them outside inline code.)"""
    out: list[str] = []
    fence = ""
    for line in body.splitlines():
        m = FENCE.match(line)
        if fence:
            # only a fence of the same character, at least as long, with nothing after it closes the block
            if (
                m
                and m.group(1)[0] == fence[0]
                and len(m.group(1)) >= len(fence)
                and not line.strip()[len(m.group(1)) :]
            ):
                fence = ""
            continue
        if m:
            fence = m.group(1)
            continue
        if line.strip().startswith("|"):
            out.append(line)
    return out


def columns(header: list[str]) -> dict[str, int]:
    index = {name: i for i, name in enumerate(header)}
    missing = [n for n in REQUIRED if n not in index]
    if missing:
        raise TableError(f"표 머리 줄에 빠진 칸: {', '.join(missing)}")
    return index


def parse(body: str) -> list[Row]:
    """Rows of the 「완료 기준요건」 section body; TableError when the table itself is unreadable."""
    lines = table_lines(body)
    if not lines:
        raise TableError("「완료 기준요건」 절에 표가 없어")
    index = columns(split_cells(lines[0]))
    if len(lines) < 2 or not all(SEP_CELL.match(c) for c in split_cells(lines[1])):
        raise TableError("「완료 기준요건」 표의 둘째 줄이 나누는 줄(|---|)이 아니야")
    if len(lines) < 3:
        raise TableError("「완료 기준요건」 표에 기준요건 줄이 없어")
    rows: list[Row] = []
    seen: set[str] = set()
    for line in lines[2:]:
        row = parse_row(split_cells(line), index)
        if row.rid and row.rid in seen and row.problem is None:
            row = Row(
                row.cells, row.rid, row.acs, problem=f"같은 번호 {row.rid} 가 또 있어"
            )
        seen.add(row.rid)
        rows.append(row)
    return rows


def parse_row(raw: list[str], index: dict[str, int]) -> Row:
    def get(name: str) -> str:
        i = index.get(name)
        return raw[i] if i is not None and i < len(raw) else ""

    cells = (
        get("#"),
        get("기준요건"),
        get("확인 명령"),
        get("통과 기준"),
        get(RESULT_COL),
    )
    m = ROW_ID.match(cells[0])
    if not m:
        return Row(
            cells,
            problem=f"번호 「{cells[0]}」 는 K1, K2 … 꼴이 아니야(AC 는 `K3 (AC-05)`, 기능 전체는 `K9 (전체)`)",
        )
    rid = f"K{m.group(1)}"
    acs = tuple(AC_ID.findall(m.group(2) or ""))
    return replace(parse_body(cells, raw, rid, acs), whole=m.group(2) == WHOLE)


def parse_body(
    cells: tuple[str, str, str, str, str],
    raw: list[str],
    rid: str,
    acs: tuple[str, ...],
) -> Row:
    """The row's rule and command, once its number is read."""
    if len(raw) < len(REQUIRED):
        return Row(cells, rid, acs, problem="칸 수가 머리 줄보다 적어")
    rule, why = parse_rule(cells[3])
    if rule is None:
        return Row(cells, rid, acs, problem=why)
    if rule.manual:
        return Row(cells, rid, acs, rule=rule)
    argv, why = parse_command(cells[2])
    if why:
        return Row(cells, rid, acs, rule=rule, problem=why)
    return Row(cells, rid, acs, argv=argv, rule=rule)


def parse_rule(cell: str) -> tuple[Rule | None, str]:
    text = cell.replace("\\|", "|").strip()
    if text == MANUAL:
        return Rule(manual=True), ""
    exits: list[int] = []
    texts: list[str] = []
    for part in split_rule(text):
        e, o = EXIT_RULE.match(part), OUT_RULE.match(part)
        if e and int(e.group(1)) <= 255:
            exits.append(int(e.group(1)))
        elif o and o.group(1):
            texts.append(o.group(1))
        elif part == MANUAL:
            return None, "`수동` 은 다른 통과 기준과 함께 쓰지 않는다"
        else:
            return None, f"통과 기준 「{part}」 를 읽을 수 없어 — {RULE_HELP}"
    if len(exits) > 1:
        return None, "`exit N` 은 한 번만 쓴다"
    return Rule(exit=exits[0] if exits else None, texts=tuple(texts)), ""


def split_rule(text: str) -> list[str]:
    """Conditions joined by 「·」. A piece that opened a 「 but does not end with 」 yet takes the next pieces
    back, so a 「·」 inside the searched text (「가·나」) or a text that starts with 「 (「「오류」) stays whole."""
    parts: list[str] = []
    for piece in text.split("·"):
        if parts and "「" in parts[-1] and not parts[-1].rstrip().endswith("」"):
            parts[-1] += "·" + piece
        else:
            parts.append(piece)
    return [p.strip() for p in parts]


def parse_command(cell: str) -> tuple[tuple[str, ...], str]:
    m = CODE.match(cell.strip())
    if not m:
        return (), "확인 명령은 인라인 코드(`…`) 하나로 쓴다"
    cmd = m.group(1).replace("\\|", "|").strip()
    special = shell_syntax(cmd)
    if special:
        return (), (
            f"셸 문법 「{special}」 이 따옴표 밖에 있어 — 명령은 셸 없이 돈다. "
            "셸이 필요하면 `bash -c '…'` 로 쓴다"
        )
    try:
        argv = tuple(shlex.split(cmd))
    except ValueError:
        return (), "명령의 따옴표가 닫히지 않았어"
    if not argv:
        return (), "확인 명령이 비었어"
    if ENV_PREFIX.match(argv[0]):
        return (
            (),
            "셸 문법(맨 앞 `이름=값`) — 셸 없이 도니 `env 이름=값 명령` 으로 쓴다",
        )
    return argv, ""


def shell_syntax(cmd: str) -> str | None:
    """The first character a shell would treat specially outside quotes (in double quotes: $ and `)."""
    quote = ""
    escaped = False
    word_start = True
    for ch in cmd:
        if escaped:
            escaped, word_start = False, False
            continue
        if quote == "'":
            quote = "" if ch == "'" else quote
            continue
        if ch == "\\":
            escaped = True
            continue
        if quote == '"':
            if ch in INSIDE_DOUBLE:
                return ch
            quote = "" if ch == '"' else quote
            continue
        if ch in "'\"":
            quote, word_start = ch, False
            continue
        if ch in OUTSIDE_QUOTES or (word_start and ch in "~#"):
            return ch
        word_start = ch.isspace()
    return None


def git_root(path: Path) -> Path | None:
    """The work tree holding `path`. A file inside a .git folder (quick mode's $DONE_DIR) belongs to the
    repository whose work tree the current folder is in, which is where quick mode runs. Anything else
    outside a work tree has no root: its commands are not run."""
    top = git_out(path.parent, "--show-toplevel")
    if top:
        return Path(top)
    if git_out(path.parent, "--is-inside-git-dir") == "true":
        top = git_out(Path.cwd(), "--show-toplevel")
        return Path(top) if top else None
    return None


def git_out(folder: Path, flag: str) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", str(folder), "rev-parse", flag],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout.strip() if proc.returncode == 0 else ""


class Scan:
    """Search texts across chunk borders and keep only the output tail."""

    def __init__(self, texts: tuple[str, ...]) -> None:
        self.wanted = [t.encode("utf-8") for t in texts]
        self.found = [False] * len(self.wanted)
        self.keep = max((len(w) for w in self.wanted), default=1) - 1
        self.carry = b""
        self.tail = b""

    def feed(self, chunk: bytes) -> None:
        buf = self.carry + chunk
        self.found = [
            f or w in buf for f, w in zip(self.found, self.wanted, strict=True)
        ]
        self.carry = buf[-self.keep :] if self.keep else b""
        self.tail = (self.tail + chunk)[-TAIL:]


def stop_group(proc: subprocess.Popen[bytes]) -> None:
    """End the command's process group: TERM, then KILL after a second if anything is left."""
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(proc.pid, 0)
        os.killpg(proc.pid, signal.SIGTERM)
        end = time.monotonic() + 1.0
        while time.monotonic() < end:
            proc.poll()
            os.killpg(proc.pid, 0)  # raises when the group is gone
            time.sleep(0.05)
        os.killpg(proc.pid, signal.SIGKILL)


def run_row(
    argv: tuple[str, ...], root: Path, limit: float, texts: tuple[str, ...]
) -> Outcome:
    """Run one command without a shell; stream its output; stop it at `limit` seconds."""
    try:
        proc = subprocess.Popen(
            list(argv),
            cwd=root,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    except (OSError, ValueError) as e:
        return Outcome(error=f"실행할 수 없음: {argv[0]} ({type(e).__name__})")
    scan = Scan(texts)
    deadline = time.monotonic() + limit
    rc = read_until(proc, scan, deadline)
    stop_group(proc)
    if proc.stdout:
        proc.stdout.close()
    if rc is None:
        proc.wait()
        return Outcome(timed_out=True, found=scan.found, last=last_line(scan.tail))
    return Outcome(rc=rc, found=scan.found, last=last_line(scan.tail))


def read_until(
    proc: subprocess.Popen[bytes], scan: Scan, deadline: float
) -> int | None:
    """Read output until EOF, or GRACE after the command exits; the exit code, None on timeout."""
    assert proc.stdout is not None
    fd = proc.stdout.fileno()
    rc: int | None = None
    with selectors.DefaultSelector() as sel:
        sel.register(fd, selectors.EVENT_READ)
        while True:
            now = time.monotonic()
            if rc is None and proc.poll() is not None:
                rc = exit_code(proc.returncode)
                deadline = min(deadline, now + GRACE)
            if now >= deadline:
                return rc
            if not sel.select(min(deadline - now, 0.2)):
                continue
            chunk = os.read(fd, CHUNK)
            if not chunk:
                return rc if rc is not None else wait_exit(proc, deadline)
            scan.feed(chunk)


def wait_exit(proc: subprocess.Popen[bytes], deadline: float) -> int | None:
    """Output closed, the command may still run: wait for it only until the deadline (None: timed out)."""
    try:
        return exit_code(proc.wait(timeout=max(0.0, deadline - time.monotonic())))
    except subprocess.TimeoutExpired:
        return None


def exit_code(returncode: int) -> int:
    return 128 - returncode if returncode < 0 else returncode


def last_line(tail: bytes) -> str:
    text = ANSI.sub("", tail.decode("utf-8", "replace"))
    lines = [x for x in text.splitlines() if x.strip()]
    if not lines:
        return ""
    line = "".join(c for c in lines[-1] if unicodedata.category(c) != "Cc").strip()
    return line if len(line) <= LAST_LINE_MAX else line[:LAST_LINE_MAX] + "…"


def escape(text: str) -> str:
    """Text from a command's output, safe inside a table cell and a <details> block."""
    text = "".join(c for c in text if unicodedata.category(c) != "Cc")
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("|", "\\|")
    )


def cell_text(text: str) -> str:
    """sos's own words inside a cell: only the border character is escaped."""
    return re.sub(r"(?<!\\)\|", r"\\|", text)


def judge(row: Row, out: Outcome, limit: float) -> tuple[bool, str]:
    """(PASS or not, the evidence after 「PASS — 」 / 「FAIL — 」)."""
    assert row.rule is not None
    if out.error:
        return False, escape(out.error)
    tail = f"끝 줄 「{escape(out.last)}」" if out.last else "끝 줄 없음"
    if out.timed_out:
        return False, f"시간 초과({limit:g}초), {tail}"
    why = []
    if row.rule.exit is not None and out.rc != row.rule.exit:
        why.append(f"exit {out.rc} (기대 exit {row.rule.exit})")
    why += [
        f"출력에 「{escape(t)}」 없음"
        for t, f in zip(row.rule.texts, out.found, strict=True)
        if not f
    ]
    if not why:
        return True, f"exit {out.rc}, {tail}"
    if row.rule.exit is None or out.rc == row.rule.exit:
        why.append(f"exit {out.rc}")
    return False, ", ".join([*why, tail])


def manual_note(row: Row) -> str:
    return row.cells[4] or "수동 — 사람이 적는다"


def static_result(row: Row) -> str:
    if row.problem:
        return cell_text(f"줄 오류: {row.problem}")
    if row.rule and row.rule.manual:
        return manual_note(row)
    return "아직 재지 않음"


def render(rows: list[Row], results: list[str]) -> str:
    out = ["| # | 기준요건 | 확인 명령 | 통과 기준 | 결과 |", "|---|---|---|---|---|"]
    for row, res in zip(rows, results, strict=True):
        out.append("| " + " | ".join([*row.cells[:4], res]) + " |")
    return "\n".join(out)


def table_acs(rows: list[Row]) -> set[str]:
    """ACs of the machine rows: what a (전체) row waits for. A manual row's AC never holds it back."""
    return {a for r in rows if not (r.rule and r.rule.manual) for a in r.acs}


def later(row: Row, acs: set[str] | None, every: set[str]) -> bool:
    """The row belongs to a later task. With `acs` (the ACs in scope): a row naming ACs none of which is in
    scope; a (전체) row while some AC named in the table (`every`) is still out of scope."""
    if acs is None:
        return False
    if row.whole:
        return not every <= acs
    return bool(row.acs) and not set(row.acs) & acs


def later_note(row: Row) -> str:
    if row.whole:
        return "뒤 작업 — 기능 전체 줄이라 표의 AC 가 모두 범위에 들 때 잰다"
    return f"뒤 작업 — {', '.join(row.acs)} 를 맡은 작업이 아직이다"


def run_all(
    rows: list[Row],
    root: Path,
    timeout: float,
    total: float | None,
    acs: set[str] | None,
) -> tuple[list[str], int, int, int]:
    """(result cells, passed, machine rows judged, manual rows)."""
    results: list[str] = []
    passed = judged = manual = 0
    end = None if total is None else time.monotonic() + total
    every = table_acs(rows)
    for row in rows:
        if later(row, acs, every):
            results.append(later_note(row))
            continue
        if row.rule is not None and row.rule.manual and not row.problem:
            manual += 1
            results.append("MANUAL — " + (row.cells[4] or "사람이 적는다"))
            continue
        judged += 1
        if row.problem:
            results.append(cell_text(f"FAIL — 줄 오류: {row.problem}"))
            continue
        limit = timeout if end is None else min(timeout, end - time.monotonic())
        if limit <= 0:
            results.append(f"FAIL — 시간이 남지 않음(--total {total:g}초)")
            continue
        assert row.rule is not None
        ok, why = judge(row, run_row(row.argv, root, limit, row.rule.texts), limit)
        passed += ok
        results.append(("PASS — " if ok else "FAIL — ") + why)
    return results, passed, judged, manual
