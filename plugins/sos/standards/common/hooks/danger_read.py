#!/usr/bin/env python3
"""danger_read.py — read a shell command the way the shell runs it, for danger.py.

shell_text  drops comments and line joins, decodes $'..', and handles heredocs: a body fed to a
            shell stays as commands; any other body is data, but its unquoted $( ) still runs.
lift        takes $( ), backticks and <( ) out before splitting, leaving `$__SOS<n>__` placeholders.
split_shell splits on ; | |& || && & and newlines outside quotes.
plain       strips reserved words, wrappers (sudo -u x, timeout -s KILL 10, env X=1 …) and
            redirections from a token list.
code_arg, run_files, reads_stdin, fetch_outputs
            what one command runs (bash -c CODE, node -r x.js, python3 -m x) or downloads to.
stdlib only.
"""

from __future__ import annotations

import os
import posixpath
import re
import sys
from collections.abc import Callable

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
# one binary holding many commands: the first argument is the command it runs
MULTICALL = frozenset({"busybox", "toybox"})


# `case` and `esac` as words: inside $( ) a case pattern's `)` does not close the substitution
CASE_RE = re.compile(r"case[ \t\n]+\S+[ \t\n]+in(?=[ \t\n;]|$)")
CMD_WORD_RE = re.compile(r"(^|[\s;|&(])(then|do|else|elif|\{|!|time)$")
ESAC_RE = re.compile(r"esac(?=$|[ \t\n;|&)])")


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
PIPE_END_RE = re.compile(r"(?<!\|)\|&?\s*$")  # a line that ends with | or |& (not ||)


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
    lines = text[i:].split("\n")
    used = 0
    bodies: list[str] = []
    for strip_tabs, word, *_ in pending:
        body: list[str] = []
        while True:
            if used >= len(lines):
                raise Unsure  # never closed
            ln = lines[used]
            used += 1
            if (ln.lstrip("\t") if strip_tabs else ln) == word:
                break
            body.append(ln)
        bodies.append("\n".join(body))
    line = "".join(out[line_start:])
    # `cat <<EOF |` ends the line with a pipe: the command it feeds comes after the bodies
    for nxt in lines[used:]:
        if not PIPE_END_RE.search(MARK_RE.sub(" ", line)):
            break
        line = line.rstrip() + " " + nxt
    runs = _heredoc_consumers(line, len(pending), lambda: "".join(out[:line_start]))
    for k, (_, _, quoted, op_text, at) in enumerate(pending):
        joined = bodies[k]
        data = "<<< '" + joined.replace("'", "'\\''") + "'"
        if runs[k] == "shell":
            out[at] = op_text
            extra.append(joined)
        elif runs[k] == "xargs":
            out[at] = data  # xargs rm <<EOF: the lines are its arguments
            extra.append(joined)  # … and xargs may hand them to a shell
        else:
            out[at] = data
            if not quoted:
                extra.extend(substitutions(joined))
    return i + sum(len(ln) + 1 for ln in lines[:used])


def _heredoc_consumers(line: str, count: int, earlier: Callable[[], str]) -> list[str]:
    """For each heredoc marker on the line: "shell" when its body reaches a shell
    (`bash <<EOF`, `<<EOF bash`, `cat <<EOF | bash`), "xargs" when xargs reads it, else "".
    earlier() gives the lines before, read only when the line closes a group."""
    segs = split_shell(line)
    runs = [""] * count
    for k, (_, seg) in enumerate(segs):
        for num in MARK_RE.findall(seg):
            heads = [MARK_RE.sub(" ", seg)]
            for op, nxt in segs[k + 1 :]:
                if op != "|":
                    break
                heads.append(MARK_RE.sub(" ", nxt))
            kinds = {_consumer(h) for h in heads + _group_before(segs, k, earlier)}
            if int(num) < count:
                runs[int(num)] = (
                    "shell"
                    if "shell" in kinds
                    else ("xargs" if "xargs" in kinds else "")
                )
    return runs


CLOSE_WORDS = frozenset({"}", "fi", "done", "esac"})


