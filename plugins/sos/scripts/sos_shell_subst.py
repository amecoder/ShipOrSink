from __future__ import annotations

# Command substitutions of a shell command for the test-lock hook (E6, 0.4.4).
#
# substitutions() returns the text inside each outermost `$( )`, `$(( ))`,
# backtick and `<( )` / `>( )` of a command, so sos_shell can judge it as a
# command of its own. It follows quotes (nothing runs inside '...'), double
# quotes (where $( ) and backticks still run), comments and here-docs (a body
# with a quoted delimiter is text; an unquoted one runs its $( ) and
# backticks). Nested substitutions are left inside the returned text: the
# caller reads them when it judges that text. A substitution that never closes
# raises Unbalanced, and the caller then judges every word of the command.
#
# normalize() (E7) rewrites a command the way bash reads it before splitting
# words: line continuations joined, comments dropped. The same scan finds them.

import re
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from functools import lru_cache

# `#` starts a comment as a new word; one glued to an expansion ($(x)#) is text
COMMENT_AFTER = frozenset(" \t\n;&|()")
WORD_END = frozenset(" \t\n;&|<>()")
TRIGGERS = ("$(", "`", "<(", ">(")
CASE_RE = re.compile(r"(case|esac)(?=[\s;&|()]|$)")
# what may stand before a command word: a separator or a reserved word
COMMAND_BEFORE_RE = re.compile(
    r"(?:^|[;&|(\n]|(?:^|[\s;&|(])(?:then|do|else|elif|if|while|until|!|\{))$"
)
OPENERS = {")": "(", "]": "["}
# spans (start, end, kind) the running scan records for normalize(); None: off
_marks: list[tuple[int, int, str]] | None = None


class Unbalanced(ValueError):
    """A substitution opens and the command ends before it closes."""


def substitutions(command: str) -> list[str]:
    """Text of each outermost command or process substitution in `command`."""
    if not any(t in command for t in TRIGGERS):
        return []
    found: list[str] = []
    _scan(command, 0, "", found)
    return found


def normalize(command: str) -> tuple[str, ...]:
    """Ways bash may read `command`: continuations joined, then comments dropped (E7).

    A comment in a here-doc body is kept, with its quotes and backslashes
    blanked: the body may be data a command reads (`xargs rm <<EOF`), and
    blanking only splits words further. A continuation in a quoted body is
    joined by a shell reading it as a script but not by a command reading
    it as data, so both readings come back. A command the scan cannot read
    stays as it is; the caller's Unbalanced path then judges every word.
    """
    variants: tuple[str, ...] = (command,)
    if "\\\n" in command:
        variants = tuple(
            dict.fromkeys(
                _rewrite(command, {"join": _drop, "join-data": glue})
                for glue in (_drop, _space)
            )
        )
    if "#" in command:
        comments = {"comment": _drop, "comment-body": _blank}
        variants = tuple(dict.fromkeys(_rewrite(v, comments) for v in variants))
    return variants


def _drop(text: str) -> str:
    return ""


def _space(text: str) -> str:
    return " "


def _blank(text: str) -> str:
    return re.sub(r"['\"\\]", " ", text)


def _rewrite(command: str, kinds: Mapping[str, Callable[[str], str]]) -> str:
    """`command` with each recorded span of `kinds` replaced as `kinds` says."""
    global _marks
    _marks = []
    try:
        _scan(command, 0, "", None)
        spans = sorted(m for m in _marks if m[2] in kinds)
    except (Unbalanced, RecursionError):
        return command
    finally:
        _marks = None
    out, last = [], 0
    for start, end, kind in spans:
        if start >= last:
            out += [command[last:start], kinds[kind](command[start:end])]
            last = end
    return "".join(out) + command[last:]


def _mark(start: int, end: int, kind: str) -> None:
    if _marks is not None:
        _marks.append((start, end, kind))


@contextmanager
def _quiet() -> Iterator[None]:
    """Record nothing inside: a scan of another string, or a cached one."""
    global _marks
    saved, _marks = _marks, None
    try:
        yield
    finally:
        _marks = saved


def _mark_body(s: str, start: int, end: int, quoted: bool) -> None:
    """Record the comments and joins of the here-doc body s[start:end] read as a script."""
    global _marks
    if _marks is None:
        return
    outer, body = _marks, s[start:end]
    _marks = []
    try:
        _scan(body, 0, "", None)
        inner = _marks
    except (Unbalanced, RecursionError):
        inner = []  # unreadable as a script: leave the body as it is
    finally:
        _marks = outer
    for a, b, kind in inner:
        if kind == "join" and b == len(body):
            continue  # joining the last line would swallow the delimiter line
        if kind == "comment":
            kind = "comment-body"
        elif kind == "join" and quoted:
            kind = "join-data"  # only a shell running the body joins it
        outer.append((a + start, b + start, kind))


