"""Here-doc bodies and inline code that are only data, for the shell reader (sos_shell).

A locked path named in text is not a write to it. These shapes are read as data:
- a here-doc that feeds cat or tee: the redirect or tee operand is what gets written;
- a here-doc that feeds `git commit -F -` or `gh pr|issue … --body-file -`;
- Python that only writes literal text to literal paths: those paths are the targets.
Anything the reader cannot prove to be one of these is read as before.

read_bodies() runs first, on the command as written: a patch keeps only the files it
names, and Python gets a comment naming the paths it builds from pieces.
"""

from __future__ import annotations

import ast
import re
import shlex
from typing import NamedTuple

from sos_shell_patch import patch_note, takes_patch
from sos_shell_pytext import joined_fragments

# A here-doc header that is one lone cat or tee and nothing else (E5)
DATA_HEREDOC_RE = re.compile(
    r"^\s*(?:cat|tee)(?:\s+[^\s|&;<>()`$]+|\s+\d*>>?\s*[^\s|&;<>()`$]+)*"
    r"\s+<<(-?)\s*(?:'(\w+)'|\"(\w+)\"|(\w+))"
    r"(?:\s+[^\s|&;<>()`$]+|\s+\d*>>?\s*[^\s|&;<>()`$]+)*\s*$"
)
# not part of `<<<`, and the delimiter word ends there (`<<EOF.x` ends at `EOF.x`, not `EOF`)
MARKER_RE = re.compile(r"(?<!<)<<(-?)\s*(?:'(\w+)'|\"(\w+)\"|(\w+))(?=$|[\s;&>])")
COMMENT_RE = re.compile(r"(?:^|\s)#")
PYTHON_RE = re.compile(r"python3?(?:\.\d+)?")
PYTHON_WORD_RE = re.compile(r"python[0-9.]*(?![\w-])")
PYTHON_FLAGS = frozenset({"-I", "-B", "-u", "-E"})
# Commands that may stand next to the here-doc's own one on its header line: none of them runs a file
BESIDE = frozenset({"mkdir", "cd", "ls", "echo", "wc", "cat"})
BESIDE_GIT = frozenset({"add", "commit", "status", "push", "log", "diff"})
# A coding line changes how Python decodes the source, so what ast reads is not what runs
CODING_RE = re.compile(r"^[ \t\f]*#.*?coding[:=]")
# a redirect the reader judges exactly: to a plain path or a descriptor, nothing glued behind it
REDIRECT_WORD_RE = re.compile(r"\d*>>?(&\d|[\w./-]*)")  # \w: letters of any language
PLAIN_PATH_RE = re.compile(r"[\w./-]+")
# names the writer check reads by meaning: code that rebinds one is not judged here
MEANT = frozenset({"open", "Path", "print"})


def quote_after(line: str, quote: str) -> str:
    """The open quote ("", "'" or '"') at the end of `line`, starting inside `quote`."""
    escaped = False
    for ch in line:
        if escaped:
            escaped = False
        elif ch == "\\" and quote != "'":
            escaped = True
        elif quote:
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
    return quote


class Part(NamedTuple):
    """One command of a header line: where it is and its words."""

    start: int
    end: int
    words: tuple[str, ...]


def header_parts(line: str) -> list[Part] | None:
    """The commands of `line` joined by `&&` or `;`, or None for any other shell syntax
    (pipes, groups, substitutions, expansions, background)."""
    if "`" in line or "$" in line:
        return None
    cuts: list[tuple[int, int]] = []
    quote, escaped, i = "", False, 0
    while i < len(line):
        ch = line[i]
        if escaped:
            escaped = False
        elif ch == "\\" and quote != "'":
            escaped = True
        elif quote:
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif ch == ";" or line.startswith("&&", i):
            width = 1 if ch == ";" else 2
            cuts.append((i, i + width))
            i += width
            continue
        elif ch in "|(){}" or (ch == "&" and line[i - 1 : i] != ">"):
            return None
        elif ch == "<" and not (line.startswith("<<", i) or line[i - 1 : i] == "<"):
            return None
        i += 1
    edges = [0, *(edge for cut in cuts for edge in cut), len(line)]
    parts: list[Part] = []
    for start, end in zip(edges[::2], edges[1::2]):
        try:
            words = tuple(shlex.split(MARKER_RE.sub(" ", line[start:end])))
        except ValueError:
            return None
        parts.append(Part(start, end, words))
    return parts


def runs_nothing(words: tuple[str, ...]) -> bool:
    """True for a command allowed beside the here-doc's own one."""
    if not words:
        return True
    if words[0] == "git":
        return len(words) > 1 and words[1] in BESIDE_GIT
    if words[0] == "gh":
        return len(words) > 1 and words[1] in ("pr", "issue")
    return words[0] in BESIDE


