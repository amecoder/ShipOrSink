#!/usr/bin/env python3
"""Judge a feature's MEASURE.md (template: references/measure.md) by exit code.

  measure-check.py design <MEASURE.md>   the four design sections are filled
  measure-check.py result <MEASURE.md>   design, and the result section has a re-measured value and one verdict
  measure-check.py table  <MEASURE.md>   print the PR 「가설·검증」 table (exit 1 when the design check fails)

Exit 0 passes; exit 1 means incomplete or unreadable (fail-closed), one reason per stderr line.
The file is only read. The spec, tc, ship skills, quick mode and the stealth gates all call this one script,
so their judgements cannot drift apart.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

DESIGN = ("가설", "기준선", "판정 기준", "측정 방법")
RESULT = "결과"
HEADING = re.compile(r"^##\s+(.+?)\s*$")
COMMENT = re.compile(r"<!--.*?-->", re.S)
PLACEHOLDER = re.compile(r"^\s*(?:[-*]\s*)?(?:<[^<>\n]*>\s*)+$")
INLINE_CODE = re.compile(r"`[^`\n]+`")
DIGIT = re.compile(r"\d")
AC_ID = re.compile(r"\bAC-\d\d\b")
VERDICT = re.compile(r"^\s*(?:[-*]\s*)?\**판정\**\s*:\s*\**\s*(채택|기각)", re.M)


def sections(text: str) -> dict[str, str]:
    """Body of each `## ` section, frontmatter and the `# ` title left out."""
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        end = next((i for i, x in enumerate(lines[1:], 1) if x.strip() == "---"), 0)
        lines = lines[end + 1 :]
    out: dict[str, list[str]] = {}
    name = None
    for line in lines:
        m = HEADING.match(line)
        if m:
            name = m.group(1)
            out.setdefault(name, [])
        elif name is not None:
            out[name].append(line)
    return {k: "\n".join(v) for k, v in out.items()}


def filled(body: str) -> list[str]:
    """Lines that say something: no blank lines, comments or `<…>` placeholders."""
    kept = COMMENT.sub("", body).splitlines()
    return [x for x in kept if x.strip() and not PLACEHOLDER.match(x)]


def outside_code(lines: list[str]) -> str:
    return INLINE_CODE.sub("", "\n".join(lines))


def design_problems(secs: dict[str, str]) -> list[str]:
    out = []
    for name in DESIGN:
        if name not in secs:
            out.append(f"빠진 절: {name}(절이 없음)")
            continue
        lines = filled(secs[name])
        if not lines:
            out.append(f"빠진 절: {name}(비었거나 자리 글뿐)")
        elif name == "기준선":
            if not INLINE_CODE.search("\n".join(lines)):
                out.append("빠진 절: 기준선(명령 없음 — 잰 명령을 `…` 로 적는다)")
            if not DIGIT.search(outside_code(lines)):
                out.append("빠진 절: 기준선(값 없음 — 명령 밖에 잰 숫자를 적는다)")
        elif name == "측정 방법" and not AC_ID.search("\n".join(lines)):
            out.append("빠진 절: 측정 방법(AC 번호 없음 — done.sh 의 AC-NN 을 적는다)")
    return out


def result_problems(secs: dict[str, str]) -> list[str]:
    if RESULT not in secs:
        return [f"빠진 절: {RESULT}(절이 없음)"]
    lines = filled(secs[RESULT])
    if not lines:
        return [f"빠진 절: {RESULT}(비었거나 자리 글뿐)"]
    out = []
    if not DIGIT.search(outside_code(lines)):
        out.append(f"빠진 절: {RESULT}(재측정 값 없음 — 다시 잰 숫자를 적는다)")
    verdicts = set(VERDICT.findall("\n".join(lines)))
    if not verdicts:
        out.append(f"빠진 절: {RESULT}(판정 줄 없음 — `판정: 채택` 또는 `판정: 기각`)")
    elif len(verdicts) > 1:
        out.append(f"빠진 절: {RESULT}(판정이 둘 — 채택과 기각 가운데 하나만 적는다)")
    return out


def cell(body: str) -> str:
    lines = [re.sub(r"^\s*[-*]\s+", "", x).strip() for x in filled(body)]
    return "<br>".join(lines).replace("|", "\\|")


def table(secs: dict[str, str]) -> str:
    rows = ["| 항목 | 내용 |", "|---|---|"]
    for name in (*DESIGN, RESULT):
        rows.append(f"| {name} | {cell(secs.get(name, '')) or '아직 재지 않음'} |")
    return "\n".join(rows)


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in ("design", "result", "table"):
        print(
            "쓰는 법: measure-check.py design|result|table <MEASURE.md>",
            file=sys.stderr,
        )
        return 1
    cmd, path = argv
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        print(
            f"MEASURE.md 를 읽을 수 없어: {path} ({type(e).__name__})", file=sys.stderr
        )
        return 1
    secs = sections(text)
    problems = design_problems(secs)
    if cmd == "result":
        problems += result_problems(secs)
    if problems:
        print(f"[sos 측정 검사] {path}", file=sys.stderr)
        for p in problems:
            print(p, file=sys.stderr)
        return 1
    if cmd == "table":
        print(table(secs))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
