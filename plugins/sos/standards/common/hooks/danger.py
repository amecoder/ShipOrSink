#!/usr/bin/env python3
"""danger.py — five kinds of dangerous shell command, judged on tokens (stdlib only).

Called by hooklib.py analyze-guard (the standard guard, in repos where sos:setup ran) and by the sos
plugin hook danger_guard.py (every repo). It reads the command and runs none of it. The one thing
it runs itself is `gh pr view` (danger_gh.py), to learn the branch `gh pr merge -d` would delete.

  remote_exec         run code fetched from the network: curl|sh, bash <(curl), sh -c "$(curl)",
                      or download a file and run it in the same command
  protected_branch    delete main/master/dev/develop/staging/production, or a branch whose name the
                      command hides (variable, glob, substitution, xargs, --prune, --mirror); for
                      gh pr merge/close --delete-branch, a head branch it cannot look up
  protected_rm        recursive delete of a system folder, the home folder, a credential folder or a
                      Claude config folder (the folders themselves; most things below them stay open)
  self_approve_label  attach the ai-ready label, which only a person may attach
  disk_wipe           erase or overwrite a disk device, --dry-run or not (danger_disk.py)

analyze(command, cwd, home) returns [(kind, reason)]. decide(found, permission_mode) turns that into
"deny", "ask" (remote exec while a person watches: default or plan mode) or "".

Limits, accepted: names built at run time (`${EMPTY}:main`, `$'\\072main'`), aliases saved in
~/.gitconfig, deletes done inside another program (`perl -e 'system(...)'`), `git update-ref -d`,
commands run on another machine (`ssh host <<EOF … EOF`), a script written to a file and then run
(`printf 'rm -rf ~' > x.sh; sh x.sh`), and a heredoc after arithmetic (`(( n++ )) <<EOF`).
Branch protection on the server is the real guarantee for branches.

What it is for: the commands an agent types by mistake, not an attacker who hides one on purpose.
A string reader cannot see every way a shell can spell the same thing, so new hidden spellings
will keep turning up. A review finding is a must-fix when an agent could plausibly type it
(bash +e -c …, python3 -m pkg.mod, `cat <<EOF |` then `sh`); a spelling made only to hide
(`$(true case x) rm …`, GIT_CONFIG_* juggling) is added when cheap, or listed here as a limit.
The sandbox and server branch protection are the guarantees; this hook is an early warning.
"""

from __future__ import annotations

import os
import posixpath
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from danger_read import (  # noqa: E402
    SHELLS,
    SOURCE,
    code_arg,
    glued_redirect,
    fetch_outputs,
    lift,
    plain,
    reads_stdin,
    shell_reads_stdin,
    run_files,
    shell_text,
    split_shell,
)
from danger_disk import disk_reason  # noqa: E402  # needs the sys.path line above
from danger_gh import (  # noqa: E402
    api_effects,
    delete_head,
    deletes_branch,
    gh_env,
    gh_split,
    labels_attach,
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
    tokens_of,
)

REMOTE = "remote_exec"
BRANCH = "protected_branch"
RM = "protected_rm"
LABEL = "self_approve_label"
DISK = "disk_wipe"
TOO_DEEP = "too_deep"

LANG_RE = re.compile(r"^(python[0-9.]*|node|nodejs|perl|ruby|deno|bun|php)$")
FETCHERS = frozenset({"curl", "wget"})

PROTECTED_BRANCHES = frozenset("main master dev develop staging production".split())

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
ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
VAR_RE = re.compile(r"^\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))$")
HIDDEN_RE = re.compile(r"[$`*?\[%\\]")
SUB_RE = re.compile(r"\$__SOS(\d+)__")
# what may stand before a subshell's ( at the start of a segment: spaces, { ! and reserved words
LEAD_RE = re.compile(
    r"(?:\s+|[({!]|(?:then|do|else|elif|if|while|until|time(?:\s+-p)?)(?=[\s(]))*"
)
MAX_DEPTH = 8

