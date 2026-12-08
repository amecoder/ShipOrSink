from __future__ import annotations

# Deploy-like commands a stealth run must not run (D6), read per simple command.
#
# `argvs` splits a Bash command the way sos_shell reads it (continuations and
# comments, `;`/`&&`/pipes/parens, `$( )`, `bash -c`, `eval`, text piped into a
# shell, runners such as `watch`/`xargs`) and returns each command's words from
# the command name on. `problem` then reads one argv per program, skipping the
# program's global options to find its subcommand, so quoting, grouping and
# `kubectl -n prod apply` do not hide a deploy, and a deploy word inside a
# commit message or a search pattern is not one.
# Limits: a command built at run time (`$CMD push`), or a program that writes
# by itself (`python3 -c ...`), is not read as a deploy.

import re
from pathlib import Path
from typing import Any

from sos_shell import (  # pyright: ignore[reportMissingImports]
    command_index,
    segments,
    split,
    stdin_scripts,
)
from sos_shell_cmds import strip_grouping, word  # pyright: ignore[reportMissingImports]
from sos_shell_readers import inner_script  # pyright: ignore[reportMissingImports]
from sos_shell_stdin import runner_texts  # pyright: ignore[reportMissingImports]
from sos_shell_subst import Unbalanced, normalize, substitutions  # pyright: ignore[reportMissingImports]

MAX_DEPTH = 6
GIT_VALUE = frozenset(
    {
        "-C",
        "-c",
        "--git-dir",
        "--work-tree",
        "--namespace",
        "--exec-path",
        "--config-env",
        "--super-prefix",
    }
)
TAG_LIST = (
    "-l",
    "--list",
    "-n",
    "--contains",
    "--no-contains",
    "--points-at",
    "--merged",
    "--no-merged",
    "--sort",
    "--format",
    "--color",
    "--column",
    "--no-column",
    "-i",
    "--ignore-case",
    "-v",
    "--verify",
    "-h",
    "--help",
)
TAG_WRITE = (
    "-a",
    "--annotate",
    "-s",
    "--sign",
    "-u",
    "--local-user",
    "-f",
    "--force",
    "-d",
    "--delete",
    "-m",
    "--message",
    "-F",
    "--file",
    "-e",
    "--edit",
    "--create-reflog",
    "--cleanup",
    "--trailer",
)
TAG_VALUE = frozenset(
    {
        "--contains",
        "--no-contains",
        "--points-at",
        "--merged",
        "--no-merged",
        "--sort",
        "--format",
        "-m",
        "--message",
        "-F",
        "--file",
        "-u",
        "--local-user",
        "--cleanup",
        "--trailer",
    }
)
PUSH_VALUE = frozenset({"-o", "--push-option", "--receive-pack", "--exec", "--repo"})
FORCE_LONG = (
    "--force",
    "--force-with-lease",
    "--force-if-includes",
    "--mirror",
    "--tags",
    "--follow-tags",
    "--all",
    "--prune",
)
SUBCOMMANDS = {
    "kubectl": {
        "apply",
        "rollout",
        "delete",
        "create",
        "replace",
        "set",
        "scale",
        "patch",
    },
    "helm": {"install", "upgrade", "uninstall", "rollback", "delete"},
    "terraform": {"apply", "destroy"},
    "tofu": {"apply", "destroy"},
    "cargo": {"publish"},
    "twine": {"upload"},
    "fly": {"deploy"},
    "flyctl": {"deploy"},
    "npm": {"publish"},
    "pnpm": {"publish"},
    "yarn": {"publish"},
    "bun": {"publish"},
    "docker": {"push"},
    "podman": {"push"},
    "buildah": {"push"},
}


def argvs(command: str, depth: int = 0) -> list[list[str]]:
    """Words of every simple command `command` may run, inner scripts included."""
    out: list[list[str]] = []
    for text in normalize(command):
        tokens = split(text)
        for seg in segments(tokens):
            n = command_index(tokens, seg)
            if n is None:
                continue
            argv = [strip_grouping(tokens[i]) for i in seg[n:]]
            out.append([word(argv[0]), *argv[1:]])
            inner = inner_script(word(argv[0]), argv[1:])
            if inner and depth < MAX_DEPTH:
                out += argvs(inner, depth + 1)
            for t in runner_texts(tokens, seg, set()) if depth < MAX_DEPTH else []:
                out += argvs(t, depth + 1)
        if depth >= MAX_DEPTH:
            continue
        try:
            inner_texts = substitutions(text)
        except (Unbalanced, RecursionError):
            inner_texts = []
        inner_texts += stdin_scripts(tokens, set())[0]
        for t in inner_texts:
            out += argvs(t, depth + 1)
    return out


