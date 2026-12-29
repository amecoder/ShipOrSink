from __future__ import annotations

# The C-family lexer of sos_comment_lex: JS and TS, Java, Kotlin, Go, Rust,
# Swift, Dart and C#. It knows each language's string forms (raw, verbatim,
# triple-quoted, char literals and Rust lifetimes), nested block comments, and
# for JS the regex literals and the code inside template `${ ... }`.

import re

from sos_comment_lex import Scan  # pyright: ignore[reportMissingImports]  # a sibling in scripts/

# block comments nest in these languages
NESTING = frozenset({"rust", "swift", "kotlin", "dart"})
# ' starts a char literal (closed within a few chars), not a string
CHAR_QUOTE = frozenset({"java", "kotlin", "go", "rust", "csharp"})
CHAR_LIT_RE = re.compile(r"'(?:\\(?:u\{[0-9a-fA-F]+\}|x[0-9a-fA-F]{2}|.)|[^'\\\n])'")
STRING_RE = re.compile(r"(b?r(#*)|(\$@|@\$|@)|(\$+)|(#+)|r)?(\"\"\"|'''|\"|'|`)")
# after one of these a / starts a regex literal in JS, not a division
REGEX_AFTER = set("(,=:[!&|?{};+-*%<>~^")
REGEX_WORDS = frozenset(
    {
        "return",
        "typeof",
        "case",
        "in",
        "of",
        "delete",
        "void",
        "throw",
        "new",
        "else",
        "do",
        "yield",
        "await",
    }
)


class Cursor:
    """Walks the text keeping the 1-based line of the current position."""

    def __init__(self, text: str) -> None:
        self.text, self.i, self.line = text, 0, 1

    def peek(self, s: str) -> bool:
        return self.text.startswith(s, self.i)

    def take(self, n: int = 1) -> None:
        self.line += self.text.count("\n", self.i, self.i + n)
        self.i += n


def scan_c(lang: str, text: str) -> Scan:
    out, c = Scan(), Cursor(text)
    n = len(text)
    holes: list[int] = []  # open `${`: brace depth inside each
    recent = ""  # the last significant code, to tell a regex from a division
    while c.i < n:
        ch = text[c.i]
        if c.peek("//"):
            end = text.find("\n", c.i)
            end = n if end < 0 else end
            out.comment(c.line, text[c.i : end].rstrip())
            c.take(end - c.i)
        elif c.peek("/*"):
            block_comment(lang, c, out)
        elif (
            lang == "js"
            and ch == "/"
            and regex_may_start(recent)
            and regex_literal(c, out)
        ):
            recent += '"'
        elif lang == "js" and ch == "`":
            c.take()
            recent += enter_template(c, out, holes)
        elif lang == "js" and ch == "}" and holes and holes[-1] == 0:
            holes.pop()
            c.take()
            recent += enter_template(c, out, holes)
        elif ch in "\"'`" or string_prefix(lang, text, c.i):
            c_string(lang, c, out)
            recent += '"'
        else:
            if holes and ch in "{}":
                holes[-1] += 1 if ch == "{" else -1
            if ch != "\n":
                out.add_code(c.line, ch)
            if not ch.isspace():
                recent = (recent + ch)[-40:]
            elif recent and recent[-1] != " ":
                recent += " "
            c.take()
    return out


def block_comment(lang: str, c: Cursor, out: Scan) -> None:
    depth, first, text = 0, c.line, c.text
    start, parts = c.i, []
    while c.i < len(text):
        if c.peek("/*") and (depth == 0 or lang in NESTING):
            depth += 1
            c.take(2)
        elif c.peek("*/"):
            depth -= 1
            c.take(2)
            if depth == 0:
                break
        elif text[c.i] == "\n":
            parts.append(text[start : c.i].rstrip())
            c.take()
            start = c.i
        else:
            c.take()
    parts.append(text[start : c.i].rstrip())
    out.block(first, parts)


