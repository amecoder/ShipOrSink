#!/usr/bin/env python3
"""danger.py — four kinds of dangerous shell command, judged on tokens (stdlib only).

Called by hooklib.py analyze-guard (the standard guard, in repos where sos:setup ran) and by the sos
plugin hook danger_guard.py (every repo). It only reads the command; nothing here runs it.

  remote_exec         run code fetched from the network: curl|sh, bash <(curl), sh -c "$(curl)",
                      or download a file and run it in the same command
  protected_branch    delete main/master/dev/develop/staging/production, or a branch whose name the
                      command hides (variable, glob, substitution, xargs, --prune, --mirror)
  protected_rm        recursive delete of a system folder, the home folder, a credential folder or a
                      Claude config folder (the folders themselves; most things below them stay open)
  self_approve_label  attach the ai-ready label, which only a person may attach

analyze(command, cwd, home) returns [(kind, reason)]. decide(found, permission_mode) turns that into
"deny", "ask" (remote exec while a person watches: default or plan mode) or "".

Limits, accepted: names built at run time (`${EMPTY}:main`, `$'\\072main'`), aliases saved in
~/.gitconfig, deletes done inside another program (`perl -e 'system(...)'`), `git update-ref -d`.
Branch protection on the server is the real guarantee for branches.
"""

from __future__ import annotations

import os
import posixpath
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from danger_paths import (  # noqa: E402
    braces,
    cd_target,
    find_reason,
    rm_flags,
    rm_reason,
    target_reason,
)
from hooklib import (  # noqa: E402
    HEREDOC_RE,
    basename_cmd,
    split_segments,
    strip_prefixes,
    strip_redirections,
    substitutions,
    tokens_of,
)

REMOTE = "remote_exec"
BRANCH = "protected_branch"
RM = "protected_rm"
LABEL = "self_approve_label"

SHELLS = frozenset("sh bash zsh dash ksh fish".split())
SOURCE = frozenset({"source", "."})
LANG_RE = re.compile(r"^(python[0-9.]*|node|nodejs|perl|ruby|deno|bun|php)$")
FETCHERS = frozenset({"curl", "wget"})
URL_RE = re.compile(r"^(https?|ftp)://", re.IGNORECASE)

PROTECTED_BRANCHES = frozenset("main master dev develop staging production".split())
GUARDED_LABELS = frozenset({"ai-ready"})
GUARDED_LABEL_RE = re.compile(r"(?<![\w-])ai-ready(?![\w-])", re.IGNORECASE)

GIT_ARG_OPTS = frozenset(
    "-C -c --git-dir --work-tree --namespace --exec-path --config-env --attr-source --super-prefix".split()
)
PUSH_ARG_OPTS = frozenset("-o --push-option --repo --receive-pack --exec".split())
XARGS_ARG_OPTS = frozenset(
    (
        "-I -n -P -L -d -E -s -a --max-args --max-procs --delimiter --arg-file --max-lines"
        " --max-chars --replace --eof"
    ).split()
)
# options a stripped wrapper leaves in front of the command (sudo -u root, nice -n 5)
LEFTOVER_ARG_OPTS = frozenset("-u -g -C -D -h -p -r -t -U -T -n".split())
GH_FIELD_FLAGS = frozenset("-f -F --field --raw-field --input".split())
ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
VAR_RE = re.compile(r"^\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))$")
HIDDEN_RE = re.compile(r"[$`*?\[%\\]")
SUB_RE = re.compile(r"\$__SOS(\d+)__")
MAX_DEPTH = 4

WHY_REMOTE = "runs code fetched from the network (curl/wget into a shell or interpreter) — save the file, read it, then run it"
WHY_BRANCH = "deleting the protected branch %s — a person deletes it"
WHY_HIDDEN = "cannot tell which branch '%s' names (variable, glob or substitution) — write the branch name out"
WHY_LABEL = "attaching the ai-ready label approves work for an autonomous run — only a person attaches it"


class _Unsure(Exception):
    """The comment/heredoc scan is not sure what runs: read the whole command instead."""


