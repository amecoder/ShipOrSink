from __future__ import annotations

# What comment-check.py blocks: the stopgap word list and the suppression forms.
#
# This file is the single list sos keeps. Other tools that look for the same
# things (a PR gate's language pack, a linter config) follow these IDs.
#
# A suppression passes only with a target rule (where the tool has rules) and
# a reason written next to it. FORMS shows the accepted shape per tool; the
# tests walk every row of it.

import bisect
import re
from dataclasses import dataclass

from sos_comment_lex import Scan

STOPGAP_WORDS = (
    "hack", "workaround", "temporary", "for now", "quick fix", "kludge",
    "XXX", "FIXME", "임시", "우회", "땜빵", "일단", "나중에 고",
)  # fmt: skip
STOPGAP_RE = re.compile(
    r"(?i:\bhack(?:s|y|ed|ing)?\b|\bworkarounds?\b|\btemporar(?:y|ily)\b|\bfor now\b"
    r"|\bquick[- ]?fix(?:es)?\b|\bkludg(?:e|es|y)\b|\bfixme\b)"
    r"|\bXXX\b|임시|우회|땜빵|일단|나중에 고"
)


@dataclass(frozen=True)
class Directive:
    """A suppression comment: `pattern` finds it; group t is the target, r the rest."""

    id: str
    pattern: re.Pattern[str]
    form: str  # the accepted shape, shown in the BLOCK message
    target: bool = True  # the tool takes rule names
    banned: str = ""  # never accepted; the message says what to use instead
    langs: frozenset[str] = frozenset()  # empty: every language


def _d(
    id_: str,
    pat: str,
    form: str,
    target: bool = True,
    banned: str = "",
    langs: str = "",
) -> Directive:
    return Directive(
        id_, re.compile(pat), form, target, banned, frozenset(langs.split())
    )


# r: everything after the directive and its target on that comment
DIRECTIVES: tuple[Directive, ...] = (
    _d(
        "noqa",
        r"#\s*noqa\b(?::\s*(?P<t>[A-Z]+[0-9]+(?:\s*,\s*[A-Z]+[0-9]+)*))?(?P<r>.*)",
        "# noqa: F401  # <사유>",
    ),
    _d(
        "ruff-noqa",
        r"#\s*ruff\s*:\s*noqa\b(?::\s*(?P<t>[A-Z]+[0-9]+(?:\s*,\s*[A-Z]+[0-9]+)*))?(?P<r>.*)",
        "# ruff: noqa: E501  # <사유>",
    ),
    _d(
        "type-ignore",
        r"#\s*type:\s*ignore\b(?:\[(?P<t>[^\]]+)\])?(?P<r>.*)",
        "# type: ignore[assignment]  # <사유>",
    ),
    _d(
        "pyright-ignore",
        r"#\s*pyright:\s*ignore\b(?:\[(?P<t>[^\]]+)\])?(?P<r>.*)",
        "# pyright: ignore[reportX]  # <사유>",
    ),
    _d(
        "pylint-disable",
        r"#\s*pylint:\s*disable(?:-next)?\b(?:=(?P<t>[\w,-]+))?(?P<r>.*)",
        "# pylint: disable=invalid-name  # <사유>",
    ),
    _d(
        "pragma-no-cover",
        r"#\s*pragma:\s*no\s*cover\b(?P<r>.*)",
        "# pragma: no cover  # <사유>",
        target=False,
    ),
    _d(
        "shellcheck",
        r"#\s*shellcheck\s+disable\b(?:=(?P<t>[\w,]+))?(?P<r>.*)",
        "# shellcheck disable=SC2034  # <사유>",
    ),
    _d(
        "rubocop",
        r"#\s*rubocop\s*:\s*(?:disable|todo)\b(?P<t>(?:(?!\s--)[^#])*)(?P<r>.*)",
        "# rubocop:disable Style/X -- <사유>",
    ),
    _d(
        "yamllint",
        r"#\s*yamllint\s+disable(?:-line|-file)?\b(?P<t>(?:\s+rule:\S+)*)(?P<r>.*)",
        "# yamllint disable-line rule:line-length  # <사유>",
    ),
    _d(
        "eslint",
        r"(?://|/\*+)\s*eslint-disable(?:-next-line|-line)?\b(?P<t>(?:(?!\s--|\*/).)*)(?P<r>.*)",
        "// eslint-disable-next-line no-x -- <사유>",
    ),
    _d(
        "ts-ignore",
        r"(?://|/\*+)\s*@ts-(?:ignore|nocheck)\b(?P<r>.*)",
        "// @ts-expect-error <사유>",
        target=False,
        banned="@ts-ignore·@ts-nocheck 대신 @ts-expect-error <사유> 를 쓴다",
    ),
    _d(
        "ts-expect-error",
        r"(?://|/\*+)\s*@ts-expect-error\b(?P<r>.*)",
        "// @ts-expect-error <사유>",
        target=False,
    ),
    _d(
        "biome-ignore",
        r"(?://|/\*+)\s*biome-ignore(?:-all|-start)?\b(?:\s+(?P<t>lint/\S+?)(?=:|\s|$))?(?P<r>.*)",
        "// biome-ignore lint/x/y: <사유>",
    ),
    _d(
        "nolint",
        r"//\s*nolint\b(?::(?P<t>[\w,-]+))?(?P<r>.*)",
        "//nolint:errcheck // <사유>",
    ),
    _d(
        "staticcheck",
        r"//\s*lint:(?:file-)?ignore\b(?:\s+(?P<t>[\w,]+))?(?P<r>.*)",
        "//lint:ignore SA1019 <사유>",
    ),
    _d(
        "noinspection",
        r"//\s*noinspection\b(?:\s+(?P<t>[\w,]+))?(?P<r>.*)",
        "//noinspection SpellCheckingInspection — 윗줄에 <사유>",
    ),
    _d(
        "nosonar",
        r"(?://|/\*+)\s*NOSONAR\b(?P<r>.*)",
        "// NOSONAR <사유>",
        target=False,
    ),
    _d(
        "checkstyle-off",
        r"(?://|/\*+)\s*CHECKSTYLE[:.]OFF\b:?(?:\s*(?P<t>\w+))?(?P<r>.*)",
        "// CHECKSTYLE:OFF RuleName <사유>",
    ),
    _d(
        "ktlint",
        r"(?://|/\*+)\s*ktlint-disable\b(?P<t>(?:\s+[\w:-]+)*)(?P<r>.*)",
        "// ktlint-disable rule-id — 윗줄에 <사유>",
    ),
    _d(
        "swiftlint",
        r"//\s*swiftlint:disable(?::next|:this|:previous)?\b(?P<t>(?:\s+\w+)*)(?P<r>.*)",
        "// swiftlint:disable:next rule — 윗줄에 <사유>",
    ),
    _d(
        "dart-ignore",
        r"//\s*ignore(?:_for_file)?\s*:\s*(?P<t>[\w,\s]+?)(?=\s*(?://|$))(?P<r>.*)",
        "// ignore: rule — 윗줄에 <사유>",
        langs="dart",
    ),
    _d(
        "resharper",
        r"//\s*ReSharper\s+disable(?:\s+once)?\b(?:\s+(?P<t>\w+))?(?P<r>.*)",
        "// ReSharper disable once Rule — 윗줄에 <사유>",
    ),
)


