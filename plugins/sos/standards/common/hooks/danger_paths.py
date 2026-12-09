#!/usr/bin/env python3
"""danger_paths.py — protected folders for danger.py: which recursive delete hits one.

Protected are the folders themselves, not most of what is inside them: `rm -rf ~/.claude` is blocked,
`rm -rf ~/.claude/backups` is not. System trees (/usr, /etc …) are protected below too when the path
is written absolutely; a relative path deep inside one (WORKDIR /usr/src/app, `rm -rf node_modules`)
is daily work and passes.

Each check returns a reason string, empty when the command hits nothing. stdlib only.
"""

from __future__ import annotations

import fnmatch
import os
import posixpath
import re

HOME_PROTECTED = tuple(
    (
        ".claude .claude/projects .claude/skills .claude/agents .claude/commands .claude/hooks"
        " .claude/rules .claude/output-styles .claude/plugins .claude/settings.json"
        " .claude/.credentials.json .claude/CLAUDE.md .claude.json .ssh .gnupg .aws .kube .azure"
        " .docker .config .codex .gemini Library"
    ).split()
)
# A relative target after `cd "$X"` (folder unknown) is blocked only by these names.
PROTECTED_NAMES = frozenset(".claude projects .ssh .gnupg .aws .config Library".split())
SYSTEM_ROOTS = tuple(
    (
        "/ /bin /boot /dev /etc /lib /lib32 /lib64 /libx32 /opt /proc /root /run /sbin /srv /sys"
        " /usr /var /tmp /home /mnt /media /Users /Volumes /System /Library /Applications /private"
        " /private/etc /private/tmp /private/var"
    ).split()
)
# Whole system trees: an absolute path anywhere below is blocked; a relative one only right below.
SYSTEM_TREES = tuple(
    (
        "/bin /boot /dev /etc /lib /lib32 /lib64 /libx32 /opt /proc /root /run /sbin /srv /sys"
        " /usr /var /System /Library /Applications /private/etc"
    ).split()
)
NOT_TARGETS = frozenset("/dev/null /dev/stdout /dev/stderr /dev/tty".split())

FIND_VALUE_FILTERS = frozenset(
    "-name -iname -path -ipath -wholename -iwholename -regex -iregex".split()
)
FIND_OTHER_FILTERS = frozenset(
    "-mtime -mmin -atime -amin -ctime -cmin -newer -size -user -group -perm".split()
)
FIND_SKIP_VALUE = frozenset("-maxdepth -mindepth -type -xtype -fstype".split())
FIND_WIDE = frozenset("* .* *.* ?* ** /* */*".split())
FIND_EXEC = frozenset("-exec -execdir -ok -okdir".split())

WHY_RM = "recursive delete of %s — a system, home, credential or Claude config folder; a person deletes it"


def braces(s: str, limit: int = 64) -> list[str]:
    """Bash brace expansion of {a,b} — what `main{,}` or `~/{.ssh,tmp}` really names."""
    m = re.search(r"\{([^{}]*,[^{}]*)\}", s)
    if not m:
        return [s]
    out: list[str] = []
    for alt in m.group(1).split(","):
        out.extend(braces(s[: m.start()] + alt + s[m.end() :], limit))
        if len(out) > limit:
            break
    return out


def resolve(t: str, cwd: str | None, home: str) -> tuple[str | None, bool]:
    """(absolute path, or None when relative to an unknown folder; whether it was written relative).

    `X/*` and `*` stand for the folder itself: `rm -rf /tmp/*` empties /tmp.
    """
    p = t
    if p == "~" or p.startswith("~/"):
        p = home + p[1:]
    elif p in ("$HOME", "${HOME}") or p.startswith(("$HOME/", "${HOME}/")):
        p = home + (p[p.index("}") + 1 :] if p.startswith("${") else p[5:])
    if p == "*":
        p = "."
    elif p.endswith("/*"):
        p = p[:-2] or "/"
    rel = not p.startswith("/")
    if rel:
        if not cwd:
            return None, True
        p = cwd.rstrip("/") + "/" + p
    return "/" + posixpath.normpath(p).lstrip("/"), rel


def cd_target(toks: list[str], cwd: str | None, home: str) -> str | None:
    """The folder after `cd`/`pushd`; None when the command hides it (`cd "$X"`, `cd -`)."""
    args = [t for t in toks[1:] if t == "-" or not t.startswith("-")]
    if not args:
        return home
    t = args[0]
    if t == "-" or "`" in t or ("$" in t and not t.startswith(("$HOME", "${HOME}"))):
        return None
    return resolve(t, cwd, home)[0]


def protected_list(home: str) -> set[str]:
    return {home, *(home + "/" + x for x in HOME_PROTECTED), *SYSTEM_ROOTS}


