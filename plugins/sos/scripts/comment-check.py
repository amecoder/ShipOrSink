#!/usr/bin/env python3
from __future__ import annotations

# sos:ship gate — block added comments that hide work or silence a tool.
#
# Usage (from the repo root): comment-check.py <base-ref> [--head <commit>]
#
# Lines added in <base>...<head> are judged where they fall in a comment (or in
# a suppression attribute) of the file as it is at <head>, read whole by a
# lexer for its language, so a line added inside a block comment counts and a
# word inside a string does not. Findings:
#   stopgap      a comment with a word from STOPGAP_WORDS (sos_comment_rules)
#   suppress     a suppression comment or attribute without a target rule or a reason
# Markdown and files marked linguist-generated (attributes at <head>) are not
# read; a type no lexer knows is listed as SKIP and does not block.
# A finding passes when docs/COMMENT-LEDGER.md (working tree) has a row for that
# file and that exact line text with approved_by and approved_at filled by a
# human. Columns: file | line_text | reason | approved_by | approved_at; write
# a | inside a cell as \|.
# The result is kept per commit (sos_results.py): PASS, FAIL, N/A when no
# readable file changed, ERROR when the check broke.
# Exit 0 = clean, 1 = blocked, 2 = error.

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
# scripts/ is put on sys.path just above, which neither Ruff nor Pyright follow
from sos_comment_lex import language, scan  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
from sos_comment_rules import (  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
    attribute_findings,
    comment_line_above,
    judge_directives,
    judge_stopgap,
)
from sos_ledger import (  # noqa: E402  # see above
    COMMENT_HEADERS,
    COMMENT_LEDGER_REL,
    git,
    parse_ledger,
    repo_paths,
)
from sos_results import sos_root, write_result  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above

HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
SKIP_EXT = (".md",)