@dataclass(frozen=True)
class Attribute:
    """A suppression written as code: an annotation, attribute or pragma."""

    id: str
    langs: frozenset[str]
    start: re.Pattern[str]
    form: str
    reason_in_args: re.Pattern[str] | None = None  # Justification = "S", reason = "S"


ATTRIBUTES: tuple[Attribute, ...] = (
    Attribute(
        "java-suppress",
        frozenset({"java"}),
        re.compile(r"@SuppressWarnings\s*\("),
        '@SuppressWarnings("unchecked") // <사유>',
    ),
    Attribute(
        "kotlin-suppress",
        frozenset({"kotlin"}),
        re.compile(r"@(?:file:)?Suppress\s*\("),
        '@Suppress("UNUSED") // <사유>',
    ),
    Attribute(
        "csharp-suppress",
        frozenset({"csharp"}),
        re.compile(r"\[\s*(?:assembly\s*:\s*)?SuppressMessage(?:Attribute)?\s*\("),
        '[SuppressMessage("Cat", "Id", Justification = "<사유>")]',
        re.compile(r"Justification\s*=\s*\"S\""),
    ),
    Attribute(
        "csharp-pragma",
        frozenset({"csharp"}),
        re.compile(r"#\s*pragma\s+warning\s+disable\b"),
        "#pragma warning disable CS0168 // <사유>",
    ),
    Attribute(
        "rust-allow",
        frozenset({"rust"}),
        re.compile(r"#!?\[\s*(?:allow|expect)\s*\("),
        '#[expect(dead_code, reason = "<사유>")]',
        re.compile(r"\breason\s*=\s*\"S\""),
    ),
)

# Directives whose tools may read extra words on the line as more rule names:
# for these the reason may also stand on the comment line just above.
ABOVE_OK = frozenset({"noinspection", "ktlint", "swiftlint", "dart-ignore", "resharper",
                      "yamllint", "checkstyle-off"})  # fmt: skip
SEGMENT_SPLIT_RE = re.compile(r"(?:^|\s)#+\s*|//+|/\*+|\*+/|\s--\s")


