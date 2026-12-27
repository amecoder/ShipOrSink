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
# name, a number, a string, `)` or `]` it is a division. `obj.require('…')` and
# `x.import(…)` are method calls, not imports.
# Accepted limits: JSX text is read as code, so an apostrophe in it opens a
# string up to the end of that line; TS type positions are read like code.

import re

Tok = tuple[str, str]  # (kind, text): id, num, str, tpl, re, p (punctuator)

SPACE = re.compile(r"\s+")
LINE_COMMENT = re.compile(r"//[^\n]*")
BLOCK_COMMENT = re.compile(r"/\*.*?(?:\*/|\Z)", re.S)
IDENT = re.compile(r"[A-Za-z_$\u00a0-\uffff][\w$\u00a0-\uffff]*")
NUMBER = re.compile(r"\.?\d[\w.]*")
PUNCT = re.compile(r"\.\.\.|\?\.|\S")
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
CLOSERS = frozenset({")", "]"})  # after a } a statement starts, so / is a regex


def _end(rx: re.Pattern[str], text: str, i: int) -> int:
    """End of rx matched at i (every caller's pattern can match there)."""
    m = rx.match(text, i)
    return m.end() if m else i + 1


def _regex_here(out: list[Tok]) -> bool:
    if not out:
        return True
    kind, text = out[-1]
    if kind == "id":
        return text in EXPR_WORDS
    if kind == "p":
        return text not in CLOSERS
    return False  # a number, string, template or regex ends an expression


def _template(text: str, i: int, out: list[Tok]) -> int:
    """Scan a template literal whose body starts at i; its ${ } code joins out."""
    n = len(text)
    while i < n:
        i = _end(TEMPLATE_TEXT, text, i)
        if i >= n:
            break
        if text[i] == "`":
            out.append(("tpl", ""))
            return i + 1
        out.append(("p", "${"))
        inner, i = tokens(text, i + 2, nested=True)
        out.extend(inner)
        out.append(("p", "}"))
    out.append(("tpl", ""))
    return n


def _skip(text: str, i: int) -> int | None:
    """End of the whitespace or comment at i, or None when there is none."""
    if text[i].isspace():
        return _end(SPACE, text, i)
    if text.startswith("//", i):
        return _end(LINE_COMMENT, text, i)
    if text.startswith("/*", i):
        return _end(BLOCK_COMMENT, text, i)
    return None


def _literal(text: str, i: int, out: list[Tok]) -> int | None:
    """End of the string, template or regex literal at i, appended to out."""
    c = text[i]
    if c in QUOTED:
        m = QUOTED[c].match(text, i)
        out.append(("str", m.group(1) if m else ""))
        return m.end() if m else i + 1
    if c == "`":
        return _template(text, i + 1, out)
    if c == "/" and _regex_here(out):
        out.append(("re", ""))
        return _end(REGEX, text, i)
    return None


def tokens(text: str, i: int = 0, nested: bool = False) -> tuple[list[Tok], int]:
    """Tokens from i; nested stops after the } that closes a template's ${."""
    out: list[Tok] = []
    depth, n = 0, len(text)
    while i < n:
        end = _skip(text, i)
        if end is None:
            end = _literal(text, i, out)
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
    return out, n


def specifiers(text: str) -> list[str]:
    """The module strings this file imports, exports from or requires."""
    toks, _ = tokens(text)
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
