"""Paths that Python code builds from pieces, for the shell reader (sos_shell).

The reader takes every path-like fragment of inline code as a target, so
`open('tests/a.py', 'w')` is seen and `open('tests/' + 'a.py', 'w')` is not.
joined_fragments() puts such pieces together: `+`, adjacent strings, f-strings,
`Path(a) / b`, joinpath, os.path.join, `sep.join([...])`, and names bound to such
text anywhere in the code. A path known only at run time (an environment
variable, a function argument, decoded text) stays unseen. Code that only reads files
gives none, so looking at a locked file through `Path(a) / b` stays open.
"""

from __future__ import annotations

import ast
import posixpath
from collections.abc import Iterable
from itertools import product

from sos_shell_cmds import path_fragments

MAX_VALUES = 32  # texts one expression may stand for
MAX_LENGTH = 4096  # no path is longer
PASSES = 3  # a name built from a name built from a name
PATH_CALLS = frozenset({"Path", "PurePath", "PosixPath", "PurePosixPath", "str"})
# code made only of these calls, attributes and imports changes no file
READ_CALLS = PATH_CALLS | {"print", "open", "len", "sorted", "list", "set", "dict"}
READ_CALLS |= {"tuple", "int", "sum", "min", "max", "any", "all", "enumerate", "zip"}
READ_CALLS |= {"range", "repr", "bool", "reversed", "isinstance"}
READ_ATTRS = frozenset(
    {"path", "join", "joinpath", "read_text", "read_bytes", "read", "readlines"}
    | {"readline", "splitlines", "split", "strip", "lstrip", "rstrip", "lower"}
    | {"startswith", "endswith", "count", "find", "index", "format"}
    | {"exists", "is_file", "is_dir", "isfile", "isdir", "iterdir", "glob", "rglob"}
    | {
        "stat",
        "st_size",
        "name",
        "stem",
        "suffix",
        "parent",
        "resolve",
        "cwd",
        "getcwd",
    }
    | {"load", "loads", "dumps", "get", "items", "keys", "values", "append"}
    | {"search", "findall", "finditer", "group", "groups", "environ", "Path"}
)
# of these, only strings have `replace` right after
TEXT_METHODS = frozenset({"read_text", "read", "readline", "strip", "replace", "lower"})
READ_MODULES = frozenset({"os", "os.path", "pathlib", "json", "re", "sys"})
Names = dict[str, tuple[str, ...]]


def capped(texts: Iterable[str]) -> tuple[str, ...]:
    out: dict[str, None] = {}
    for text in texts:
        if len(text) <= MAX_LENGTH:
            out[text] = None
        if len(out) >= MAX_VALUES:
            break
    return tuple(out)


class Folder:
    """Texts each expression may stand for, given what the names may hold."""

    def __init__(self, names: Names) -> None:
        self.names = names
        self.inner: set[int] = set()  # expressions that are a piece of a longer text

    def pieces(self, nodes: Iterable[ast.expr]) -> list[tuple[str, ...]] | None:
        """Texts of every node, or None when one of them is not known."""
        found = [(node, self.fold(node)) for node in nodes]
        if not all(texts for _, texts in found):
            return None
        self.inner.update(id(node) for node, _ in found)
        return [texts for _, texts in found]

    def path(self, nodes: Iterable[ast.expr]) -> tuple[str, ...]:
        """Path parts joined; unknown leading parts (`Path.cwd()`) read as the current folder."""
        known: list[ast.expr] = []
        for node in nodes:
            if self.fold(node):
                known.append(node)
            elif known:
                return ()
        parts = self.pieces(known)
        return capped(posixpath.join(*p) for p in product(*parts)) if parts else ()

    def text(self, nodes: Iterable[ast.expr], sep: str = "") -> tuple[str, ...]:
        parts = self.pieces(nodes)
        return capped(sep.join(p) for p in product(*parts)) if parts else ()

    def fold(self, node: ast.expr) -> tuple[str, ...]:
        """Every text `node` may be; empty when it is not known."""
        if isinstance(node, ast.Constant):
            value = node.value
            if isinstance(value, bytes):
                value = value.decode("utf-8", "replace")
            return (value,) if isinstance(value, str) else ()
        if isinstance(node, ast.Name):
            return self.names.get(node.id, ())
        if isinstance(node, ast.NamedExpr):
            return self.fold(node.value)
        if isinstance(node, ast.IfExp):
            return capped((*self.fold(node.body), *self.fold(node.orelse)))
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return self.text((node.left, node.right))
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            return self.path((node.left, node.right))
        if isinstance(node, ast.JoinedStr):
            return self.text(node.values)
        if isinstance(node, ast.FormattedValue):
            if node.format_spec is None and node.conversion == -1:
                return self.fold(node.value)
            return ()
        return self.call(node) if isinstance(node, ast.Call) else ()

    def call(self, node: ast.Call) -> tuple[str, ...]:
        func = node.func
        name = func.id if isinstance(func, ast.Name) else ""
        if isinstance(func, ast.Attribute):
            name = func.attr
            if name == "joinpath":
                return self.path((func.value, *node.args))
            if name == "join":
                return self.joined(func.value, node.args)
        elif name == "join":  # from os.path import join
            return self.path(node.args)
        return self.path(node.args) if name in PATH_CALLS else ()

    def joined(self, owner: ast.expr, args: list[ast.expr]) -> tuple[str, ...]:
        """`sep.join([a, b])`, or a path join when the owner is not text (os.path)."""
        seps = self.fold(owner)
        if not seps:
            return self.path(args)
        if len(args) != 1 or not isinstance(args[0], (ast.List, ast.Tuple)):
            return ()
        items = args[0].elts
        return capped(text for sep in seps for text in self.text(items, sep))


