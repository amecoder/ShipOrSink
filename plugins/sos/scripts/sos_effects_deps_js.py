from __future__ import annotations

# Module specifiers of one TypeScript/JavaScript file (sos_effects_deps.py).
#
# specifiers(text) tokenizes the file and returns the string of every
#   import … from '…'   export … from '…'   import '…'
#   import('…')         require('…')
# wherever it stands in code: inside `{...require('./a')}`, a template
# literal's ${ … } (scanned as code, recursively) or any expression. Comments,
# the text of strings and templates, and regex literals are no code, so an
# import that only appears there is none. A `/` starts a regex literal when the
# token before it cannot end an expression (an operator, an opening bracket,
# a closing brace, a keyword such as return, or the start of the file); after a
# name, a number, a string, `)`, `]` or a postfix `++`/`--` it is a division.
# `obj.require('…')` and `x.import(…)` are method calls, not imports.
# With jsx (every extension but .ts, .mts and .cts) a `<` where an expression
# starts, before a name or `>`, opens a JSX element: tags with their quoted and
# {…} attributes, child text (an apostrophe in it is text) and nested elements
# are skipped up to the matching close; only the {…} parts are read as code.
# A leading byte order mark is dropped. Accepted limits (DECISIONS.md D9): a
# regex literal right after `)` (`if (x) /re/.test(s)`) reads as a division;
# in .tsx a generic arrow `<T,>() =>` reads as a JSX element; TS type
# positions are read like code.

import re

Tok = tuple[str, str]  # (kind, text): id, num, str, tpl, re, jsx, p (punctuator)

SPACE = re.compile(r"\s+")
LINE_COMMENT = re.compile(r"//[^\n]*")
BLOCK_COMMENT = re.compile(r"/\*.*?(?:\*/|\Z)", re.S)
IDENT = re.compile(r"[A-Za-z_$\u00a0-\uffff][\w$\u00a0-\uffff]*")
NUMBER = re.compile(r"\.?\d[\w.]*")
PUNCT = re.compile(r"\+\+|--|\.\.\.|\?\.|\S")
QUOTED = {
    "'": re.compile(r"'((?:[^'\\\n]|\\.)*)'?", re.S),
    '"': re.compile(r'"((?:[^"\\\n]|\\.)*)"?', re.S),
}
REGEX = re.compile(r"/(?:[^/\\\[\n]|\\.|\[(?:[^\]\\\n]|\\.)*\]?)*/?[\w$]*")
TEMPLATE_TEXT = re.compile(r"(?:[^`\\$]|\\.|\$(?!\{))*", re.S)
# after these words an expression starts, so `/` opens a regex literal
EXPR_WORDS = frozenset(
    {"return", "typeof", "case", "do", "else", "in", "of", "new", "delete"}
    | {"void", "throw", "yield", "await", "instanceof", "extends"}
)
# after these an expression has ended, so / divides; after a } a statement starts
CLOSERS = frozenset({")", "]", "++", "--"})
JSX_STOP = re.compile(r"[<{]")
NO_JSX = (".ts", ".mts", ".cts")
BOM = "\ufeff"


def _end(rx: re.Pattern[str], text: str, i: int) -> int:
    """End of rx matched at i (every caller's pattern can match there)."""
    m = rx.match(text, i)
    return m.end() if m else i + 1


def _regex_here(out: list[Tok]) -> bool:
    """Whether an expression may start here (so / is a regex, < may be JSX)."""
    if not out:
        return True
    kind, text = out[-1]
    if kind == "id":
        return text in EXPR_WORDS
    if kind == "p":
        return text not in CLOSERS
    return False  # a number, string, template, regex or element ends an expression


