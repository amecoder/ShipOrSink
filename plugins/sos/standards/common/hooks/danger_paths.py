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
from collections.abc import Callable

HOME_PROTECTED = tuple(
    (
        ".claude .claude/projects .claude/skills .claude/agents .claude/commands .claude/hooks"
        " .claude/rules .claude/output-styles .claude/plugins .claude/settings.json"
        " .claude/.credentials.json .claude/CLAUDE.md .claude/references .claude/_references"
        " .claude/scripts .claude.json .ssh .gnupg .aws .kube .azure"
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
# scratch folders where `find /tmp -mtime +7 -delete` is routine cleanup
TEMP_ROOTS = frozenset("/tmp /var/tmp /private/tmp".split())

FIND_VALUE_FILTERS = frozenset(
    "-name -iname -path -ipath -wholename -iwholename -regex -iregex".split()
)
FIND_OTHER_FILTERS = frozenset(
    "-mtime -mmin -atime -amin -ctime -cmin -newer -size -user -group -perm".split()
)
FIND_SKIP_VALUE = frozenset("-maxdepth -mindepth -type -xtype -fstype".split())
FIND_WIDE = frozenset("* .* *.* ?* ** /* */*".split())
FIND_EXEC = frozenset("-exec -execdir -ok -okdir".split())
FIND_OPTS = frozenset("-H -L -P -D".split())
EXEC_SHELLS = frozenset("sh bash zsh dash ksh fish".split())

WHY_RM = "recursive delete of %s — a system, home, credential or Claude config folder; a person deletes it"


def braces(s: str, limit: int = 4096) -> list[str]:
    """Bash brace expansion of {a,b} — what `main{,}` or `~/{.ssh,tmp}` really names.

    Raises ValueError when the expansion is too large to check (callers then block).
    """
    if s.count("{") > 64:
        raise ValueError("too many brace groups")
    m = re.search(r"\{([^{}]*,[^{}]*)\}", s)
    if not m:
        return [s]
    out: list[str] = []
    for alt in m.group(1).split(","):
        out.extend(braces(s[: m.start()] + alt + s[m.end() :], limit))
        if len(out) > limit:
            raise ValueError("brace expansion too large")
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
    if len(p) > 1:
        p = p.rstrip("/") or "/"  # ~/.claude/ and /etc/*/ name the same folders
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
        return _glob_protected(p, rel, home)
    if not p.startswith(home.rstrip("/") + "/"):
        for root in SYSTEM_TREES:
            if p.startswith(root + "/"):
                return not rel or p.count("/") <= 2
    return p in protected_list(home)


def _glob_protected(p: str, rel: bool, home: str) -> bool:
    """A glob is blocked when it can name a protected folder (~/.c*) or empties one (/etc/?*)."""
    if any(fnmatch.fnmatchcase(x, p) for x in protected_list(home)):
        return True
    first = min(p.index(ch) for ch in "*?[" if ch in p)
    folder, prefix = p[:first].rsplit("/", 1)
    folder = folder or "/"
    # /etc/?* or ~/.ssh/* empties a protected folder; /tmp/build-* names only some of its entries
    if not prefix and folder in protected_list(home):
        return True
    in_tree = any(folder == r or folder.startswith(r + "/") for r in SYSTEM_TREES)
    return in_tree and not rel and not folder.startswith(home.rstrip("/") + "/")


def target_reason(tok: str, cwd: str | None, home: str, use_cwd: bool = True) -> str:
    """Why deleting `tok` recursively is blocked, or ''. use_cwd=False: only absolute and ~ paths."""
    try:
        names = braces(tok)
    except ValueError:
        return WHY_RM % ("'%s' (a brace expansion too large to check)" % tok[:80])
    for t in names:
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


def find_reason(
    toks: list[str],
    cwd: str | None,
    home: str,
    plain: Callable[[list[str]], list[str]] = list,
) -> str:
    """find … -delete / -exec rm: blocked when it starts at a protected folder without narrowing.

    `plain` strips wrappers from an -exec command (sudo rm …); danger.py passes its own.
    """
    starts, expr = _find_split(toks)
    f = _find_expr(expr, cwd, home, plain)
    if f.why or not f.deletes:
        return f.why
    for s in starts or ["."]:
        path = resolve(s, cwd, home)[0]
        hits = _find_hits(path, s, f, home)
        if hits:
            return WHY_RM % ("%s (find -name/-path)" % hits[0])
        why = target_reason(s, cwd, home)
        if why and not _narrows(f, path):
            return why
    return ""


class _Find:
    """What a find expression does: deletes, filters by name/path, widens (-o, -not, '*')."""

    def __init__(self) -> None:
        self.deletes = self.narrow = self.wide = self.aged = False
        self.names: list[str] = []  # -name/-iname values
        self.paths: list[str] = []  # -path/-wholename values
        self.why = ""  # reason from an -exec rm target


def _narrows(f: _Find, path: str | None) -> bool:
    """Only a name or path filter keeps find away from the start folder. An age or size filter
    (-mtime, -size …) can match any folder, so it narrows only in a scratch folder like /tmp."""
    if f.wide:
        return False
    return f.narrow or (f.aged and path in TEMP_ROOTS)


def _find_hits(path: str | None, written: str, f: _Find, home: str) -> list[str]:
    """Protected folders at or below the start that a -name or -path filter picks out."""
    if not path:
        return []
    below = path.rstrip("/") + "/"
    out: list[str] = []
    for x in sorted(protected_list(home)):
        if x != path and not x.startswith(below):
            continue
        # find prints the start as written
        printed = written.rstrip("/") + x[len(path.rstrip("/")) :]
        # a -path pattern that takes what is inside (*/.ssh/*) empties the folder
        inside = (x + "/x", printed + "/x")
        if any(_match(posixpath.basename(x), n) for n in f.names) or any(
            _match(c, p) for p in f.paths for c in (x, printed) + inside
        ):
            out.append(x)
    return out


def _match(name: str, pattern: str) -> bool:
    """fnmatch ignoring case: -iname/-ipath ignore it, and a wrong guess only blocks more."""
    return fnmatch.fnmatchcase(name.lower(), pattern.lower())


def _find_split(toks: list[str]) -> tuple[list[str], list[str]]:
    """(start folders, expression) of a find command."""
    k = 1
    while k < len(toks) and (toks[k] in FIND_OPTS or re.match(r"^-O\d*$", toks[k])):
        k += 2 if toks[k] == "-D" else 1  # -D debugopts takes a value; -O3 does not
    starts: list[str] = []
    while k < len(toks) and not toks[k].startswith(("-", "(", "!")):
        starts.append(toks[k])
        k += 1
    return starts, toks[k:]


def pipe_paths(pipe: list[list[str]], cwd: str | None, home: str) -> list[str]:
    """Paths the earlier commands of a pipeline name: what a later `xargs` delete may receive.

    A find that narrows (-name '*.pyc') prints matches below its start, not the start itself.
    """
    out: list[str] = []
    for toks in pipe:
        if os.path.basename(toks[0]) == "find":
            starts, expr = _find_split(toks)
            f = _find_expr(expr, None, "/", list)
            for s in starts or ["."]:
                path = resolve(s, cwd, home)[0]
                if not _narrows(f, path):
                    out.append(s)
                # find ~ -name .claude prints ~/.claude
                out += _find_hits(path, s, f, home)
        else:
            out += [t for t in toks[1:] if not t.startswith("-")]
    return out


def _find_expr(
    expr: list[str],
    cwd: str | None,
    home: str,
    plain: Callable[[list[str]], list[str]],
) -> _Find:
    f = _Find()
    j = 0
    while j < len(expr):
        t = expr[j]
        value = expr[j + 1] if j + 1 < len(expr) else ""
        if t == "-delete":
            f.deletes = True
        elif t in FIND_EXEC:
            args, j = _exec_args(expr, j + 1)
            _find_exec(plain(args), f, cwd, home)
            if f.why:
                return f
        elif t in FIND_VALUE_FILTERS:
            j += 1
            if value in FIND_WIDE:
                f.wide = True
            elif t in ("-name", "-iname"):
                f.narrow = True
                f.names.append(value)
            elif t in ("-path", "-ipath", "-wholename", "-iwholename"):
                f.narrow = True
                f.paths.append(value)
            # -regex/-iregex: a pattern the hook does not evaluate, so it does not narrow
        elif t in FIND_OTHER_FILTERS or t in FIND_SKIP_VALUE:
            f.aged = f.aged or t in FIND_OTHER_FILTERS
            j += 1
        elif t in ("-o", "-or", ",", "-not", "!"):
            f.wide = True
        elif t == "-empty":
            f.narrow = True
        j += 1
    return f


def _find_exec(args: list[str], f: _Find, cwd: str | None, home: str) -> None:
    """-exec CMD: a shell may delete anything; rm deletes, and its own targets are judged too."""
    head = os.path.basename(args[0]) if args else ""
    f.deletes = f.deletes or head in EXEC_SHELLS or head == "rm"
    if head != "rm":
        return
    for a in args[1:]:
        why = "" if a.startswith("-") or a == "{}" else target_reason(a, cwd, home)
        if why:
            f.why = why
            return


def _exec_args(expr: list[str], j: int) -> tuple[list[str], int]:
    """The command after -exec up to `;` or `+`, and the index of that terminator."""
    args: list[str] = []
    while j < len(expr) and expr[j] not in (";", "+"):
        args.append(expr[j])
        j += 1
    return args, j