def bindings(tree: ast.AST) -> list[tuple[str, ast.expr, bool]]:
    """(name, value, added to the old value) of every binding, in no scope at all."""
    out: list[tuple[str, ast.expr, bool]] = []

    def bind(target: ast.expr, value: ast.expr) -> None:
        if isinstance(target, ast.Name):
            out.append((target.id, value, False))
        elif isinstance(target, (ast.Tuple, ast.List)):
            if isinstance(value, (ast.Tuple, ast.List)):
                for t, v in zip(target.elts, value.elts):
                    bind(t, v)

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                bind(target, node.value)
        elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value:
            bind(node.target, node.value)
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            if isinstance(node.op, (ast.Add, ast.Div)):
                out.append((node.target.id, node.value, True))
        elif isinstance(node, (ast.For, ast.comprehension)):
            if isinstance(node.iter, (ast.List, ast.Tuple, ast.Set)):
                for item in node.iter.elts:
                    bind(node.target, item)
    return out


def bound_names(tree: ast.AST) -> tuple[Names, set[str]]:
    """What each name may hold, and the names built up with `+=` or `/=`."""
    names: Names = {}
    grown: set[str] = set()
    binds = bindings(tree)
    for _ in range(PASSES):
        before = dict(names)
        for name, value, added in binds:
            texts = Folder(names).fold(value)
            old = names.get(name, ())
            if added:
                grown.add(name)
                texts = tuple(
                    t for a in old for b in texts for t in (a + b, posixpath.join(a, b))
                )
            names[name] = capped((*old, *texts))
        if names == before:
            break
    return names, grown


def reads_mode(call: ast.Call) -> bool:
    """True when an `open(...)` call opens for reading."""
    modes = call.args[1:2] + [k.value for k in call.keywords if k.arg == "mode"]
    if any(k.arg is None for k in call.keywords):
        return False
    return all(
        isinstance(m, ast.Constant) and m.value in ("r", "rb", "rt") for m in modes
    )


def is_text(node: ast.expr) -> bool:
    """True for a string: a literal, or what read_text(), read(), strip() ... return."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        return node.func.attr in TEXT_METHODS
    return isinstance(node, ast.JoinedStr) or (
        isinstance(node, ast.Constant) and isinstance(node.value, str)
    )


def only_reads(tree: ast.AST) -> bool:
    """True when nothing in the code can change a file. Unlisted names mean it may.

    `replace` counts as reading on a string only: os.replace and Path.replace move files.
    """
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(a.asname or a.name not in READ_MODULES for a in node.names):
                return False
        elif isinstance(node, ast.ImportFrom):
            if any(a.asname or a.name not in ("Path", "join") for a in node.names):
                return False
        elif isinstance(node, ast.Attribute):
            if node.attr == "replace" and is_text(node.value):
                continue
            if node.attr not in READ_ATTRS:
                return False
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute):
                continue  # judged by its name above
            elif not isinstance(func, ast.Name) or func.id not in READ_CALLS | {"join"}:
                return False
            elif func.id == "open" and not reads_mode(node):
                return False
    return True


def joined_fragments(code: str) -> list[str]:
    """Path-like fragments of the texts `code` builds from pieces."""
    try:
        tree = ast.parse(code)
        if only_reads(tree):
            return []
        names, grown = bound_names(tree)
        folder = Folder(names)
        built = (ast.BinOp, ast.JoinedStr, ast.Call)
        texts = [
            (id(node), folder.fold(node))
            for node in ast.walk(tree)
            if isinstance(node, built)
        ]
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return []
    # adjacent strings are one constant in the tree but apart in the source
    whole = [
        n.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant)
        and isinstance(n.value, str)
        and len(n.value) <= MAX_LENGTH
        and n.value not in code
    ]
    whole += [t for node, found in texts if node not in folder.inner for t in found]
    whole += [t for name in sorted(grown) for t in names[name]]
    return list(dict.fromkeys(f for text in whole for f in path_fragments(text)))
