#!/usr/bin/env python3
"""danger_gh.py — what a gh command does to labels and branches, for danger.py.

labels_attach  gh issue/pr create -l, edit --add-label/-l: whether it attaches ai-ready.
api_effects    gh api: whether a write to a label path carries ai-ready, and the branches a
               DELETE of …/git/refs/heads/<name> removes.
delete_head    gh pr merge/close --delete-branch: the head branch it deletes, looked up.

The command names a pull request, not its branch, so the head branch is looked up:
`gh pr view <selector> --json headRefName --jq .headRefName [-R repo]`, run in the folder the
command runs in, for at most LOOKUP_SECONDS. Only a command that deletes the branch is looked up;
`gh pr merge 2 --squash` runs nothing.

delete_head(sub, args, repo, cwd, env) returns (head branch, '') or ('', reason it is unknown):
a selector or repo the hook cannot read ($PR, $(…)), GH_REPO or GH_HOST set for it, a folder
it cannot tell, or a lookup that fails or times out. danger.py blocks an unknown head (fail closed).
stdlib only.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hooklib import input_files_text  # noqa: E402

GUARDED_LABELS = frozenset({"ai-ready"})
GUARDED_LABEL_RE = re.compile(r"(?<![\w-])ai-ready(?![\w-])", re.IGNORECASE)
GH_FIELD_FLAGS = frozenset("-f -F --field --raw-field --input".split())
GH_FIELD_PREFIXES = ("--field=", "--raw-field=", "--input=", "-f", "-F")
# gh api paths that change an issue's labels: the labels endpoint, or PATCH of the issue/PR itself
LABEL_PATH_RE = re.compile(r"(^|/)(labels(/|$|\?)|(issues|pulls)/\d+/?($|\?))")

LOOKUP_SECONDS = 5
# options of gh pr merge / close that take a value: the selector is the first other word
VALUE_OPTS = frozenset(
    (
        "-b --body -F --body-file -t --subject -A --author-email --match-head-commit"
        " -c --comment -R --repo"
    ).split()
)
SHORT_VALUE = frozenset("bFtAcR")  # -cduplicate: what follows c is the comment
HIDDEN_RE = re.compile(r"[$`]")
GH_ENV = frozenset({"GH_REPO", "GH_HOST"})
ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")

WHY_UNKNOWN = (
    "gh pr %s --delete-branch deletes a branch the hook could not look up (%s) — "
    "check the PR's head branch, then delete it by name"
)


def deletes_branch(args: list[str]) -> bool:
    """-d, --delete-branch, or a short-flag cluster holding d (-sd). --delete-branch=false does not;
    neither does an option value (-b "-d", -cduplicate)."""
    k = 0
    while k < len(args):
        t = args[k]
        if t in VALUE_OPTS:
            k += 2
            continue
        if t == "--delete-branch" or t.startswith("--delete-branch="):
            if t.partition("=")[2].lower() not in ("false", "no", "off", "0"):
                return True
        elif re.match(r"^-[A-Za-z]", t):
            for ch in t[1:]:
                if ch == "d":
                    return True
                if ch in SHORT_VALUE or not ch.isalpha():
                    break
        k += 1
    return False


def _selector_and_repo(args: list[str], repo: str) -> tuple[str, str]:
    selector = ""
    k = 0
    while k < len(args):
        t = args[k]
        if t in VALUE_OPTS:
            if t in ("-R", "--repo") and k + 1 < len(args):
                repo = args[k + 1]
            k += 2
            continue
        if t.startswith("--repo="):
            repo = t.split("=", 1)[1]
        elif t.startswith("-R"):
            repo = t[2:].removeprefix("=")  # -Rowner/repo, -R=owner/repo
        elif not t.startswith("-") and not selector:
            selector = t
        k += 1
    return selector, repo


def delete_head(
    sub: str, args: list[str], repo: str, cwd: str | None, env: bool
) -> tuple[str, str]:
    """(head branch, '') when found; ('', reason) when the branch cannot be known."""
    selector, repo = _selector_and_repo(args, repo)
    if env:
        return "", WHY_UNKNOWN % (sub, "GH_REPO or GH_HOST is set for it")
    for word, what in ((selector, "PR"), (repo, "repo")):
        if HIDDEN_RE.search(word):
            return "", WHY_UNKNOWN % (
                sub,
                "the %s is a variable or substitution" % what,
            )
    if not cwd or not os.path.isdir(cwd):
        return "", WHY_UNKNOWN % (sub, "the folder it runs in is unknown")
    cmd = ["gh", "pr", "view"] + ([selector] if selector else [])
    cmd += ["--json", "headRefName", "--jq", ".headRefName"]
    cmd += ["-R", repo] if repo else []
    try:
        done = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=LOOKUP_SECONDS,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return "", WHY_UNKNOWN % (sub, "lookup failed: %s" % type(exc).__name__)
    head = done.stdout.strip()
    if done.returncode != 0 or not head:
        return "", WHY_UNKNOWN % (sub, "lookup failed")
    return head, ""


def gh_split(toks: list[str]) -> tuple[str, list[str], str]:
    """(subcommand, its words, repo from a global -R/--repo) of a gh command."""
    k, repo = 1, ""
    while k < len(toks) and toks[k].startswith("-"):
        if toks[k] in ("-R", "--repo") and k + 1 < len(toks):
            repo = toks[k + 1]
        elif toks[k].startswith("--repo="):
            repo = toks[k].split("=", 1)[1]
        elif toks[k].startswith("-R") and len(toks[k]) > 2:
            repo = toks[k][2:].removeprefix("=")
        k += 2 if toks[k] in ("-R", "--repo") else 1
    if k >= len(toks):
        return "", [], repo
    return toks[k], toks[k + 1 :], repo


def labels_attach(rest: list[str]) -> bool:
    """gh issue/pr create|new -l/--label, edit --add-label/-l: whether ai-ready is attached."""
    if not rest:
        return False
    if rest[0] in ("create", "new"):
        keys: tuple[str, ...] = ("--label", "-l")
    elif rest[0] == "edit":
        keys = ("--add-label", "-l")
    else:
        return False
    for j, t in enumerate(rest[1:], 1):
        value = rest[j + 1] if t in keys and j + 1 < len(rest) else None
        for key in keys:
            if t.startswith(key + "="):
                value = t.split("=", 1)[1]
            elif key == "-l" and t.startswith("-l") and len(t) > 2:
                value = t[2:].lstrip("=")  # -lai-ready
        if value and any(x.strip().lower() in GUARDED_LABELS for x in value.split(",")):
            return True
    return False


def api_effects(
    rest: list[str], cwd: str, all_tokens: list[str]
) -> tuple[bool, list[str]]:
    """(attaches ai-ready, branch names a DELETE of refs/heads/… removes) of `gh api REST`."""
    method, fields, paths = "", False, []
    k = 0
    while k < len(rest):
        t = rest[k]
        if t in ("-X", "--method") and k + 1 < len(rest):
            method = rest[k + 1]
            k += 2
            continue
        if t.startswith("--method="):
            method = t.split("=", 1)[1]
        elif t.startswith("-X") and len(t) > 2:
            method = t[2:].lstrip("=")
        elif t in GH_FIELD_FLAGS or t.startswith(GH_FIELD_PREFIXES):
            fields = True  # -f k=v, -fk=v, --field=k=v, --input file
        elif not t.startswith("-"):
            paths.append(t)
        k += 1
    method = (method or ("POST" if fields else "GET")).upper()
    if method == "DELETE":
        return False, _deleted_refs(paths)  # deleting a label is not attaching it
    if method == "GET" or not any(LABEL_PATH_RE.search(p) for p in paths):
        return False, []
    texts = rest + input_files_text(rest, cwd)
    if any(t in ("-", "--input=-") for t in rest):
        texts += all_tokens  # --input - : the body comes from earlier in the pipeline
    return any(GUARDED_LABEL_RE.search(t) for t in texts), []


def _deleted_refs(paths: list[str]) -> list[str]:
    names: list[str] = []
    for p in paths:
        decoded = p
        for _ in range(3):  # refs%2Fheads/main, he%61ds, double encoding
            decoded = unquote(decoded)
        if "refs/heads/" in decoded:
            names.append(decoded.split("refs/heads/", 1)[1].split("?", 1)[0])
    return names


def gh_env(raw: list[str]) -> tuple[bool, bool]:
    """(GH_REPO/GH_HOST set for this command, exported for later ones). Only the assignments in
    front of the command, or after env/export, count: `-t "GH_REPO=x"` is a subject."""
    start = 1 if raw and raw[0] in ("env", "export") else 0
    names = []
    for t in raw[start:]:
        if not ASSIGN_RE.match(t) and not (start and t in GH_ENV):
            break
        names.append(t.split("=", 1)[0])
    hit = any(n in GH_ENV for n in names)
    return hit, hit and raw[0] == "export"