WHY_REMOTE = "runs code fetched from the network (curl/wget into a shell or interpreter) — save the file, read it, then run it"
WHY_BRANCH = "deleting the protected branch %s — a person deletes it"
WHY_HIDDEN = "cannot tell which branch '%s' names (variable, glob or substitution) — write the branch name out"
WHY_ALIAS = "git alias '%s' takes its command from a variable the hook cannot read — write the command out"
WHY_XARGS_PR = "xargs hands gh pr %s --delete-branch a PR the hook cannot look up — write the PR number out"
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
        self.git_env: dict[str, str] = {}  # GIT_CONFIG_* assignments seen so far
        self.fetched = False
        self.fetched_files: set[str] = set()
        self.all_tokens: list[str] = []
        # GH_REPO/GH_HOST exported earlier, or set on the current command
        self.gh_exported = self.gh_seg = False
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
        sub.git_env = dict(self.git_env)
        sub.fetched = self.fetched
        sub.gh_exported = self.gh_exported or self.gh_seg  # GH_REPO=x bash -c '…'
        # shared: a download inside counts outside too
        sub.fetched_files = self.fetched_files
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
        var = (m.group(1) or m.group(2)) if m else ""
        if var in ctx.git_vars:
            toks = ["git"] + toks[1:]
        elif var == "SHELL":  # $SHELL -c CODE runs CODE in the user's shell
            toks = ["sh"] + toks[1:]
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
        raw = _unglue(tokens_of(seg))
        if raw == ["__UNPARSEABLE__"]:
            # the shell may read it differently: judge it again with quotes ignored
            _walk_child(seg.replace('"', " ").replace("'", " "), ctx)
            raw = []
        ctx.gh_seg, exported = gh_env(raw)
        ctx.gh_exported = ctx.gh_exported or exported
        toks = _command(raw, ctx)
        piped = piped_fetch if op == "|" else False
        piped_fetch = piped
        if op != "|":
            ctx.pipe = []
        ctx.all_tokens.extend(raw)
        ctx.redirs = _redirects(raw)
        # GIT_CONFIG_PARAMETERS=… git push, export GIT_CONFIG_KEY_0=…: git reads them like -c
        for name, eq, value in (t.partition("=") for t in raw):
            if name.startswith("GIT_CONFIG") and eq:
                ctx.git_env[name] = value
        while toks:
            piped_fetch = _judge(toks, seg, ctx, piped) or piped_fetch
            # `$(true) rm -rf ~`, `$EMPTY git branch -D main`: a substitution in command
            # position may expand to nothing, so the words after it are judged as a command too
            toks = plain(toks[1:]) if toks[0].startswith("$") else []
        for _ in range(min(closes, len(groups))):
            ctx.cwd = groups.pop()


def _unglue(raw: list[str]) -> list[str]:
    """`sh>/tmp/log`, `sudo bash<<<'…'`, `then bash</tmp/i`: split the redirection off the command
    word — the first word, or any word that names a shell or an interpreter."""
    out: list[str] = []
    first = True
    for t in raw:
        if first and ASSIGN_RE.match(
            t
        ):  # FMT="a<b" bash x.sh: the value is not a redirection
            out.append(t)
            continue
        glued = glued_redirect(t)
        name = basename_cmd(glued[0]) if glued else ""
        runs = name in SHELLS or name in SOURCE or bool(LANG_RE.match(name))
        if glued and (first or runs):
            out += list(glued)
        else:
            out.append(t)
        first = False
    return out


def _judge(toks: list[str], seg: str, ctx: _Ctx, piped: bool) -> bool:
    """Check one command. Returns whether its output carries a download down the pipe."""
    head = basename_cmd(toks[0])
    redirs = ctx.redirs
    _check_remote(head, toks, seg, ctx, piped, redirs)
    _note_fetch(head, toks, redirs, ctx, piped)
    _note_copy(head, toks, redirs, ctx)
    _dispatch(head, toks, ctx)
    # cat <<EOF | xargs rm: what a command reads in also flows down the pipe
    fed = [] if head == "find" else _fed_words(redirs, ctx)
    ctx.pipe.append(toks + fed)
    return piped or head in FETCHERS


