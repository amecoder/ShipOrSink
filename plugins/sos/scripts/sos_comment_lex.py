from __future__ import annotations

# Split a source file into comments and code, line by line, for comment-check.py.
#
# Scan.comments maps a 1-based line to the comment texts on it (marker kept:
# "# x", "// x", "/* x"); a block comment gives one entry per line it covers.
# Scan.units lists every comment whole (first line, last line, text), so a
# directive written over several lines of one block comment is read at once.
# Scan.code maps a line to its code with every string literal masked: "S" for
# a literal with text in it, "" for an empty one, so suppression attributes can
# be read (Justification = "S") while words inside strings are never judged.
# Lexers: Python (tokenize), C family (sos_comment_lex_c), and hash comments
# (shell, Ruby, YAML). Anything else is unknown.

import io
import re
import tokenize
from dataclasses import dataclass, field

C_EXT = {
    ".js": "js", ".jsx": "js", ".mjs": "js", ".cjs": "js",
    ".ts": "js", ".tsx": "js", ".mts": "js", ".cts": "js",
    ".java": "java", ".kt": "kotlin", ".kts": "kotlin", ".go": "go",
    ".rs": "rust", ".swift": "swift", ".dart": "dart", ".cs": "csharp",
}  # fmt: skip
HASH_EXT = {
    ".sh": "shell", ".bash": "shell", ".zsh": "shell", ".bats": "shell",
    ".rb": "ruby", ".yml": "yaml", ".yaml": "yaml",
}  # fmt: skip
PY_EXT = {".py", ".pyi"}
SHEBANG_RE = re.compile(r"^#!.*\b(?:env\s+(?:-\S+\s+)*)?(python3?|bash|sh|zsh|ruby)\b")
HEREDOC_RE = re.compile(r"<<(-|~)?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
BLOCK_SCALAR_RE = re.compile(r"(^|:|-)\s*[|>][-+0-9]*\s*(#.*)?$")


@dataclass(frozen=True)
class Unit:
    """One whole comment: its first and last line and its text on one line."""

    first: int
    last: int
    text: str


@dataclass
class Scan:
    comments: dict[int, list[str]] = field(default_factory=dict)
    units: list[Unit] = field(default_factory=list)
    code: dict[int, str] = field(default_factory=dict)

    def comment(self, line: int, text: str) -> None:
        """A comment that sits on one line."""
        if text:
            self.comments.setdefault(line, []).append(text)
            self.units.append(Unit(line, line, text))

    def block(self, first: int, parts: list[str]) -> None:
        """A comment over several lines: parts[k] is on line first + k."""
        for k, part in enumerate(parts):
            if part:
                self.comments.setdefault(first + k, []).append(part)
        # continuation lines lose their leading " * " so the block reads as one line
        joined = " ".join(
            [parts[0], *(re.sub(r"^\s*\*(?!/)\s?", "", p) for p in parts[1:])]
        )
        self.units.append(Unit(first, first + len(parts) - 1, joined))

    def add_code(self, line: int, text: str) -> None:
        self.code[line] = self.code.get(line, "") + text


def language(path: str, text: str) -> str | None:
    """The lexer name for `path`, from its extension or its shebang; None when unknown."""
    name = path.rsplit("/", 1)[-1]
    ext = name[name.rfind(".") :].lower() if "." in name else ""
    if ext in PY_EXT:
        return "python"
    if ext in C_EXT:
        return C_EXT[ext]
    if ext in HASH_EXT:
        return HASH_EXT[ext]
    if not ext:
        m = SHEBANG_RE.match(text.split("\n", 1)[0])
        if m:
            prog = m.group(1)
            if prog.startswith("python"):
                return "python"
            return "ruby" if prog == "ruby" else "shell"
    return None


def scan(lang: str, text: str) -> Scan:
    if lang == "python":
        return scan_python(text)
    if lang in ("shell", "ruby", "yaml"):
        return scan_hash(lang, text)
    from sos_comment_lex_c import scan_c  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

    return scan_c(lang, text)


def has_text(literal: str) -> bool:
    """True when a string literal (quotes and prefix included) holds non-space text."""
    body = re.sub(r"^[A-Za-z@$#]*(\"\"\"|'''|\"|'|`)", "", literal)
    body = re.sub(r"(\"\"\"|'''|\"|'|`)#*$", "", body)
    return bool(body.strip())


def scan_python(text: str) -> Scan:
    out = Scan()
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, SyntaxError):
        return scan_hash("shell", text)  # broken source: read # comments the plain way
    skip = {
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.ENDMARKER,
    }
    for tok in tokens:
        line = tok.start[0]
        if tok.type == tokenize.COMMENT:
            if not (line == 1 and tok.string.startswith("#!")):
                out.comment(line, tok.string)
        elif tok.type == tokenize.STRING:
            out.add_code(line, '"S"' if has_text(tok.string) else '""')
        elif tok.type not in skip:
            out.add_code(line, tok.string + " ")
    return out