def _scan(
    s: str, i: int, closer: str, found: list[str] | None, arith: bool = False
) -> int:
    """Read command text from i up to an unmatched `closer` and return its index.

    `closer` is ")", "]" or "`" inside a substitution and "" at the top level.
    Substitutions met at this level go into `found` (None: only skip them).
    In arithmetic (`arith`) `<<` is a shift, not a here-doc. Inside `case`,
    a `)` ends a pattern, not the substitution.
    """
    depth = cases = 0
    glued = pattern_end = -1  # index right after an expansion / a case pattern
    heredocs: list[tuple[str, bool, bool]] = []  # (delimiter, quoted, strip tabs)
    while i < len(s):
        ch = s[i]
        new_word = i == 0 or (s[i - 1] in COMMENT_AFTER and glued != i)
        word = None
        if new_word and _command_position(s, i, pattern_end):
            word = CASE_RE.match(s, i)
        if ch == "`" and closer == "`":
            return i
        if (j := _skip(s, i, found, quoted=False)) >= 0:
            i = glued = j
        elif ch == "#" and new_word and not arith:
            nl = s.find("\n", i)
            i, start = (len(s) if nl < 0 else nl), i
            _mark(start, i, "comment")
        elif word:
            cases = cases + 1 if word.group(1) == "case" else max(cases - 1, 0)
            i += 4
        elif s.startswith("((", i) and (j := _arith(s, i + 2, found)) >= 0:
            i = j  # otherwise the two ( are read as subshells below
        elif s.startswith("<<", i):
            i = _redirect(s, i, arith, heredocs)
        elif ch == "\n" and heredocs:
            i = _heredoc_bodies(s, i + 1, heredocs, found)
            heredocs = []
        elif closer in OPENERS and ch == OPENERS[closer]:
            depth, i = depth + 1, i + 1
        elif ch == closer and closer in OPENERS and depth == 0 and not cases:
            return i
        elif ch == ")" and depth == 0 and cases:
            i = pattern_end = i + 1
        else:
            depth -= 1 if ch == closer and depth else 0
            i += 1
    if heredocs:
        _heredoc_bodies(s, len(s), heredocs, found)
    if closer:
        raise Unbalanced(closer)
    return i


def _redirect(
    s: str, i: int, arith: bool, heredocs: list[tuple[str, bool, bool]]
) -> int:
    """Index after the `<<` at s[i]: a here-string, a shift in arithmetic, or a here-doc."""
    if s.startswith("<<<", i):
        return i + 3
    if arith:
        return i + 2
    i, doc = _heredoc_word(s, i + 2)
    heredocs.append(doc)  # its body starts at the next newline
    return i


def _skip(s: str, i: int, found: list[str] | None, quoted: bool) -> int:
    """Index after the escape, quote or expansion at s[i]; -1 when none starts there."""
    if s[i] == "\\":
        if s.startswith("\n", i + 1):
            _mark(i, i + 2, "join")
        return i + 2
    if s[i] == "'" and not quoted:
        return _single(s, i + 1, escapes=False)
    if s.startswith("$'", i) and not quoted:
        return _single(s, i + 2, escapes=True)  # $'...' ANSI-C quoting
    if s[i] == '"' and not quoted:
        return _double(s, i + 1, found)
    if s.startswith("${", i):
        return _param(s, i + 2, found)
    if s.startswith("$[", i):
        return _scan(s, i + 2, "]", found, arith=True) + 1  # old arithmetic $[ ]
    if _opens(s, i, quoted):
        return _take(s, i, found)
    return -1


def _opens(s: str, i: int, quoted: bool) -> bool:
    """True when a substitution starts at s[i]; <( and >( only outside quotes."""
    if s.startswith("$(", i) or s[i] == "`":
        return True
    return not quoted and s[i] in "<>" and s.startswith("(", i + 1)


def _take(s: str, i: int, found: list[str] | None) -> int:
    """Read the substitution starting at s[i], record its text, return the index after it."""
    if s.startswith("$((", i):
        if (j := _arith(s, i + 3, found)) >= 0:
            return j  # arithmetic: only what is nested runs
        # bash rereads `$((cmd); x)` as a command substitution of a subshell
        end = _scan(s, i + 2, ")", None)
        text, after = s[i + 2 : end], end + 1
    elif s[i] == "`":
        end = _scan(s, i + 1, "`", None)
        text = re.sub(r"\\([$`\\])", r"\1", s[i + 1 : end])  # \` nests inside `...`
        after = end + 1
    else:
        end = _scan(s, i + 2, ")", None)  # $( <( >(
        text, after = s[i + 2 : end], end + 1
    if found is not None:
        found.append(text)
    return after


