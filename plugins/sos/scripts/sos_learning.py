#!/usr/bin/env python3
from __future__ import annotations

# Count how often a learning comes back, and offer the ones a machine can catch as lint-rule candidates.
#
# A learning is docs/solutions/<category>/<slug>.md (verify-compound.md Phase 4) with these frontmatter keys:
#   seen: <n>              how many PRs ran into it
#   seen_in: [12, 15]      those PR numbers; a PR counts once however many times it is reported
#   lintable: true|false   a machine can find the mistake (an ast-grep pattern or a linter rule)
#   promoted_to: <rule id> set once a rule covers it; it is never offered again
#
# Usage (from the repo root):
#   sos_learning.py record <slug> --pr <n>   count PR n for the learning <slug>
#   sos_learning.py promote <slug> --rule <id>
# record prints one line and exits 0: SAME (PR already counted), SEEN <n>, or CANDIDATE <slug> when the
# learning reaches seen 2, is lintable, is not promoted and has no row yet in docs/solutions/LINT-CANDIDATES.md
# (the row is added then). It exits 3 with NEW when no file has that slug: the caller writes the learning with
# seen: 1 and seen_in: [n]. Exit 2 = usage error or a broken file.

import argparse
import os
import re
import sys
import tempfile
from pathlib import Path

SOLUTIONS = Path("docs/solutions")
CANDIDATES = SOLUTIONS / "LINT-CANDIDATES.md"
CANDIDATE_AT = 2
SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
CANDIDATES_HEAD = (
    "# 린트 규칙 후보\n\n"
    "같은 학습이 두 PR 에서 나왔고 기계로 찾을 수 있는 실수다. 사람이 승인하면 별도 PR(cycle quick)에서\n"
    "규칙, 규칙 테스트, 기존 위반 수정을 함께 하고 `sos_learning.py promote` 로 적는다.\n\n"
    "| slug | file | seen_in | status | rule |\n"
    "|---|---|---|---|---|\n"
)


class LearningError(Exception):
    pass


def find(slug: str) -> Path | None:
    hits = sorted(SOLUTIONS.glob(f"*/{slug}.md"))
    if len(hits) > 1:
        raise LearningError(
            f"slug {slug} 가 여러 곳에 있어: {', '.join(map(str, hits))}"
        )
    return hits[0] if hits else None


def split_front(text: str) -> tuple[list[str], str]:
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        raise LearningError("frontmatter(--- ... ---)가 없어.")
    for i in range(1, len(lines)):
        if (
            lines[i].rstrip() == "---"
        ):  # unindented only: an indented --- belongs to a block value
            return lines[1:i], "\n".join(lines[i:])
    raise LearningError("frontmatter 가 닫히지 않았어.")


def get(front: list[str], key: str) -> str | None:
    for line in front:
        k, sep, v = line.partition(":")
        if sep and k == key:
            return v.split(" #", 1)[0].strip()
    return None


def put(front: list[str], key: str, value: str) -> list[str]:
    out = [
        f"{key}: {value}" if line.partition(":")[0] == key else line for line in front
    ]
    return (
        out
        if any(line.partition(":")[0] == key for line in front)
        else [*out, f"{key}: {value}"]
    )


def pr_list(raw: str | None) -> list[int]:
    if raw is None:
        return []
    inner = raw.strip()
    if not (
        inner.startswith("[") and inner.endswith("]")
    ):  # also a block list (seen_in: then - 11)
        raise LearningError(f"seen_in 은 [1, 2] 꼴이어야 해: {raw}")
    try:
        return [int(x.strip().lstrip("#")) for x in inner[1:-1].split(",") if x.strip()]
    except ValueError as e:
        raise LearningError(f"seen_in 에 PR 번호가 아닌 값이 있어: {raw}") from e


def write_atomic(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def seen_in_cell(prs: list[int]) -> str:
    return ", ".join(f"#{n}" for n in prs)


def candidate_rows() -> dict[str, str]:
    """slug -> its seen_in cell, for each row of the candidate table."""
    if not CANDIDATES.is_file():
        return {}
    rows: dict[str, str] = {}
    for line in CANDIDATES.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) >= 3 and SLUG_RE.fullmatch(cells[0]):
            rows[cells[0]] = cells[2]
    return rows


def add_candidate(slug: str, path: Path, prs: list[int]) -> None:
    text = (
        CANDIDATES.read_text(encoding="utf-8")
        if CANDIDATES.is_file()
        else CANDIDATES_HEAD
    )
    if not text.endswith("\n"):
        text += "\n"
    seen_in = seen_in_cell(prs)
    CANDIDATES.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(
        CANDIDATES,
        text + f"| {slug} | {path.as_posix()} | {seen_in} | candidate | |\n",
    )


def mark_promoted(slug: str, rule: str) -> None:
    if not CANDIDATES.is_file():
        return
    out = []
    for line in CANDIDATES.read_text(encoding="utf-8").split("\n"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) == 5 and cells[0] == slug:
            line = f"| {cells[0]} | {cells[1]} | {cells[2]} | promoted | {rule} |"
        out.append(line)
    write_atomic(CANDIDATES, "\n".join(out))


def record(slug: str, pr: int) -> str:
    path = find(slug)
    if path is None:
        return "NEW"
    front, rest = split_front(path.read_text(encoding="utf-8"))
    prs = pr_list(get(front, "seen_in"))
    if pr in prs:
        return "SAME"
    prs.append(pr)
    seen = max(int(get(front, "seen") or "0"), len(prs) - 1) + 1
    front = put(
        put(front, "seen", str(seen)), "seen_in", "[" + ", ".join(map(str, prs)) + "]"
    )
    promoted = (get(front, "promoted_to") or "").strip("'\"")
    offer = seen >= CANDIDATE_AT and get(front, "lintable") == "true" and not promoted
    # the row first: if the learning file then fails to write, a retry counts the PR again,
    # finds its own row (same seen_in) and still reports the candidate
    rows = candidate_rows()
    fresh = offer and slug not in rows
    if fresh:
        add_candidate(slug, path, prs)
    write_atomic(path, "---\n" + "\n".join(front) + "\n" + rest)
    if fresh or (offer and rows.get(slug) == seen_in_cell(prs)):
        return f"CANDIDATE {slug}"
    return f"SEEN {seen}"


def promote(slug: str, rule: str) -> str:
    path = find(slug)
    if path is None:
        raise LearningError(f"학습 {slug} 가 없어.")
    front, rest = split_front(path.read_text(encoding="utf-8"))
    mark_promoted(slug, rule)  # the row first, as in record
    write_atomic(
        path, "---\n" + "\n".join(put(front, "promoted_to", rule)) + "\n" + rest
    )
    return f"PROMOTED {slug} {rule}"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="sos_learning.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("slug")
    r.add_argument("--pr", type=int, required=True)
    p = sub.add_parser("promote")
    p.add_argument("slug")
    p.add_argument("--rule", required=True)
    try:
        a = ap.parse_args(argv[1:])
    except SystemExit:
        return 2
    if not SLUG_RE.fullmatch(a.slug):
        print(f"slug 는 소문자·숫자·하이픈만 써: {a.slug}", file=sys.stderr)
        return 2
    try:
        out = record(a.slug, a.pr) if a.cmd == "record" else promote(a.slug, a.rule)
    except (LearningError, OSError, ValueError) as e:
        print(f"[sos learning] {e}", file=sys.stderr)
        return 2
    print(out)
    return 3 if out == "NEW" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
