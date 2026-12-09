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
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from danger_read import (  # noqa: E402
    SHELLS,
    SOURCE,
    lift,
    plain,
    shell_text,
    split_shell,
)
from danger_paths import (  # noqa: E402
    braces,
    cd_target,
    find_reason,
    pipe_paths,
    rm_flags,
    rm_reason,
    target_reason,
)
from hooklib import (  # noqa: E402
    basename_cmd,
    input_files_text,
    tokens_of,
)

REMOTE = "remote_exec"
BRANCH = "protected_branch"
RM = "protected_rm"
LABEL = "self_approve_label"
TOO_DEEP = "too_deep"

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
GH_FIELD_FLAGS = frozenset("-f -F --field --raw-field --input".split())
GH_FIELD_PREFIXES = ("--field=", "--raw-field=", "--input=", "-f", "-F")
# gh api paths that change an issue's labels: the labels endpoint, or PATCH of the issue/PR itself
LABEL_PATH_RE = re.compile(r"(^|/)(labels(/|$|\?)|(issues|pulls)/\d+/?($|\?))")
# interpreter options that take a value before the script (bash -o x, python3 -W x, node -r x)
SCRIPT_ARG_OPTS = frozenset("-o +o -O +O -W -X -r --require -I -M".split())
ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
VAR_RE = re.compile(r"^\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))$")
HIDDEN_RE = re.compile(r"[$`*?\[%\\]")
SUB_RE = re.compile(r"\$__SOS(\d+)__")
MAX_DEPTH = 8

WHY_REMOTE = "runs code fetched from the network (curl/wget into a shell or interpreter) — save the file, read it, then run it"
WHY_BRANCH = "deleting the protected branch %s — a person deletes it"
WHY_HIDDEN = "cannot tell which branch '%s' names (variable, glob or substitution) — write the branch name out"
WHY_LABEL = "attaching the ai-ready label approves work for an autonomous run — only a person attaches it"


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
        self.pipe: list[list[str]] = []  # commands earlier in the current pipeline
        # redirections of the current segment
        self.redirs: list[tuple[str, str]] = []
        self.subs: list[
            tuple[str, str]
        ] = []  # bodies lifted out by lift, by placeholder number

    def add(self, kind: str, reason: str) -> None:
        item = (kind, reason.replace("\n", " "))
        if item not in self.found:
            self.found.append(item)

    def child(self) -> _Ctx:
        sub = _Ctx(self.cwd, self.home, self.depth + 1, self.found)
        sub.git_vars = dict(self.git_vars)
        return sub


def _command(raw: list[str], ctx: _Ctx) -> list[str]:
    """The command tokens of one segment. NAME=git alone is remembered so `$NAME push` reads as git."""
    if raw and raw != ["__UNPARSEABLE__"] and all(ASSIGN_RE.match(t) for t in raw):
        for t in raw:
            name, value = t.split("=", 1)
            if basename_cmd(value) == "git":
                ctx.git_vars[name] = value
        return []
    toks = plain(raw)
    if toks:
        m = VAR_RE.match(toks[0])
        if m and (m.group(1) or m.group(2)) in ctx.git_vars:
            toks = ["git"] + toks[1:]
    return toks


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
    masked, ctx.subs = lift(shell_text(text))
    for _, body in ctx.subs:
        _walk_child(body, ctx)
    piped_fetch = False
    groups: list[
        str | None
    ] = []  # cwd saved at each ( — a cd inside a subshell stays there
    for op, seg in split_shell(masked):
        opens, closes = _parens(seg)
        groups.extend([ctx.cwd] * opens)
        raw = tokens_of(seg)
        if raw == ["__UNPARSEABLE__"]:
            # the shell may read it differently: judge it again with quotes ignored
            _walk_child(seg.replace('"', " ").replace("'", " "), ctx)
            raw = []
        toks = _command(raw, ctx)
        piped = piped_fetch if op == "|" else False
        piped_fetch = piped
        if op != "|":
            ctx.pipe = []
        if toks:
            head = basename_cmd(toks[0])
            ctx.all_tokens.extend(raw)
            redirs = ctx.redirs = _redirects(raw)
            _check_remote(head, toks, seg, ctx, piped, redirs)
            _note_fetch(head, toks, redirs, ctx, piped)
            piped_fetch = piped or head in FETCHERS
            _dispatch(head, toks, ctx)
            ctx.pipe.append(toks)
        for _ in range(min(closes, len(groups))):
            ctx.cwd = groups.pop()


