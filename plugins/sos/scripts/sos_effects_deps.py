from __future__ import annotations

# Module dependency graph of one exported commit (sos_effects.py), and what
# HEAD adds to the merge-base's graph.
#
# edges(copy) reads every source file under copy and returns the set of
# (from, to) edges between modules of that copy; imports of anything outside
# it (os, express, kotlinx...) are no edge. Nodes are paths relative to copy
# for Python and TypeScript/JavaScript, package names for Kotlin and Java.
#   Python      ast: `import a.b`, `from a.b import c` (c may be a submodule),
#               relative imports; a.b must be a/b.py or a/b/__init__.py under
#               the copy root or src/
#   TS / JS     `import … from`, `export … from`, `import '…'`, `import(…)`,
#               `require(…)` found by a tokenizer (sos_effects_deps_js), so
#               comments, strings and regex literals are no imports; a ./ or
#               ../ specifier is tried as written, with each extension and as a
#               folder index (`./` too); a .js/.jsx/.mjs/.cjs one with no such
#               file is the TS file beside it (TS ESM: './a.js' is a.ts)
#   Kotlin/Java the file's `package` is the node (comments scrubbed);
#               `import x.y.Z` (or import static x.y.Z.m) is an edge to package
#               x.y only when the copy declares x.y and Z at the top of one of
#               its files (any class, interface, object, enum, annotation,
#               record or typealias; fun, val or var, generic or extension
#               ones too; or a file named Z); `import x.y.*` also when x.y
#               itself is declared. A longer external package that starts like
#               an in-repo one (com.vendor.lib) is no edge
# Test files (the skip predicate, sos_effects.is_test) are no nodes; neither are
# self edges. A file that cannot be parsed (too deep for ast, say) gives no edges
# and is listed under "unread"; it never stops the run. A leading byte order
# mark is dropped. This is a static approximation with known misses (no build
# tool resolution: tsconfig paths, sys.path, Gradle source sets): DECISIONS.md D9
# of docs/features/2026-12-27_backend-evidence.
# compare(base, head) returns the result's "deps" object: the new edges
# (head minus base), the number of removed edges, and a Mermaid flowchart that
# draws the new edges with the old edges touching their ends, the new ones
# highlighted by linkStyle — or no picture and 「새로 생긴 의존 없음」.

import ast
import os
import posixpath
import re
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
# scripts/ is put on sys.path just above, which neither Ruff nor Pyright follow
from sos_effects_deps_js import NO_JSX, specifiers  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above

Edge = tuple[str, str]
Skip = Callable[[str], bool]  # test files: sos_effects.is_test

PY_EXT = frozenset({".py"})
JS_EXT = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")
# a TS ESM import names the emitted .js file: these TS sources stand for it
TS_FOR_JS = {
    ".js": (".ts", ".tsx"),
    ".jsx": (".tsx",),
    ".mjs": (".mts",),
    ".cjs": (".cts",),
}
JVM_EXT = frozenset({".kt", ".kts", ".java"})
PY_ROOTS = ("", "src")
SKIP_DIRS = frozenset({".git", "node_modules", "__pycache__", ".venv", "venv"})
MAX_FILE = 1 << 20  # bytes; a bigger source file is generated, not written
MAX_DRAWN = 60  # past this many arrows only the new ones are drawn
NO_NEW = "새로 생긴 의존 없음"
HIGHLIGHT = "stroke:#d33,stroke-width:3px"

JVM_PACKAGE = re.compile(r"package\s+([\w.]+)")
JVM_IMPORT = re.compile(r"import\s+(?:static\s+)?([\w.]+?)(\.\*)?(?:\s+as\s+\w+)?")
# `enum class X`, `annotation class X`: the name is after the last keyword
JVM_TYPE = re.compile(
    r"\b(?:class|interface|object|typealias|enum|record)\s+(?!class\b|interface\b)(\w+)"
)
JVM_CALLABLE = re.compile(r"\b(?:fun|val|var)\s+")
CALLABLE_STOP = frozenset("(:=;{\n")
SCRUB_MARK = re.compile(r'//|/\*|"""|["\']')
UNPARSABLE = (SyntaxError, ValueError, RecursionError, MemoryError)


def scrub(text: str) -> tuple[str, list[str]]:
    """Kotlin/Java text without comments, each string as '#<n>'; and the strings."""
    out: list[str] = []
    lits: list[str] = []
    i, n = 0, len(text)
    while i < n:
        m = SCRUB_MARK.search(text, i)
        if not m:
            out.append(text[i:])
            break
        out.append(text[i : m.start()])
        k, i = m.group(), m.end()
        if k == "//":
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif k == "/*":
            j = text.find("*/", i)
            out.append(" ")
            i = n if j < 0 else j + 2
        else:
            j = _string_end(text, i, k)
            lits.append(text[i:j])
            out.append(f"'#{len(lits) - 1}'")
            i = min(n, j + len(k))
    return "".join(out), lits


