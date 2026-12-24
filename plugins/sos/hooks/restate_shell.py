#!/usr/bin/env python3
"""Shell-command readers for the restate gate: split a command line into segments and judge git, awk,
gh api, sed and xargs arguments, and the shape of a for loop. None of them calls back into restate_gate.

Split from restate_gate.py to keep that file under the 800-line limit.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass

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
        "range-diff",
        "merge-base",
    }
)
# git tag lists only with these options; with none of them a bare word creates a tag. -v/--verify runs
# gpg.program, -a/-s/-d/-f/-m and friends write, so anything not listed here is refused.
GIT_TAG_LIST = frozenset(
    {"-l", "--list", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at"}
)
# Display options, with or without =value. A signature atom in --format (%(signature), %(*signature:signer))
# or sort key (signature, -*signature) checks the signature, which runs gpg.program like -v. tag_lists refuses
# any value that names "signature" at all, %(contents:signature) included: that only keeps the turn locked.
GIT_TAG_DISPLAY = frozenset({"--sort", "--format", "--column", "--no-column", "--color", "--no-color"})
SIGNATURE = re.compile(r"signature", re.I)
GIT_TAG_SHORT = re.compile(r"-[lin0-9]+")  # -l, -n5, -i (ignore case) and clusters of them
# git grep -O/--open-files-in-pager runs a program on the matching files.
GIT_GREP_PAGER = "--open-files-in-pager"
# git reflog subcommands that only show; git keeps adding writing ones (drop 2.49, write 2.50).
GIT_REFLOG_READ = frozenset({"show", "list", "exists"})
# Options that only say where the repository is: --git-dir=X, --work-tree X, ...
GIT_LOCATION = ("--git-dir", "--work-tree")
# awk runs a command with system(), getline and a pipe, and gawk loads more code with @load and @f().
AWK_UNSAFE = re.compile(r"system|getline|@")
# One | that is not half of ||: print | "cmd", print |& "cmd" and "cmd" | getline.
AWK_PIPE = re.compile(r"(?<!\|)\|(?!\|)")
AWK_PRINT = re.compile(r"\bprintf?\b")
GIT_BRANCH_FLAGS = frozenset(
    {"--show-current", "-a", "--all", "-r", "--remotes", "-v", "-vv", "--list", "-l"}
)
GIT_LIST_ONLY = frozenset(
    {"stash", "worktree"}
)  # read only as "<sub> list" (stash also "show")
GIT_CAT_FILE_FLAGS = frozenset(
    {"-p", "-t", "-s", "-e"}
)  # --textconv/--filters run configured drivers
# Long options that write a file or run a program (a configured diff or textconv driver). git accepts any
# unique abbreviation ("--u" for --upload-pack), so an option is refused when it starts one of these or one
# of these starts it.
# --show-signature (and %G placeholders in a format, refused apart) hands signatures to gpg.program.
GIT_UNSAFE_LONG = (
    "--output",
    "--upload-pack",
    "--exec",
    "--ext-diff",
    "--textconv",
    "--show-signature",
)
# A word the shell ends a word on; a # right after one of these starts a comment.
WORD_BREAKS = " \t\n;|&()<>"
# zsh reads $NAME[...] as a subscript and evaluates it as arithmetic, where a NAME[$(cmd)] in the value runs cmd.
# Special and positional parameters take a subscript too ($*[x], $0[x], $1[x]), with zsh flags before them.
SUBSCRIPT = re.compile(r"\$[#+^=~]*(?:[A-Za-z_][A-Za-z0-9_]*|[0-9]+|[@*#?$!-])\[")
# The shell splits words on blanks only; Python's \s and shlex also split on these, so the two would disagree.
ODD_SPACE = re.compile(r"[\r\v\f]")
# bash opens a network connection for a redirect to these.
DEV_NET = re.compile(r"/dev/(?:tcp|udp)/")


@dataclass(frozen=True)
class OptSpec:
    """The options a command may get, each spelled out in full. Anything else is refused: an unknown option,
    an abbreviation ("--o" for --output) and a short letter not listed, wherever it stands in a cluster.
    flags: short letters that stand alone. values: short letters that take a value, glued ("-k2") or the next
    word ("-k 2"). glued: short letters whose value can only be glued ("-Iseconds"). long_flags: long options
    without a value. long_values: long options with a value ("--key=2" or "--key 2"). long_glued: long options
    whose value can only follow "=" (GNU optional arguments: "--replace=X"; bare "--replace" is refused, since
    the tool would not take the next word as its value)."""

    flags: str = ""
    values: str = ""
    glued: str = ""
    long_flags: frozenset[str] = frozenset()
    long_values: frozenset[str] = frozenset()
    long_glued: frozenset[str] = frozenset()


# GNU sort: ordering and field options only. -o/--output writes a file, -T/-S/--compress-program and
# --files0-from are left out with every other option.
SORT = OptSpec(
    flags="bdfgiMhnRrVuszcCm",
    values="kt",
    long_flags=frozenset(
        {
            "--ignore-leading-blanks",
            "--dictionary-order",
            "--ignore-case",
            "--general-numeric-sort",
            "--ignore-nonprinting",
            "--month-sort",
            "--human-numeric-sort",
            "--numeric-sort",
            "--random-sort",
            "--reverse",
            "--version-sort",
            "--check",
            "--merge",
            "--stable",
            "--unique",
            "--zero-terminated",
        }
    ),
    long_values=frozenset({"--key", "--field-separator"}),
)
# date: print options only; -s/--set and a bare MMDDhhmm operand set the clock, -f reads a file of dates.
DATE = OptSpec(
    flags="uR",
    values="dr",
    glued="I",
    long_flags=frozenset({"--utc", "--universal", "--rfc-email", "--iso-8601"}),
    long_values=frozenset({"--date", "--reference"}),
    long_glued=frozenset({"--iso-8601", "--rfc-3339"}),
)
# xargs (GNU and BSD): options end at the first word that is not one, the command follows. GNU's -i, -l, -e
# and bare --replace, --max-lines, --eof take an optional value that must be glued, so they are refused.
XARGS = OptSpec(
    flags="0rtx",
    values="nLPsdIa",
    long_flags=frozenset({"--null", "--no-run-if-empty", "--verbose", "--exit"}),
    long_values=frozenset(
        {"--max-args", "--max-procs", "--max-chars", "--delimiter", "--arg-file"}
    ),
    long_glued=frozenset({"--replace", "--max-lines"}),
)
# gh api with these options sends GET: -X/--method, -f/-F/--field/--raw-field and --input are left out.
GH_API = OptSpec(
    flags="i",
    values="Hqtp",
    long_flags=frozenset(
        {"--paginate", "--slurp", "--include", "--silent", "--verbose"}
    ),
    long_values=frozenset(
        {"--header", "--jq", "--template", "--cache", "--hostname", "--preview"}
    ),
)
# gh auth status without -t/--show-token, which prints the token.
GH_AUTH_STATUS = OptSpec(
    flags="a",
    values="h",
    long_flags=frozenset({"--active"}),
    long_values=frozenset({"--hostname"}),
)
# git fetch updates only remote-tracking refs, FETCH_HEAD and the tags git follows by default with these options. -u, --depth, --unshallow,
# --upload-pack, --tags and refspecs with ":" or "+" or a "tag NAME" pair (which write local refs) are left out.
GIT_FETCH = OptSpec(
    flags="qvp",
    long_flags=frozenset(
        {"--quiet", "--verbose", "--prune", "--all", "--no-tags", "--dry-run"}
    ),
)
GIT_LS_REMOTE = OptSpec(
    flags="htqb",
    long_flags=frozenset(
        {
            "--heads",
            "--tags",
            "--branches",
            "--refs",
            "--quiet",
            "--exit-code",
            "--get-url",
            "--symref",
        }
    ),
    long_values=frozenset({"--sort"}),
)
# sed scripts that only print or substitute. A /regex/ address or s/// part cannot hold another command,
# and the s flags exclude w (write a file) and e (run the pattern space as a command).
# A backslash takes the next character with it, and "\/" is refused: sed reads it as a slash inside the regex,
# so "/a\/,/e cmd #/p" would end the address later than this reader thinks and run e or w.
SED_RE = r"(?:[^/\\\n]|\\[^/\n])*"
SED_ADDR = rf"(?:[0-9$]+|/{SED_RE}/)"
SED_PRINT = re.compile(rf"{SED_ADDR}(?:,(?:{SED_ADDR}|[0-9$+]+))?p")
SED_SUB = re.compile(rf"s/{SED_RE}/{SED_RE}/[gpI0-9]*")
# test and [ compare these as numbers; zsh evaluates each side as arithmetic, so only integers are let through.
ARITH_TEST = frozenset({"-eq", "-ne", "-lt", "-le", "-gt", "-ge"})
# zsh also evaluates the file descriptor of -t as arithmetic.
ARITH_UNARY = frozenset({"-t"})
INTEGER = re.compile(r"-?[0-9]+")
SAFE_REDIRECT = re.compile(r"[ \t]*(/dev/null|&[12])(?=[ \t\n;|&]|$)")
BRACED_NAME = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_]*\}")
# Braces the shell leaves as they are: "{}" (xargs -I {}) and git's "@{0}", "@{upstream}". Any other unquoted
# brace may expand ({a,b}, nested or with quoted parts), so it is refused.
GIT_AT_BRACE = re.compile(r"\{[\w.:/-]*\}")
# A $NAME or ${NAME} the shell expands; the third group catches $1, $@, $* and a lone $.
VAR_REF = re.compile(r"\$(?:\{([^}]*)\}|([A-Za-z_][A-Za-z0-9_]*)|(.?))")
BLANKS = " \t"  # the shell splits words on these only, not on \r or other characters Python calls space
GLOB_START = "*?["


def join_lines(command: str) -> str:
    """Drop backslash-newline outside single quotes and outside comments, as the shell does before it reads
    words. A # at the start of a word opens a comment that runs to the end of the line as written: bash and
    zsh do not join lines there, so "true # \\" followed by a newline leaves the next line a command."""
    out: list[str] = []
    quote = ""
    boundary = True  # at the start of a word
    i, n = 0, len(command)
    while i < n:
        c = command[i]
        if quote == "'":
            quote = "" if c == "'" else quote
        elif c == "\\" and i + 1 < n:
            if command[i + 1] != "\n":
                out.extend((c, command[i + 1]))
                boundary = False
            i += 2  # a joined line leaves the word state as it was
            continue
        elif c == "#" and boundary and not quote:
            end = command.find("\n", i)
            end = n if end < 0 else end
            out.append(command[i:end])
            i = end
            continue
        elif c in "'\"" and not (quote == '"' and c == "'"):
            quote = "" if quote == c else c
        out.append(c)
        boundary = not quote and c in WORD_BREAKS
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
                # append, not a new list per $: a long run of $ must not take seconds (the hook would time out)
                found.append((ref.group(1) or ref.group(2) or "", quote == '"'))
        elif c in "'\"" and not (quote == '"' and c == "'"):
            quote = "" if quote == c else c
        i += 1
    return found


def glob_words(segment: str) -> bool:
    """True when a word starts with an unquoted * ? or [, or a word starting with "-" holds one ("-delet?"):
    either may expand to a file named like an option."""
    quote, start, dash = (
        "",
        True,
        False,
    )  # dash: the word began with "-", so a glob may name an option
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
            start, dash = True, False
        else:
            lone_bracket = c == "[" and segment[i + 1 : i + 2] in ("", *BLANKS)
            if (
                (start or dash) and c in GLOB_START and not lone_bracket
            ):  # "[" alone is the test command
                return True
            if start:
                dash = c == "-"
            start = False
        i += 1
    return False


def split_command(command: str) -> list[str] | None:
    """Segments between unquoted ; & | and newlines, comments dropped. None when the command can write a file
    or run other code, or when the shell would split it differently: a redirect to anything but /dev/null or a
    file descriptor, $( ), backticks, ${...} other than ${NAME}, $[...], $'...', $"...", a here-document,
    a subshell, a brace other than {} and git's @{...}, zsh's $~ $= $^ and $NAME[...], or /dev/tcp and
    /dev/udp. Backslash-newline is joined first, as the shell does."""
    command = join_lines(command)
    if DEV_NET.search(command) or ODD_SPACE.search(command):
        return None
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
        elif c == "$" and command[i + 1 : i + 2] in ("~", "=", "^"):
            return None  # zsh $~x globs the value (with (e:...:) qualifiers), $=x splits it, $^x distributes it
        elif c == "$" and SUBSCRIPT.match(command, i):
            return None  # zsh $x[...]: the subscript is arithmetic, which can run a command
        elif c == "\\" and i + 1 < n:
            if command[i + 1] == "\n":
                return None  # join_lines left it, so this reader and the shell disagree on a comment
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


def operands(args: list[str], spec: OptSpec, stop: bool = False) -> list[str] | None:
    """The words of args that are neither options nor option values, or None when an option is not on spec's
    list or lacks its value. stop: options end at the first operand and the rest is returned whole (xargs,
    where a command follows); otherwise options may stand anywhere, as GNU tools and gh allow."""
    found: list[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg == "--":
            return [*found, *args[i:]]
        if arg.startswith("--"):
            name, eq, _ = arg.partition("=")
            if name in spec.long_values:
                if not eq:
                    if i >= len(args):
                        return None
                    i += 1
            elif not (
                (eq and name in spec.long_glued) or (not eq and arg in spec.long_flags)
            ):
                return None
        elif arg.startswith("-") and arg != "-":
            for pos, letter in enumerate(arg[1:], start=1):
                if letter in spec.glued:
                    break  # the rest of the cluster, possibly empty, is its value
                if letter in spec.values:
                    if pos == len(arg) - 1:  # the value is the next word
                        if i >= len(args):
                            return None
                        i += 1
                    break
                if letter not in spec.flags:
                    return None
        elif stop:
            return [*found, *args[i - 1 :]]
        else:
            found.append(arg)
    return found


def git_unsafe(arg: str) -> bool:
    """A long option that is, or abbreviates, one of GIT_UNSAFE_LONG."""
    name = arg.split("=", 1)[0]
    if not name.startswith("--") or name == "--":
        return False
    return any(u.startswith(name) or name.startswith(u) for u in GIT_UNSAFE_LONG)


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
    if any(git_unsafe(o) or "%G" in o for o in opts):
        return False
    if sub == "fetch":
        refs = operands(opts, GIT_FETCH)
        return refs is not None and not any(
            ":" in r or r.startswith("+") or r == "tag" for r in refs
        )
    if sub == "ls-remote":  # <transport>::<address> runs git-remote-<transport>
        words = operands(opts, GIT_LS_REMOTE)
        return words is not None and not any("::" in w for w in words)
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
    if sub == "tag":
        return tag_lists(opts)
    if sub == "cat-file":
        return (
            all(o in GIT_CAT_FILE_FLAGS for o in flags) and len(opts) - len(flags) == 1
        )
    if sub == "remote":
        return opts == ["-v"] or (opts[:1] == ["get-url"] and len(opts) == 2)
    if sub == "check-ignore":
        return "--stdin" not in opts
    if sub == "grep":
        return not any(grep_pager(o) for o in opts)
    if sub == "reflog":
        return reflog_reads(opts)
    return sub in GIT_READ


def tag_lists(opts: list[str]) -> bool:
    """git tag that only lists: no options, or only listing options. A plain word is a pattern (with -l or
    --list), the value of --contains and friends, or else the name of a tag to create."""
    flags = [o for o in opts if o.startswith("-")]
    # --format/--sort only glued to their value ("--format X" hides X among the patterns)
    if any(
        o in ("--format", "--sort")
        or (o.split("=", 1)[0] in ("--format", "--sort") and SIGNATURE.search(o.split("=", 1)[1]))
        for o in flags
    ):
        return False
    known = all(
        o.split("=", 1)[0] in GIT_TAG_LIST | GIT_TAG_DISPLAY or GIT_TAG_SHORT.fullmatch(o)
        for o in flags
    )
    lists = any(
        o in GIT_TAG_LIST
        or o.split("=", 1)[0] in GIT_TAG_LIST
        or (GIT_TAG_SHORT.fullmatch(o) and ("l" in o or "n" in o))
        for o in flags
    )
    return known and (lists or len(flags) == len(opts))


def reflog_reads(opts: list[str]) -> bool:
    """git reflog that only shows entries.

    git keeps unknown options before the subcommand ("reflog --all expire"), so the first word that is
    not an option decides. It must be a showing subcommand or a ref spelled so it cannot be one (HEAD,
    @{...}, a path): a bare name such as "main" is refused, as a new writing subcommand would look the same.
    """
    # A number is an option value ("-n 5"), never a subcommand.
    word = next(
        (
            o
            for o in opts
            if not o.startswith("-") and not (o.isascii() and o.isdigit())
        ),
        None,
    )
    if word is None:
        return True
    return (
        word in GIT_REFLOG_READ
        or word.startswith("HEAD")
        or any(c in word for c in "@/^~")
    )


def grep_pager(arg: str) -> bool:
    """git grep -O (alone or in a short cluster) or --open-files-in-pager and its abbreviations.

    A short cluster with an O is refused even when the O is a value ("-eO"): refusing a read is the
    safe side. "--o" is ambiguous in git, so refusing it as an abbreviation is safe too.
    """
    name = arg.split("=", 1)[0]
    if name.startswith("--"):
        return len(name) > 2 and GIT_GREP_PAGER.startswith(name)
    return name.startswith("-") and "O" in name[1:]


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
    return i < len(args) and awk_program_reads(args[i])


def awk_program_reads(program: str) -> bool:
    """An awk program that cannot run a command or write a file: no system, getline, @ or single |, and
    no > after the first print or printf. Only print and printf write to a file with > and >>, so a > before
    them is a comparison. Strings and regular expressions are not taken apart: one holding ; or " could hide
    where a print statement ends, so any > after a print counts, even in a string or within parentheses."""
    if AWK_UNSAFE.search(program) or AWK_PIPE.search(program):
        return False
    first = AWK_PRINT.search(program)
    return first is None or ">" not in program[first.end() :]


def arith_test_safe(args: list[str]) -> bool:
    """Both sides of every -eq/-ne/-lt/-le/-gt/-ge in a test or [ are integers, and so is the word after -t."""
    for k, arg in enumerate(args):
        if arg in ARITH_UNARY and k + 1 < len(args):
            if not INTEGER.fullmatch(args[k + 1]):
                return False
        elif arg in ARITH_TEST:
            left = args[k - 1] if k > 0 else ""
            right = args[k + 1] if k + 1 < len(args) else ""
            if not (INTEGER.fullmatch(left) and INTEGER.fullmatch(right)):
                return False
    return True


def search_reads(cmd: str, args: list[str]) -> bool:
    """rg, fd and uniq. rg --pre/-z and fd --exec/-l start other programs; a second uniq operand is written."""
    if cmd == "rg":
        return not any(
            a.startswith(("--pre", "--hostname-bin", "--search-zip"))
            or short_flag(a, "z")
            for a in args
        )
    if cmd == "fd":
        return not any(
            a.startswith(("--exec", "--list-details")) or short_flag(a, "xXl")
            for a in args
        )
    return all(a.startswith("-") and a != "--" for a in args)  # uniq: options only


def gh_api_reads(args: list[str]) -> bool:
    """gh api <endpoint> with options that keep the request a GET."""
    endpoint = operands(args, GH_API)
    return endpoint is not None and len(endpoint) == 1


def gh_auth_status_reads(args: list[str]) -> bool:
    return operands(args, GH_AUTH_STATUS) == []


# base64, GNU and BSD: decode, wrap and ignore options only. BSD -o/--output writes a file, so it is left out
# with every other option. BSD -i takes an input file, GNU -i is a flag: as a value letter both stay read-only.
BASE64 = OptSpec(
    flags="dD",
    values="wbi",
    long_flags=frozenset({"--decode", "--ignore-garbage"}),
    long_values=frozenset({"--wrap", "--break", "--input"}),
)
CHECKED = {"sort": SORT, "base64": BASE64}


def checked_reads(cmd: str, args: list[str]) -> bool:
    """A command whose every option is listed in its OptSpec (sort, base64)."""
    return operands(args, CHECKED[cmd]) is not None


def date_reads(args: list[str]) -> bool:
    """date that prints: one +FORMAT at most; any other operand sets the clock."""
    words = operands(args, DATE)
    return (
        words is not None and len(words) <= 1 and all(w.startswith("+") for w in words)
    )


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
    """The command xargs would run, after its options. None when an option is not on XARGS or lacks its value."""
    return operands(args, XARGS, stop=True)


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


# A loop word the body may get in place of its variable: no blank, quote, glob, $ or brace, so putting it in
# the text gives the shell's own word. Not "=" first: zsh turns an unquoted "=ls" into the path of ls.
LOOP_LITERAL = re.compile(r"[A-Za-z0-9_./:@%+,-][A-Za-z0-9_./:@%+=,-]*")
MAX_LOOP_COMBOS = 64  # body copies judged for one segment; more is refused, so the hook stays fast


def put_words(segment: str, values: dict[str, str]) -> str:
    """The segment with each $NAME / ${NAME} in `values` replaced by its word, outside single quotes."""
    out: list[str] = []
    quote = ""
    i = 0
    while i < len(segment):
        c = segment[i]
        if quote == "'":
            quote = "" if c == "'" else quote
        elif c == "\\":
            out.append(segment[i : i + 2])
            i += 2
            continue
        elif c == "$":
            ref = VAR_REF.match(segment, i)
            name = (ref.group(1) or ref.group(2) or "") if ref else ""
            if ref and name in values:
                out.append(values[name])
                i = ref.end()
                continue
        elif c in "'\"" and not (quote == '"' and c == "'"):
            quote = "" if quote == c else c
        out.append(c)
        i += 1
    return "".join(out)


LOOP_ASSIGN = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=")


def changed_loops(parsed: list[tuple[str, list[str]]]) -> set[int]:
    """Indexes of for heads whose variable the body sets again: an inner loop of the same name or NAME=…
    ("for r in a; do r=-delete; find . "$r"; done"). Their words no longer say what $r holds."""
    stack: list[tuple[str, int]] = []
    changed: set[int] = set()
    for i, (_, argv) in enumerate(parsed):
        words = argv[1:] if argv[:1] == ["do"] else argv
        if words[:1] == ["for"] and len(words) > 1:
            changed.update(k for name, k in stack if name == words[1])
        set_here = set()  # every leading NAME=value: "x=1 r=-delete find ..." sets r too
        for word in words:
            match = LOOP_ASSIGN.match(word)
            if match is None:
                break
            set_here.add(match.group(1))
        changed.update(k for name, k in stack if name in set_here)
        if argv[:1] == ["for"] and len(argv) > 1:
            stack.append((argv[1], i))
        elif argv[:1] == ["done"] and stack:
            stack.pop()
    return changed


Copies = list[tuple[str, list[str]]]


def expand_loops(parsed: list[tuple[str, list[str]]]) -> list[tuple[str, list[str], Copies | None]]:
    """Each segment with the copies of it a loop runs: one per loop word, the word in place of the variable,
    so "for r in a b; do gh repo view $r; done" can be judged as "gh repo view a" and "gh repo view b".
    Copies is None when the segment uses no loop variable, uses one whose words are not all LOOP_LITERAL or
    that the body sets again, puts a word with "-" in an unquoted variable, or would need more than
    MAX_LOOP_COMBOS copies: then only the segment itself is judged. The caller judges the copies only when
    the segment itself does not pass. The loop shape itself is checked by loops_closed first."""
    changed = changed_loops(parsed)
    stack: list[tuple[str, list[str] | None]] = []
    out: list[tuple[str, list[str], Copies | None]] = []
    for i, (segment, argv) in enumerate(parsed):
        if argv[:1] == ["for"] and len(argv) > 1:
            words = argv[3:]
            literal = i not in changed and all(LOOP_LITERAL.fullmatch(w) for w in words)
            stack.append((argv[1], words if literal else None))
            out.append((segment, argv, None))
            continue
        if argv[:1] == ["done"] and stack:
            stack.pop()
        out.append((segment, argv, loop_copies(segment, dict(stack))))
    return out


def loop_copies(segment: str, bound: dict[str, list[str] | None]) -> Copies | None:
    """The copies of one segment for the loop variables it uses (the inner loop wins in `bound`)."""
    refs = [(n, q) for n, q in expanded_vars(segment) if n in bound]
    if not refs or any(bound[n] is None for n, _ in refs):
        return None
    if any(not q and any("-" in w for w in bound[n] or []) for n, q in refs):
        return None
    combos: list[dict[str, str]] = [{}]
    for name in dict.fromkeys(n for n, _ in refs):
        if len(combos) * len(bound[name] or []) > MAX_LOOP_COMBOS:
            return None  # counted before the copies are made
        combos = [{**c, name: w} for c in combos for w in bound[name] or []]
    copies: Copies = []
    for values in combos:
        text = put_words(segment, values)
        copies.append((text, shlex.split(text)))
    return copies