def scan_hash(lang: str, text: str) -> Scan:
    out = Scan()
    lines = text.split("\n")
    quote = ""  # a quote still open from an earlier line
    heredocs: list[tuple[str, bool]] = []
    block_indent: int | None = (
        None  # YAML block scalar: lines deeper than this are text
    )
    in_begin = False  # Ruby =begin ... =end
    for no, raw in enumerate(lines, start=1):
        if heredocs:
            if _ends_heredoc(raw, *heredocs[0], lang):
                heredocs.pop(0)
            continue
        if lang == "ruby" and (in_begin or raw.startswith("=begin")):
            out.comment(no, raw)
            in_begin = not raw.startswith("=end")
            continue
        if lang == "yaml" and block_indent is not None and not quote:
            if not raw.strip() or len(raw) - len(raw.lstrip()) > block_indent:
                continue
            block_indent = None
        if no == 1 and raw.startswith("#!"):
            continue
        quote, found = _hash_line(lang, raw, no, quote, out)
        # a marker whose end line never comes is not a heredoc (a shift, a typo)
        heredocs += [
            h for h in found if any(_ends_heredoc(r, *h, lang) for r in lines[no:])
        ]
        if lang == "yaml" and not quote and BLOCK_SCALAR_RE.search(raw):
            block_indent = len(raw) - len(raw.lstrip())
    return out


def _ends_heredoc(raw: str, word: str, strip_tabs: bool, lang: str) -> bool:
    if lang == "ruby":
        return raw.strip() == word
    return (raw.lstrip("\t") if strip_tabs else raw) == word


def _heredoc_at(lang: str, raw: str, i: int) -> re.Match[str] | None:
    if raw.startswith("<<<", i) or raw.startswith("<<=", i):
        return None
    m = HEREDOC_RE.match(raw, i)
    if m is None:
        return None
    if lang == "shell":
        # inside $(( )) or (( )) << is a shift
        return None if raw[:i].count("((") > raw[:i].count("))") else m
    # Ruby: <<~X, <<-X, <<'X' or <<X with a capital first letter; `a <<b` is a shift
    word, prefix, quoted = m.group(3), m.group(1), m.group(2)
    if raw[i + 2 : i + 3].isspace():
        return None
    return m if prefix or quoted or word[0].isupper() else None


def _hash_line(
    lang: str, raw: str, no: int, quote: str, out: Scan
) -> tuple[str, list[tuple[str, bool]]]:
    """Read one line; return the quote still open at its end and heredocs it opens."""
    found: list[tuple[str, bool]] = []
    i, n = 0, len(raw)
    code: list[str] = []
    while i < n:
        ch = raw[i]
        if quote:
            if ch == "\\" and quote == '"':
                i += 2
                continue
            if ch == quote:
                if lang == "yaml" and quote == "'" and raw.startswith("''", i):
                    i += 2  # '' is a quote inside a YAML single-quoted string
                    continue
                quote = ""
                code.append('"S"')
            i += 1
            continue
        if ch == "\\" and lang != "yaml":
            code.append(raw[i : i + 2])
            i += 2
            continue
        if ch == "#" and (i == 0 or raw[i - 1].isspace() or raw[i - 1] in ";(|&"):
            out.comment(no, raw[i:].rstrip())
            break
        if ch in "'\"" and _opens_quote(lang, raw, i):
            quote = ch
            i += 1
            continue
        if ch == "<" and lang in ("shell", "ruby"):
            m = _heredoc_at(lang, raw, i)
            if m:
                found.append((m.group(3), m.group(1) == "-"))
                code.append(m.group(0))
                i = m.end()
                continue
        code.append(ch)
        i += 1
    out.add_code(no, "".join(code))
    return quote, found


def _opens_quote(lang: str, raw: str, i: int) -> bool:
    """In YAML a quote opens a string only at the start of a value."""
    if lang != "yaml":
        return True
    before = raw[:i].rstrip()
    return before == "" or before.endswith((":", "-", "[", "{", ",", "?"))
