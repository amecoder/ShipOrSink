#!/usr/bin/env python3
"""danger_read.py — read a shell command the way the shell runs it, for danger.py.

shell_text  drops comments and line joins, decodes $'..', and handles heredocs: a body fed to a
            shell stays as commands; any other body is data, but its unquoted $( ) still runs.
lift        takes $( ), backticks and <( ) out before splitting, leaving `$__SOS<n>__` placeholders.
split_shell splits on ; | |& || && & and newlines outside quotes.
plain       strips reserved words, wrappers (sudo -u x, timeout -s KILL 10, env X=1 …) and
            redirections from a token list.
stdlib only.
"""

from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hooklib import (  # noqa: E402
    HEREDOC_RE,
    basename_cmd,
    strip_prefixes,
    strip_redirections,
    substitutions,
    tokens_of,
)


SHELLS = frozenset("sh bash zsh dash ksh fish".split())


SOURCE = frozenset({"source", "."})


# options a stripped wrapper leaves in front of the command (nice -n 5)
LEFTOVER_ARG_OPTS = frozenset("-u -g -C -D -h -p -r -t -U -T -n".split())


SUDO_ARG_OPTS = frozenset(
    (
        "-u -g -C -D -h -p -r -t -U -T -R --user --group --chdir --prompt --host --role"
        " --type --other-user --close-from --command-timeout --chroot"
    ).split()
)


# wrappers whose options take values: unwrapped by _unwrap, with the options that take a value
OPT_WRAPPERS = {
    "timeout": frozenset("-s -k --signal --kill-after".split()),
    "sudo": SUDO_ARG_OPTS,
    "doas": frozenset({"-u", "-C"}),
}


ANSI_ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "a": "\a",
    "b": "\b",
    "e": "\x1b",
    "E": "\x1b",
}


class Unsure(Exception):
    """The comment/heredoc scan is not sure what runs: read the whole command instead."""


def shell_text(command: str) -> str:
    """The command as the shell runs it: comments dropped, line joins joined, $'..' read as '..'.

    A heredoc body fed to a shell stays as commands. Any other body is data, but an unquoted one still
    runs its $( ) — those bodies stay. When the scan is unsure, the whole command is read instead.
    """
    text = command.replace("\r", "").replace("\x00", "")
    try:
        return _scan(text)
    except Unsure:
        return text.replace("\\\n", "")


def _scan(text: str) -> str:
    out: list[str] = []
    extra: list[str] = []
    pending: list[Heredoc] = []
    quote = ""
    line_start = 0
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if quote == "'":
            quote = "" if c == "'" else quote
        elif c == "\\" and i + 1 < n:
            if text[i + 1] != "\n":
                out.append(text[i : i + 2])
            i += 2
            continue
        elif quote == '"' and (text.startswith("$(", i) or c == "`"):
            i = _copy_sub(text, i, out)
            continue
        elif quote == '"':
            quote = "" if c == '"' else quote
        elif c in ("'", '"'):
            quote = c
        elif c == "$" and text.startswith("'", i + 1):
            plain_text, i = _ansi_c(
                text, i + 2
            )  # $'..' — decoded, written as plain '..'
            out.append(plain_text)
            continue
        elif c == "#" and (i == 0 or text[i - 1] in " \t\n;|&()<>"):
            i = _comment_end(text, i)
            continue
        elif text.startswith("<<", i):
            i = _heredoc_op(text, i, out, pending)
            continue
        elif c == "\n":
            out.append(c)
            i += 1
            if pending:
                i = _heredoc_bodies(text, i, pending, out, line_start, extra)
                pending = []
            line_start = len(out)
            continue
        out.append(c)
        i += 1
    if quote or pending:
        raise Unsure
    return "".join(out) + "".join("\n" + e for e in extra)


def _ansi_c(text: str, i: int) -> tuple[str, int]:
    """Decode $'..' from index i (just past the opening quote). Returns ('..' as plain single
    quotes, index after the closing quote). In $'..' a backslash escapes, so \\' does not close it."""
    chars: list[str] = []
    n = len(text)
    while i < n and text[i] != "'":
        if text[i] == "\\" and i + 1 < n:
            m = re.match(
                r"x[0-9A-Fa-f]{1,2}|[0-7]{1,3}|u[0-9A-Fa-f]{1,4}|.", text[i + 1 :], re.S
            )
            esc = m.group(0) if m else text[i + 1]
            if esc[0] in "xu" and len(esc) > 1:
                chars.append(chr(int(esc[1:], 16)))
            elif esc[0] in "01234567":
                chars.append(chr(int(esc, 8)))
            else:
                chars.append(ANSI_ESCAPES.get(esc, esc))
            i += 1 + len(esc)
            continue
        chars.append(text[i])
        i += 1
    if i >= n:
        raise Unsure  # never closed
    decoded = "".join(chars).replace("\x00", "")  # bash ends the word at NUL
    return "'" + decoded.replace("'", "'\\''") + "'", i + 1