def _is_directive(seg: str) -> bool:
    return any(
        d.pattern.match(p) for d in DIRECTIVES for p in ("# " + seg, "// " + seg)
    )


def reason_text(rest: str) -> bool:
    """True when `rest` holds a piece of words that is not itself a directive.

    Directives may be chained on one comment (`# noqa: E402  # pyright: ignore[x]  # why`):
    each piece between comment markers or ` -- ` is tried on its own.
    """
    for seg in SEGMENT_SPLIT_RE.split(rest or ""):
        seg = seg.strip(" \t:;,—–-*")
        if re.search(r"\w", seg) and not _is_directive(seg):
            return True
    return False


def plain_comment(texts: list[str]) -> bool:
    """A comment line that states something and is not itself a directive."""
    return any(reason_text(t) and not find_directive(t) for t in texts)


def find_directive(text: str, lang: str = "") -> tuple[Directive, re.Match[str]] | None:
    found = find_directives(text, lang)
    return found[0] if found else None


def find_directives(text: str, lang: str = "") -> list[tuple[Directive, re.Match[str]]]:
    out = []
    for d in DIRECTIVES:
        if d.langs and lang not in d.langs:
            continue
        m = d.pattern.search(text)
        if m:
            out.append((d, m))
    return out


def judge_stopgap(text: str) -> list[str]:
    """'stopgap 「word」' when a comment text holds a word from STOPGAP_WORDS."""
    hit = STOPGAP_RE.search(text)
    return [f"stopgap 「{hit.group(0)}」"] if hit else []


def judge_directives(text: str, above: list[str], lang: str) -> list[str]:
    """'suppress <id>: ...' for each suppression in one whole comment that lacks a target or a reason."""
    found: list[str] = []
    for d, m in find_directives(text, lang):
        target = (m.groupdict().get("t") or "").strip()
        has_reason = reason_text(m.group("r")) or reason_text(text[: m.start()])
        if d.id in ABOVE_OK and not has_reason:
            has_reason = plain_comment(above)
        if d.banned:
            found.append(f"suppress {d.id}: {d.banned}")
            continue
        missing = [
            w
            for w, ok in (("대상 규칙", target or not d.target), ("사유", has_reason))
            if not ok
        ]
        if missing:
            found.append(f"suppress {d.id}: {'·'.join(missing)} 없음 — 형식 {d.form}")
    return found


def judge_comment(text: str, above: list[str], lang: str) -> list[str]:
    """Both judgments on a one-line comment."""
    return judge_stopgap(text) + judge_directives(text, above, lang)


def attribute_findings(lang: str, sc: Scan, added: set[int]) -> list[tuple[int, str]]:
    """Suppression attributes whose span touches an added line, without a reason."""
    nums = sorted(sc.code)
    if not nums:
        return []
    joined = "\n".join(sc.code[n] for n in nums)
    starts = [0]
    for n in nums[:-1]:
        starts.append(starts[-1] + len(sc.code[n]) + 1)
    out: list[tuple[int, str]] = []
    for a in ATTRIBUTES:
        if lang not in a.langs:
            continue
        for m in a.start.finditer(joined):
            end = _span_end(joined, m.end(), a.id == "csharp-pragma")
            first = nums[bisect.bisect_right(starts, m.start()) - 1]
            last = nums[bisect.bisect_right(starts, max(m.start(), end - 1)) - 1]
            lines = [n for n in nums if first <= n <= last]
            if not added.intersection(range(first, last + 1)):
                continue
            body = joined[m.start() : end]
            if a.reason_in_args and a.reason_in_args.search(body):
                continue
            if a.id == "csharp-pragma" and not re.search(r"disable\s+\w", body):
                out.append((first, f"suppress {a.id}: 대상 규칙 없음 — 형식 {a.form}"))
                continue
            near = [
                t for n in lines for t in sc.comments.get(n, [])
            ] + comment_line_above(sc, first)
            if not plain_comment(near):
                out.append((first, f"suppress {a.id}: 사유 없음 — 형식 {a.form}"))
    return out


def comment_line_above(sc: Scan, line: int) -> list[str]:
    """Comments of the line above `line` when that line holds nothing but comments."""
    if sc.code.get(line - 1, "").strip():
        return []
    return sc.comments.get(line - 1, [])


def _span_end(text: str, i: int, line_only: bool) -> int:
    """End of the attribute that opened a bracket just before i (or of the line)."""
    if line_only:
        nl = text.find("\n", i)
        return len(text) if nl < 0 else nl
    depth = 1
    while i < len(text) and depth:
        if text[i] in "([":
            depth += 1
        elif text[i] in ")]":
            depth -= 1
        i += 1
    return i