def _group_before(
    segs: list[tuple[str, str]], k: int, earlier: Callable[[], str]
) -> list[str]:
    """When segment k closes a group or compound command (`{ bash; } >f <<EOF`, `(bash; true) <<EOF`,
    `if …; then bash; fi <<EOF`, `while …; done <<EOF`), the heredoc is the stdin of the commands
    inside it. Where the group opened is not worked out: every earlier segment counts (fail closed)."""
    toks = strip_redirections(tokens_of(MARK_RE.sub(" ", segs[k][1])))
    closes = bool(toks) and (
        toks[0] in CLOSE_WORDS or any(t.endswith(")") and "(" not in t for t in toks)
    )
    if not closes:
        return []
    before = [seg for _, seg in split_shell(earlier()) + segs[:k]]
    return before + [" ".join(toks).rstrip(")")]


def _consumer(text: str) -> str:
    toks = plain(tokens_of(text))
    head = basename_cmd(re.split(r"&?[<>]", toks[0], maxsplit=1)[0]) if toks else ""
    if head in SHELLS | SOURCE | {"eval"} or re.match(r"^\$\{?SHELL\}?$", head):
        return "shell"
    if head != "xargs":
        return ""
    k = 1
    while k < len(toks) and toks[k].startswith("-"):
        k += 2 if toks[k] in ("-I", "-n", "-P", "-L", "-d", "-E", "-s", "-a") else 1
    inner = plain(toks[k:])
    runs = bool(inner) and basename_cmd(inner[0]) in SHELLS | SOURCE | {"eval"}
    return "shell" if runs else "xargs"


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
    if len(toks) > 1 and basename_cmd(toks[0]) in MULTICALL:
        return plain(toks[1:])  # busybox rm -rf … runs rm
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
        rest = rest[2:] if _takes_next(opt, OPT_WRAPPERS[head]) else rest[1:]
    return rest[1:] if head == "timeout" else rest


def _takes_next(opt: str, arg_opts: frozenset[str]) -> bool:
    """Whether the option's value is the next word: -u, --user, or a cluster ending in one (-nu root).
    In -uroot the rest of the word is the value."""
    if opt in arg_opts or opt.startswith("--"):
        return opt in arg_opts
    first = next((k for k, ch in enumerate(opt[1:], 1) if "-" + ch in arg_opts), 0)
    return first == len(opt) - 1 and first > 0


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
    end, saw_case = _paren_end(text, start, True)
    if end == n and saw_case:
        # a `case` read that never closes may be a misread (`$(true case x) rm …`): read without it
        end = _paren_end(text, start, False)[0]
    return end


def _paren_end(text: str, start: int, case_aware: bool) -> tuple[int, bool]:
    """(index of the ) closing $( at start, or len(text); whether a `case` was read)."""
    n = len(text)
    level, quote, j = 1, "", start
    cases: list[int] = []  # paren level at each open `case`: a `)` there ends a pattern
    saw_case = False
    while j < n:
        c = text[j]
        if quote in ('"', "$'") and c == "\\":
            j += 2  # \" inside "…" and \' inside $'…' do not close them
            continue
        word_start = j == start or text[j - 1] in " \t\n;|&("
        if quote:
            quote = "" if c == quote[-1] else quote
        elif c == "$" and text.startswith("'", j + 1):
            quote = "$'"
            j += 1
        elif c == "#" and word_start:
            nl = text.find("\n", j)
            j = n if nl == -1 else nl
            continue
        elif c == "\\":
            j += 1
        elif c in ("'", '"'):
            quote = c
        elif case_aware and word_start and _case_word(text, start, j, cases, level):
            saw_case = True
        elif c == "(":
            level += 1
        elif c == ")":
            if cases and cases[-1] == level:
                j += 1  # `a)` of a case pattern
                continue
            level -= 1
            if not level:
                return j, saw_case
        j += 1
    return n, saw_case


def _case_word(text: str, start: int, j: int, cases: list[int], level: int) -> bool:
    """`case W in` in command position opens a pattern list at this paren level; `esac` closes it.
    True when j starts one. `echo case x` or `true case x) …` is an argument, not a case."""
    if CASE_RE.match(text, j) and _command_position(text[start:j]):
        cases.append(level)
        return True
    if cases and ESAC_RE.match(text, j):
        cases.pop()
        return True
    return False


