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
# - any other file selects the tests that mention its file name; a Python
#   module also selects tests that mention a file importing it; a file under
#   plugins/sos/standards/<lang>/ also selects *.bats whose name has <lang>;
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
    proc = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=False
    )
    if proc.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} 실패: {proc.stderr.strip()}")
    return [line for line in proc.stdout.splitlines() if line]


def changed_files(root: Path, base: str) -> list[str]:
    merge_base = git_lines(root, "merge-base", base, "HEAD")[0]
    names = set(git_lines(root, "diff", "--name-only", merge_base))
    names |= set(git_lines(root, "ls-files", "--others", "--exclude-standard"))
    return sorted(n for n in names if (root / n).exists())


def importers(root: Path, module: str) -> set[str]:
    """Base names of plugin Python files that import the module."""
    pat = re.compile(rf"^\s*(from\s+{module}\s+import|import\s+{module}\b)", re.M)
    found: set[str] = set()
    for py in (root / "plugins").rglob("*.py"):
        if py.stem != module and pat.search(
            py.read_text(encoding="utf-8", errors="replace")
        ):
            found.add(py.name)
    return found


def keys_for(root: Path, path: str) -> set[str]:
    name = Path(path).name
    keys = {name}
    if name.endswith(".py"):
        keys |= importers(root, Path(path).stem)
    return keys


def select(root: Path, files: list[str]) -> Selection:
    tests = root / "tests"
    shell_all = sorted(p.name for p in tests.glob("test-*.sh"))
    bats_all = sorted(p.name for p in tests.glob("*.bats"))
    texts = {
        n: (tests / n).read_text(encoding="utf-8", errors="replace")
        for n in shell_all + bats_all
    }
    sel = Selection()
    for path in files:
        if path.endswith(".md"):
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
        keys = keys_for(root, path)
        hits = {n for n, text in texts.items() if any(k in text for k in keys)}
        if path.startswith(STANDARDS):
            lang = path[len(STANDARDS) :].split("/", 1)[0]
            hits |= {
                n for n in bats_all if re.search(rf"(^|-){re.escape(lang)}(-|\.)", n)
            }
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


def run(root: Path, sel: Selection) -> int:
    failed: list[str] = []
    for name in sorted(sel.shell):
        rc = subprocess.run(["bash", f"tests/{name}"], cwd=root, check=False).returncode
        if rc != 0:
            failed.append(name)
    if sel.bats:
        argv = ["bats", "--jobs", "8", *(f"tests/{n}" for n in sorted(sel.bats))]
        if subprocess.run(argv, cwd=root, check=False).returncode != 0:
            failed.append("bats")
    if sel.markdown:
        argv = [
            "npx",
            "--yes",
            f"markdownlint-cli2@{markdownlint_version(root)}",
            *sorted(sel.markdown),
        ]
        if subprocess.run(argv, cwd=root, check=False).returncode != 0:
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