class _Ctx:
    def __init__(
        self, cwd: str | None, home: str, depth: int, found: list[tuple[str, str]]
    ):
        self.cwd = cwd or None
        self.home = home
        self.depth = depth
        self.found = found
        self.git_vars: dict[str, str] = {}
        self.fetched = False
        self.fetched_files: set[str] = set()
        self.all_tokens: list[str] = []
        self.subs: list[
            tuple[str, str]
        ] = []  # bodies lifted out by _lift, by placeholder number

    def add(self, kind: str, reason: str) -> None:
        item = (kind, reason.replace("\n", " "))
        if item not in self.found:
            self.found.append(item)

    def child(self) -> _Ctx:
        sub = _Ctx(self.cwd, self.home, self.depth + 1, self.found)
        sub.git_vars = dict(self.git_vars)
        return sub


# ─── reading the command ──────────────────────────────────────────────────


def _shell_text(command: str) -> str:
    """The command as the shell runs it: comments dropped, line joins joined, $'..' read as '..'.

    A heredoc body fed to a shell stays as commands. Any other body is data, but an unquoted one still
    runs its $( ) — those bodies stay. When the scan is unsure, the whole command is read instead.
    """
    text = command.replace("\r", "")
    try:
        return _scan(text)
    except _Unsure:
        return text.replace("\\\n", "")


def _scan(text: str) -> str:
    out: list[str] = []
    extra: list[str] = []
    pending: list[tuple[bool, str, bool]] = []
    quote = ""
    line_start = 0
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if quote == "'":
            quote = "" if c == "'" else quote
        elif c == "\\" and i + 1 < n:
            if text[i + 1] != "\n":
                out.append(text[i : i + 2])
            i += 2
            continue
        elif quote == '"':
            quote = "" if c == '"' else quote
        elif c in ("'", '"'):
            quote = c
        elif c == "$" and text.startswith("'", i + 1):
            i += 1  # $'..' — read the quoted text as plain '..'
            continue
        elif c == "#" and (i == 0 or text[i - 1] in " \t\n;|&()<>"):
            j = text.find("\n", i)
            i = n if j == -1 else j
            continue
        elif text.startswith("<<<", i):
            out.append("<<<")
            i += 3
            continue
        elif text.startswith("<<", i):
            i = _heredoc_op(text, i, out, pending)
            continue
        elif c == "\n" and pending:
            out.append(c)
            line = "".join(out[line_start:])
            i = _heredoc_bodies(text, i + 1, pending, line, extra)
            pending = []
            line_start = len(out)
            continue
        out.append(c)
        i += 1
    if quote or pending:
        raise _Unsure
    return "".join(out) + "".join("\n" + e for e in extra)


def _heredoc_op(
    text: str, i: int, out: list[str], pending: list[tuple[bool, str, bool]]
) -> int:
    m = HEREDOC_RE.match(text, i)
    if not m:
        raise _Unsure
    word = m.group(2) if m.group(2) is not None else m.group(3)
    quoted = word is not None or bool(m.group(4))
    word = word if word is not None else m.group(5)
    if not word:
        raise _Unsure  # <<'' ends at the first empty line
    pending.append((m.group(1) == "-", word, quoted))
    out.append(m.group(0))
    return m.end()


def _heredoc_bodies(
    text: str,
    i: int,
    pending: list[tuple[bool, str, bool]],
    line: str,
    extra: list[str],
) -> int:
    lines = text[i:].split("\n")
    used = 0
    runs = _feeds_shell(line)
    for strip_tabs, word, quoted in pending:
        body: list[str] = []
        while True:
            if used >= len(lines):
                raise _Unsure  # never closed
            ln = lines[used]
            used += 1
            if (ln.lstrip("\t") if strip_tabs else ln) == word:
                break
            body.append(ln)
        joined = "\n".join(body)
        if runs:
            extra.append(joined)
        elif not quoted:
            extra.extend(substitutions(joined))
    consumed = sum(len(ln) + 1 for ln in lines[:used])
    return i + consumed


def _feeds_shell(line: str) -> bool:
    for _, seg in split_segments(line.replace("\n", " ")):
        if "<<" in seg.replace("<<<", ""):
            toks = _plain(tokens_of(seg.split("<<", 1)[0]))
            return bool(toks) and (basename_cmd(toks[0]) in SHELLS | SOURCE)
    return False


def _plain(raw: list[str]) -> list[str]:
    """Strip reserved words, wrappers (sudo -E, env X=1, nice -n 5 …) and redirections."""
    if not raw or raw == ["__UNPARSEABLE__"]:
        return []
    toks = strip_prefixes(raw)
    while toks and toks[0].startswith("-") and toks[0] != "-":
        opt = toks[0]
        toks = toks[2:] if opt in LEFTOVER_ARG_OPTS else toks[1:]
        toks = strip_prefixes(toks)
    return strip_redirections(toks)