def _string_end(text: str, i: int, quote: str) -> int:
    """Index of the quote closing a literal whose body starts at i."""
    n = len(text)
    if quote == '"""':
        j = text.find(quote, i)
        return n if j < 0 else j
    j = i
    while j < n and text[j] != quote and text[j] != "\n":
        j += 2 if text[j] == "\\" else 1
    return min(j, n)


def sources(copy: Path, skip: Skip) -> Iterator[tuple[str, str]]:
    """(relative posix path, text) of every readable non-test source file."""
    exts = PY_EXT | set(JS_EXT) | JVM_EXT
    for top, dirs, files in os.walk(copy):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            p = Path(top) / name
            rel = p.relative_to(copy).as_posix()
            if p.suffix.lower() not in exts or skip(rel) or p.is_symlink():
                continue
            try:
                if p.stat().st_size > MAX_FILE:
                    continue
                # utf-8-sig: a leading byte order mark is no part of the code
                yield rel, p.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue


# --- Python ---------------------------------------------------------------------


def _py_module(
    files: frozenset[str], parts: list[str], base: str | None = None
) -> str | None:
    """The file of module parts, under base (relative import) or the roots."""
    if not parts:
        return (
            posixpath.join(base, "__init__.py")
            if base is not None and posixpath.join(base, "__init__.py") in files
            else None
        )
    for root in PY_ROOTS if base is None else (base,):
        stem = posixpath.join(root, *parts)
        for cand in (stem + ".py", posixpath.join(stem, "__init__.py")):
            if cand in files:
                return cand
    return None


def _py_targets(path: str, node: ast.AST, files: frozenset[str]) -> Iterator[str]:
    if isinstance(node, ast.Import):
        for a in node.names:
            t = _py_module(files, a.name.split("."))
            if t:
                yield t
        return
    if not isinstance(node, ast.ImportFrom):
        return
    parts = node.module.split(".") if node.module else []
    base: str | None = None
    if node.level:
        if node.level - 1 > path.count("/"):
            return  # climbs out of the copy
        base = posixpath.dirname(path)
        for _ in range(node.level - 1):
            base = posixpath.dirname(base)
    owner = _py_module(files, parts, base)
    for a in node.names:
        sub = _py_module(files, [*parts, a.name], base) if a.name != "*" else None
        t = sub or owner
        if t:
            yield t


def py_edges(path: str, text: str, files: frozenset[str]) -> set[Edge]:
    tree = ast.parse(text, filename=path)  # UNPARSABLE is caught per file by edges()
    return {
        (path, t)
        for node in ast.walk(tree)
        for t in _py_targets(path, node, files)
        if t != path
    }


# --- TypeScript / JavaScript ------------------------------------------------------


def _js_resolve(path: str, spec: str, files: frozenset[str]) -> str | None:
    stem = posixpath.normpath(posixpath.join(posixpath.dirname(path), spec))
    if stem.startswith("..") or stem.startswith("/"):
        return None
    root, ext = posixpath.splitext(stem)
    cands = [stem, *(root + e for e in TS_FOR_JS.get(ext, ()))]
    cands += [stem + e for e in JS_EXT]
    # "./" normalizes to ".": its index lives at the folder's top
    cands += [posixpath.normpath(posixpath.join(stem, "index" + e)) for e in JS_EXT]
    for c in cands:
        if c in files and posixpath.splitext(c)[1] in JS_EXT:
            return c
    return None


def js_edges(path: str, text: str, files: frozenset[str]) -> set[Edge]:
    out = set()
    jsx = not path.endswith(NO_JSX)
    for spec in specifiers(text, jsx):
        if spec not in (".", "..") and not spec.startswith(("./", "../")):
            continue
        t = _js_resolve(path, spec, files)
        if t and t != path:
            out.add((path, t))
    return out


# --- Kotlin / Java ------------------------------------------------------------------


def _top_level(code: str) -> str:
    """code with every {…} body and (…) parameter list left out (the brackets
    stay): what is declared at the top, not constructor parameters."""
    out, braces, parens = [], 0, 0
    for piece in re.split(r"([{}()])", code):
        if piece == "{":
            braces += 1
        elif piece == "}":
            braces = max(0, braces - 1)
        elif braces:
            continue
        elif piece in "()" and piece:
            parens = max(0, parens + (1 if piece == "(" else -1))
            out.append(piece)
        elif parens == 0:
            out.append(piece)
    return " ".join(out)