def _parens(seg: str) -> tuple[int, int]:
    """(subshell parens opened at the start, parens closed beyond those opened later) outside quotes.
    `( cd x ) >/dev/null` opens one and closes one; `f() {` opens and closes none."""
    leading = len(seg) - len(seg.lstrip("( "))
    leading = seg[:leading].count("(")
    opens = closes = 0
    quote = ""
    chars = iter(seg)
    for c in chars:
        if c == "\\" and quote != "'":
            next(chars, "")  # \( and \" are plain characters
        elif quote:
            quote = "" if c == quote else quote
        elif c in ("'", '"'):
            quote = c
        elif c == "(":
            opens += 1
        elif c == ")":
            closes += 1
    return leading, max(0, closes - (opens - leading))


def _redirects(raw: list[str]) -> list[tuple[str, str]]:
    """(operator, target) of each redirection: '>' writes a file, '<' reads one, '<<<' feeds a word."""
    out: list[tuple[str, str]] = []
    for k, t in enumerate(raw):
        nxt = raw[k + 1] if k + 1 < len(raw) else ""
        m = re.match(r"^\d*(<<<|>>|>\||&>>|&>|>|<)(.*)$", t)
        if not m or m.group(2).startswith(("&", "(")):
            continue
        kind = "<<<" if m.group(1) == "<<<" else ("<" if m.group(1) == "<" else ">")
        out.append((kind, m.group(2) or nxt))
    return out


def _note_fetch(
    head: str, toks: list[str], redirs: list[tuple[str, str]], ctx: _Ctx, piped: bool
) -> None:
    """Remember the files a download writes: -o/-O, `> file`, or `| tee file` after it."""
    written = {posixpath.basename(t) for kind, t in redirs if kind == ">" and t}
    if head in FETCHERS:
        ctx.fetched = True
        ctx.fetched_files |= _fetch_outputs(head, toks) | written
    elif piped:
        ctx.fetched_files |= written
        if head == "tee":
            ctx.fetched_files |= {
                posixpath.basename(t) for t in toks[1:] if not t.startswith("-")
            }


def _walk_child(text: str, ctx: _Ctx) -> None:
    if not text.strip():
        return
    if ctx.depth >= MAX_DEPTH:  # fail closed: what cannot be read is not let through
        ctx.add(
            TOO_DEEP,
            "nested more than %d levels deep, so it cannot be checked — write it flatter"
            % MAX_DEPTH,
        )
        return
    _walk(text, ctx.child())


def _dispatch(head: str, toks: list[str], ctx: _Ctx) -> None:
    if head in ("cd", "pushd"):
        ctx.cwd = cd_target(toks, ctx.cwd, ctx.home)
    elif head == "git":
        _git(toks, ctx, False)
    elif head == "gh":
        _gh(toks, ctx)
    elif head in ("rm", "find"):
        if head == "rm":
            why = rm_reason(toks, ctx.cwd, ctx.home)
        else:
            why = find_reason(toks, ctx.cwd, ctx.home, plain)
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