def git_split(args: list[str]) -> tuple[str, list[str], str]:
    """(subcommand, its arguments, the -C directory or "") past git's global options."""
    k, cdir = 0, ""
    while k < len(args) and args[k].startswith("-"):
        a = args[k]
        if a in GIT_VALUE:
            cdir = args[k + 1] if a == "-C" and k + 1 < len(args) else cdir
            k += 2
            continue
        if a.startswith("-C") and len(a) > 2:
            cdir = a[2:]
        k += 1
    return (args[k], args[k + 1 :], cdir) if k < len(args) else ("", [], cdir)


def tag_writes(args: list[str]) -> bool:
    flags = {a.split("=", 1)[0] for a in args if a.startswith("-")}
    if any(f in TAG_WRITE for f in flags):
        return True
    shorts = {
        c for a in args if a.startswith("-") and not a.startswith("--") for c in a[1:]
    }
    if shorts & set("asufdmFe"):
        return True
    listing = any(f in TAG_LIST or f.startswith("-n") for f in flags)
    k, positional = 0, False
    while k < len(args):
        a = args[k]
        if a in TAG_VALUE:
            k += 2
            continue
        positional = positional or not a.startswith("-")
        k += 1
    return positional and not listing


def push_problem(args: list[str], at: Path, ctx: Any) -> str | None:
    remote_given, positional, k = False, [], 0
    while k < len(args):
        a = args[k]
        if a == "--repo" or a.startswith("--repo="):
            remote_given = True
        if a in PUSH_VALUE:
            k += 2
            continue
        if a.startswith("--"):
            if a.split("=", 1)[0] in FORCE_LONG:
                return "강제·태그·전체 푸시"
        elif a.startswith("-") and len(a) > 1:
            if "f" in a[1:]:
                return "강제 푸시"
        else:
            positional.append(a)
        k += 1
    refs = positional if remote_given else positional[1:]
    current = ctx.branch(at)
    for r in refs:
        if r.startswith("+"):
            return "강제 푸시"
        dst = r.split(":", 1)[-1] or r
        if dst in ("HEAD", "@"):
            dst = current or dst
        name = dst.removeprefix("refs/heads/")
        if dst.startswith("refs/tags/") or dst in ctx.tags(at):
            return "태그 푸시"
        if name in ctx.defaults(at):
            return f"기본 브랜치({name})로 직접 푸시"
    if not refs and current in ctx.defaults(at):
        return "기본 브랜치에서 푸시"
    return None


def gh_problem(args: list[str], state: dict[str, Any]) -> str | None:
    k = 0
    while k < len(args) and args[k].startswith("-"):
        k += 2 if args[k] in ("-R", "--repo") else 1
    rest = args[k:]
    sub = rest[:2]
    if (
        sub[:1] == ["release"]
        and rest[1:2]
        and rest[1] in ("create", "upload", "edit", "delete")
    ):
        return "gh release"
    if sub == ["workflow", "run"]:
        return "gh workflow run"
    if sub == ["pr", "merge"]:
        return merge_problem(rest[2:], state)
    return None


def merge_problem(args: list[str], state: dict[str, Any]) -> str | None:
    """A PR merge passes only as `gh pr merge N --match-head-commit <head>` after merge-ok."""
    pr, head = "", ""
    for i, a in enumerate(args):
        if a.startswith("--match-head-commit="):
            head = a.split("=", 1)[1]
        elif a == "--match-head-commit" and i + 1 < len(args):
            head = args[i + 1]
        elif not pr and re.fullmatch(r"\d+|https?://\S+/pull/\d+", a):
            pr = a.rsplit("/", 1)[-1]
    if pr and head and (state.get("merge_ok") or {}).get(pr) == head:
        return None
    return (
        "머지 관문을 통과하지 않은 PR 머지(`sos_stealth.py merge-ok --pr N` 이 낸 "
        "`gh pr merge N --squash --match-head-commit <머리>` 그대로만 된다)"
    )


def problem(argv: list[str], cwd: Path, state: dict[str, Any], ctx: Any) -> str | None:
    """Why this one command is a deploy the run must leave to a person, or None."""
    name, args = argv[0], argv[1:]
    bare = [a for a in args if not a.startswith("-")]
    if name == "git":
        sub, rest, cdir = git_split(args)
        at = (cwd / cdir) if cdir else cwd
        if sub == "tag" and tag_writes(rest):
            return "git tag"
        if sub == "push":
            return push_problem(rest, at, ctx)
        return None
    if name == "gh":
        return gh_problem(args, state)
    if name == "vercel" and any(a in ("--prod", "--production") for a in args):
        return "vercel --prod"
    if (
        name in ("docker", "podman")
        and "buildx" in bare
        and ("--push" in args or any("type=registry" in a for a in args))
    ):
        return "이미지 push"
    words = SUBCOMMANDS.get(name)
    if words and words & set(bare):
        return f"{name} {sorted(words & set(bare))[0]}"
    return None
