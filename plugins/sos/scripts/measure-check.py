#!/usr/bin/env python3
"""Judge a feature's MEASURE.md (template: references/measure.md) by exit code.

  measure-check.py design <MEASURE.md>   the four design sections are filled
  measure-check.py result <MEASURE.md>   design, and the result section has a re-measured value and one verdict
  measure-check.py table  <MEASURE.md>   print the PR 「가설·검증」 table (exit 1 when the design check fails)
  measure-check.py criteria <MEASURE.md> [--run] [--timeout S] [--total S] [--acs AC-01,AC-02]
                                         print the 「완료 기준요건」 table; with --run run each check command
                                         (no shell, from the git root) and fill the result column

Exit 0 passes; exit 1 means incomplete or unreadable (fail-closed), one reason per stderr line.
criteria: 0 passes, 1 a row failed or is malformed, 2 the table, the file or the arguments cannot be read.
design also checks the 「완료 기준요건」 rows when that section exists; a document without it only gets a
notice (documents merged before the section existed). The file is only read. The spec, tc, ship skills, quick mode and the stealth gates all call this one script,
so their judgements cannot drift apart.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import NoReturn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import measure_criteria as crit  # noqa: E402  # sys.path above  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

DESIGN = ("가설", "기준선", "판정 기준", "측정 방법")
RESULT = "결과"
CRITERIA = "완료 기준요건"
CRITERIA_NOTICE = (
    "알림: 「완료 기준요건」 절이 없다 — 새 기능은 이 절에 기준요건 표를 쓴다(references/measure.md). "
    "이 절이 생기기 전의 문서라 실패로 보지 않는다"
)
HEADING = re.compile(r"^##\s+(.+?)\s*$")
# an inline code span comes first, so a comment written inside code is kept (it is part of a command)
CODE_OR_COMMENT = re.compile(r"(`[^`\n]*`)|<!--.*?-->", re.S)
PLACEHOLDER = re.compile(r"^\s*(?:[-*]\s*)?(?:<[^<>\n]*>\s*)+$")
INLINE_CODE = re.compile(r"`[^`\n]+`")
DIGIT = re.compile(r"\d")
# A Korean particle may follow the number (AC-01을); AC-010 is another number.
AC_ID = re.compile(rf"(?<![A-Za-z0-9]){crit.AC}(?![0-9A-Za-z])")
# Digits that are names, not measured values: AC numbers, commit hashes (hex with a letter and a digit).
NOT_VALUE = re.compile(
    r"(?<![A-Za-z0-9])AC-\d+|(?<![0-9A-Za-z])(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{7,40}(?![0-9A-Za-z])"
)
VERDICT_LINE = re.compile(r"^\s*(?:[-*]\s*)?\**판정\**\s*:\s*(.*)$", re.M)
VERDICT_WORD = re.compile(r"채택|기각")
UNDECIDED = re.compile(r"(?:채택|기각)\s*(?:/|\||,|·|또는|혹은|or)\s*(?:채택|기각)")


def sections(text: str) -> dict[str, str]:
    """Body of each `## ` section, frontmatter, comments and the `# ` title left out.

    Comments go first, multi-line ones too: a heading inside `<!-- -->` is no section."""
    lines = strip_comments(text).splitlines()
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


def strip_comments(text: str) -> str:
    """`<!-- -->` comments removed, except inside inline code."""
    return CODE_OR_COMMENT.sub(lambda m: m.group(1) or "", text)


def filled(body: str) -> list[str]:
    """Lines that say something: no blank lines, comments or `<…>` placeholders."""
    kept = strip_comments(body).splitlines()
    return [x for x in kept if x.strip() and not PLACEHOLDER.match(x)]


def has_value(lines: list[str]) -> bool:
    """A measured number: a digit outside inline code, AC numbers and commit hashes."""
    return bool(DIGIT.search(NOT_VALUE.sub("", INLINE_CODE.sub("", "\n".join(lines)))))


def verdict_problem(lines: list[str]) -> str | None:
    """Each 판정 line starts with one of 채택·기각 and names only it; all lines agree."""
    found = VERDICT_LINE.findall("\n".join(lines))
    if not found:
        return "판정 줄 없음 — `판정: 채택` 또는 `판정: 기각`"
    chosen = set()
    for value in found:
        value = value.replace("*", "").strip()
        first = VERDICT_WORD.match(value)
        # 「채택/기각」, 「채택 또는 기각」 leave the choice open; a note after the word is fine
        if first is None or UNDECIDED.match(value):
            return "판정을 아직 고르지 않음 — 판정 줄에는 채택 또는 기각 하나만 쓴다"
        chosen.add(first.group(0))
    if len(chosen) > 1:
        return "판정이 둘 — 채택과 기각 가운데 하나만 적는다"
    return None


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
            if not has_value(lines):
                out.append("빠진 절: 기준선(값 없음 — 명령 밖에 잰 숫자를 적는다)")
        elif name == "측정 방법" and not AC_ID.search("\n".join(lines)):
            out.append("빠진 절: 측정 방법(AC 번호 없음 — done.sh 의 AC-NN 을 적는다)")
    return out + criteria_problems(secs)


def criteria_problems(secs: dict[str, str]) -> list[str]:
    """Row problems of the 「완료 기준요건」 section; none when the section is absent (see CRITERIA_NOTICE)."""
    if CRITERIA not in secs:
        return []
    try:
        rows = crit.parse(secs[CRITERIA])
    except crit.TableError as e:
        return [f"{CRITERIA}: {e}"]
    return [
        f"{CRITERIA}: {r.rid or r.cells[0]} 줄 오류 — {r.problem}"
        for r in rows
        if r.problem
    ]


def result_problems(secs: dict[str, str]) -> list[str]:
    if RESULT not in secs:
        return [f"빠진 절: {RESULT}(절이 없음)"]
    lines = filled(secs[RESULT])
    if not lines:
        return [f"빠진 절: {RESULT}(비었거나 자리 글뿐)"]
    out = []
    if not has_value(lines):
        out.append(f"빠진 절: {RESULT}(재측정 값 없음 — 다시 잰 숫자를 적는다)")
    why = verdict_problem(lines)
    if why:
        out.append(f"빠진 절: {RESULT}({why})")
    return out


def cell(body: str) -> str:
    lines = [re.sub(r"^\s*[-*]\s+", "", x).strip() for x in filled(body)]
    return "<br>".join(lines).replace("|", "\\|")


def table(secs: dict[str, str]) -> str:
    rows = ["| 항목 | 내용 |", "|---|---|"]
    for name in (*DESIGN, RESULT):
        rows.append(f"| {name} | {cell(secs.get(name, '')) or '아직 재지 않음'} |")
    return "\n".join(rows)


def read(path: str) -> str | None:
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        print(
            f"MEASURE.md 를 읽을 수 없어: {path} ({type(e).__name__})", file=sys.stderr
        )
        return None


def seconds(text: str) -> float:
    value = float(text)
    if not 0 < value <= 86400:
        raise argparse.ArgumentTypeError("0 보다 크고 86400 이하의 초")
    return value


def ac_list(text: str) -> set[str]:
    items = {x.strip() for x in text.split(",") if x.strip()}
    if not items or any(not re.fullmatch(crit.AC, x) for x in items):
        raise argparse.ArgumentTypeError("AC-01,AC-02 꼴")
    return items


class Parser(argparse.ArgumentParser):
    def error(
        self, message: str
    ) -> NoReturn:  # usage errors exit 2 with one Korean line
        print(
            f"쓰는 법: measure-check.py criteria <MEASURE.md> [--run] [--timeout S] [--total S] "
            f"[--acs AC-01,AC-02] [--root 폴더] ({message})",
            file=sys.stderr,
        )
        sys.exit(2)


def criteria_main(argv: list[str]) -> int:
    # no abbreviations: `--r` must not mean --run (it would run commands unasked)
    ap = Parser(prog="measure-check.py criteria", add_help=False, allow_abbrev=False)
    ap.add_argument("path")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--timeout", type=seconds, default=600.0)
    ap.add_argument("--total", type=seconds, default=None)
    ap.add_argument("--acs", type=ac_list, default=None)
    ap.add_argument("--root", type=Path, default=None)
    a = ap.parse_args(argv)
    head = f"[sos 기준요건 검사] {a.path}"
    text = read(a.path)
    if text is None:
        return 2
    secs = sections(text)
    if CRITERIA not in secs:
        print(
            head + "\n「완료 기준요건」 절이 없어 — references/measure.md 의 틀로 쓴다",
            file=sys.stderr,
        )
        return 2
    try:
        rows = crit.parse(secs[CRITERIA])
    except crit.TableError as e:
        print(f"{head}\n{e}", file=sys.stderr)
        return 2
    bad = [f"{r.rid or r.cells[0]} 줄 오류 — {r.problem}" for r in rows if r.problem]
    if bad:
        print(head + "".join(f"\n{b}" for b in bad), file=sys.stderr)
    if not a.run:
        print(crit.render(rows, [crit.static_result(r) for r in rows]))
        return 1 if bad else 0
    return criteria_run(a, rows)


def criteria_run(a: argparse.Namespace, rows: list[crit.Row]) -> int:
    root = a.root.resolve() if a.root else crit.git_root(Path(a.path).resolve())
    if root is not None and not root.is_dir():
        print(f"[sos 기준요건 검사] --root {a.root} 가 폴더가 아니야", file=sys.stderr)
        return 2
    if root is None:
        print(
            f"[sos 기준요건 검사] {a.path} 는 git 저장소 밖이야 — 저장소의 문서만 돌린다",
            file=sys.stderr,
        )
        return 2
    every = crit.table_acs(rows)
    count = sum(1 for r in rows if r.argv and not crit.later(r, a.acs, every))
    print(
        f"[sos 기준요건] {a.path} 의 명령 {count}개를 저장소 루트 {root} 에서 셸 없이 돌린다",
        file=sys.stderr,
        flush=True,
    )
    results, passed, judged, manual = crit.run_all(
        rows, root, a.timeout, a.total, a.acs
    )
    print(crit.render(rows, results))
    print(f"\nCRITERIA {passed}/{judged} (수동 {manual})")
    return 0 if judged and passed == judged else 1


def main(argv: list[str]) -> int:
    if argv and argv[0] == "criteria":
        return criteria_main(argv[1:])
    if len(argv) != 2 or argv[0] not in ("design", "result", "table"):
        print(
            "쓰는 법: measure-check.py design|result|table|criteria <MEASURE.md>",
            file=sys.stderr,
        )
        return 1
    cmd, path = argv
    text = read(path)
    if text is None:
        return 1
    secs = sections(text)
    if CRITERIA not in secs:
        print(CRITERIA_NOTICE, file=sys.stderr)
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
