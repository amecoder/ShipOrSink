#!/usr/bin/env python3
"""claude-promote — which features of a personal Claude Code settings repo went into sos, and what changed since.

Reads only the remote `main` of the settings repo named by SOS_PROMOTE_REPO (`owner/name` on GitHub, or a git
URL or path). It keeps a bare clone under SOS_PROMOTE_CACHE (default ~/.cache/sos/promote/), fetches `main` on
every run, and never reads the local working clone. When the fetch fails it stops (exit 3) instead of answering
from the old cache.

The catalog `sos-promote.toml` at the root of that repo lists features, not files. Each feature names pieces:

  config/hooks/gate.py                        whole file
  config/skills/grill/                        whole directory (trailing slash)
  config/CLAUDE.md#Some heading               markdown section whose heading text starts with the given text
  config/settings.json::hooks~gate            every hook entry (event, matcher, command) whose command holds it
  config/settings.json::key=env.SOME_VAR      one value by dotted key path

`synced` is the commit last reflected in sos. A commit after it counts for a feature only when it changed
that feature's own pieces, so editing another section or another hook does not flag it.

Commands:
  status             table of every feature: state, sos location, commits that changed it since `synced`
  unowned [--strict] files under [meta].roots that no feature covers (--strict: exit 1 when any)

Exit 2: missing SOS_PROMOTE_REPO or a broken catalog. Exit 3: the remote could not be fetched.
Skill: skills/claude-promote/SKILL.md · Test: tests/test-claude-promote.sh
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tomllib
from typing import Any

REF = "main"
CATALOG = "sos-promote.toml"
STATES = ("승격됨", "실험 중", "승격 대기", "개인 전용", "안 옮김")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
SKIP = re.compile(r"(^|/)__pycache__/|\.pyc$")
OWNER_NAME = re.compile(r"^[\w.-]+/[\w.-]+$")


class CatalogError(Exception):
    pass


class FetchError(Exception):
    pass


class Repo:
    """Read-only view of one ref in a bare cache clone."""

    def __init__(self, git_dir: str) -> None:
        self.git_dir = git_dir

    def run(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        r = subprocess.run(
            ["git", f"--git-dir={self.git_dir}", *args], capture_output=True, text=True
        )
        if check and r.returncode != 0:
            raise CatalogError(f"git {' '.join(args)}: {r.stderr.strip()}")
        return r

    def show(self, rev: str, path: str) -> str | None:
        r = self.run("show", f"{rev}:{path}", check=False)
        return r.stdout if r.returncode == 0 else None


def remote_url(repo: str) -> str:
    return f"https://github.com/{repo}.git" if OWNER_NAME.match(repo) else repo


def cache_dir(repo: str) -> str:
    base = os.environ.get("SOS_PROMOTE_CACHE") or os.path.expanduser(
        "~/.cache/sos/promote"
    )
    return os.path.join(base, re.sub(r"[^\w.-]+", "_", repo.strip("/")) + ".git")


def fetch(repo: str) -> Repo:
    """Clone once, then fetch main every run. Any failure is fatal: no answer from a stale cache."""
    url, path = remote_url(repo), cache_dir(repo)
    if not os.path.isdir(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        r = subprocess.run(
            ["git", "init", "-q", "--bare", path], capture_output=True, text=True
        )
        if r.returncode != 0:
            raise FetchError(f"캐시를 만들지 못했다: {r.stderr.strip()}")
    r = subprocess.run(
        [
            "git",
            f"--git-dir={path}",
            "fetch",
            "-q",
            "--prune",
            url,
            f"+refs/heads/{REF}:refs/heads/{REF}",
        ],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        raise FetchError(
            f"{url} 의 {REF} 를 받지 못했다: {r.stderr.strip() or 'git fetch 실패'}"
        )
    return Repo(path)


def parse_piece(piece: str) -> tuple[str, str, str]:
    """Return (path, kind, arg) with kind in file, dir, heading, hooks, key."""
    if "::" in piece:
        path, sel = piece.split("::", 1)
        if sel.startswith("hooks~"):
            return path, "hooks", sel[len("hooks~") :]
        if sel.startswith("key="):
            return path, "key", sel[len("key=") :]
        raise CatalogError(f"모르는 선택자: {piece}")
    if "#" in piece:
        path, heading = piece.split("#", 1)
        return path, "heading", heading
    return piece, ("dir" if piece.endswith("/") else "file"), ""


def section(text: str, prefix: str) -> str | None:
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = HEADING.match(line)
        if m and m.group(2).startswith(prefix):
            level, body = len(m.group(1)), [line]
            for nxt in lines[i + 1 :]:
                h = HEADING.match(nxt)
                if h and len(h.group(1)) <= level:
                    break
                body.append(nxt)
            return "\n".join(body)
    return None


def hook_entries(text: str, needle: str) -> str | None:
    data = json.loads(text)
    found = []
    for event, groups in sorted((data.get("hooks") or {}).items()):
        for group in groups:
            for hook in group.get("hooks") or []:
                if needle in json.dumps(hook, ensure_ascii=False):
                    found.append([event, group.get("matcher", ""), hook])
    # No match means the hook was renamed or removed: report the piece as missing, not as empty.
    return json.dumps(found, ensure_ascii=False, sort_keys=True) if found else None


def key_value(text: str, dotted: str) -> str | None:
    value = json.loads(text)
    for part in dotted.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    return (
        None if value is None else json.dumps(value, ensure_ascii=False, sort_keys=True)
    )


def extract(repo: Repo, rev: str, piece: str) -> str | None:
    """Content of one piece at a revision; None when the file, directory, heading or entry is not there."""
    path, kind, arg = parse_piece(piece)
    if kind == "dir":
        names = [
            n
            for n in repo.run(
                "ls-tree", "-r", "--name-only", rev, "--", path
            ).stdout.split()
            if not SKIP.search(n)
        ]
        return "\n".join(f"{n}\n{repo.show(rev, n)}" for n in names) if names else None
    text = repo.show(rev, path)
    if text is None:
        return None
    if kind == "heading":
        return section(text, arg)
    if kind == "hooks":
        return hook_entries(text, arg)
    if kind == "key":
        return key_value(text, arg)
    return text


def changed_commits(repo: Repo, feature: dict[str, Any]) -> int:
    """Commits after `synced` (up to main) that changed at least one piece of the feature."""
    paths = sorted({parse_piece(p)[0] for p in feature["pieces"]})
    revs = repo.run(
        "rev-list", "--reverse", f"{feature['synced']}..{REF}", "--", *paths
    ).stdout.split()
    count = 0
    for rev in revs:
        parent = repo.run("rev-parse", f"{rev}^").stdout.strip()
        if any(
            extract(repo, rev, p) != extract(repo, parent, p) for p in feature["pieces"]
        ):
            count += 1
    return count


def load(repo: Repo) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    text = repo.show(REF, CATALOG)
    if text is None:
        raise CatalogError(f"{REF} 에 {CATALOG} 가 없다")
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise CatalogError(f"{CATALOG} 를 읽지 못했다: {exc}") from exc
    features = data.get("feature") or []
    seen = set()
    for f in features:
        fid = f.get("id", "?")
        if fid in seen:
            raise CatalogError(f"{fid}: id 가 두 번 나온다")
        seen.add(fid)
        if f.get("state") not in STATES:
            raise CatalogError(
                f"{fid}: 상태 '{f.get('state')}' 는 {', '.join(STATES)} 가운데 하나가 아니다"
            )
        if not f.get("pieces"):
            raise CatalogError(f"{fid}: pieces 가 비어 있다")
        if f["state"] == "승격됨" and not f.get("synced"):
            raise CatalogError(f"{fid}: 승격됨인데 synced 커밋이 없다")
        for piece in f["pieces"]:
            if extract(repo, REF, piece) is None:
                raise CatalogError(f"{fid}: {REF} 에 없는 조각 — {piece}")
    return data.get("meta") or {}, features


def status(repo: Repo, features: list[dict[str, Any]]) -> None:
    print("| id | 기능 | 상태 | sos 위치 | 반영 뒤 |")
    print("|---|---|---|---|---|")
    for f in features:
        if f.get("synced"):
            n = changed_commits(repo, f)
            since = "최신" if n == 0 else f"{n}커밋"
        else:
            since = "—"
        print(
            f"| {f['id']} | {f.get('name', '')} | {f['state']} | {f.get('sos', '') or '—'} | {since} |"
        )


def unowned(
    repo: Repo, meta: dict[str, Any], features: list[dict[str, Any]], strict: bool
) -> int:
    roots = meta.get("roots") or []
    files = [
        x
        for x in repo.run(
            "ls-tree", "-r", "--name-only", REF, "--", *roots
        ).stdout.splitlines()
        if not SKIP.search(x)
    ]
    covered = [parse_piece(p)[0] for f in features for p in f["pieces"]]
    left = [
        x
        for x in files
        if not any(x == c or (c.endswith("/") and x.startswith(c)) for c in covered)
    ]
    for x in left:
        print(f"미분류: {x}")
    print(f"미분류 {len(left)}개 (검사한 파일 {len(files)}개)")
    return 1 if strict and left else 0


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd not in ("status", "unowned"):
        print("사용법: claude-promote.py status | unowned [--strict]", file=sys.stderr)
        return 2
    repo_name = os.environ.get("SOS_PROMOTE_REPO", "").strip()
    if not repo_name:
        print(
            "SOS_PROMOTE_REPO 가 없다. 개인 설정 저장소를 settings.json 의 env 에 "
            '"SOS_PROMOTE_REPO": "<owner>/<repo>" 로 적는다',
            file=sys.stderr,
        )
        return 2
    repo = fetch(repo_name)
    head = repo.run("rev-parse", "--short", REF).stdout.strip()
    print(f"원격 {repo_name} {REF} @ {head}")
    meta, features = load(repo)
    if cmd == "status":
        status(repo, features)
        return 0
    return unowned(repo, meta, features, "--strict" in argv)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except CatalogError as exc:
        print(f"목록 오류: {exc}", file=sys.stderr)
        sys.exit(2)
    except FetchError as exc:
        print(f"원격 오류: {exc}", file=sys.stderr)
        sys.exit(3)