def _command(raw: list[str], ctx: _Ctx) -> list[str]:
    """The command tokens of one segment. NAME=git alone is remembered so `$NAME push` reads as git."""
    if raw and raw != ["__UNPARSEABLE__"] and all(ASSIGN_RE.match(t) for t in raw):
        for t in raw:
            name, value = t.split("=", 1)
            if basename_cmd(value) == "git":
                ctx.git_vars[name] = value
        return []
    toks = _plain(raw)
    if toks:
        m = VAR_RE.match(toks[0])
        if m and (m.group(1) or m.group(2)) in ctx.git_vars:
            toks = ["git"] + toks[1:]
    return toks


def _lift(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Take $( ), backticks and <( ) >( ) out of the text before it is split on | ; &&.

    Each becomes a placeholder `$__SOS<n>__` (a `$` word, so a branch name made of it counts as
    hidden) and its body is kept with its kind: "$" for command substitution, "<" for process
    substitution. Single-quoted text is left alone: the shell does not run it there.
    """
    out: list[str] = []
    subs: list[tuple[str, str]] = []
    quote = ""
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if quote == "'":
            quote = "" if c == "'" else quote
            out.append(c)
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            out.append(text[i : i + 2])
            i += 2
            continue
        kind, start = _sub_start(text, i, quote)
        if kind:
            end = _sub_end(text, start, kind)
            subs.append(("<" if kind == "<" else "$", text[start:end]))
            out.append("$__SOS%d__" % (len(subs) - 1))
            i = end + 1
            continue
        if quote == '"':
            quote = "" if c == '"' else quote
        elif c in ("'", '"'):
            quote = c
        out.append(c)
        i += 1
    return "".join(out), subs


def _sub_start(text: str, i: int, quote: str) -> tuple[str, int]:
    if text.startswith("$(", i) and not text.startswith("$((", i):
        return "$", i + 2
    if text[i] == "`":
        return "`", i + 1
    if (
        not quote
        and text[i] in "<>"
        and text.startswith("(", i + 1)
        and (i == 0 or text[i - 1] not in "<>")
    ):
        return "<", i + 2
    return "", i


def _sub_end(text: str, start: int, kind: str) -> int:
    """Index of the closing ) or `, or len(text) when it never closes."""
    n = len(text)
    if kind == "`":
        j = start
        while j < n and text[j] != "`":
            j += 2 if text[j] == "\\" else 1
        return min(j, n)
    level, quote, j = 1, "", start
    while j < n:
        c = text[j]
        if quote:
            quote = "" if c == quote else quote
        elif c == "\\":
            j += 1
        elif c in ("'", '"'):
            quote = c
        elif c == "(":
            level += 1
        elif c == ")":
            level -= 1
            if not level:
                return j
        j += 1
    return n


def _placeholders(text: str, ctx: _Ctx, kind: str) -> list[str]:
    return [
        ctx.subs[int(m)][1]
        for m in SUB_RE.findall(text)
        if int(m) < len(ctx.subs) and ctx.subs[int(m)][0] == kind
    ]


# ─── walking the command ──────────────────────────────────────────────────


def analyze(command: str, cwd: str = "", home: str = "") -> list[tuple[str, str]]:
    home = (home or os.environ.get("HOME") or os.path.expanduser("~")).rstrip(
        "/"
    ) or "/"
    found: list[tuple[str, str]] = []
    _walk(command, _Ctx(cwd, home, 0, found))
    return found


def decide(found: list[tuple[str, str]], permission_mode: str) -> tuple[str, str]:
    """('deny'|'ask'|'', reason). Remote exec asks only while a person watches (default or plan)."""
    for kind, reason in found:
        if kind != REMOTE:
            return "deny", reason
    if found:
        mode = permission_mode or "default"
        return ("ask" if mode in ("default", "plan") else "deny"), found[0][1]
    return "", ""