# A heredoc found on the current line: (strip tabs, end word, quoted word, operator text, index in out)
Heredoc = tuple[bool, str, bool, str, int]
MARK_RE = re.compile("\x00(\\d+)\x00")


def _comment_end(text: str, i: int) -> int:
    """Index of the newline that ends the comment at i. A quote inside the comment may mean the
    quoting before it was misread, so then the scan gives up and the whole command is read."""
    j = text.find("\n", i)
    j = len(text) if j == -1 else j
    if "'" in text[i:j] or '"' in text[i:j]:
        raise Unsure
    return j


def _copy_sub(text: str, i: int, out: list[str]) -> int:
    """A substitution inside double quotes has its own quoting: copy it whole, return the index after it."""
    kind, start = ("`", i + 1) if text[i] == "`" else ("$", i + 2)
    end = _sub_end(text, start, kind)
    out.append(text[i : end + 1])
    return end + 1


def _heredoc_op(text: str, i: int, out: list[str], pending: list[Heredoc]) -> int:
    if text.startswith("<<<", i):  # a here-string, not a heredoc
        out.append("<<<")
        return i + 3
    m = HEREDOC_RE.match(text, i)
    if not m:
        raise Unsure
    word = m.group(2) if m.group(2) is not None else m.group(3)
    quoted = word is not None or bool(m.group(4))
    word = word if word is not None else m.group(5)
    if not word:
        raise Unsure  # <<'' ends at the first empty line
    pending.append((m.group(1) == "-", word, quoted, m.group(0), len(out)))
    out.append(
        "\x00%d\x00" % (len(pending) - 1)
    )  # marker: replaced once the body is read
    return m.end()


def _heredoc_bodies(
    text: str,
    i: int,
    pending: list[Heredoc],
    out: list[str],
    line_start: int,
    extra: list[str],
) -> int:
    """Read the bodies after this line. A body fed to a shell is kept as commands; any other body
    becomes a quoted here-string, so the command still sees it as data (gh api --input -) and an
    unquoted body still runs its $( )."""
    runs = _heredoc_consumers("".join(out[line_start:]), len(pending))
    lines = text[i:].split("\n")
    used = 0
    for k, (strip_tabs, word, quoted, op_text, at) in enumerate(pending):
        body: list[str] = []
        while True:
            if used >= len(lines):
                raise Unsure  # never closed
            ln = lines[used]
            used += 1
            if (ln.lstrip("\t") if strip_tabs else ln) == word:
                break
            body.append(ln)
        joined = "\n".join(body)
        if runs[k]:
            out[at] = op_text
            extra.append(joined)
        else:
            out[at] = "<<< '" + joined.replace("'", "'\\''") + "'"
            if not quoted:
                extra.extend(substitutions(joined))
    return i + sum(len(ln) + 1 for ln in lines[:used])


def _heredoc_consumers(line: str, count: int) -> list[bool]:
    """For each heredoc marker on the line: does its body reach a shell?
    `bash <<EOF`, `<<EOF bash`, `cat <<EOF | bash` do; `cat <<EOF > f` does not."""
    segs = split_shell(line)
    runs = [False] * count
    for k, (_, seg) in enumerate(segs):
        for num in MARK_RE.findall(seg):
            heads = [MARK_RE.sub(" ", seg)]
            for op, nxt in segs[k + 1 :]:
                if op != "|":
                    break
                heads.append(MARK_RE.sub(" ", nxt))
            if int(num) < count:
                runs[int(num)] = any(
                    _runs_shell(h) for h in heads + _group_before(segs, k)
                )
    return runs


def _group_before(segs: list[tuple[str, str]], k: int) -> list[str]:
    """When segment k closes a group (`{ bash; } <<EOF`, `( bash; true ) <<EOF`), the commands
    of that group: the heredoc is the stdin of all of them."""
    before = segs[k][1].split("\x00", 1)[0].strip()
    if not re.search(r"(^|\s)[)}]$", before):
        return []
    group = [before.rstrip(")} ")]
    for _, seg in reversed(segs[:k]):
        group.append(seg.lstrip("{( "))
        if seg.lstrip().startswith(("{", "(")):
            break
    return group


def _runs_shell(text: str) -> bool:
    toks = plain(tokens_of(text))
    return bool(toks) and basename_cmd(toks[0]) in SHELLS | SOURCE | {"xargs", "eval"}


def split_shell(text: str) -> list[tuple[str, str]]:
    """Split on ; | |& || && & and newlines outside quotes: (operator before, segment).

    `|&` counts as a pipe. A lone `&` (background) splits too, unless it belongs to a
    redirection (2>&1, &>file, >&2, <&0).
    """
    segs: list[tuple[str, str]] = []
    buf: list[str] = []
    op, quote = "", ""
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if quote:
            buf.append(c)
            if c == "\\" and quote == '"' and i + 1 < n:
                buf.append(text[i + 1])
                i += 1
            elif c == quote:
                quote = ""
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            buf.append(text[i : i + 2])
            i += 2
            continue
        if c in ("'", '"'):
            quote = c
        sep, width = _separator(text, i)
        if sep is None:
            buf.append(c)
            i += 1
            continue
        if "".join(buf).strip():
            segs.append((op, "".join(buf).strip()))
        buf, op = [], sep
        i += width
    if "".join(buf).strip():
        segs.append((op, "".join(buf).strip()))
    return segs