def _check_remote(
    head: str,
    toks: list[str],
    seg: str,
    ctx: _Ctx,
    piped: bool,
    redirs: list[tuple[str, str]],
) -> None:
    runs_code = head in SHELLS or head in SOURCE or bool(LANG_RE.match(head))
    hits = [
        piped and (head in SHELLS or head == "xargs"),  # curl … | sh
        piped and bool(LANG_RE.match(head)) and _reads_stdin(toks),  # curl … | python3
        runs_code and _any_fetch(_placeholders(seg, ctx, "<")),  # bash <(curl …)
        _any_fetch(_placeholders(toks[0], ctx, "$")),  # $(curl …) run as the command
        runs_code
        and _any_fetch(  # bash <<< "$(curl …)"
            [
                b
                for kind, t in redirs
                if kind == "<<<"
                for b in _placeholders(t, ctx, "$")
            ]
        ),
    ]
    code = (
        " ".join(toks[1:])
        if head == "eval"
        else (_code_arg(head, toks) if runs_code else None)
    )
    hits.append(
        bool(code) and _any_fetch(_placeholders(code or "", ctx, "$"))
    )  # sh -c "$(curl …)"
    if ctx.fetched:  # curl -o i.sh … && bash i.sh · bash < i.sh · ./i.sh
        hits.append(_runs_fetched(head, toks, ctx))
        hits.append(
            runs_code and any(_is_fetched(t, ctx) for kind, t in redirs if kind == "<")
        )
    if any(hits):
        ctx.add(REMOTE, WHY_REMOTE)


def _any_fetch(bodies: list[str]) -> bool:
    return any(_fetches(b) for b in bodies)


def _is_fetched(name: str, ctx: _Ctx) -> bool:
    """A file the command downloaded, or a name the hook cannot read ($F, a glob)."""
    return posixpath.basename(name) in ctx.fetched_files or bool(
        re.search(r"[$`*?\[]", name)
    )


def _fetches(body: str) -> bool:
    for _, seg in split_shell(body):
        toks = plain(tokens_of(seg))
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
    if not (
        (head in SHELLS or head in SOURCE) and _code_arg(head, toks) is None
    ) and not LANG_RE.match(head):
        return "/" in toks[0] and _is_fetched(toks[0], ctx)
    script = _script_arg(toks)
    return script is not None and _is_fetched(script, ctx)


def _script_arg(toks: list[str]) -> str | None:
    """The script a shell or interpreter runs: its first argument after options and their values
    (bash -o errexit i.sh, python3 -W ignore i.py). None when it runs a module (-m)."""
    k = 1
    while (
        k < len(toks) and toks[k].startswith(("-", "+")) and toks[k] not in ("-", "--")
    ):
        if toks[k] == "-m":
            return None
        k += 2 if toks[k] in SCRIPT_ARG_OPTS else 1
    if k < len(toks) and toks[k] == "--":
        k += 1
    return toks[k] if k < len(toks) else None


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
        glued = re.match(r"^-([A-Za-np-z]*)o(.+)$", t)  # -oNAME, -sLoNAME
        if t.startswith("--output="):
            names.add(t.split("=", 1)[1])
        elif glued:
            names.add(glued.group(2))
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
    try:
        names = braces(name)
    except ValueError:
        ctx.add(BRANCH, WHY_HIDDEN % name[:80])
        return True
    for n in names:
        why = _branch_reason(n)
        if why:
            ctx.add(BRANCH, why)
            return True
    return False


def _git(toks: list[str], ctx: _Ctx, from_xargs: bool) -> None:
    aliases: dict[str, tuple[str, list[str]]] = {}
    k = 1
    while k < len(toks) and toks[k].startswith("-"):
        t = toks[k]
        if t in GIT_ARG_OPTS and k + 1 < len(toks):
            if t == "-c":
                _note_alias(toks[k + 1], aliases)
            k += 2
            continue
        if t.startswith("-c") and not t.startswith("--"):
            _note_alias(t[2:], aliases)  # -calias.p=push
        k += 1
    if k >= len(toks):
        return
    sub, rest = toks[k], toks[k + 1 :]
    if sub.lower() in aliases:
        kind, words = aliases[sub.lower()]
        if kind == "!":  # a shell alias runs its text as a command line
            _walk_child(" ".join(words + rest), ctx)
            return
        sub, rest = kind, words + rest
    if sub == "branch":
        _git_branch(rest, ctx, from_xargs)
    elif sub in ("push", "send-pack"):
        _git_push(rest, ctx, from_xargs)