def _walk(text: str, ctx: _Ctx) -> None:
    masked, ctx.subs = _lift(_shell_text(text))
    for _, body in ctx.subs:
        _walk_child(body, ctx)
    piped_fetch = False
    for op, seg in split_segments(masked.replace("\n", " ; ")):
        toks = _command(tokens_of(seg), ctx)
        piped = piped_fetch if op == "|" else False
        if not toks:
            piped_fetch = piped
            continue
        head = basename_cmd(toks[0])
        ctx.all_tokens.extend(toks)
        _check_remote(head, toks, seg, ctx, piped)
        if head in FETCHERS:
            ctx.fetched = True
            ctx.fetched_files |= _fetch_outputs(head, toks)
        piped_fetch = piped or head in FETCHERS
        _dispatch(head, toks, ctx)


def _walk_child(text: str, ctx: _Ctx) -> None:
    if ctx.depth < MAX_DEPTH and text.strip():
        _walk(text, ctx.child())


def _dispatch(head: str, toks: list[str], ctx: _Ctx) -> None:
    if head in ("cd", "pushd"):
        ctx.cwd = cd_target(toks, ctx.cwd, ctx.home)
    elif head == "git":
        _git(toks, ctx, False)
    elif head == "gh":
        _gh(toks, ctx)
    elif head in ("rm", "find"):
        why = (rm_reason if head == "rm" else find_reason)(toks, ctx.cwd, ctx.home)
        if why:
            ctx.add(RM, why)
    elif head == "xargs":
        _xargs(toks, ctx)
    elif head == "eval":
        _walk_child(" ".join(toks[1:]), ctx)
    elif head in SHELLS:
        code = _code_arg(head, toks)
        if code:
            _walk_child(code, ctx)


# ─── remote exec ──────────────────────────────────────────────────────────


def _check_remote(head: str, toks: list[str], seg: str, ctx: _Ctx, piped: bool) -> None:
    runs_code = head in SHELLS or head in SOURCE or bool(LANG_RE.match(head))
    if piped and (head in SHELLS or head == "xargs"):
        ctx.add(REMOTE, WHY_REMOTE)
    elif piped and LANG_RE.match(head) and _reads_stdin(toks):
        ctx.add(REMOTE, WHY_REMOTE)
    if runs_code and any(_fetches(b) for b in _placeholders(seg, ctx, "<")):
        ctx.add(REMOTE, WHY_REMOTE)  # bash <(curl …)
    if any(_fetches(b) for b in _placeholders(toks[0], ctx, "$")):
        ctx.add(REMOTE, WHY_REMOTE)  # $(curl …) run as the command itself
    code = (
        " ".join(toks[1:])
        if head == "eval"
        else (_code_arg(head, toks) if runs_code else None)
    )
    if code and any(_fetches(b) for b in _placeholders(code, ctx, "$")):
        ctx.add(REMOTE, WHY_REMOTE)  # sh -c "$(curl …)" · eval "$(curl …)"
    if ctx.fetched and _runs_fetched(head, toks, ctx):
        ctx.add(REMOTE, WHY_REMOTE)  # curl -O …/i.sh && bash i.sh


def _fetches(body: str) -> bool:
    for _, seg in split_segments(body):
        toks = _plain(tokens_of(seg))
        if toks and basename_cmd(toks[0]) in FETCHERS:
            return True
    return False


def _reads_stdin(toks: list[str]) -> bool:
    """An interpreter with no script argument (or `-`) runs what comes in on stdin."""
    for t in toks[1:]:
        if t == "-":
            return True
        if t in ("-c", "-e", "-m", "-E", "--eval"):
            return False
        if not t.startswith("-"):
            return False
    return True


def _code_arg(head: str, toks: list[str]) -> str | None:
    """The code string of `bash -c CODE`, `python3 -c CODE`, `node -e CODE`."""
    letter = "c" if head in SHELLS or head.startswith("python") else "e"
    k = 1
    while k < len(toks):
        t = toks[k]
        if t in ("-o", "+o", "-O", "+O"):
            k += 2
            continue
        if t == "--eval" and letter == "e":
            return toks[k + 1] if k + 1 < len(toks) else None
        if re.match(r"^-[A-Za-z]+$", t):
            if letter in t[1:]:
                return toks[k + 1] if k + 1 < len(toks) else None
            k += 1
            continue
        return None
    return None


def _runs_fetched(head: str, toks: list[str], ctx: _Ctx) -> bool:
    """After a download in the same command: a shell runs a script file, or the downloaded file runs."""
    args = [t for t in toks[1:] if not t.startswith("-")]
    if head in SHELLS or head in SOURCE:
        return bool(args) and _code_arg(head, toks) is None
    if LANG_RE.match(head):
        return any(posixpath.basename(a) in ctx.fetched_files for a in args)
    return "/" in toks[0] and posixpath.basename(toks[0]) in ctx.fetched_files