def reads_text(words: tuple[str, ...]) -> bool:
    """True when the command only stores what it reads from input."""
    if not words:
        return False
    if words[0] in ("cat", "tee"):
        return True
    fed = any(
        (flag in options and value == "-") or flag + value in glued
        for options, glued in [
            {
                "git": (("-F", "--file"), ("-F-", "--file=-")),
                "gh": (("-F", "--body-file"), ("-F-", "--body-file=-")),
            }.get(words[0], ((), ()))
        ]
        for flag, value in zip(words, (*words[1:], ""))
    )
    if words[0] == "git":
        return words[1:2] == ("commit",) and fed
    return words[0] == "gh" and words[1:2] in (("pr",), ("issue",)) and fed


def is_python(words: tuple[str, ...]) -> bool:
    """`python3 [-I -B …] [-]`, redirects aside: the here-doc is the program."""
    if not words or not PYTHON_RE.fullmatch(words[0]):
        return False
    rest, operand = [], False
    for w in words[1:]:
        if operand:
            if not PLAIN_PATH_RE.fullmatch(w):
                return False
            operand = False
        elif redirect := REDIRECT_WORD_RE.fullmatch(w):
            operand = not redirect.group(1)  # `> file` takes the next word
        elif w not in PYTHON_FLAGS:
            rest.append(w)
    return not operand and rest in ([], ["-"])


class NotPlain(Exception):
    """The code does more than write literal text to literal paths."""


def text_of(node: ast.expr, names: set[str]) -> None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return
    if isinstance(node, ast.Name) and node.id in names:
        return
    raise NotPlain


def literal(node: ast.expr) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        if not set(node.value) & set("$`\0\n"):
            return node.value
    raise NotPlain


def plain_keywords(call: ast.Call) -> None:
    for keyword in call.keywords:
        if keyword.arg != "encoding":
            raise NotPlain
        literal(keyword.value)


def opened(node: ast.expr) -> str:
    """The path of `open("p", "w"|"a")`."""
    if not (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "open"
        and len(node.args) == 2
        and literal(node.args[1]) in ("w", "a")
    ):
        raise NotPlain
    plain_keywords(node)
    return literal(node.args[0])


def written(node: ast.expr, names: set[str], handles: set[str]) -> list[str]:
    """The paths one call writes: `open(p, "w").write(s)`, `Path(p).write_text(s)`,
    `handle.write(s)`, or print of literal text (no path)."""
    if not isinstance(node, ast.Call):
        raise NotPlain
    func = node.func
    if isinstance(func, ast.Name) and func.id == "print" and not node.keywords:
        for arg in node.args:
            text_of(arg, names)
        return []
    if not (isinstance(func, ast.Attribute) and len(node.args) == 1):
        raise NotPlain
    text_of(node.args[0], names)
    target = func.value
    if func.attr == "write" and not node.keywords:
        if isinstance(target, ast.Name) and target.id in handles:
            return []
        return [opened(target)]
    if (
        func.attr == "write_text"
        and isinstance(target, ast.Call)
        and isinstance(target.func, ast.Name)
        and target.func.id == "Path"
        and len(target.args) == 1
        and not target.keywords
    ):
        plain_keywords(node)
        return [literal(target.args[0])]
    raise NotPlain


def statement(node: ast.stmt, names: set[str], handles: set[str]) -> list[str]:
    if isinstance(node, ast.ImportFrom):
        if node.module == "pathlib" and node.level == 0:
            if all(a.name == "Path" and a.asname is None for a in node.names):
                return []
    elif isinstance(node, ast.Assign) and len(node.targets) == 1:
        name = node.targets[0]
        if isinstance(name, ast.Name) and name.id not in MEANT:
            text_of(node.value, names)
            names.add(name.id)
            handles.discard(name.id)
            return []
    elif isinstance(node, ast.Expr):
        return written(node.value, names, handles)
    elif isinstance(node, ast.With) and len(node.items) == 1:
        handle = node.items[0].optional_vars
        if isinstance(handle, ast.Name) and handle.id not in MEANT:
            path = opened(node.items[0].context_expr)
            handles.add(handle.id)
            names.discard(handle.id)
            out = [path]
            for inner in node.body:
                out += statement(inner, names, handles)
            return out
    raise NotPlain


