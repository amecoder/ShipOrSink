#!/usr/bin/env python3
from __future__ import annotations

# Run only the tests related to what changed, instead of the whole suite.
#
#   python3 scripts/test_changed.py            # changed vs origin/main, run them
#   python3 scripts/test_changed.py --list     # print the selection, run nothing
#   python3 scripts/test_changed.py --base REF --root DIR
#
# Changed = commits since the merge base with --base, plus uncommitted and
# untracked files. Selection:
# - a changed tests/test-*.sh or tests/*.bats runs itself;
#   tests/_lib.sh runs every test-*.sh, tests/helpers.bash every *.bats;
# - any other file (deleted and renamed ones too) selects the tests that
#   mention its file name; a Python module also selects tests that mention a
#   file importing it, directly or through other modules; a file under
#   plugins/sos/standards/<lang>/ also selects *.bats sharing a name token with
#   <lang> (java-spring -> enforcement-java*.bats) or naming <lang>/;
#   a file of a mod folder plugins/<mod>/ (any but sos) also selects the
#   tests naming that folder (plugins/sos-board/hooks/x.tsx -> test-mods.sh);
# - changed *.md files are linted with markdownlint-cli2 (version from ci.yml).
# Files no test mentions are listed as a warning: the full suite before merge
# still covers them (CLAUDE.md 「고친 뒤 검사」).

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

STANDARDS = "plugins/sos/standards/"
NO_TEST_NEEDED = re.compile(r"(^|/)(CHANGELOG|HANDOFF)\.md$|^docs/")


@dataclass
class Selection:
    shell: set[str] = field(default_factory=set)
    bats: set[str] = field(default_factory=set)
    markdown: set[str] = field(default_factory=set)
    unmatched: list[str] = field(default_factory=list)


def git_lines(root: Path, *args: str) -> list[str]:
    # core.quotePath=false: non-ASCII paths come out as they are, not quoted octal.
    proc = subprocess.run(
        ["git", "-C", str(root), "-c", "core.quotePath=false", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} 실패: {proc.stderr.strip()}")
    return [line for line in proc.stdout.splitlines() if line]


def changed_files(root: Path, base: str) -> list[str]:
    merge_base = git_lines(root, "merge-base", base, "HEAD")[0]
    # --no-renames keeps the old path of a rename; deleted paths stay too, so
    # tests that still name them are selected.
    names = set(git_lines(root, "diff", "--no-renames", "--name-only", merge_base))
    names |= set(git_lines(root, "ls-files", "--others", "--exclude-standard"))
    return sorted(names)


def import_graph(root: Path) -> dict[str, set[str]]:
    """Module name -> base names of plugin Python files that import it."""
    by_module: dict[str, set[str]] = {}
    imp = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w., ]+))", re.M)
    for py in (root / "plugins").rglob("*.py"):
        text = py.read_text(encoding="utf-8", errors="replace")
        for m in imp.finditer(text):
            mods = [m.group(1)] if m.group(1) else m.group(2).split(",")
            for mod in mods:
                name = mod.strip().split(" ")[0].split(".")[0]
                if name and name != py.stem:
                    by_module.setdefault(name, set()).add(py.name)
    return by_module


def importers(graph: dict[str, set[str]], module: str) -> set[str]:
    """Base names of files importing the module, directly or through others."""
    found: set[str] = set()
    todo = [module]
    while todo:
        for name in graph.get(todo.pop(), set()):
            if name not in found:
                found.add(name)
                todo.append(name[: -len(".py")])
    return found


def keys_for(graph: dict[str, set[str]], path: str) -> set[str]:
    name = Path(path).name
    keys = {name}
    if name.endswith(".py"):
        keys |= importers(graph, Path(path).stem)
    return keys


def lang_bats(lang: str, bats_all: list[str], texts: dict[str, str]) -> set[str]:
    """Bats of a standards language folder: a name token in common
    (java-spring -> enforcement-java*.bats) or a body naming the folder."""
    if lang in ("common", "docs") or "." in lang:
        return set()
    want = set(lang.split("-"))
    return {
        n
        for n in bats_all
        if want & set(re.split(r"[-.]", n)) or f"{lang}/" in texts[n]
    }


