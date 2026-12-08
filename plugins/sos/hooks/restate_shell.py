#!/usr/bin/env python3
"""Shell-command readers for the restate gate: split a command line into segments and judge git, awk,
gh api, sed and xargs arguments, and the shape of a for loop. None of them calls back into restate_gate.

Split from restate_gate.py to keep that file under the 800-line limit.
"""

from __future__ import annotations

import re

GIT_READ = frozenset(
    {
        "status",
        "log",
        "diff",
        "show",
        "rev-list",
        "ls-remote",
        "fetch",
        "ls-files",
        "ls-tree",
        "rev-parse",
    }
)
# Options that only say where the repository is: --git-dir=X, --work-tree X, ...
GIT_LOCATION = ("--git-dir", "--work-tree")
AWK_UNSAFE = re.compile(r"system|getline|[>|]")
GIT_BRANCH_FLAGS = frozenset(
    {"--show-current", "-a", "--all", "-r", "--remotes", "-v", "-vv", "--list", "-l"}
)
GIT_LIST_ONLY = frozenset(
    {"stash", "worktree"}
)  # read only as "<sub> list" (stash also "show")
GIT_CAT_FILE_FLAGS = frozenset(
    {"-p", "-t", "-s", "-e"}
)  # --textconv/--filters run configured drivers
# Long options that write a file or run a program; git accepts unique prefixes, so match the prefix.
GIT_UNSAFE_PREFIXES = ("--ou", "--up", "--ex")  # --output · --upload-pack · --exec
# gh api sends GET unless one of these sets a method or a request body.
GH_API_WRITE_SHORT = frozenset("XfF")
GH_API_WRITE_LONG = ("--method", "--field", "--raw-field", "--input")
# xargs options that take a value (GNU and BSD); the value is attached ("-n1") or the next argument ("-n 1").
XARGS_VALUE_LETTERS = frozenset("nLPsdEIaJRS")
XARGS_VALUE_LONG = frozenset(
    {
        "--max-args",
        "--max-lines",
        "--max-procs",
        "--max-chars",
        "--arg-file",
        "--delimiter",
        "--eof",
        "--replace",
        "--process-slot-var",
    }
)
# sed scripts that only print or substitute. A /regex/ address or s/// part cannot hold another command,
# and the s flags exclude w (write a file) and e (run the pattern space as a command).
SED_ADDR = r"(?:[0-9$]+|/[^/\n]*/)"
SED_PRINT = re.compile(rf"{SED_ADDR}(?:,(?:{SED_ADDR}|[0-9$+]+))?p")
SED_SUB = re.compile(r"s/[^/\n]*/[^/\n]*/[gpI0-9]*")
SAFE_REDIRECT = re.compile(r"\s*(/dev/null|&[12])(?=[\s;|&]|$)")
BRACED_NAME = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_]*\}")
# Braces the shell leaves as they are: "{}" (xargs -I {}) and git's "@{0}", "@{upstream}". Any other unquoted
# brace may expand ({a,b}, nested or with quoted parts), so it is refused.
GIT_AT_BRACE = re.compile(r"\{[\w.:/-]*\}")
# A $NAME or ${NAME} the shell expands; the third group catches $1, $@, $* and a lone $.
VAR_REF = re.compile(r"\$(?:\{([^}]*)\}|([A-Za-z_][A-Za-z0-9_]*)|(.?))")
BLANKS = " \t"  # the shell splits words on these only, not on \r or other characters Python calls space
GLOB_START = "*?["


def join_lines(command: str) -> str:
    """Drop backslash-newline outside single quotes, as the shell does before it reads words."""
    out: list[str] = []
    quote = ""
    i, n = 0, len(command)
    while i < n:
        c = command[i]
        if quote == "'":
            quote = "" if c == "'" else quote
        elif c == "\\" and i + 1 < n:
            if command[i + 1] == "\n":
                i += 2
                continue
            out.append(c)
            c = command[i + 1]
            i += 1
        elif c in "'\"" and not (quote == '"' and c == "'"):
            quote = "" if quote == c else c
        out.append(c)
        i += 1
    return "".join(out)