def _parens(seg: str) -> tuple[int, int]:
    """(subshell parens opened at the start, parens closed beyond those opened later) outside quotes.
    `( cd x ) >/dev/null` opens one and closes one; `f() {` opens and closes none."""
    # `{ ( cd x )`, `if ( cd x )`, `! ( cd x )` open a subshell too
    lead = LEAD_RE.match(seg)
    leading = lead.group(0).count("(") if lead else 0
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
        ctx.fetched_files |= fetch_outputs(head, toks) | written
    elif piped:
        ctx.fetched_files |= written
        if head == "tee":
            ctx.fetched_files |= {
                posixpath.basename(t) for t in toks[1:] if not t.startswith("-")
            }


def _note_copy(
    head: str, toks: list[str], redirs: list[tuple[str, str]], ctx: _Ctx
) -> None:
    """A downloaded file moved or copied is still downloaded under its new name: mv tmp run.sh,
    cat a > b, tee b < a, dd if=a of=b. Any command that reads one and writes files passes it on."""
    if not ctx.fetched_files:
        return
    args = [t for t in toks[1:] if not t.startswith("-")]
    sources = args + [t for kind, t in redirs if kind == "<"]
    sources += [a[3:] for a in args if a.startswith("if=")]
    dests = [t for kind, t in redirs if kind == ">"] + [
        a[3:] for a in args if a.startswith("of=")
    ]
    if head in ("mv", "cp", "ln", "install") and len(args) >= 2:
        sources, dests = args[:-1], dests + args[-1:]
    elif head == "tee":
        dests += args
    if any(_is_fetched(s, ctx) for s in sources):
        ctx.fetched_files.update(posixpath.basename(d.rstrip("/")) for d in dests if d)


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
    sub = ctx.child()
    _walk(text, sub)
    ctx.fetched = ctx.fetched or sub.fetched  # X=$(curl -o f …); bash f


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
        code = code_arg(head, toks)
        if code:
            _walk_child(code, ctx)
        elif shell_reads_stdin(
            toks
        ):  # bash <<< 'rm -rf ~': the here-string is the script
            for kind, word in ctx.redirs:
                if kind == "<<<":
                    _walk_child(word, ctx)
    elif why := disk_reason(head, toks):
        ctx.add(DISK, why)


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
        piped and bool(LANG_RE.match(head)) and reads_stdin(toks),  # curl … | python3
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
        else (code_arg(head, toks) if runs_code else None)
    )
    hits.append(
        bool(code) and _any_fetch(_placeholders(code or "", ctx, "$"))
    )  # sh -c "$(curl …)"
    if ctx.fetched:  # curl -o i.sh … && bash i.sh · bash < i.sh · ./i.sh
        hits.append(_runs_fetched(head, toks, ctx))
        hits.append(
            runs_code and any(_is_fetched(t, ctx) for kind, t in redirs if kind == "<")
        )
        # curl -o i …; cat i | sh: the downloaded file reaches a shell on stdin
        hits.append(
            (
                shell_reads_stdin(toks)
                if head in SHELLS
                else bool(LANG_RE.match(head)) and reads_stdin(toks)
            )
            and any(
                _is_fetched(t, ctx)
                for cmd in ctx.pipe
                for t in cmd[1:]
                if not t.startswith("-")
            )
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


def _runs_fetched(head: str, toks: list[str], ctx: _Ctx) -> bool:
    """After a download in the same command: a shell or interpreter runs it (as its script, or
    loaded by an option even next to -c: bash --rcfile x.sh -i -c :), or the downloaded file runs."""
    if head not in SHELLS and head not in SOURCE and not LANG_RE.match(head):
        return "/" in toks[0] and _is_fetched(toks[0], ctx)
    return any(_is_fetched(f, ctx) for f in run_files(toks))


# ─── protected branches ───────────────────────────────────────────────────


def _branch_reason(name: str) -> str:
    n = name.lstrip("+").lstrip(":")
    for prefix in ("refs/heads/", "heads/"):
        if n.startswith(prefix):
            n = n[len(prefix) :]
    n = n.strip("/")  # refs/heads//main names main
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
    # -c key=value: aliases, and remote.X.push/mirror for git push
    configs: list[str] = []
    k = 1
    while k < len(toks) and toks[k].startswith("-"):
        t = toks[k]
        if t in GIT_ARG_OPTS and k + 1 < len(toks):
            if t == "-c":
                configs.append(toks[k + 1])
            elif t == "--config-env":
                configs.append(_env_config(toks[k + 1]))
            k += 2
            continue
        if t.startswith("-c") and not t.startswith("--"):
            configs.append(t[2:])  # -calias.p=push
        elif t.startswith("--config-env="):
            configs.append(_env_config(t.split("=", 1)[1]))
        k += 1
    configs = _env_configs(ctx.git_env) + configs
    for value in configs:
        _note_alias(value, aliases)
    if k >= len(toks):
        return
    sub, rest = toks[k], toks[k + 1 :]
    if sub.lower() in aliases:
        kind, words = aliases[sub.lower()]
        if kind == "!":  # a shell alias runs its text as a command line
            _walk_child(" ".join(words + rest), ctx)
            return
        if kind == "?":
            ctx.add(BRANCH, WHY_ALIAS % sub)
            return
        sub, rest = kind, words + rest
    if sub == "branch":
        _git_branch(rest, ctx, from_xargs)
    elif sub in ("push", "send-pack"):
        if not _push_config(configs, ctx):
            _git_push(rest, ctx, from_xargs)


def _env_config(value: str) -> str:
    """--config-env key=VAR takes the value from $VAR: written as key=$VAR, a value it cannot read."""
    key, _, var = value.partition("=")
    return "%s=$%s" % (key, var)


def _env_configs(env: dict[str, str]) -> list[str]:
    """key=value pairs git reads from GIT_CONFIG_PARAMETERS ('k=v' 'k2'='v2') and from
    GIT_CONFIG_KEY_n / GIT_CONFIG_VALUE_n, as if given with -c."""
    out: list[str] = []
    params = env.get("GIT_CONFIG_PARAMETERS")
    if params is not None:
        words = tokens_of(params)
        out += [params] if words == ["__UNPARSEABLE__"] else words
    for name, key in env.items():
        m = re.match(r"^GIT_CONFIG_KEY_(\d+)$", name)
        if m:
            value = env.get("GIT_CONFIG_VALUE_" + m.group(1))
            out.append(key if value is None else "%s=%s" % (key, value))
    return out


def _push_config(configs: list[str], ctx: _Ctx) -> bool:
    """-c remote.X.push=:main deletes main on a plain push; remote.X.mirror=true deletes unnamed ones.
    (--config-env gives the env var holding the value: the value cannot be read, so it blocks.)"""
    for value in configs:
        m = re.match(
            r"^remote\..+\.(push|mirror)(?:=(.*))?$", value, re.DOTALL | re.IGNORECASE
        )
        if not m:
            continue
        if m.group(2) is None:  # git -c remote.X.mirror: a key alone means true
            ctx.add(BRANCH, WHY_HIDDEN % value)
            return True
        if m.group(1).lower() == "mirror":
            if m.group(2).strip().lower() not in ("false", "no", "off", "0"):
                ctx.add(
                    BRANCH,
                    "git -c %s pushes as a mirror and deletes branches the command does not name — delete by name"
                    % value,
                )
                return True
        elif m.group(2).lstrip("+").startswith(":") or HIDDEN_RE.search(m.group(2)):
            if _branch_hit(m.group(2).lstrip("+"), ctx):
                return True
    return False


def _note_alias(value: str, aliases: dict[str, tuple[str, list[str]]]) -> None:
    """Aliases set on the command line with -c: to push, to branch, or to a shell command (!)."""
    m = re.match(r"^alias\.([^=]+)=(.*)$", value, re.DOTALL | re.IGNORECASE)
    if not m:
        return
    body = m.group(2).strip()
    words = body.split()
    if HIDDEN_RE.search(body.split(" ", 1)[0]):
        # --config-env alias.p=X: the body is in $X
        aliases[m.group(1).lower()] = ("?", [])
    elif body.startswith("!"):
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
        t = toks[k]
        # xargs -a FILE / --arg-file=FILE reads its arguments from FILE, like `< FILE`
        if t in ("-a", "--arg-file") and k + 1 < len(toks):
            ctx.redirs = ctx.redirs + [("<", toks[k + 1])]
        elif t.startswith(("--arg-file=", "-a")) and t not in ("-a", "--arg-file="):
            ctx.redirs = ctx.redirs + [("<", t.split("=", 1)[1] if "=" in t else t[2:])]
        k += 2 if t in XARGS_ARG_OPTS else 1
    inner = plain(toks[k:])
    if not inner:
        return
    head = basename_cmd(inner[0])
    if head == "git":
        _git(inner, ctx, True)
    elif head == "gh":
        _gh(inner, ctx, True)  # xargs gh issue edit {} --add-label …
    elif head == "eval" or head in SHELLS:
        _dispatch(head, inner, ctx)  # xargs sh -c …
    elif head == "rm" and rm_flags(inner)[0]:
        # the targets arrive on stdin from earlier in the pipeline: judge the paths those commands name
        fed = _fed_words(ctx.redirs, ctx)
        own = rm_reason(inner, ctx.cwd, ctx.home)
        if own:
            ctx.add(RM, own)
            return
        for t in pipe_paths(ctx.pipe, ctx.cwd, ctx.home) + fed:
            why = target_reason(t, ctx.cwd, ctx.home)
            if why:
                ctx.add(RM, why)
                return


def _fed_words(redirs: list[tuple[str, str]], ctx: _Ctx) -> list[str]:
    """Words fed on stdin by `< file`, `<<< words`, `< <(cmd)` or `<<< "$(cmd)"`: for a
    substitution, the paths its commands name (echo ~/.claude prints ~/.claude)."""
    out: list[str] = []
    for kind, t in redirs:
        if kind not in ("<", "<<<"):
            continue
        for w in t.split():
            nums = SUB_RE.findall(w)
            if not nums:
                out.append(w)
            for num in nums:
                if int(num) < len(ctx.subs):
                    body = ctx.subs[int(num)][1]
                    cmds = [_with_input(seg) for _, seg in split_shell(body)]
                    out += pipe_paths([c for c in cmds if c], ctx.cwd, ctx.home)
    return out


def _with_input(seg: str) -> list[str]:
    """A command's words plus the words it reads from `<<< words` (cat <<< /etc prints /etc)."""
    raw = tokens_of(seg)
    toks = plain(raw)
    if not toks or basename_cmd(toks[0]) == "find":
        return toks
    return toks + [w for kind, t in _redirects(raw) if kind == "<<<" for w in t.split()]


# ─── gh: branch refs and labels ───────────────────────────────────────────


def _gh(toks: list[str], ctx: _Ctx, from_xargs: bool = False) -> None:
    sub, rest, repo = gh_split(toks)
    if sub == "api":
        attaches, refs = api_effects(rest, ctx.cwd or os.getcwd(), ctx.all_tokens)
        if attaches:
            ctx.add(LABEL, WHY_LABEL)
        for name in refs:  # gh api -X DELETE …/git/refs/heads/<name>
            if _branch_hit(name, ctx):
                return
    elif sub in ("issue", "pr") and labels_attach(rest):
        ctx.add(LABEL, WHY_LABEL)
    if (
        sub == "pr"
        and rest
        and rest[0] in ("merge", "close")
        and deletes_branch(rest[1:])
    ):
        if from_xargs:
            ctx.add(BRANCH, WHY_XARGS_PR % rest[0])
            return
        env = ctx.gh_exported or ctx.gh_seg
        head, why = delete_head(rest[0], rest[1:], repo, ctx.cwd, env)
        if why:
            ctx.add(BRANCH, why)
        elif head.lower() in PROTECTED_BRANCHES:
            ctx.add(BRANCH, WHY_BRANCH % head.lower())


if __name__ == "__main__":  # debugging aid: python3 danger.py '<command>' [cwd]
    for kind, reason in analyze(
        sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.getcwd()
    ):
        print("%s: %s" % (kind, reason))