def _command_position(s: str, i: int, pattern_end: int) -> bool:
    """True when a word at s[i] stands where a command name goes."""
    j = i
    while j > 0 and s[j - 1] in " \t":
        j -= 1
    # 7 characters hold the longest reserved word (until) and the one before it
    return j in (0, pattern_end) or bool(COMMAND_BEFORE_RE.search(s[max(0, j - 7) : j]))


def _arith(s: str, i: int, found: list[str] | None) -> int:
    """Index after the `))` closing arithmetic that starts at s[i], or -1.

    Its substitutions still run and go into `found`. When the text does not
    close with `))`, bash reads the two `(` as subshells: -1, nothing recorded.
    """
    end, nested = _arith_end(s, i)
    if end >= 0 and found is not None:
        found += nested
    return end


@lru_cache(maxsize=4096)
def _arith_end(s: str, i: int) -> tuple[int, tuple[str, ...]]:
    """_arith without side effects, once per position: `((` inside `((` would retry."""
    nested: list[str] = []
    try:
        with _quiet():
            end = _scan(s, i, ")", nested, arith=True)
    except Unbalanced:
        return -1, ()
    return (end + 2, tuple(nested)) if s.startswith("))", end) else (-1, ())


def _param(s: str, i: int, found: list[str] | None) -> int:
    """Index after the `}` closing a `${...}` expansion; no comments or here-docs inside."""
    depth = 0
    while i < len(s):
        if (j := _skip(s, i, found, quoted=False)) >= 0:
            i = j
            continue
        if s[i] == "}" and depth == 0:
            return i + 1
        depth += {"{": 1, "}": -1}.get(s[i], 0)
        i += 1
    return len(s)


def _single(s: str, i: int, escapes: bool) -> int:
    """Index after the `'` closing a single-quoted string (len(s) when it never closes)."""
    while i < len(s):
        if escapes and s[i] == "\\":
            i += 2
        elif s[i] == "'":
            return i + 1
        else:
            i += 1
    return len(s)


def _double(s: str, i: int, found: list[str] | None) -> int:
    """Index after the `"` closing a double-quoted string, reading its substitutions."""
    while i < len(s):
        ch = s[i]
        if ch == "\\":
            if s.startswith("\n", i + 1):
                _mark(i, i + 2, "join")
            i += 2
        elif ch == '"':
            return i + 1
        elif _opens(s, i, quoted=True):
            i = _take(s, i, found)
        else:
            i += 1
    return len(s)


def _heredoc_word(s: str, i: int) -> tuple[int, tuple[str, bool, bool]]:
    """Read the delimiter after `<<`: (index after it, (delimiter, quoted, strip tabs))."""
    strip = s.startswith("-", i)
    i += 1 if strip else 0
    while i < len(s) and s[i] in " \t":
        i += 1
    start, quote = i, ""
    while i < len(s) and (quote or s[i] not in WORD_END):
        if quote:
            quote = "" if s[i] == quote else quote
        elif s[i] in "'\"":
            quote = s[i]
        elif s[i] == "\\":
            i += 1
        i += 1
    raw = s[start:i]
    quoted = bool(set(raw) & set("'\"\\"))
    return i, (re.sub(r"['\"\\]", "", raw), quoted, strip)


def _heredoc_bodies(
    s: str, i: int, docs: list[tuple[str, bool, bool]], found: list[str] | None
) -> int:
    """Skip the here-doc bodies starting at s[i]; return the index after the last delimiter line.

    Bodies with an unquoted delimiter run their substitutions, so those go into `found`.
    """
    for delim, quoted, strip in docs:
        start = i
        while i < len(s):
            nl = s.find("\n", i)
            end = len(s) if nl < 0 else nl
            line = s[i:end]
            if (line.lstrip("\t") if strip else line) == delim:
                break
            i = end + 1
        _mark_body(s, start, i, quoted)
        if not quoted:
            with _quiet():
                _body(s[start:i], found)
        nl = s.find("\n", i)
        i = len(s) if nl < 0 else nl + 1
    return i


def _body(text: str, found: list[str] | None) -> None:
    """Read the substitutions of an unquoted here-doc body (quotes there are plain text)."""
    i = 0
    while i < len(text):
        if text[i] == "\\":
            i += 2
        elif _opens(text, i, quoted=True):
            i = _take(text, i, found)
        else:
            i += 1