def _command_position(before: str) -> bool:
    """Whether a word after `before` starts a command: at the start, after ; | & ( or a newline,
    or after a reserved word that a command follows (then, do, else …)."""
    before = before.rstrip(" \t")
    return not before or before[-1] in ";|&(\n" or bool(CMD_WORD_RE.search(before))


# ─── what a command runs or writes ─────────────────────────────────────────

URL_RE = re.compile(r"^(https?|ftp)://", re.IGNORECASE)
# interpreter options that take a value before the script (bash -o x, python3 -W x, node -r x)
SCRIPT_ARG_OPTS = frozenset(
    (
        "-o +o -O +O -W -X -r --require -I -M --import --loader --experimental-loader"
        " --rcfile --init-file"
    ).split()
)
# of those, the ones whose value is a file the interpreter runs first (node -r ./x.js, bash --rcfile x)
LOAD_OPTS = frozenset(
    "-r --require --import --loader --experimental-loader --rcfile --init-file".split()
)


def reads_stdin(toks: list[str]) -> bool:
    """An interpreter with no script argument (or `-`) runs what comes in on stdin."""
    for t in toks[1:]:
        if t == "-":
            return True
        if t in ("-c", "-e", "-m", "-E", "--eval"):
            return False
        if not t.startswith("-"):
            return False
    return True


SHELL_VALUE_OPTS = frozenset("-o +o -O +O --rcfile --init-file".split())


def shell_reads_stdin(toks: list[str]) -> bool:
    """A shell runs stdin when it has no script file, or with -s (bash -s stable, bash -o pipefail)."""
    k = 1
    while k < len(toks):
        t = toks[k]
        if t in SHELL_VALUE_OPTS or t in (
            "&>",
            "&>>",
        ):  # &> /tmp/log: skip its target too
            k += 2
            continue
        if t == "-":
            return True
        if t == "--":
            return k + 1 >= len(toks)
        if re.match(r"^[-+][A-Za-z]+$", t):
            if t[0] == "-" and "s" in t[1:]:
                return True
            if t[0] == "-" and "c" in t[1:]:
                return False
            if _takes_value(t):
                k += 2  # -euo pipefail: the value follows the cluster
                continue
        elif not t.startswith(("-", "+", "&>")):  # &>log is a redirection
            return False  # a script file: stdin is its data
        k += 1
    return True


def glued_redirect(t: str) -> tuple[str, str] | None:
    """('sh', '>/tmp/log') for `sh>/tmp/log`, ('sh', '&>log') for `sh&>log`; None when the word has
    no redirection after a command name. Found by index, not a regex: a word may be megabytes long."""
    cut = min((i for i in (t.find("<"), t.find(">")) if i > 0), default=-1)
    if cut < 0:
        return None
    cut -= t[cut - 1] == "&"
    word = t[:cut]
    if not word or word.isdigit() or any(c in word for c in "&'\""):
        return None
    return word, t[cut:]


def _takes_value(t: str) -> bool:
    """A shell option cluster ending in -o/-O takes the next word: -euo pipefail, +eo x."""
    return bool(re.match(r"^[-+][A-Za-z]*[oO][A-Za-z]*$", t))


def code_arg(head: str, toks: list[str]) -> str | None:
    """The code string of `bash -c CODE`, `python3 -c CODE`, `node -e CODE`."""
    letter = "c" if head in SHELLS or head.startswith("python") else "e"
    k = 1
    while k < len(toks):
        t = toks[k]
        if t in ("-o", "+o", "-O", "+O", "--rcfile", "--init-file"):
            k += 2
            continue
        if t == "--eval" and letter == "e":
            return toks[k + 1] if k + 1 < len(toks) else None
        if t.startswith("--eval=") and letter == "e":
            return t.split("=", 1)[1]
        if t.startswith("--") and len(t) > 2:
            k += 1  # bash --norc -c CODE, node --no-warnings -e CODE
            continue
        if re.match(r"^[-+][A-Za-z]+$", t):  # +e turns an option off: bash +e -c CODE
            if t[0] == "-" and letter in t[1:]:
                return toks[k + 1] if k + 1 < len(toks) else None
            k += 2 if head in SHELLS and _takes_value(t) else 1  # bash -euo pipefail -c
            continue
        return None
    return None