def _fetch_outputs(head: str, toks: list[str]) -> set[str]:
    """File names a curl/wget call writes: -o NAME, -O (the URL's name), wget's default name."""
    url_names = {
        posixpath.basename(re.split(r"[?#]", t)[0]) for t in toks[1:] if URL_RE.match(t)
    }
    names = (
        _curl_outputs(toks, url_names)
        if head == "curl"
        else _wget_outputs(toks, url_names)
    )
    return {posixpath.basename(x) for x in names if x and x != "-"}


def _curl_outputs(toks: list[str], url_names: set[str]) -> set[str]:
    names: set[str] = set()
    for k, t in enumerate(toks[1:], 1):
        nxt = toks[k + 1] if k + 1 < len(toks) else ""
        short = re.match(r"^-([A-Za-z]+)$", t)
        if t.startswith("--output="):
            names.add(t.split("=", 1)[1])
        elif t == "--output" or (short and short.group(1).endswith("o")):
            names.add(nxt)  # -o NAME, -fsSLo NAME
        elif t in ("--remote-name", "--remote-name-all") or (
            short and "O" in short.group(1)
        ):
            names |= url_names
    return names


def _wget_outputs(toks: list[str], url_names: set[str]) -> set[str]:
    doc: str | None = None
    for k, t in enumerate(toks[1:], 1):
        nxt = toks[k + 1] if k + 1 < len(toks) else ""
        short = re.match(r"^-([A-Za-z]*O)(.*)$", t)
        if t.startswith("--output-document="):
            doc = t.split("=", 1)[1]
        elif t == "--output-document":
            doc = nxt
        elif short:
            doc = short.group(2) or nxt  # -O NAME, -qO-, -ONAME
    if doc is None:
        return url_names
    return set() if doc == "-" else {doc}


# ─── protected branches ───────────────────────────────────────────────────


def _branch_reason(name: str) -> str:
    n = name.lstrip("+").lstrip(":")
    for prefix in ("refs/heads/", "heads/"):
        if n.startswith(prefix):
            n = n[len(prefix) :]
    n = n.rstrip("/")
    if not n:
        return ""
    hidden = HIDDEN_RE.search(n)
    if hidden:
        return "" if "/" in n[: hidden.start()] else WHY_HIDDEN % name
    return WHY_BRANCH % n.lower() if n.lower() in PROTECTED_BRANCHES else ""


def _branch_hit(name: str, ctx: _Ctx) -> bool:
    for n in braces(name):
        why = _branch_reason(n)
        if why:
            ctx.add(BRANCH, why)
            return True
    return False


def _git(toks: list[str], ctx: _Ctx, from_xargs: bool) -> None:
    aliases: dict[str, list[str]] = {}
    k = 1
    while k < len(toks) and toks[k].startswith("-"):
        if toks[k] in GIT_ARG_OPTS and k + 1 < len(toks):
            if toks[k] == "-c":
                _note_alias(toks[k + 1], aliases)
            k += 2
            continue
        k += 1
    if k >= len(toks):
        return
    sub, rest = toks[k], toks[k + 1 :]
    if sub in aliases:
        sub, rest = "push", aliases[sub] + rest
    if sub == "branch":
        _git_branch(rest, ctx, from_xargs)
    elif sub in ("push", "send-pack"):
        _git_push(rest, ctx, from_xargs)


def _note_alias(value: str, aliases: dict[str, list[str]]) -> None:
    m = re.match(r"^alias\.([^=]+)=(.*)$", value, re.DOTALL)
    words = m.group(2).split() if m else []
    if words and words[0] in ("push", "send-pack"):
        aliases[m.group(1)] = words[1:]  # type: ignore[union-attr]


def _git_branch(rest: list[str], ctx: _Ctx, from_xargs: bool) -> None:
    delete = remotes = False
    names: list[str] = []
    for t in rest:
        if t.startswith("--"):
            delete = delete or t.startswith("--d")  # git takes unique prefixes: --del
            remotes = remotes or t.startswith("--rem")
        elif t.startswith("-") and len(t) > 1:
            delete = delete or any(ch in t[1:] for ch in "dD")
            remotes = remotes or "r" in t[1:]
        else:
            names.append(t)
    if not delete:
        return
    if from_xargs:
        ctx.add(
            BRANCH,
            "xargs hands git branch names the hook cannot see — write the branch names out",
        )
        return
    for name in names:
        if _branch_hit(name.split("/", 1)[-1] if remotes else name, ctx):
            return