def expanded_vars(segment: str) -> list[tuple[str, bool]]:
    """(name, inside double quotes) of each variable the shell expands: outside single quotes. "" for $1, $@ ..."""
    found: list[tuple[str, bool]] = []
    quote = ""
    i = 0
    while i < len(segment):
        c = segment[i]
        if quote == "'":
            quote = "" if c == "'" else quote
        elif c == "\\":
            i += 1
        elif c == "$":
            ref = VAR_REF.match(segment, i)
            if ref:  # always matches; group 3 may be empty at the end
                found = [*found, (ref.group(1) or ref.group(2) or "", quote == '"')]
        elif c in "'\"" and not (quote == '"' and c == "'"):
            quote = "" if quote == c else c
        i += 1
    return found


def glob_words(segment: str) -> bool:
    """True when a word starts with an unquoted * ? or [, which may expand to a file named like an option."""
    quote, start = "", True
    i = 0
    while i < len(segment):
        c = segment[i]
        if quote:
            quote = "" if c == quote else quote
            start = False
        elif c == "\\":
            i += 1
            start = False
        elif c in "'\"":
            quote, start = c, False
        elif c in BLANKS:
            start = True
        else:
            if start and c in GLOB_START:
                return True
            start = False
        i += 1
    return False


def split_command(command: str) -> list[str] | None:
    """Segments between unquoted ; & | and newlines, comments dropped. None when the command can write a file
    or run other code, or when the shell would split it differently: a redirect to anything but /dev/null or a
    file descriptor, $( ), backticks, ${...} other than ${NAME}, $[...], $'...', $"...", a here-document,
    a subshell, or a brace other than {} and git's @{...}. Backslash-newline is joined first, as the shell does."""
    command = join_lines(command)
    segments: list[str] = []
    buf: list[str] = []
    quote = ""
    boundary = True  # at the start of a word: a # here starts a comment
    i, n = 0, len(command)
    while i < n:
        c = command[i]
        if quote == "'":
            buf.append(c)
            quote = "" if c == "'" else quote
        elif c == "`" or (c == "$" and command[i + 1 : i + 2] == "("):
            return None
        elif c == "$" and command[i + 1 : i + 2] in ("{", "["):
            # ${x@P}, ${x:-...} and $[...] can run code; only a plain ${NAME} is read
            braced = BRACED_NAME.match(command, i)
            if not braced:
                return None
            buf.extend(braced.group(0))
            i = braced.end() - 1
        elif c == "$" and not quote and command[i + 1 : i + 2] in ("'", '"'):
            return None  # $'...' and $"..." end where the shell, not this reader, says
        elif c == "\\" and i + 1 < n:
            buf.extend((c, command[i + 1]))
            i += 1
        elif quote == '"':
            buf.append(c)
            quote = "" if c == '"' else quote
        elif c in "'\"":
            quote = c
            buf.append(c)
        elif c == "&" and command[i + 1 : i + 2] == ">":
            pass  # "&>" — the redirect itself is judged on the next character
        elif c == ">":
            target = SAFE_REDIRECT.match(command, i + 1)
            if not target:
                return None
            if buf and buf[-1].isdigit() and (len(buf) == 1 or buf[-2] in BLANKS):
                buf.pop()  # the file descriptor number glued to the redirect ("2>")
            buf.append(" ")
            i = target.end() - 1
            boundary = True
            i += 1
            continue
        elif c == "<":
            if command[i + 1 : i + 2] in ("<", "("):
                return None
            buf.append(" ")
            boundary = True
            i += 1
            continue
        elif c in "()":
            return None  # subshell
        elif c == "{":
            if command[i : i + 2] == "{}":
                brace = "{}"
            elif (
                buf
                and buf[-1] == "@"
                and (at := GIT_AT_BRACE.match(command, i))
                and ".." not in at.group(0)
            ):
                brace = at.group(0)
            else:
                return (
                    None  # {a,b}, {1..3}, a group, or anything the shell might expand
                )
            buf.extend(brace)
            i += len(brace) - 1
        elif c == "#" and boundary:
            # a comment runs to the end of the line, quotes in it included; the next line is judged on its own
            end = command.find("\n", i)
            if end < 0:
                break
            i = end
            continue
        elif c in ";|&\n":
            segments.append("".join(buf))
            buf = []
            boundary = True
            i += 1
            continue
        else:
            buf.append(c)
            boundary = c in BLANKS
            i += 1
            continue
        boundary = False
        i += 1
    if quote:
        return None
    return [*segments, "".join(buf)]