def run_files(toks: list[str]) -> list[str]:
    """Files a shell or interpreter runs: files loaded by an option (node -r x, bash --rcfile x),
    a module (python3 -m x reads x.py), then its first argument after options and their values
    (bash -o errexit i.sh, python3 -W ignore i.py)."""
    files: list[str] = []
    head = basename_cmd(toks[0])
    # bash -m is job control and bash -r restricted mode, not values
    shell = head in SHELLS
    k = 1
    while (
        k < len(toks) and toks[k].startswith(("-", "+")) and toks[k] not in ("-", "--")
    ):
        t = toks[k]
        nxt = toks[k + 1] if k + 1 < len(toks) else ""
        if not shell and t.startswith("-m") and not t.startswith("--"):
            return files + _module_files(t[2:] or nxt, ".py")
        if head == "perl" and t.startswith("-M"):
            files += _module_files((t[2:] or nxt).split("=")[0], ".pm")  # perl -Mx
        elif t in LOAD_OPTS:
            files.append(nxt)
        elif "=" in t and t.split("=", 1)[0] in LOAD_OPTS:
            files.append(t.split("=", 1)[1])  # --require=./x.js
        elif not shell and t.startswith("-r") and len(t) > 2:
            files.append(t[2:])  # ruby -r./x.rb, node -r./x.js
        k += 2 if t in SCRIPT_ARG_OPTS or (shell and _takes_value(t)) else 1
    if k < len(toks) and toks[k] == "--":
        k += 1
    return files + toks[k : k + 1]


def _module_files(name: str, ext: str) -> list[str]:
    """Files a module name may load: python3 -m p.x reads p/x.py (a package needs no __init__),
    perl -MA::B reads A/B.pm. Each part counts, since the downloaded file is known by its name."""
    parts = [p for p in re.split(r"\.|::", name) if p]
    return [f for p in parts for f in (p, p + ext)]


def fetch_outputs(head: str, toks: list[str]) -> set[str]:
    """File names a curl/wget call writes: -o NAME, -O (the URL's name), wget's default name."""
    url_names = {
        posixpath.basename(re.split(r"[?#]", t)[0]) for t in toks[1:] if URL_RE.match(t)
    }
    names = (
        _curl_outputs(toks, url_names)
        if head == "curl"
        else _wget_outputs(toks, url_names)
    )
    return {posixpath.basename(x) for x in names if x and x != "-"}


def _curl_outputs(toks: list[str], url_names: set[str]) -> set[str]:
    names: set[str] = set()
    for k, t in enumerate(toks[1:], 1):
        nxt = toks[k + 1] if k + 1 < len(toks) else ""
        short = re.match(r"^-([A-Za-z]+)$", t)
        glued = re.match(r"^-([A-Za-np-z]*)o(.+)$", t)  # -oNAME, -sLoNAME
        if t.startswith("--output="):
            names.add(t.split("=", 1)[1])
        elif glued:
            names.add(glued.group(2))
        elif t == "--output" or (short and short.group(1).endswith("o")):
            names.add(nxt)  # -o NAME, -fsSLo NAME
        elif t in ("--remote-name", "--remote-name-all") or (
            short and "O" in short.group(1)
        ):
            names |= url_names
    return names


def _wget_outputs(toks: list[str], url_names: set[str]) -> set[str]:
    doc: str | None = None
    for k, t in enumerate(toks[1:], 1):
        nxt = toks[k + 1] if k + 1 < len(toks) else ""
        short = re.match(r"^-([A-Za-z]*O)(.*)$", t)
        if t.startswith("--output-document="):
            doc = t.split("=", 1)[1]
        elif t == "--output-document":
            doc = nxt
        elif short:
            doc = short.group(2) or nxt  # -O NAME, -qO-, -ONAME
    if doc is None:
        return url_names
    return set() if doc == "-" else {doc}
