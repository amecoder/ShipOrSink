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
#               `require(…)` with a ./ or ../ specifier, tried as written, with
#               each extension and as a folder index
#   Kotlin/Java the file's `package` is the node; `import x.y.Z` (or x.y.*,
#               import static …) is an edge to the longest prefix that some
#               file of the copy declares as its package
# Test files (the skip predicate, sos_effects.is_test) are no nodes; neither are self edges.
# compare(base, head) returns the result's "deps" object: the new edges
# (head minus base), the number of removed edges, and a Mermaid flowchart that
# draws the new edges with the old edges touching their ends, the new ones
# highlighted by linkStyle — or no picture and 「새로 생긴 의존 없음」.

import ast
import os
import posixpath
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

Edge = tuple[str, str]
Skip = Callable[[str], bool]  # test files: sos_effects.is_test

PY_EXT = frozenset({".py"})
JS_EXT = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")
JVM_EXT = frozenset({".kt", ".kts", ".java"})
PY_ROOTS = ("", "src")
SKIP_DIRS = frozenset({".git", "node_modules", "__pycache__", ".venv", "venv"})
MAX_FILE = 1 << 20  # bytes; a bigger source file is generated, not written
MAX_DRAWN = 60  # past this many arrows only the new ones are drawn
NO_NEW = "새로 생긴 의존 없음"
HIGHLIGHT = "stroke:#d33,stroke-width:3px"

JS_SPEC = re.compile(
    r"""(?:\bfrom|\bimport)\s*['"]([^'"\n]+)['"]"""
    r"""|\b(?:import|require)\s*\(\s*['"]([^'"\n]+)['"]\s*\)"""
)
JVM_PACKAGE = re.compile(r"^\s*package\s+([\w.]+)", re.MULTILINE)
JVM_IMPORT = re.compile(
    r"^\s*import\s+(?:static\s+)?([\w.]+?)(\.\*)?\s*(?:\bas\s+\w+)?\s*;?\s*$",
    re.MULTILINE,
)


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
                yield rel, p.read_text(encoding="utf-8", errors="replace")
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
    try:
        tree = ast.parse(text, filename=path)
    except (SyntaxError, ValueError):
        return set()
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
    cands = [stem, *(stem + e for e in JS_EXT)]
    cands += [posixpath.join(stem, "index" + e) for e in JS_EXT]
    for c in cands:
        if c in files and posixpath.splitext(c)[1] in JS_EXT:
            return c
    return None


def js_edges(path: str, text: str, files: frozenset[str]) -> set[Edge]:
    out = set()
    for m in JS_SPEC.finditer(text):
        spec = m.group(1) or m.group(2)
        if not spec.startswith(("./", "../")):
            continue
        t = _js_resolve(path, spec, files)
        if t and t != path:
            out.add((path, t))
    return out


# --- Kotlin / Java ------------------------------------------------------------------


def jvm_edges(texts: dict[str, str]) -> set[Edge]:
    packages: dict[str, str] = {}
    for path, text in texts.items():
        m = JVM_PACKAGE.search(text)
        if m:
            packages[path] = m.group(1)
    declared = set(packages.values())
    out = set()
    for path, own in packages.items():
        for m in JVM_IMPORT.finditer(texts[path]):
            names = m.group(1).split(".")
            # x.y.* names the package itself; x.y.Z names a member of x.y
            longest = len(names) if m.group(2) else len(names) - 1
            for n in range(longest, 0, -1):
                pkg = ".".join(names[:n])
                if pkg in declared:
                    if pkg != own:
                        out.add((own, pkg))
                    break
    return out


def edges(copy: Path, skip: Skip) -> set[Edge]:
    """Every in-copy module edge of the tree at copy."""
    texts = dict(sources(copy, skip))
    files = frozenset(texts)
    out: set[Edge] = set()
    jvm: dict[str, str] = {}
    for path, text in texts.items():
        ext = posixpath.splitext(path)[1].lower()
        if ext in PY_EXT:
            out |= py_edges(path, text, files)
        elif ext in JS_EXT:
            out |= js_edges(path, text, files)
        elif ext in JVM_EXT:
            jvm[path] = text
    return out | jvm_edges(jvm)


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
    before = edges(base, skip) if base.is_dir() else set()
    after = edges(head, skip)
    new = sorted(after - before)
    removed = len(before - after)
    if not new:
        return {"new": [], "removed": removed, "mermaid": None, "note": NO_NEW}
    return {
        "new": [list(e) for e in new],
        "removed": removed,
        "mermaid": flowchart(new, after & before),
    }
