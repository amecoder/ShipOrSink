#!/usr/bin/env python3
from __future__ import annotations

# sos:ship gate — run the project's ast-grep lint rules on the tree at <head>.
#
# Usage (from the repo root): lint-rules-check.py <base-ref> [--head <commit>]
#
# The tree at <head> is checked out (a private index) to a folder removed afterwards, so the
# result belongs to that commit and not to whatever the work tree holds. There
# the check reads sgconfig.yml's ruleDirs and counts the rule files (*.yml,
# *.yaml) under them:
#   N/A    no sgconfig.yml or no rule file: nothing to run
#   FAIL   rules exist and ast-grep is missing or older than AST_GREP_MIN
#          (the output names an install command), a rule test fails
#          (ast-grep test --skip-snapshot-tests), or a rule matches
#          (ast-grep scan --error)
#   PASS   the rule tests and the scan both pass
#   ERROR  the check broke (git, export, ast-grep crashed), or sgconfig.yml
#          names ruleDirs in a form this reader does not know
# <base> only keys the result (sos_results.py) the way the other gate checks
# do; the scan reads the whole tree, not the diff.
# Exit 0 = PASS or N/A, 1 = FAIL, 2 = error.

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sos_results import sos_root, write_result  # noqa: E402  # pyright: ignore[reportMissingImports]  # scripts/ is put on sys.path just above

CHECK = "lint-rules"
CONFIG = "sgconfig.yml"
# Lowest ast-grep the shipped rules were tested on: 0.41.1 cannot parse the Dart rule.
AST_GREP_MIN = (0, 51, 4)
INSTALL = (
    "brew install ast-grep | npm install -g @ast-grep/cli | "
    "pipx install ast-grep-cli  (ast-grep {min} or newer)"
)
# the tree holds tracked files only: scan all of them, .github/ and .claude/ included
SCAN_ALL = tuple(
    a for k in ("hidden", "dot", "exclude", "global", "vcs") for a in ("--no-ignore", k)
)
RUN_TIMEOUT = 50  # each ast-grep call; the stealth gate gives the whole check 60 s
VERSION_RE = re.compile(r"(\d+)\.(\d+)\.(\d+)")
LIST_KEY_RE = re.compile(r"^ruleDirs\s*:\s*(.*)$")