def _callable_name(code: str, i: int) -> str | None:
    """Name of the fun/val/var whose rest starts at i.

    The text up to its ( : = ; { or line end, with <…> type parameters and
    arguments left out, is `[Receiver.]name [get|set|by …]`: the name is the
    first word after the last dot (`fun <T> List<T>.first()`, `val answer get()`)."""
    depth, j, flat = 0, i, []
    while j < len(code) and not (depth == 0 and code[j] in CALLABLE_STOP):
        c = code[j]
        if c in "<>":
            depth = max(0, depth + (1 if c == "<" else -1))
        elif depth == 0:
            flat.append(c)
        j += 1
    words = re.findall(r"\w+", "".join(flat).rsplit(".", 1)[-1])
    return words[0] if words else None


def jvm_members(path: str, code: str) -> set[str]:
    """Names declared at the top of one scrubbed Kotlin/Java file."""
    top = _top_level(code)
    found = {posixpath.splitext(posixpath.basename(path))[0]}
    found |= {m.group(1) for m in JVM_TYPE.finditer(top)}
    for m in JVM_CALLABLE.finditer(top):
        name = _callable_name(top, m.end())
        if name:
            found.add(name)
    return found


def jvm_edges(texts: dict[str, str]) -> set[Edge]:
    packages: dict[str, str] = {}
    imports: dict[str, list[tuple[list[str], bool]]] = {}
    members: dict[str, set[str]] = {}
    for path, text in texts.items():
        code, _ = scrub(text)
        sts = [st.strip() for st in re.split(r"[;\n]", code) if st.strip()]
        pkg = next((m.group(1) for st in sts if (m := JVM_PACKAGE.fullmatch(st))), None)
        if pkg is None:
            continue
        packages[path] = pkg
        members.setdefault(pkg, set()).update(jvm_members(path, code))
        imports[path] = [
            (m.group(1).split("."), bool(m.group(2)))
            for st in sts
            if (m := JVM_IMPORT.fullmatch(st))
        ]
    out = set()
    for path, own in packages.items():
        for names, star in imports[path]:
            target = _jvm_target(names, star, members)
            if target and target != own:
                out.add((own, target))
    return out


def _jvm_target(
    names: list[str], star: bool, members: dict[str, set[str]]
) -> str | None:
    """The in-copy package an import names, or None for an outside one."""
    if star and ".".join(names) in members:
        return ".".join(names)
    # x.y.Z (or x.y.Z.m, x.y.Z.*): package x.y must hold Z
    for n in range(len(names) - 1, 0, -1):
        pkg = ".".join(names[:n])
        if names[n] in members.get(pkg, ()):
            return pkg
    return None


def edges(copy: Path, skip: Skip) -> tuple[set[Edge], list[str]]:
    """Every in-copy module edge of the tree at copy, and the files not read."""
    texts = dict(sources(copy, skip))
    files = frozenset(texts)
    out: set[Edge] = set()
    unread: list[str] = []
    jvm: dict[str, str] = {}
    for path, text in texts.items():
        ext = posixpath.splitext(path)[1].lower()
        try:
            if ext in PY_EXT:
                out |= py_edges(path, text, files)
            elif ext in JS_EXT:
                out |= js_edges(path, text, files)
            elif ext in JVM_EXT:
                jvm[path] = text
        except UNPARSABLE:
            unread.append(path)
    try:
        out |= jvm_edges(jvm)
    except (RecursionError, MemoryError):
        unread += sorted(jvm)
    return out, unread


# --- picture ------------------------------------------------------------------------


def _label(name: str) -> str:
    return name.replace('"', "#quot;")


def flowchart(new: list[Edge], old: set[Edge]) -> str:
    """Mermaid flowchart: new edges plus the old ones touching their ends."""
    ends = {n for e in new for n in e}
    near = sorted(e for e in old if e[0] in ends or e[1] in ends)
    drawn = sorted(set(new) | set(near))
    if len(drawn) > MAX_DRAWN:
        drawn = sorted(new)
    nodes = sorted({n for e in drawn for n in e})
    ids = {n: f"n{i}" for i, n in enumerate(nodes)}
    fresh = set(new)
    lines = ["flowchart LR"]
    lines += [f'  {ids[n]}["{_label(n)}"]' for n in nodes]
    lines += [f"  {ids[a]} --> {ids[b]}" for a, b in drawn]
    hl = [str(i) for i, e in enumerate(drawn) if e in fresh]
    lines.append(f"  linkStyle {','.join(hl)} {HIGHLIGHT}")
    return "\n".join(lines)


def compare(base: Path, head: Path, skip: Skip) -> dict[str, Any]:
    """The "deps" object of the effects result for two exported commits."""
    before = edges(base, skip)[0] if base.is_dir() else set()
    after, unread = edges(head, skip)
    new = sorted(after - before)
    out: dict[str, Any] = {
        "new": [list(e) for e in new],
        "removed": len(before - after),
    }
    if unread:
        out["unread"] = unread  # HEAD files whose imports could not be read
    if not new:
        return {**out, "mermaid": None, "note": NO_NEW}
    return {**out, "mermaid": flowchart(new, after & before)}
