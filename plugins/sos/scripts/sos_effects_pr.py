from __future__ import annotations

# The 「## 백엔드 증거」 section of the PR body evidence region, drawn from the
# effects result (sos_effects.py run), and the merge gate's effects check.
#
#   <!-- sos:evidence:start -->
#   ## 화면 증거 …                  (sos_evidence_pr, when the screen has one)
#   ## 백엔드 증거
#   기록한 커밋 `<HEAD 12>` · AC 2개, 차이 7줄, 새 의존 1
#   ### 효과 기록                   a table per AC (30 rows, then 「… 차이 n줄 더」),
#                                   or 「이유: …」 for a SKIP
#   ### 의존 그래프                 ```mermaid flowchart, or 「새로 생긴 의존 없음」
#   ### 트레이스 흐름               ```mermaid sequenceDiagram per AC, or its note
#   <!-- sos:evidence:end -->
#
# The section is plain text (no attachment): verify draws it again from the
# result and wants the same text, line ends \r\n read as \n. Only what the
# result holds goes in, and the result is already masked (sos_effects_diff).
# Every value is escaped so that it stays text: table cells cannot close the
# row, start a fence, open an HTML tag or comment, mention someone or link; the
# Mermaid text cannot close its fence or carry a region marker. A result that
# does not have the shape run writes is refused, never half drawn. Whitespace
# stays visible in values (runs of spaces as &nbsp;, invisible characters as
# \uXXXX or \UXXXXXXXX at a fixed width, a backslash of the text itself
# doubled, a cut value with the sha256 of the whole), so two different values
# never draw the same cell. A lone surrogate (a JSON \ud800 escape) can never
# be written as UTF-8: utf8_safe turns it into that escape as text before run
# writes the result, and the digest hashes ASCII JSON.
#
# A PASS or SKIP counts only when `sos_effects.py run` wrote it: run stores
# "recorder": {"by": "sos_effects.py run", "digest": <sha256 of the result
# without "at" and "recorder">}, and a PASS holds at least one AC. A result
# written with `sos_results.py record`, or edited after the run, has no
# matching digest. Accepted limit: the digest takes no secret, so someone who
# writes the whole file by hand and computes it is not told apart; it stops
# the record command and edits, not a forger (as the screen evidence's file
# hashes).

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Callable

from sos_evidence_pr import (  # pyright: ignore[reportMissingImports]  # a sibling in scripts/
    BACKEND_HEADING,
    END,
    START,
    clean_title,
    pr_state,
)
from sos_results import read_result, write_result  # pyright: ignore[reportMissingImports]

CHECK = "effects"
RECORDER = "sos_effects.py run"
STATUSES = frozenset({"PASS", "FAIL", "SKIP", "ERROR", "N/A"})
SHAPE = "효과 결과 형식이 맞지 않아"
NO_SCRIPT = "건너뜀: effects.sh 없음"
MAX_ROWS = 30
CELL_MAX = 60
SHOWN = frozenset({"PASS", "SKIP"})
AC_RE = re.compile(r"^AC-[0-9]+$")
SHA_RE = re.compile(r"^[0-9a-f]{40,64}$")
BASE_NOTE = {"없음": "변경 전 없음", "실패": "변경 전 실패"}
# HTML and Markdown that a value could use to leave its cell or its line
ESCAPES = str.maketrans(
    {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        "|": "&#124;",
        "\\": "&#92;",
        "`": "&#96;",
        "*": "&#42;",
        "~": "&#126;",
        "[": "&#91;",
        "]": "&#93;",
        "#": "&#35;",
        "@": "&#64;",
        "!": "&#33;",
    }
)
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f\u2028\u2029]+")


class ResultError(ValueError):
    """The effects result cannot be drawn (or must not be: FAIL, ERROR)."""


def esc(text: str) -> str:
    """One line of inert text: control characters become a space, markup an entity."""
    return visible(" ".join(CONTROL_RE.sub(" ", text).split())).translate(ESCAPES)


def utf8_text(text: str) -> str:
    """text that UTF-8 can hold: a lone surrogate becomes its escape as text."""
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