def short_flag(arg: str, letters: str) -> bool:
    return (
        arg.startswith("-")
        and not arg.startswith("--")
        and any(ch in arg for ch in letters)
    )


def git_reads(args: list[str]) -> bool:
    rest = list(args)
    while rest and (
        rest[0] in ("-C", "--no-pager", *GIT_LOCATION)
        or rest[0].split("=", 1)[0] in GIT_LOCATION
    ):
        rest = rest[2:] if rest[0] in ("-C", *GIT_LOCATION) else rest[1:]
    if not rest:
        return False
    sub, opts = rest[0], rest[1:]
    if any(o.startswith(GIT_UNSAFE_PREFIXES) for o in opts):
        return False
    flags = [o for o in opts if o.startswith("-")]
    if sub == "branch":
        listing = (
            "--list" in opts or "-l" in opts
        )  # then the other words are name patterns
        return all(o in GIT_BRANCH_FLAGS for o in flags) and (
            listing or len(flags) == len(opts)
        )
    if sub in GIT_LIST_ONLY:
        reads = ("list", "show") if sub == "stash" else ("list",)
        return bool(opts) and opts[0] in reads
    if sub == "cat-file":
        return (
            all(o in GIT_CAT_FILE_FLAGS for o in flags) and len(opts) - len(flags) == 1
        )
    if sub == "remote":
        return opts == ["-v"] or (opts[:1] == ["get-url"] and len(opts) == 2)
    if sub == "check-ignore":
        return "--stdin" not in opts
    return sub in GIT_READ


def awk_reads(args: list[str]) -> bool:
    """awk with only -F and -v options and a program that cannot run a command or write a file."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        arg = args[i]
        if arg in ("-F", "-v"):
            i += 2
        elif arg.startswith(("-F", "-v")):
            i += 1
        else:
            return False  # -f runs a program file, -i inplace edits, the rest is not needed to read
    return i < len(args) and not AWK_UNSAFE.search(args[i])


def gh_api_reads(args: list[str]) -> bool:
    for arg in args:
        if arg.startswith("--"):
            if arg.startswith(GH_API_WRITE_LONG):
                return False
        elif arg.startswith("-") and arg[1:2] in GH_API_WRITE_SHORT:
            return False
    return True


def sed_reads(args: list[str]) -> bool:
    """sed -n with a print script, or sed with one substitution, then file names only."""
    if args[:1] == ["-n"]:
        script, files = args[1:2], args[2:]
        ok = bool(script) and bool(SED_PRINT.fullmatch(script[0]))
    else:
        script, files = args[:1], args[1:]
        ok = bool(script) and bool(SED_SUB.fullmatch(script[0]))
    return ok and not any(a.startswith("-") for a in files)


def xargs_command(args: list[str]) -> list[str] | None:
    """The command xargs would run, after its options. None when an option is missing its value."""
    i = 0
    while i < len(args) and args[i].startswith("-") and args[i] != "-":
        arg = args[i]
        i += 1
        if arg == "--":
            break
        if arg.startswith("--"):
            if "=" not in arg and arg in XARGS_VALUE_LONG:
                if i >= len(args):
                    return None
                i += 1
            continue
        for pos, letter in enumerate(arg[1:], start=1):
            if letter in XARGS_VALUE_LETTERS:
                if pos == len(arg) - 1:  # value is the next argument
                    if i >= len(args):
                        return None
                    i += 1
                break
    return args[i:]


def loops_closed(parsed: list[list[str]]) -> bool:
    """Every for head has its own do and done, in that order."""
    depth, want = 0, ""
    for argv in parsed:
        word = argv[0] if argv else ""
        if word == "for":
            if want == "do":
                return False
            depth, want = depth + 1, "do"
        elif word == "do":
            if want != "do":
                return False
            want = ""
        elif word == "done":
            if depth == 0 or want == "do":
                return False
            depth -= 1
    return depth == 0 and want == ""