def writer_paths(code: str) -> list[str] | None:
    """The paths Python `code` writes, when writing literal text to literal paths is all it does."""
    if any(CODING_RE.match(line) for line in code.splitlines()[:2]):
        return None
    names: set[str] = set()
    handles: set[str] = set()
    try:
        tree = ast.parse(code)
        paths = [p for node in tree.body for p in statement(node, names, handles)]
    except (NotPlain, SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    return paths or None


def marker_of(line: str) -> re.Match[str] | None:
    """The one here-doc `line` opens, or None: none, several, a here-string, or a `<<` that is
    quoted, escaped or commented out."""
    marker = MARKER_RE.search(line)
    if not marker or line.count("<<") != 1 or "<<<" in line:
        return None
    before = line[: marker.start()]
    if quote_after(before, "") or before.endswith("\\") or COMMENT_RE.search(before):
        return None
    return marker


def body_end(lines: list[str], start: int, delim: str, strip_tabs: bool) -> int | None:
    for j in range(start, len(lines)):
        if (lines[j].lstrip("\t") if strip_tabs else lines[j]) == delim:
            return j
    return None


def rewritten(line: str, body: list[str], quoted: bool) -> str | None:
    """The header line to read in place of `line` and its `body`, or None to keep both."""
    parts = header_parts(line)
    marker = MARKER_RE.search(line)
    if parts is None or marker is None:
        return None
    own = [p for p in parts if p.start <= marker.start() < p.end]
    if len(own) != 1 or not all(
        runs_nothing(p.words) for p in parts if p is not own[0]
    ):
        return None
    words = own[0].words
    if reads_text(words):
        live = not quoted and any("$(" in b or "`" in b for b in body)
        return None if live else line
    if quoted and is_python(words):
        paths = writer_paths("\n".join(body) + "\n")
        if paths is not None:
            # what the code writes, as redirects ahead of the command: its own redirects stay as written
            writes = " ".join(f"> {shlex.quote(p)}" for p in paths)
            start = own[0].start
            return f"{line[:start]} : {writes} ; {line[start:].replace(marker.group(0), '', 1)}"
    return None


def drop_data_heredocs(command: str) -> str:
    """`command` without the bodies of here-docs that are only data (see the module text).

    Such a body is text written somewhere, not words the shell runs or a command
    consumes (E5). A body stays when its header has anything else (pipes, groups,
    a command that may run a file, a second here-doc), or when an unquoted
    delimiter lets $( ) or backticks in it run.
    """
    lines = command.split("\n")
    out: list[str] = []
    quote = ""  # a header inside a multi-line quote is only text
    i = 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        lone = None if quote else DATA_HEREDOC_RE.match(line)
        m = None if quote else marker_of(line)
        quote = quote_after(line, quote)
        if not m:
            continue
        delim = m.group(2) or m.group(3) or m.group(4)
        end = body_end(lines, i, delim, m.group(1) == "-")
        if end is None:
            continue
        body = lines[i:end]
        if m.group(1) == "-":
            body = [b.lstrip("\t") for b in body]
        quoted = m.group(4) is None
        header: str | None = line
        if not (lone and (quoted or not any("$(" in b or "`" in b for b in body))):
            header = rewritten(line, body, quoted)
        if header is None:
            continue
        if header == line:
            i = end  # keep the delimiter line, drop the body
        else:
            out[-1], i = header, end + 1  # nothing is left to feed: drop both
    return "\n".join(out)


def patch_header(line: str, body: list[str], quoted: bool) -> str | None:
    """`git apply - <<'EOF'` as a here-string of the files its patch names, or None."""
    parts = header_parts(line)
    marker = MARKER_RE.search(line)
    if parts is None or marker is None:
        return None
    own = [p for p in parts if p.start <= marker.start() < p.end]
    if len(own) != 1 or not takes_patch(own[0].words):
        return None
    note = patch_note("\n".join(body), quoted)
    if note is None:
        return None
    return f"{line[: marker.start()]}<<< {shlex.quote(note)}{line[marker.end() :]}"


def read_bodies(command: str) -> str:
    """`command` with its here-doc patches cut to file names and the paths its here-doc
    Python builds from pieces written out.

    This reads the bodies before sos_shell_subst.normalize pads operators inside them.
    """
    if "<<" not in command:
        return command
    lines = command.split("\n")
    out: list[str] = []
    quote, i = "", 0
    while i < len(lines):
        line = lines[i]
        joined = line.endswith("\\") or bool(i and lines[i - 1].endswith("\\"))
        out.append(line)
        i += 1
        m = None if quote else marker_of(line)
        quote = quote_after(line, quote)
        if not m:
            continue
        end = body_end(
            lines, i, m.group(2) or m.group(3) or m.group(4), m.group(1) == "-"
        )
        if end is None:
            continue
        body = [b.lstrip("\t") for b in lines[i:end]] if m.group(1) else lines[i:end]
        header = None if joined else patch_header(line, body, m.group(4) is None)
        if header is not None:
            out[-1], i = header, end + 1
            continue
        out += lines[i:end]
        if PYTHON_WORD_RE.search(line):
            built = joined_fragments("\n".join(body))
            out += ["# " + " ".join(built)] if built else []
        out.append(lines[end])
        i = end + 1
    return "\n".join(out)