def _git_push(rest: list[str], ctx: _Ctx, from_xargs: bool) -> None:
    if from_xargs:
        ctx.add(
            BRANCH, "xargs hands git push refspecs the hook cannot see — write them out"
        )
        return
    delete = False
    args: list[str] = []
    k = 0
    while k < len(rest):
        t = rest[k]
        if t in PUSH_ARG_OPTS:
            k += 2
            continue
        if t.startswith("--"):
            delete = delete or t.startswith("--de")
            if t.startswith(("--pru", "--mi")):
                ctx.add(
                    BRANCH,
                    "git push %s deletes branches the command does not name — delete by name"
                    % t,
                )
                return
        elif t.startswith("-") and len(t) > 1:
            delete = delete or "d" in t[1:]
        else:
            args.append(t)
        k += 1
    for n, spec in enumerate(args):
        bare = spec.lstrip("+")
        if bare.startswith(":"):
            name = bare[1:]
        elif delete and n > 0:
            name = (
                spec  # the first argument is the remote, which may be named production
            )
        else:
            continue
        if _branch_hit(name, ctx):
            return


def _xargs(toks: list[str], ctx: _Ctx) -> None:
    k = 1
    while k < len(toks) and toks[k].startswith("-"):
        k += 2 if toks[k] in XARGS_ARG_OPTS else 1
    inner = _plain(toks[k:])
    if not inner:
        return
    head = basename_cmd(inner[0])
    if head == "git":
        _git(inner, ctx, True)
    elif head == "rm" and rm_flags(inner)[0]:
        # the targets arrive on stdin: any protected path written in the command counts
        for t in ctx.all_tokens:
            why = target_reason(t, None, ctx.home, use_cwd=False)
            if why:
                ctx.add(RM, why)
                return


# ─── gh: branch refs and labels ───────────────────────────────────────────


def _gh(toks: list[str], ctx: _Ctx) -> None:
    k = 1
    while k < len(toks) and toks[k].startswith("-"):
        k += 2 if toks[k] in ("-R", "--repo") else 1
    if k >= len(toks):
        return
    sub, rest = toks[k], toks[k + 1 :]
    if sub == "api":
        _gh_api(rest, ctx)
    elif sub in ("issue", "pr") and rest:
        _gh_labels(rest, ctx)


def _gh_labels(rest: list[str], ctx: _Ctx) -> None:
    if rest[0] in ("create", "new"):
        keys: tuple[str, ...] = ("--label", "-l")
    elif rest[0] == "edit":
        keys = ("--add-label",)
    else:
        return
    for j, t in enumerate(rest[1:], 1):
        value = rest[j + 1] if t in keys and j + 1 < len(rest) else None
        for key in keys:
            if t.startswith(key + "="):
                value = t.split("=", 1)[1]
        if value and any(x.strip().lower() in GUARDED_LABELS for x in value.split(",")):
            ctx.add(LABEL, WHY_LABEL)
            return


def _gh_api(rest: list[str], ctx: _Ctx) -> None:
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
        elif t in GH_FIELD_FLAGS or t.startswith(("--field=", "--raw-field=")):
            fields = True
        elif not t.startswith("-"):
            paths.append(t)
        k += 1
    method = (method or ("POST" if fields else "GET")).upper()
    if method == "DELETE" and _gh_ref_delete(paths, ctx):
        return
    if (
        method != "GET"
        and any("labels" in p for p in paths)
        and any(GUARDED_LABEL_RE.search(t) for t in rest)
    ):
        ctx.add(LABEL, WHY_LABEL)


def _gh_ref_delete(paths: list[str], ctx: _Ctx) -> bool:
    for p in paths:
        if "refs/heads%2f" in p.lower():
            ctx.add(BRANCH, WHY_HIDDEN % p)  # an encoded path: the name cannot be read
            return True
        if "refs/heads/" in p and _branch_hit(
            p.split("refs/heads/", 1)[1].split("?", 1)[0], ctx
        ):
            return True
    return False


if __name__ == "__main__":  # debugging aid: python3 danger.py '<command>' [cwd]
    for kind, reason in analyze(
        sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.getcwd()
    ):
        print("%s: %s" % (kind, reason))