class Scanner:
    """Tokens of one file; jsx turns JSX element recognition on."""

    def __init__(self, text: str, jsx: bool) -> None:
        self.text = text.removeprefix(BOM)
        self.jsx = jsx
        self.n = len(self.text)

    def tokens(self, i: int = 0, nested: bool = False) -> tuple[list[Tok], int]:
        """Tokens from i; nested stops after the } that closes a ${ or {…}."""
        text, depth = self.text, 0
        out: list[Tok] = []
        while i < self.n:
            end = self._skip(i)
            if end is None:
                end = self._literal(i, out)
            if end is not None:
                i = end
                continue
            m = IDENT.match(text, i) or NUMBER.match(text, i)
            if m:
                out.append(("id" if m.re is IDENT else "num", m.group()))
                i = m.end()
                continue
            c = text[i]
            if c == "{":
                depth += 1
            elif c == "}":
                if nested and depth == 0:
                    return out, i + 1
                depth -= 1
            end = _end(PUNCT, text, i)
            out.append(("p", text[i:end]))
            i = end
        return out, self.n

    def _skip(self, i: int) -> int | None:
        """End of the whitespace or comment at i, or None when there is none."""
        text = self.text
        if text[i].isspace():
            return _end(SPACE, text, i)
        if text.startswith("//", i):
            return _end(LINE_COMMENT, text, i)
        if text.startswith("/*", i):
            return _end(BLOCK_COMMENT, text, i)
        return None

    def _literal(self, i: int, out: list[Tok]) -> int | None:
        """End of the string, template, regex or JSX element at i (into out)."""
        text, c = self.text, self.text[i]
        if c in QUOTED:
            m = QUOTED[c].match(text, i)
            out.append(("str", m.group(1) if m else ""))
            return m.end() if m else i + 1
        if c == "`":
            return self._template(i + 1, out)
        if c == "/" and _regex_here(out):
            out.append(("re", ""))
            return _end(REGEX, text, i)
        nxt = text[i + 1 : i + 2]
        if c == "<" and self.jsx and _regex_here(out) and (nxt.isalpha() or nxt == ">"):
            end = self._element(i, out)
            out.append(("jsx", ""))
            return end
        return None

    def _code(self, i: int, out: list[Tok]) -> int:
        """Read the code of a ${ or { whose inside starts at i into out."""
        inner, i = self.tokens(i, nested=True)
        out += [("p", "{"), *inner, ("p", "}")]
        return i

    def _template(self, i: int, out: list[Tok]) -> int:
        """Scan a template literal whose body starts at i."""
        while i < self.n:
            i = _end(TEMPLATE_TEXT, self.text, i)
            if i >= self.n:
                break
            if self.text[i] == "`":
                out.append(("tpl", ""))
                return i + 1
            i = self._code(i + 2, out)
        out.append(("tpl", ""))
        return self.n

    def _element(self, i: int, out: list[Tok]) -> int:
        """End of the JSX element whose < is at i; its {…} code goes to out."""
        text, depth = self.text, 0
        while i < self.n:
            if text.startswith("</", i):
                j = text.find(">", i)
                i = self.n if j < 0 else j + 1
                depth -= 1
                if depth <= 0:
                    return i
            else:
                i, closed = self._tag(i + 1, out)
                if not closed:
                    depth += 1
                elif depth == 0:
                    return i
            i = self._children(i, out)
        return self.n

    def _tag(self, i: int, out: list[Tok]) -> tuple[int, bool]:
        """(end, self-closing) of the tag whose name starts at i."""
        text = self.text
        while i < self.n:
            c = text[i]
            if text.startswith("/>", i):
                return i + 2, True
            if c == ">":
                return i + 1, False
            if c == "{":
                i = self._code(i + 1, out)
            elif c in "'\"":  # attribute strings have no escapes
                j = text.find(c, i + 1)
                i = self.n if j < 0 else j + 1
            else:
                i += 1
        return self.n, True

    def _children(self, i: int, out: list[Tok]) -> int:
        """Skip child text up to the next tag; {…} children are code."""
        while i < self.n:
            m = JSX_STOP.search(self.text, i)
            if not m:
                return self.n
            if m.group() == "<":
                return m.start()
            i = self._code(m.end(), out)
        return self.n


def tokens(text: str, jsx: bool = False) -> list[Tok]:
    return Scanner(text, jsx).tokens()[0]


def specifiers(text: str, jsx: bool = False) -> list[str]:
    """The module strings this file imports, exports from or requires."""
    toks = tokens(text, jsx)
    out = []
    for k, (kind, word) in enumerate(toks):
        if kind != "id" or word not in ("import", "require", "from"):
            continue
        if k and toks[k - 1] in (("p", "."), ("p", "?.")):
            continue  # a method or property of that name
        nxt = toks[k + 1 : k + 4]
        if word != "require" and nxt[:1] and nxt[0][0] == "str":
            out.append(nxt[0][1])
        elif (
            word != "from"
            and len(nxt) == 3
            and nxt[0] == ("p", "(")
            and nxt[1][0] == "str"
            and nxt[2] == ("p", ")")
        ):
            out.append(nxt[1][1])
    return out