def git(root: Path, *args: str) -> str | None:
    try:
        done = subprocess.run(
            ("git", "-C", str(root), *args), capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return done.stdout.strip()


def export_tree(root: Path, head: str, dest: Path) -> None:
    """Write every tracked file of <head> into dest.

    Not git archive: it drops paths marked export-ignore in .gitattributes, and
    a violation there would pass. A private index file leaves the real one alone."""
    env = {**os.environ, "GIT_INDEX_FILE": str(dest.parent / f".{dest.name}.index")}
    for args in (
        ("read-tree", head),
        ("checkout-index", "--all", "--force", f"--prefix={dest}{os.sep}"),
    ):
        done = subprocess.run(
            ("git", "-C", str(root), *args),
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        if done.returncode != 0:
            raise RuntimeError(f"git {args[0]} failed: {done.stderr.strip()}")


def unquote(v: str) -> str:
    v = v.split(" #", 1)[0].strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        return v[1:-1]
    return v


def rule_dirs(config: str) -> list[str]:
    """ruleDirs of an sgconfig.yml: a block list (- a) or a flow list ([a, b])."""
    dirs: list[str] = []
    lines = config.splitlines()
    for i, line in enumerate(lines):
        m = LIST_KEY_RE.match(line)
        if not m:
            continue
        rest = m.group(1).split(" #", 1)[0].strip()
        if rest.startswith("["):
            return [unquote(x) for x in rest.strip("[]").split(",") if x.strip()]
        for item in lines[i + 1 :]:
            s = item.strip()
            if not s or s.startswith("#"):
                continue
            if not s.startswith("- "):
                break
            dirs.append(unquote(s[2:]))
        return dirs
    return dirs


def count_rules(tree: Path) -> int:
    cfg = tree / CONFIG
    if not cfg.is_file():
        return 0
    text = cfg.read_text(encoding="utf-8", errors="replace")
    dirs = rule_dirs(text)
    if not dirs and re.search(r"^[\"']?ruleDirs", text, re.MULTILINE):
        raise RuntimeError(
            f"{CONFIG} 의 ruleDirs 를 읽지 못했어. 한 줄에 하나씩 '- <폴더>' 꼴이나 한 줄 [a, b] 꼴로 쓴다."
        )
    n = 0
    for d in dirs:
        base = (tree / d).resolve()
        if base.is_dir() and base.is_relative_to(tree.resolve()):
            n += sum(
                1
                for p in base.rglob("*")
                if p.suffix in (".yml", ".yaml") and p.is_file()
            )
    return n


def tool_problem(exe: str | None) -> str | None:
    """Why ast-grep cannot run the rules, or None."""
    need = ".".join(map(str, AST_GREP_MIN))
    hint = INSTALL.format(min=need)
    if exe is None:
        return f"ast-grep 이 없어. 설치: {hint}"
    try:
        out = subprocess.run(
            (exe, "--version"), capture_output=True, text=True, timeout=10, check=False
        ).stdout
    except (OSError, subprocess.SubprocessError) as e:
        return f"ast-grep --version 이 실패했어({e.__class__.__name__}). 설치: {hint}"
    m = VERSION_RE.search(out or "")
    if not m or tuple(int(x) for x in m.groups()) < AST_GREP_MIN:
        found = m.group(0) if m else "알 수 없음"
        return f"ast-grep {found} 은 {need} 보다 낮아. 설치: {hint}"
    return None


def run(exe: str, tree: Path, *args: str) -> tuple[int, str]:
    try:
        done = subprocess.run(
            (exe, *args), cwd=tree, capture_output=True, text=True,
            errors="replace", timeout=RUN_TIMEOUT, check=False,
        )  # fmt: skip
    except subprocess.TimeoutExpired:
        return 124, f"ast-grep {args[0]} timed out after {RUN_TIMEOUT}s"
    return done.returncode, (done.stdout + done.stderr).strip()


def judge(exe: str | None, tree: Path) -> tuple[str, list[str]]:
    """(status, details) for the exported tree."""
    rules = count_rules(tree)
    if rules == 0:
        return "N/A", ["규칙 파일이 없어(sgconfig.yml 의 ruleDirs)."]
    why = tool_problem(exe)
    if why or exe is None:
        return "FAIL", [why or "ast-grep 이 없어."]
    rc, out = run(exe, tree, "test", "--skip-snapshot-tests")
    if rc != 0:
        return ("ERROR" if rc == 124 else "FAIL"), [
            f"ast-grep test exit {rc}",
            *out.splitlines()[-20:],
        ]
    rc, out = run(exe, tree, "scan", "--error", *SCAN_ALL)
    if rc == 0:
        return "PASS", [f"규칙 {rules}개 통과"]
    if rc == 1:
        return "FAIL", out.splitlines()[:60]
    return "ERROR", [f"ast-grep scan exit {rc}", *out.splitlines()[-20:]]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="lint-rules-check.py")
    ap.add_argument("base")
    ap.add_argument("--head", default="HEAD")
    try:
        a = ap.parse_args(argv[1:])
    except SystemExit:
        return 2
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    if not top:
        print("not inside a git repository", file=sys.stderr)
        return 2
    root = Path(top)
    base = git(root, "rev-parse", "--verify", "--quiet", f"{a.base}^{{commit}}")
    head = git(root, "rev-parse", "--verify", "--quiet", f"{a.head}^{{commit}}")
    if not base or not head or a.base.startswith("-") or a.head.startswith("-"):
        print(f"unknown commit: {a.base if not base else a.head}", file=sys.stderr)
        return 2
    store = sos_root(root)
    try:
        with tempfile.TemporaryDirectory(prefix="sos-lint-rules-") as tmp:
            export_tree(root, head, Path(tmp))
            status, details = judge(shutil.which("ast-grep"), Path(tmp))
    except (RuntimeError, OSError) as e:
        status, details = "ERROR", [str(e)]
    if store:
        write_result(store, CHECK, head, base, status, details)
    for line in details:
        print(line)
    if status in ("PASS", "N/A"):
        print(f"OK: lint rules {status}")
        return 0
    if status == "FAIL":
        print(
            "\nlint rules blocked this commit. Fix each match (the note line says how), "
            "or fix the rule and its test in the same change."
        )
        return 1
    print("lint rules check failed to run", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