def _separator(text: str, i: int) -> tuple[str | None, int]:
    two = text[i : i + 2]
    if two in ("||", "&&"):
        return two, 2
    if two == "|&":
        return "|", 2
    c = text[i]
    if c in (";", "|", "\n"):
        return c, 1
    if c == "&":
        prev = text[i - 1] if i else ""
        nxt = text[i + 1] if i + 1 < len(text) else ""
        if prev not in "<>" and nxt != ">":
            return "&", 1
    return None, 1


def plain(raw: list[str]) -> list[str]:
    """Strip reserved words, wrappers (sudo -E, env X=1, nice -n 5 …) and redirections."""
    if not raw or raw == ["__UNPARSEABLE__"]:
        return []
    toks = strip_redirections(
        list(raw)
    )  # `>/dev/null sudo rm …`: a redirection may come first
    while toks:
        # timeout/sudo/doas take options with values that strip_prefixes does not know: unwrap them here
        j = next(
            (k for k, t in enumerate(toks) if basename_cmd(t) in OPT_WRAPPERS),
            len(toks),
        )
        before = strip_prefixes(toks[:j]) if j else []
        if before or j == len(toks):
            toks = before + toks[j:]
            break
        toks = _unwrap(toks[j:])
    while toks and toks[0].startswith("-") and toks[0] != "-":
        opt = toks[0]
        toks = toks[2:] if opt in LEFTOVER_ARG_OPTS else toks[1:]
        toks = strip_prefixes(toks)
    return strip_redirections(toks)


def _unwrap(toks: list[str]) -> list[str]:
    """Drop `timeout [opts] DURATION` or `sudo [opts]` / `doas [opts]` from the front."""
    head = basename_cmd(toks[0])
    rest = toks[1:]
    while rest and rest[0].startswith("-") and rest[0] != "-":
        opt = rest[0]
        if opt == "--":
            rest = rest[1:]
            break
        rest = rest[2:] if opt in OPT_WRAPPERS[head] else rest[1:]
    return rest[1:] if head == "timeout" else rest


def lift(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Take $( ), backticks and <( ) >( ) out of the text before it is split on | ; &&.

    Each becomes a placeholder `$__SOS<n>__` (a `$` word, so a branch name made of it counts as
    hidden) and its body is kept with its kind: "$" for command substitution, "<" for process
    substitution. Single-quoted text is left alone: the shell does not run it there.
    """
    out: list[str] = []
    subs: list[tuple[str, str]] = []
    quote = ""
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if quote == "'":
            quote = "" if c == "'" else quote
            out.append(c)
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            out.append(text[i : i + 2])
            i += 2
            continue
        kind, start = _sub_start(text, i, quote)
        if kind:
            end = _sub_end(text, start, kind)
            subs.append(("<" if kind == "<" else "$", text[start:end]))
            out.append("$__SOS%d__" % (len(subs) - 1))
            i = end + 1
            continue
        if quote == '"':
            quote = "" if c == '"' else quote
        elif c in ("'", '"'):
            quote = c
        out.append(c)
        i += 1
    return "".join(out), subs


def _sub_start(text: str, i: int, quote: str) -> tuple[str, int]:
    if text.startswith("$(", i) and not text.startswith("$((", i):
        return "$", i + 2
    if text[i] == "`":
        return "`", i + 1
    if (
        not quote
        and text[i] in "<>"
        and text.startswith("(", i + 1)
        and (i == 0 or text[i - 1] not in "<>")
    ):
        return "<", i + 2
    return "", i


def _sub_end(text: str, start: int, kind: str) -> int:
    """Index of the closing ) or `, or len(text) when it never closes."""
    n = len(text)
    if kind == "`":
        j = start
        while j < n and text[j] != "`":
            j += 2 if text[j] == "\\" else 1
        return min(j, n)
    level, quote, j = 1, "", start
    while j < n:
        c = text[j]
        if quote in ('"', "$'") and c == "\\":
            j += 2  # \" inside "…" and \' inside $'…' do not close them
            continue
        if quote:
            quote = "" if c == quote[-1] else quote
        elif c == "$" and text.startswith("'", j + 1):
            quote = "$'"
            j += 1
        elif c == "#" and (j == start or text[j - 1] in " \t\n;|&("):
            nl = text.find("\n", j)
            j = n if nl == -1 else nl
            continue
        elif c == "\\":
            j += 1
        elif c in ("'", '"'):
            quote = c
        elif c == "(":
            level += 1
        elif c == ")":
            level -= 1
            if not level:
                return j
        j += 1
    return n