def protected(p: str, rel: bool, home: str) -> bool:
    if p in NOT_TARGETS or p.startswith("/dev/fd/"):
        return False
    if any(ch in p for ch in "*?["):
        return any(fnmatch.fnmatchcase(x, p) for x in protected_list(home))
    if not p.startswith(home.rstrip("/") + "/"):
        for root in SYSTEM_TREES:
            if p.startswith(root + "/"):
                return not rel or p.count("/") <= 2
    return p in protected_list(home)


def target_reason(tok: str, cwd: str | None, home: str, use_cwd: bool = True) -> str:
    """Why deleting `tok` recursively is blocked, or ''. use_cwd=False: only absolute and ~ paths."""
    for t in braces(tok):
        if t.rstrip("/") in ("..", "../*") or t == "../":
            return WHY_RM % ".. (the parent folder)"
        path, rel = resolve(t, cwd if use_cwd else None, home)
        if path is None:
            name = posixpath.basename(t.rstrip("/").removesuffix("/*"))
            if use_cwd and (name in (".", "..", "*") or name in PROTECTED_NAMES):
                where = "'%s' in a folder the hook cannot tell (cd to a variable)" % t
                return WHY_RM % where
            continue
        if protected(path, rel, home):
            return WHY_RM % path
    return ""


def rm_flags(toks: list[str]) -> tuple[bool, bool, list[str]]:
    """(recursive, --no-preserve-root, targets) of an rm command."""
    recursive = no_root = done = False
    targets: list[str] = []
    for t in toks[1:]:
        if done or not t.startswith("-") or t == "-":
            targets.append(t)
        elif t == "--":
            done = True
        elif t.startswith("--"):
            no_root = no_root or t == "--no-preserve-root"
            recursive = recursive or t.startswith("--r")  # --recursive, --rec …
        else:
            recursive = recursive or "r" in t[1:] or "R" in t[1:]
    return recursive, no_root, targets


def rm_reason(toks: list[str], cwd: str | None, home: str) -> str:
    recursive, no_root, targets = rm_flags(toks)
    if no_root:
        return WHY_RM % "/ (--no-preserve-root)"
    if not recursive:
        return ""
    for t in targets:
        why = target_reason(t, cwd, home)
        if why:
            return why
    return ""


def find_reason(toks: list[str], cwd: str | None, home: str) -> str:
    """find … -delete / -exec rm: blocked when it starts at a protected folder without narrowing."""
    k = 1
    while k < len(toks) and toks[k] in ("-H", "-L", "-P"):
        k += 1
    starts: list[str] = []
    while k < len(toks) and not toks[k].startswith(("-", "(", "!")):
        starts.append(toks[k])
        k += 1
    deletes, narrow, wide, names, why = _find_expr(toks[k:], cwd, home)
    if why or not deletes:
        return why
    for s in starts or ["."]:
        path = resolve(s, cwd, home)[0]
        if path and any(protected(posixpath.join(path, n), False, home) for n in names):
            return WHY_RM % ("%s (find -name)" % path)
        why = target_reason(s, cwd, home)
        if why and (wide or not narrow):
            return why
    return ""


def _find_expr(
    expr: list[str], cwd: str | None, home: str
) -> tuple[bool, bool, bool, list[str], str]:
    """(deletes, narrowed, widened, -name values, reason from -exec rm targets)."""
    deletes = narrow = wide = False
    names: list[str] = []
    j = 0
    while j < len(expr):
        t = expr[j]
        value = expr[j + 1] if j + 1 < len(expr) else ""
        if t == "-delete":
            deletes = True
        elif t in FIND_EXEC:
            args, j = _exec_args(expr, j + 1)
            if args and os.path.basename(args[0]) == "rm":
                deletes = True
                for a in args[1:]:
                    why = (
                        ""
                        if a.startswith("-") or a == "{}"
                        else target_reason(a, cwd, home)
                    )
                    if why:
                        return deletes, narrow, wide, names, why
        elif t in FIND_VALUE_FILTERS:
            wide, narrow = wide or value in FIND_WIDE, narrow or value not in FIND_WIDE
            names += (
                [value] if t in ("-name", "-iname") and value not in FIND_WIDE else []
            )
            j += 1
        elif t in FIND_OTHER_FILTERS or t in FIND_SKIP_VALUE:
            narrow = narrow or t in FIND_OTHER_FILTERS
            j += 1
        elif t in ("-o", "-or", ",", "-not", "!"):
            wide = True
        elif t == "-empty":
            narrow = True
        j += 1
    return deletes, narrow, wide, names, ""


def _exec_args(expr: list[str], j: int) -> tuple[list[str], int]:
    """The command after -exec up to `;` or `+`, and the index of that terminator."""
    args: list[str] = []
    while j < len(expr) and expr[j] not in (";", "+"):
        args.append(expr[j])
        j += 1
    return args, j