def enter_template(c: Cursor, out: Scan, holes: list[int]) -> str:
    """Read template text; what `recent` gets: an expression start at `${`, a value at the closing `."""
    if template_text(c, out):
        holes.append(0)
        return " {"  # a regex may open the expression inside ${
    return '"'


def regex_may_start(recent: str) -> bool:
    tail = recent.rstrip()
    if not tail:
        return True
    if tail.endswith(("++", "--")):
        return False  # a postfix ++/-- ends a value: the / after it divides
    if tail[-1] in REGEX_AFTER:
        return True
    word = re.search(r"[A-Za-z_$][\w$]*$", tail)
    return word is not None and word.group(0) in REGEX_WORDS


def regex_literal(c: Cursor, out: Scan) -> bool:
    """Read a JS regex literal at the cursor; False (cursor unmoved) when it is not one."""
    text, i, in_class = c.text, c.i + 1, False
    while i < len(text) and text[i] != "\n":
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "[":
            in_class = True
        elif ch == "]":
            in_class = False
        elif ch == "/" and not in_class:
            j = i + 1
            while j < len(text) and (text[j].isalpha()):
                j += 1
            out.add_code(c.line, '"S"')
            c.take(j - c.i)
            return True
        i += 1
    return False


def template_text(c: Cursor, out: Scan) -> bool:
    """Read template text after ` or }; True when it stops at `${` (code follows)."""
    line, text, start = c.line, c.text, c.i
    while c.i < len(text):
        if text[c.i] == "\\":
            c.take(2)
        elif text[c.i] == "`":
            out.add_code(line, '"S"' if text[start : c.i].strip() else '""')
            c.take()
            return False
        elif c.peek("${"):
            out.add_code(line, '"S"' if text[start : c.i].strip() else '""')
            c.take(2)
            return True
        else:
            c.take()
    return False


def string_prefix(lang: str, text: str, i: int) -> bool:
    """A raw or verbatim string opener at i: r"..", r#".."#, @"..", #"..."#."""
    prev = text[i - 1] if i else " "
    if prev.isalnum() or prev == "_":
        return False
    if lang == "rust":
        return bool(re.match(r"b?r#*\"", text[i : i + 40]))
    if lang == "csharp":
        return bool(re.match(r"(\$@|@\$|@|\$+)\"", text[i : i + 4]))
    if lang == "swift":
        return bool(re.match(r"#+\"", text[i : i + 20]))
    if lang == "dart":
        return bool(re.match(r"r['\"]", text[i : i + 2]))
    return False


def c_string(lang: str, c: Cursor, out: Scan) -> None:
    text, i, line = c.text, c.i, c.line
    if text[i] == "'" and lang in CHAR_QUOTE:
        m = CHAR_LIT_RE.match(text, i)
        if not m:  # a Rust lifetime or a stray quote: plain code
            out.add_code(line, "'")
            c.take()
            return
        out.add_code(line, '"S"')
        c.take(m.end() - i)
        return
    m = STRING_RE.match(text, i)
    if not m:
        out.add_code(line, text[i])
        c.take()
        return
    prefix, quote = m.group(1) or "", m.group(6)
    hashes = m.group(2) or m.group(5) or ""
    verbatim = bool(m.group(3))
    raw = (
        prefix.startswith(("r", "b"))
        or verbatim
        or bool(m.group(5))
        or quote == "`"  # Go raw string (JS backticks are read by template_text)
        or (quote == '"""' and lang == "kotlin")
    )
    multiline = (
        len(quote) == 3 or quote == "`" or verbatim or bool(hashes) or lang == "rust"
    )
    c.take(m.end() - i)
    closer, start = quote + hashes, c.i
    while c.i < len(text):
        if verbatim and c.peek('""'):
            c.take(2)
        elif not raw and text[c.i] == "\\":
            c.take(2)
        elif c.peek(closer):
            break
        elif text[c.i] == "\n" and not multiline:
            break  # an unclosed one-line string ends at the line end
        else:
            c.take()
    body = text[start : c.i]
    if c.peek(closer):
        c.take(len(closer))
    out.add_code(line, '"S"' if body.strip() else '""')