def _note_alias(value: str, aliases: dict[str, tuple[str, list[str]]]) -> None:
    """Aliases set on the command line with -c: to push, to branch, or to a shell command (!)."""
    m = re.match(r"^alias\.([^=]+)=(.*)$", value, re.DOTALL | re.IGNORECASE)
    if not m:
        return
    body = m.group(2).strip()
    words = body.split()
    if body.startswith("!"):
        aliases[m.group(1).lower()] = ("!", [body[1:]])
    elif words and words[0] in ("push", "send-pack", "branch"):
        aliases[m.group(1).lower()] = (
            words[0],
            words[1:],
        )  # git config keys ignore case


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
    delete = named_repo = False
    args: list[str] = []
    k = 0
    while k < len(rest):
        t = rest[k]
        if t in PUSH_ARG_OPTS:
            named_repo = named_repo or t == "--repo"
            k += 2
            continue
        if t.startswith("--"):
            named_repo = named_repo or t.startswith("--repo=")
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
        elif delete and (n > 0 or named_repo):
            name = spec  # without --repo the first argument is the remote (may be named production)
        else:
            continue
        if _branch_hit(name, ctx):
            return


def _xargs(toks: list[str], ctx: _Ctx) -> None:
    k = 1
    while k < len(toks) and toks[k].startswith("-"):
        k += 2 if toks[k] in XARGS_ARG_OPTS else 1
    inner = plain(toks[k:])
    if not inner:
        return
    head = basename_cmd(inner[0])
    if head == "git":
        _git(inner, ctx, True)
    elif head in ("gh", "eval") or head in SHELLS:
        _dispatch(
            head, inner, ctx
        )  # xargs gh issue edit {} --add-label …, xargs sh -c …
    elif head == "rm" and rm_flags(inner)[0]:
        # the targets arrive on stdin from earlier in the pipeline: judge the paths those commands name
        fed = [w for kind, t in ctx.redirs if kind in ("<", "<<<") for w in t.split()]
        own = rm_reason(inner, ctx.cwd, ctx.home)
        if own:
            ctx.add(RM, own)
            return
        for t in pipe_paths(ctx.pipe, ctx.cwd, ctx.home) + fed:
            why = target_reason(t, ctx.cwd, ctx.home)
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
            elif key == "-l" and t.startswith("-l") and len(t) > 2:
                value = t[2:].lstrip("=")  # -lai-ready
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
        elif t in GH_FIELD_FLAGS or t.startswith(GH_FIELD_PREFIXES):
            fields = True  # -f k=v, -fk=v, --field=k=v, --input file
        elif not t.startswith("-"):
            paths.append(t)
        k += 1
    method = (method or ("POST" if fields else "GET")).upper()
    if method == "DELETE":
        _gh_ref_delete(paths, ctx)
        return  # deleting a label from an issue is not attaching it
    if method == "GET" or not any(LABEL_PATH_RE.search(p) for p in paths):
        return
    texts = rest + input_files_text(rest, ctx.cwd or os.getcwd())
    if any(t in ("-", "--input=-") for t in rest):
        texts += (
            ctx.all_tokens
        )  # --input - : the body comes from earlier in the pipeline
    if any(GUARDED_LABEL_RE.search(t) for t in texts):
        ctx.add(LABEL, WHY_LABEL)


def _gh_ref_delete(paths: list[str], ctx: _Ctx) -> bool:
    for p in paths:
        decoded = p
        for _ in range(3):  # refs%2Fheads/main, he%61ds, double encoding
            decoded = unquote(decoded)
        if "refs/heads/" not in decoded:
            continue
        name = decoded.split("refs/heads/", 1)[1].split("?", 1)[0]
        if _branch_hit(name, ctx):
            return True
    return False


if __name__ == "__main__":  # debugging aid: python3 danger.py '<command>' [cwd]
    for kind, reason in analyze(
        sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.getcwd()
    ):
        print("%s: %s" % (kind, reason))