def mod_tests(path: str, texts: dict[str, str]) -> set[str]:
    """Tests naming the mod folder a file sits in: plugins/<mod>/, any but sos.
    The name must start and end there: plugins/sos-board takes neither
    plugins/sos-boardish, plugins/sos-board.old nor myplugins/sos-board."""
    parts = path.split("/")
    if len(parts) < 3 or parts[0] != "plugins" or parts[1] == "sos":
        return set()
    folder = re.compile(rf"(?<![\w.-])plugins/{re.escape(parts[1])}(?![\w.-])")
    return {n for n, text in texts.items() if folder.search(text)}


def select(root: Path, files: list[str]) -> Selection:
    tests = root / "tests"
    shell_all = sorted(p.name for p in tests.glob("test-*.sh"))
    bats_all = sorted(p.name for p in tests.glob("*.bats"))
    texts = {
        n: (tests / n).read_text(encoding="utf-8", errors="replace")
        for n in shell_all + bats_all
    }
    graph = import_graph(root)
    sel = Selection()
    for path in files:
        if path.endswith(".md") and (root / path).is_file():
            sel.markdown.add(path)
        if path.startswith("tests/"):
            rel = path[len("tests/") :]
            if rel in shell_all:
                sel.shell.add(rel)
                continue
            if rel in bats_all:
                sel.bats.add(rel)
                continue
            if rel == "_lib.sh":
                sel.shell.update(shell_all)
                continue
            if rel == "helpers.bash":
                sel.bats.update(bats_all)
                continue
        keys = keys_for(graph, path)
        hits = {n for n, text in texts.items() if any(k in text for k in keys)}
        if path.startswith(STANDARDS):
            lang = path[len(STANDARDS) :].split("/", 1)[0]
            hits |= lang_bats(lang, bats_all, texts)
        hits |= mod_tests(path, texts)
        sel.shell.update(h for h in hits if h.endswith(".sh"))
        sel.bats.update(h for h in hits if h.endswith(".bats"))
        if not hits and not NO_TEST_NEEDED.search(path):
            sel.unmatched.append(path)
    return sel


def markdownlint_version(root: Path) -> str:
    ci = (root / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    m = re.search(r'MARKDOWNLINT_CLI2_VERSION:\s*"([^"]+)"', ci)
    if not m:
        raise SystemExit("ci.yml 에서 MARKDOWNLINT_CLI2_VERSION 을 찾지 못했어.")
    return m.group(1)


def report(sel: Selection) -> None:
    print(f"셸 테스트 {len(sel.shell)}개: {' '.join(sorted(sel.shell)) or '-'}")
    print(f"bats {len(sel.bats)}개: {' '.join(sorted(sel.bats)) or '-'}")
    print(
        f"markdownlint {len(sel.markdown)}개: {' '.join(sorted(sel.markdown)) or '-'}"
    )
    for path in sel.unmatched:
        print(f"경고: {path} 를 언급하는 테스트가 없어. 머지 직전 전체 검사가 맡는다.")


def call(argv: list[str], root: Path) -> int:
    try:
        return subprocess.run(argv, cwd=root, check=False).returncode
    except FileNotFoundError:
        print(f"{argv[0]} 가 없어. bash scripts/install-dev-tools.sh 로 깔아.")
        return 127


def run(root: Path, sel: Selection) -> int:
    failed: list[str] = []
    for name in sorted(sel.shell):
        rc = call(["bash", f"tests/{name}"], root)
        if rc != 0:
            failed.append(name)
    if sel.bats:
        argv = ["bats", "--jobs", "8", *(f"tests/{n}" for n in sorted(sel.bats))]
        if call(argv, root) != 0:
            failed.append("bats")
    if sel.markdown:
        argv = [
            "npx",
            "--yes",
            f"markdownlint-cli2@{markdownlint_version(root)}",
            *sorted(sel.markdown),
        ]
        if call(argv, root) != 0:
            failed.append("markdownlint")
    print(f"실패: {' '.join(failed)}" if failed else "선택한 검사 모두 통과")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="test_changed")
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--root", default=".")
    ap.add_argument("--list", action="store_true", help="print the selection only")
    a = ap.parse_args(argv)
    root = Path(git_lines(Path(a.root), "rev-parse", "--show-toplevel")[0])
    sel = select(root, changed_files(root, a.base))
    report(sel)
    return 0 if a.list else run(root, sel)


if __name__ == "__main__":
    sys.exit(main())