def git_raw(root: Path, *args: str) -> str | None:
    """git stdout as it is (no strip: leading blank lines keep their numbers), or None."""
    try:
        done = subprocess.run(
            ("git", "-C", str(root), *args), capture_output=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return done.stdout.decode("utf-8", "replace")


def approved_lines(text: str) -> frozenset[tuple[str, str]]:
    """(file, line_text) pairs a human approved in the comment ledger."""
    return frozenset(
        (r.get("file"), r.get("line_text"))
        for r in parse_ledger(text, COMMENT_HEADERS)
        if r.approved
    )


def added_lines(root: Path, base: str, head: str, rel: str) -> set[int]:
    diff = git_raw(
        root, "diff", "-U0", "--no-color", "--no-ext-diff", "--no-renames",
        f"{base}...{head}", "--", f":(literal){rel}",
    )  # fmt: skip
    out: set[int] = set()
    for ln in (diff or "").splitlines():
        m = HUNK_RE.match(ln)
        if m:
            start, count = int(m.group(1)), int(m.group(2) or "1")
            out.update(range(start, start + count))
    return out


def generated(root: Path, head: str, rels: list[str]) -> set[str]:
    """Paths marked linguist-generated in the attributes at <head>."""
    if not rels:
        return set()
    args = ["check-attr", "-z", "linguist-generated", "--", *rels]
    out = git_raw(root, "check-attr", f"--source={head}", *args[1:])
    if out is None:  # git older than 2.40 has no --source: read the work tree's
        out = git_raw(root, *args) or ""
    parts = out.split("\0")
    return {
        parts[i]
        for i in range(0, len(parts) - 2, 3)
        if parts[i + 2] not in ("unspecified", "unset", "false")
    }


def changed_files(root: Path, base: str, head: str) -> list[str] | None:
    out = git_raw(root, "diff", "-z", "--name-only", "--no-renames", "--diff-filter=d",
              f"{base}...{head}")  # fmt: skip
    return None if out is None else [p for p in out.split("\0") if p]


def file_text(root: Path, head: str, rel: str) -> str | None:
    """File content at <head>; None for links, submodules and binary files."""
    mode = (git_raw(root, "ls-tree", head, "--", f":(literal){rel}") or "").split(
        " ", 1
    )[0]
    if mode != "100644" and mode != "100755":
        return None
    text = git_raw(root, "show", f"{head}:{rel}")
    return None if text is None or "\0" in text else text


def check(root: Path, base: str, head: str, allowed: frozenset[tuple[str, str]]
          ) -> tuple[list[str], list[str], int]:  # fmt: skip
    """(BLOCK lines, SKIP lines, files read)."""
    rels = changed_files(root, base, head)
    if rels is None:
        raise RuntimeError("git diff failed")
    rels = [r for r in rels if not r.lower().endswith(SKIP_EXT)]
    rels = [r for r in rels if r not in generated(root, head, rels)]
    blocks: list[str] = []
    skips: list[str] = []
    read = 0
    for rel in rels:
        text = file_text(root, head, rel)
        if text is None:
            continue
        lang = language(rel, text)
        if lang is None:
            skips.append(f"SKIP {rel}")
            continue
        read += 1
        added = added_lines(root, base, head, rel)
        if not added:
            continue
        lines = text.split("\n")
        sc = scan(lang, text)
        found: list[tuple[int, str]] = []
        for no in sorted(added):
            for t in sc.comments.get(no, []):
                found += [(no, f) for f in judge_stopgap(t)]
        for u in sc.units:  # a directive is read over its whole comment
            touched = sorted(added.intersection(range(u.first, u.last + 1)))
            if touched:
                above = comment_line_above(sc, u.first)
                found += [
                    (touched[0], f) for f in judge_directives(u.text, above, lang)
                ]
        found += attribute_findings(lang, sc, added)
        for no, what in sorted(set(found)):
            line_text = lines[no - 1].strip() if no <= len(lines) else ""
            if (rel, line_text) in allowed:
                continue
            blocks.append(f"BLOCK {rel}:{no} {what} | {line_text}")
    return blocks, skips, read


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="comment-check.py")
    ap.add_argument("base")
    ap.add_argument("--head", default="HEAD")
    try:
        a = ap.parse_args(argv[1:])
    except SystemExit:
        return 2
    repo = repo_paths(Path.cwd())
    if repo is None:
        print("not inside a git repository", file=sys.stderr)
        return 2
    root = repo[0]
    base = git(root, "rev-parse", "--verify", "--quiet", f"{a.base}^{{commit}}")
    head = git(root, "rev-parse", "--verify", "--quiet", f"{a.head}^{{commit}}")
    if not base or not head or a.base.startswith("-") or a.head.startswith("-"):
        print(f"unknown commit: {a.base if not base else a.head}", file=sys.stderr)
        return 2
    store = sos_root(root)
    ledger = root / COMMENT_LEDGER_REL
    try:
        allowed = (
            approved_lines(ledger.read_text(encoding="utf-8"))
            if ledger.exists()
            else frozenset()
        )
    except (OSError, UnicodeDecodeError) as e:
        if store:
            write_result(store, "comment-check", head, base, "ERROR", [f"ledger: {e}"])
        print(f"cannot read {COMMENT_LEDGER_REL}: {e}", file=sys.stderr)
        return 2
    try:
        blocks, skips, read = check(root, base, head, allowed)
    except (RuntimeError, OSError) as e:
        if store:
            write_result(store, "comment-check", head, base, "ERROR", [str(e)])
        print(f"comment check failed: {e}", file=sys.stderr)
        return 2
    for line in [*blocks, *skips]:
        print(line)
    status = "FAIL" if blocks else ("PASS" if read else "N/A")
    if store:
        write_result(store, "comment-check", head, base, status, blocks + skips)
    if blocks:
        print(
            f"\n{len(blocks)} line(s) blocked. Fix the comment (remove the stopgap note, or name the rule "
            f"and the reason), or add a row to {COMMENT_LEDGER_REL} and get a human to approve it."
        )
        return 1
    print(f"OK: {read} file(s) read, no stopgap or unexplained suppression comment")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