def utf8_safe(v: Any) -> Any:
    """v (from JSON) with every string, keys too, made UTF-8 safe (utf8_text)."""
    if isinstance(v, str):
        return utf8_text(v)
    if isinstance(v, dict):
        return {utf8_safe(k): utf8_safe(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [utf8_safe(x) for x in v]
    return v


INVISIBLE = frozenset({"Zs", "Zl", "Zp", "Cc", "Cf", "Co", "Cs", "Cn"})
SPACES_RE = re.compile(r"^ +| +$| {2,}")


def _visible(ch: str, raw: bool) -> str:
    if raw and ch == "\\":
        return "\\\\"
    if ch != " " and unicodedata.category(ch) in INVISIBLE:
        code = ord(ch)
        return f"\\u{code:04x}" if code <= 0xFFFF else f"\\U{code:08x}"
    return ch


def visible(text: str, raw: bool = True) -> str:
    """Invisible characters as fixed-width escapes; with raw, the text's own
    backslashes doubled (JSON text has them doubled already)."""
    return "".join(_visible(ch, raw) for ch in text)


def shown(text: str, raw: bool = True) -> str:
    """text as one cell that keeps every difference: no space collapsed, nothing invisible."""
    text = visible(text, raw)
    if len(text) > CELL_MAX:
        whole = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]
        text = f"{text[: CELL_MAX - 1]}… (sha256 {whole})"
    text = text.translate(ESCAPES)
    return SPACES_RE.sub(lambda m: "&nbsp;" * len(m.group(0)), text)


def cell(value: Any) -> str:
    return shown(json.dumps(value, ensure_ascii=False), raw=False)


def digest(result: dict[str, Any]) -> str:
    """sha256 of the result without its time and its recorder mark."""
    kept = {k: v for k, v in result.items() if k not in ("at", "recorder")}
    # ASCII JSON: a lone surrogate is hashed as its escape, never encoded
    text = json.dumps(kept, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def recorder_mark(result: dict[str, Any]) -> dict[str, str]:
    """The "recorder" field run adds to the result it writes."""
    return {"by": RECORDER, "digest": digest(result)}


def shape_problem(result: dict[str, Any]) -> str | None:
    """Why a PASS or SKIP result is not one that run wrote, or its shape is off; None when fine."""
    status = result.get("status")
    if not isinstance(status, str) or status not in STATUSES:
        return f"{SHAPE}(status). sos_effects.py run 으로 다시 기록해."
    if not isinstance(result.get("details", []), list):
        return f"{SHAPE}(details). sos_effects.py run 으로 다시 기록해."
    if status not in SHOWN:
        return None
    mark = result.get("recorder")
    try:
        want = recorder_mark(result)
    except (TypeError, ValueError, RecursionError):
        return f"{SHAPE}(해시를 낼 수 없는 값). sos_effects.py run 으로 다시 기록해."
    if not isinstance(mark, dict) or mark != want:
        return "이 효과 결과는 sos_effects.py run 이 쓴 것이 아니야(기록 표시가 없거나 맞지 않아). sos_effects.py run 으로 다시 기록해."
    acs = result.get("acs")
    if status == "PASS" and (not isinstance(acs, list) or not acs):
        return "효과 결과가 PASS 인데 AC 가 없어. sos_effects.py run 으로 다시 기록해."
    return None


def _text(v: Any, what: str) -> str:
    if not isinstance(v, str):
        raise ResultError(f"효과 결과의 {what} 가 글이 아니야.")
    return v


def _row(row: Any, base_state: str) -> str:
    if not isinstance(row, dict):
        raise ResultError("효과 결과의 차이 줄이 객체가 아니야.")
    section = esc(_text(row.get("section"), "칸 이름"))
    path = row.get("path")
    if path is None:
        return f"| {section} | 차이 없음 | | |"
    where = shown(_text(path, "자리"))
    if row.get("masked") is True:
        return f"| {section} | {where} | — | 가린 값이 바뀌었어 |"
    if base_state in BASE_NOTE:
        before = BASE_NOTE[base_state]
    else:
        before = cell(row["before"]) if "before" in row else "(없음)"
    after = cell(row["after"]) if "after" in row else "(없음)"
    return f"| {section} | {where} | {before} | {after} |"


def _ac_id(ac: Any) -> str:
    if not isinstance(ac, dict) or not AC_RE.match(str(ac.get("id", ""))):
        raise ResultError("효과 결과의 AC 항목이 맞지 않아.")
    return str(ac["id"])


def _table(ac: Any) -> list[str]:
    ident = _ac_id(ac)
    rows = ac.get("rows")
    if not isinstance(rows, list):
        raise ResultError("효과 결과의 차이 줄 목록이 목록이 아니야.")
    title = esc(clean_title(_text(ac.get("scenario", ""), "시나리오 이름")))
    state = _text(ac.get("base_state", "ok"), "변경 전 상태")
    lines = ["", f"#### {ident}" + (f" — {title}" if title else ""), ""]
    lines += ["| 칸 | 자리 | 바꾸기 전 | 바꾼 뒤 |", "|---|---|---|---|"]
    lines += [_row(r, state) for r in rows[:MAX_ROWS]]
    if len(rows) > MAX_ROWS:
        lines += ["", f"… 차이 {len(rows) - MAX_ROWS}줄 더"]
    return lines


def mermaid(text: Any) -> list[str]:
    """A fenced Mermaid block whose text can close neither the fence nor the region."""
    body = _text(text, "그림")
    body = body.replace("`", "'").replace("<!--", "<!-\u200b-")
    lines = [ln.rstrip() for ln in body.replace("\r\n", "\n").split("\n")]
    # a line of its own heading would cut the region where it is looked for
    lines = [f"  {ln}" if ln.lstrip().startswith("#") else ln for ln in lines]
    return ["```mermaid", *lines, "```"]


def _deps(result: dict[str, Any]) -> list[str]:
    deps = result.get("deps")
    if deps is None:
        return []
    if not isinstance(deps, dict):
        raise ResultError("효과 결과의 의존 그래프가 객체가 아니야.")
    lines = ["", "### 의존 그래프", ""]
    if deps.get("mermaid"):
        return lines + mermaid(deps["mermaid"])
    return lines + [esc(_text(deps.get("note", "새로 생긴 의존 없음"), "의존 메모"))]


def _trace(ac: Any) -> list[str]:
    ident = _ac_id(ac)
    tr = ac.get("trace")
    if not isinstance(tr, dict):
        raise ResultError("효과 결과의 트레이스가 객체가 아니야.")
    lines = ["", f"#### {ident}", ""]
    if tr.get("mermaid"):
        lines += mermaid(tr["mermaid"])
        hidden = tr.get("hidden")
        if isinstance(hidden, int) and not isinstance(hidden, bool) and hidden > 0:
            lines += ["", f"… 화살표 {hidden}개 더"]
        return lines
    return lines + [esc(_text(tr.get("note", ""), "트레이스 메모"))]


def _details(result: dict[str, Any]) -> list[str]:
    details = result.get("details") or []
    if not isinstance(details, list):
        raise ResultError("효과 결과의 details 가 목록이 아니야.")
    return [esc(str(d)) for d in details]


def _draw(result: dict[str, Any]) -> str:
    head = _text(result.get("head"), "HEAD")
    if not SHA_RE.match(head):
        raise ResultError("효과 결과의 HEAD 가 커밋 해시가 아니야.")
    details = _details(result)
    lines = [BACKEND_HEADING, ""]
    lines.append(
        f"기록한 커밋 `{head[:12]}` · {details[0] if details else ''}".rstrip(" ·")
    )
    lines += ["", "### 효과 기록"]
    acs = result.get("acs") or []
    if not isinstance(acs, list):
        raise ResultError("효과 결과의 acs 가 목록이 아니야.")
    if result.get("status") == "SKIP" or not acs:
        lines += ["", f"이유: {'; '.join(details) or esc(str(result.get('status')))}"]
    for ac in acs:
        lines += _table(ac)
    lines += _deps(result)
    if acs:
        lines += ["", "### 트레이스 흐름"]
        for ac in acs:
            lines += _trace(ac)
    return "\n".join(lines)


def render_section(result: dict[str, Any]) -> str | None:
    """The section for a PASS or SKIP result; None for N/A. ResultError otherwise."""
    why = shape_problem(result)
    if why is not None:
        raise ResultError(why)
    status = result.get("status")
    if status == "N/A":
        return None
    if status not in SHOWN:
        raise ResultError(
            f"효과 결과가 {status} 야. sos:done 으로 돌아가 고친 뒤 sos_effects.py run 으로 다시 기록해."
        )
    try:
        return utf8_text(_draw(result))
    except ResultError:
        raise
    except (KeyError, TypeError, AttributeError, ValueError, IndexError) as e:
        raise ResultError(f"효과 결과의 형식이 맞지 않아({type(e).__name__}).") from e


def load(store: Path, head: str, base: str) -> dict[str, Any] | None:
    """The effects result of head against base, or None (none, or not for them)."""
    data = read_result(store, CHECK, head, base)
    if data is None or data.get("head") != head or data.get("base") != base:
        return None
    return data


def section_for(store: Path, head: str, base: str) -> str | None:
    """The section body and update put in the region; ResultError when there must be none."""
    data = load(store, head, base)
    return None if data is None else render_section(data)


def found_sections(body: str) -> list[str]:
    """Every backend section inside the one region of body (\r\n read as \n)."""
    text = body.replace("\r\n", "\n")
    if text.count(START) != 1 or text.count(END) != 1:
        return []
    s, e = text.find(START), text.find(END)
    if e < s:
        return []
    lines = text[s + len(START) : e].split("\n")
    marks = [i for i, ln in enumerate(lines) if ln == BACKEND_HEADING]
    ends = [*marks[1:], len(lines)]
    return ["\n".join(lines[a:b]).rstrip("\n") for a, b in zip(marks, ends)]


def section_problems(store: Path, head: str, base: str, body: str) -> list[str]:
    """Why the backend section of body does not match the effects result; [] when it does."""
    found = found_sections(body)
    data = load(store, head, base)
    try:
        want = None if data is None else render_section(data)
    except ResultError as e:
        return [str(e)]
    if want is None:
        return (
            ["효과 결과가 없거나 N/A 인데 본문에 백엔드 증거 절이 있어."]
            if found
            else []
        )
    if not found:
        return ["PR 본문의 증거 영역에 백엔드 증거 절이 없어."]
    if len(found) > 1:
        return [f"백엔드 증거 절이 {len(found)}개야. 하나여야 해."]
    if found[0] != want:
        return [
            "백엔드 증거 절이 효과 결과와 달라. sos:ship 의 update 단계로 영역을 다시 써."
        ]
    return []


def _status_problem(
    data: dict[str, Any] | None,
    head: str,
    script_there: Callable[[dict[str, Any]], bool],
) -> str | None:
    if data is None:
        return f"백엔드 파일을 바꿨는데 이 커밋({head[:12]})의 효과 결과가 없어. sos_effects.py run 으로 기록해."
    why = shape_problem(data)
    if why is not None:
        return why
    status = data.get("status")
    details = (
        [str(d) for d in data.get("details") or []]
        if isinstance(data.get("details"), list)
        else []
    )
    if status == "PASS":
        return None
    if status == "SKIP" and details[:1] == [NO_SCRIPT]:
        if not script_there(data):
            return None
        return "효과 기록 스크립트가 HEAD 에 있는데 결과가 「건너뜀: effects.sh 없음」이야. sos_effects.py run 으로 다시 기록해."
    if status == "N/A":
        return "백엔드 파일을 바꿨는데 효과 결과가 N/A 야(관문이 다시 가름)."
    shown = "; ".join(details[:3])
    return f"백엔드 파일을 바꿨는데 효과 결과가 {status} 야. {shown}".rstrip()


def gate(
    root: Path,
    store: Path,
    head: str,
    base: str,
    pr: int | None,
    changed: bool | None,
    script_there: Callable[[dict[str, Any]], bool],
) -> int:
    """The stealth merge gate's effects check: compare, never record again.

    changed is whether base...head changes a backend file, sorted again by the
    caller so a result written by hand cannot say N/A for a backend change."""
    if changed is None:
        print("effects: 바뀐 파일을 읽지 못했어.")
        return 2
    if not changed:
        write_result(
            store,
            CHECK,
            head,
            base,
            "N/A",
            ["백엔드 파일을 바꾸지 않았어(관문이 다시 가름)."],
        )
        print("effects: N/A — 백엔드 파일을 바꾸지 않았어.")
        return 0
    why = _status_problem(load(store, head, base), head, script_there)
    if why is None and pr is None:
        why = "백엔드 파일을 바꿨는데 PR 번호가 없어 백엔드 증거 절을 대조할 수 없어."
    if why is not None or pr is None:
        print(utf8_text(f"effects: {why}"))
        return 1
    state = pr_state(root, pr)
    if isinstance(state, str):
        print(utf8_text(f"effects: {state}"))
        return 2
    body, pr_head = state
    problems = section_problems(store, head, base, body)
    if pr_head != head:
        problems.insert(
            0,
            f"PR 머리({pr_head[:12] or '?'})가 효과를 기록한 커밋({head[:12]})과 달라.",
        )
    for p in problems:
        print(utf8_text(f"effects: {p}"))
    return 1 if problems else 0
