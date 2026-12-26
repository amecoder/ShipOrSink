from __future__ import annotations

# Shell command reader for the test-lock hook.
#
# write_targets() returns the absolute paths a Bash command may change, each
# marked whether files below it count too (ancestor) or whether the command
# changes files it cannot name (unknown). It follows `cd`, `pushd`, `git -C`
# and `env -C`, reads `bash -c` / `eval` strings and `$( )`, backtick and
# `<( )` substitutions (sos_shell_subst) with the same rules, reads the
# command without comments and line continuations as bash does, and
# asks sos_shell_readers about single commands (archives, patches, find,
# interpreter code). Deciding which repository and lock a path belongs to is
# the hook's job.

import re
import shlex
from dataclasses import replace
from pathlib import Path

from sos_fs import cand_isdir

from sos_shell_cmds import (
    FIND_EXEC,
    Call,
    expand,
    fragments,
    short_flags,
    literal_dir,
    failed_cd_bases,
    moved,
    strip_grouping,
    Target,
    targets,
    word,
)
from sos_shell_readers import find_exec_scripts, inner_script, segment_targets
from sos_shell_stdin import (
    fed_words,
    here_words,
    is_shell,
    pipelines,
    reads_input,
    runner_texts,
    runs_text,
    script_texts,
    with_params,
    xargs_texts,
)
from sos_shell_subst import Unbalanced, normalize, substitutions

MAX_DEPTH = 3
ED_WORDS = frozenset({"ed", "red", "ex"})
VIM_WORDS = frozenset({"vi", "vim", "nvim"})
MUTATING_WORDS = frozenset(
    {"rm", "mv", "cp", "truncate", "tee", "dd", "install", "unlink", "shred"}
)
INPLACE_FLAGS = ("-i", "--in-place")
INPLACE_TOOLS = frozenset({"sed", "perl", "gsed", "ruby"})
GIT_MUTATING = frozenset({"rm", "mv", "checkout", "restore", "apply"})
# [fd or &] > or >> [&] [target]; group 3 "&" means a fd duplication like 2>&1
REDIRECT_RE = re.compile(r"^(\d*|&)(>\||>>?)(&?)(.*)$")
# [fd] < [file]; not << (here-doc), <& (dup) or <( (process substitution)
INPUT_RE = re.compile(r"^(\d*)<(?![<&(])(.*)$")
HEREDOC_RE = re.compile(r"^\d*<<")
DISCARD_TARGETS = frozenset({"/dev/null", "/dev/stdout", "/dev/stderr"})
SEPARATORS = frozenset({"&&", "||", ";", "|", "|&", "&", ";;", ";&", ";;&"})
CD_WORDS = frozenset({"cd", "pushd"})
PWD_PREFIXES = ("$PWD/", "${PWD}/", "$(pwd)/", "~+/")
# beyond MAX_DEPTH every piece of every word is a target: `bash -c 'rm x'` -> x
PIECES_RE = re.compile(r"[\s'\"`;&|()<>=\\]+")
# a token that feeds a command's input: a here-string or here-doc
FEED_RE = re.compile(r"^\d*<<")
# a redirect operator ending a word whose file is the next word (E8)
OPEN_REDIRECT_RE = re.compile(r"(?:>&?|>>|>\||<>)$")
SHELL_WORDS = frozenset({"bash", "sh", "zsh", "dash", "ksh", "fish", "su"})
# Any word that may change the shell directory, wherever it appears in the command
DIR_WORD_RE = re.compile(r"(?<![\w./-])(?:cd|pushd|popd)(?![\w./-])")
# A command name built at run time ($x, `...`, eval) may be a cd the parser cannot see
DYNAMIC_RE = re.compile(r"[$`]|(?<![\w./-])eval(?![\w./-])")
ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
PREFIX_WORDS = frozenset(
    {"command", "builtin", "time", "nohup", "exec", "!"}
    | {"then", "do", "else", "elif", "if", "while", "until", "{"}
)
GIT_VALUE_OPTS = frozenset(
    {"-C", "-c", "--namespace", "--super-prefix", "--config-env"}
    | {"--git-dir", "--work-tree", "--exec-path"}
)
ENV_VALUE_OPTS = frozenset(
    {"-u", "--unset", "-a", "--argv0", "-S", "--split-string", "-C", "--chdir"}
)
ENV_MOVES = ("-C", "--chdir", "-S", "--split-string")  # -S may hide a cd in its string
# wrappers that run the command after them: (option values they consume, operands)
WRAPPERS = {
    "nice": (frozenset({"-n", "--adjustment"}), 0),
    "timeout": (frozenset({"-s", "-k", "--signal", "--kill-after"}), 1),
    "setsid": (frozenset(), 0),
    "stdbuf": (frozenset({"-i", "-o", "-e"}), 0),
    "ionice": (frozenset({"-c", "-n", "-p", "-P", "-u"}), 0),
    "flock": (frozenset({"-w", "-E", "--timeout", "--conflict-exit-code"}), 1),
    "busybox": (frozenset(), 0),
    "toybox": (frozenset(), 0),
    "sudo": (
        frozenset({"-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-U", "-r", "-t"})
        | {"--user", "--group", "--host", "--prompt", "--close-from", "--chdir"}
        | {"--chroot", "--command-timeout", "--other-user", "--role", "--type"},
        0,
    ),
    "doas": (frozenset({"-u", "-C"}), 0),
    "taskset": (frozenset(), 1),
    "chrt": (frozenset(), 1),
    "xargs": (frozenset({"-I", "-n", "-P", "-L", "-s", "-d", "-E", "-a"}), 0),
}


def closers(token: str) -> int:
    """Number of `)` closing a subshell at the end of a token (`true);` -> 1)."""
    core = token.rstrip(";")
    return len(core) - len(core.rstrip(")"))


def unquoted_newlines_as_separators(command: str) -> str:
    """Turn newlines outside quotes into `;` so shlex keeps the segment boundary."""
    out: list[str] = []
    quote, escaped = "", False
    for ch in command:
        if escaped:
            escaped = False
            if quote == '"' and ch in "$`":
                out.pop()  # in double quotes \$ is a plain $ (shlex keeps the \)
        elif ch == "\\" and quote != "'":
            escaped = True
        elif quote:
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif ch == "\n":
            ch = " ; "
        out.append(ch)
    return "".join(out)


def split(command: str) -> list[str]:
    """Shell tokens of `command`, newlines kept as segment separators."""
    command = unquoted_newlines_as_separators(command)
    try:
        tokens = shlex.split(command, posix=True)
    except ValueError:
        tokens = command.split()
    return [t.split("\0", 1)[0] for t in tokens]  # the shell stops an argument at NUL


def redirect_targets(tokens: list[str]) -> tuple[list[tuple[int, str]], set[int]]:
    """((token index, file target) written by redirects, indexes used as redirects)."""
    found: list[tuple[int, str]] = []
    used: set[int] = set()
    for i, t in enumerate(tokens):
        m = REDIRECT_RE.match(t)
        if m:
            used.add(i)
            if not m.group(4) and i + 1 < len(tokens):  # `2> file`
                used.add(i + 1)
                rest = tokens[i + 1]
                if not (m.group(3) and (rest.isdigit() or rest == "-")):
                    found += [(i, rest)] if rest not in DISCARD_TARGETS else []
                continue
        found += [(i, f) for f in glued_redirects(t)]
        if OPEN_REDIRECT_RE.search(t) and i + 1 < len(
            tokens
        ):  # `a>& f`, `{fd}> f`, `<> f`
            nxt = tokens[i + 1]
            used.add(i + 1)
            if not (t.endswith("&") and (nxt.isdigit() or nxt == "-")):
                found.append((i, nxt))
    return found, used


def glued_redirects(token: str) -> list[str]:
    """Files every `>` inside `token` writes: `a>x`, `2>&1>x`, `>&x`, `x>a>b` (E8).

    The text after each `>` up to the next one is its target; `&` and a
    digit or `-` after it is an fd duplication, and `&` before a file
    (`>&file`) still writes that file.
    """
    out: list[str] = []
    for piece in re.split(r">>?\|?", token)[1:]:
        if piece.startswith("&"):
            piece = piece[1:]
            if not piece or piece.isdigit() or piece == "-":
                continue
        if piece and piece not in DISCARD_TARGETS:
            out.append(piece)
    return out


def input_redirects(tokens: list[str], seg: list[int]) -> tuple[str, set[int]]:
    """(stdin of the segment: "" / "<<" / file, token indexes used by it)."""
    stdin, used = "", set()
    for n, i in enumerate(seg):
        t = tokens[i]
        if HEREDOC_RE.match(t):
            stdin = "<<"
            used.add(i)
            if t.rstrip("0123456789<-") == "" and n + 1 < len(seg):
                used.add(seg[n + 1])  # `<< EOF` with the word apart
            continue
        m = INPUT_RE.match(t)
        if not m:
            continue
        used.add(i)
        name = m.group(2)
        if not name and n + 1 < len(seg):
            name = tokens[seg[n + 1]]
            used.add(seg[n + 1])
        stdin = name
    return stdin, used


def cd_target(tokens: list[str], i: int) -> str:
    """Directory operand of the cd/pushd at tokens[i], or "" when it cannot be known."""
    j = i + 1
    while j < len(tokens) and tokens[j].startswith("-") and tokens[j] != "-":
        j += 1  # -P, -L, -e, --
    if j >= len(tokens) or tokens[j] in SEPARATORS:
        return ""
    target = tokens[j].rstrip(";")
    return target if literal_dir(target) and closers(tokens[j]) == 0 else ""


def git_moves(tokens: list[str], i: int) -> list[str]:
    """Directory steps the git at tokens[i] takes before its subcommand ("" = unknown).

    Repeated -C compose like git does (`-C sub -C ..` is the start directory).
    """
    steps: list[str] = []
    j = i + 1
    while j < len(tokens) and tokens[j].startswith("-") and tokens[j] not in SEPARATORS:
        t = tokens[j]
        value = tokens[j + 1] if t in GIT_VALUE_OPTS and j + 1 < len(tokens) else None
        if t == "-C":
            steps.append(value if value is not None and literal_dir(value) else "")
        elif t.startswith("-C"):
            steps.append(t[2:] if literal_dir(t[2:]) else "")
        elif t.startswith(("--git-dir", "--work-tree")):
            steps.append("")
        j += 2 if value is not None else 1
    return steps


def env_moves(tokens: list[str], i: int) -> list[str]:
    """Directory steps of the env at tokens[i] ("" = unknown, -S may hide a cd)."""
    steps: list[str] = []
    j = i + 1
    while j < len(tokens) and tokens[j] not in SEPARATORS:
        t = tokens[j]
        nxt = tokens[j + 1] if j + 1 < len(tokens) else ""
        if t in ("-C", "--chdir"):
            steps.append(nxt if literal_dir(nxt) else "")
        elif t.startswith("--chdir="):
            steps.append(t[8:] if literal_dir(t[8:]) else "")
        elif t.startswith(ENV_MOVES):
            steps.append("")
        if t.startswith("-"):
            j += 2 if t in ENV_VALUE_OPTS else 1
        elif "=" in t:
            j += 1  # NAME=VALUE before the command
        else:
            break
    return steps


def script_arg(tokens: list[str], k: int) -> bool:
    """True when tokens[k] is a script string: after `eval` or a shell's -c option."""
    prev = tokens[k - 1]
    if word(prev) == "eval":
        return True
    near = {word(x) for x in tokens[max(0, k - 4) : k]}
    return prev.startswith("-") and "c" in prev and bool(near & SHELL_WORDS)


def dir_operands(tokens: list[str], depth: int = 0) -> list[str]:
    """Operands of every cd/pushd and env -C/--chdir, also inside eval and sh -c strings."""
    names: list[str] = []
    for k, t in enumerate(tokens):
        w = word(t)
        if w in CD_WORDS:
            j = k + 1
            while j < len(tokens) and tokens[j].startswith("-") and tokens[j] != "-":
                j += 1
            if j < len(tokens):
                name = tokens[j]
                for prefix in PWD_PREFIXES:
                    name = (
                        "./" + name[len(prefix) :] if name.startswith(prefix) else name
                    )
                names.append(re.split(r"[;&|)]", name)[0])
        elif t == "--chdir" or (
            t == "-C" and "env" in map(word, tokens[max(0, k - 4) : k])
        ):
            names.append(tokens[k + 1] if k + 1 < len(tokens) else "")
        elif t.startswith("--chdir="):
            names.append(t[len("--chdir=") :])
        elif depth < MAX_DEPTH and k > 0 and script_arg(tokens, k):
            names += dir_operands(split(t), depth + 1)  # eval "cd x", bash -c '...'
    return names


def candidate_dirs(tokens: list[str], cwd: Path, root: Path) -> tuple[Path, ...]:
    """Literal directory operands of the command, read from cwd and root."""
    out: list[Path] = []
    for n in dir_operands(tokens):
        for prefix in PWD_PREFIXES:
            n = n[len(prefix) :] if n.startswith(prefix) else n
        for b in (cwd, root):
            if literal_dir(n):
                out.append((b / n).resolve())
            elif n and not set(n) & set("$`~&|;()<>"):
                # `cd t*`, `cd te{sts,x}`: every directory the pattern names
                names = expand(n, b) or []
                out += [(b / x).resolve() for x in names if cand_isdir(b / x)]
    return tuple(dict.fromkeys(out))


def token_bases(
    tokens: list[str],
    cwd: Path,
    root: Path,
    command: str,
    tool_moves: bool = True,
) -> list[tuple[Path, ...]]:
    """Directories each token's relative path may be read from.

    Follows `cd`/`pushd` at the start of a segment, restores the directory
    after a `( ... )` subshell, and applies `git -C <dir>` within its segment.
    An unknown target keeps every base seen so far plus the cwd and `root`.
    When the command may change directory in a way this does not follow (cd
    in `$( )`, after `builtin`/`then`, glued operators, or any `$`, backtick
    or `eval` that can build a command name) every token gets all those
    bases, so `root` stays a floor. Literal directory operands anywhere in
    the command (`builtin cd tests`, `eval cd tests`) join that set.
    """
    fallback = (cwd, root, *candidate_dirs(tokens, cwd, root))
    current: tuple[Path, ...] = (cwd,)
    seen: list[Path] = [cwd]
    stack: list[tuple[Path, ...]] = []
    seg_base: tuple[Path, ...] = current
    seg_words: list[str] = []
    out: list[tuple[Path, ...]] = []
    followed = 0
    stayed: tuple[Path, ...] = ()  # where a failed cd leaves the shell
    stayed_depth = 0  # parenthesis depth of that cd
    cd_in_seg = False  # the simple command now ending is that cd
    for i, raw in enumerate(tokens):
        stack.extend([current] * (len(raw) - len(raw.lstrip("("))))
        w = word(raw)
        out.append(seg_base)
        if not seg_words and w in CD_WORDS | {"popd"} and raw.lstrip("(") == w:
            followed += 1
            target = cd_target(tokens, i) if w != "popd" else ""
            if w != "popd":
                failed = failed_cd_bases(current, target)
                if failed:
                    stayed = tuple(dict.fromkeys((*stayed, *failed)))
                    stayed_depth, cd_in_seg = len(stack), True
            current = moved(current, target, fallback)
            seg_base = current
        elif w == "git" and tool_moves:
            for step in git_moves(tokens, i):
                seg_base = moved(seg_base, step, fallback)
        elif w == "env" and tool_moves:
            for step in env_moves(tokens, i):
                seg_base = moved(seg_base, step, fallback)
        seen.extend(seg_base)
        if raw not in SEPARATORS and raw.strip("({") != "":
            seg_words.append(w)
        if raw in SEPARATORS or raw.endswith(";") or closers(raw):
            for _ in range(closers(raw)):
                current = stack.pop() if stack else current
            if stayed and ends_failed_cd(raw, cd_in_seg, len(stack) <= stayed_depth):
                current, stayed = tuple(dict.fromkeys((*current, *stayed))), ()
            cd_in_seg = False
            seg_base, seg_words = current, []
    if followed != len(DIR_WORD_RE.findall(command)) or DYNAMIC_RE.search(command):
        every = tuple(dict.fromkeys((*seen, *fallback)))
        return [every] * len(tokens)
    return out


def ends_failed_cd(raw: str, cd_in_seg: bool, same_depth: bool) -> bool:
    """The separator `raw` ends the && chain a failed cd skips.

    The command after the chain runs where the shell stayed. A pipe ends the
    chain only when the cd itself is in the pipeline (`cd x | cat > f`);
    inside the chain (`cd x && a | b`) the whole pipeline is skipped.
    Separators inside a deeper ( ) belong to the skipped part."""
    return same_depth and raw != "&&" and (raw not in ("|", "|&") or cd_in_seg)


def segments(tokens: list[str]) -> list[list[int]]:
    """Token indexes of each simple command, split at operators, `;` and parens."""
    out: list[list[int]] = []
    cur: list[int] = []
    # Inside find -exec, shlex makes `\;` and a bare `;` the same token. Read it
    # both ways: as the end of -exec (the find keeps going) and as a command
    # separator (the tokens after it are a command of their own).
    in_exec, tail = False, -1

    def close() -> None:
        nonlocal cur, tail
        out.append(cur)
        if tail >= 0:
            out.append(cur[tail:])
        cur, tail = [], -1

    for i, raw in enumerate(tokens):
        if in_exec and raw in (";", "+"):
            cur.append(i)
            in_exec = False
            tail = len(cur) if raw == ";" and tail < 0 else tail
            continue
        if raw in FIND_EXEC and any(word(tokens[j]) == "find" for j in cur):
            in_exec = True
        if raw in SEPARATORS:
            close()
            continue
        if raw.strip("({") != "":
            cur.append(i)
        if raw.endswith(";") or closers(raw):
            close()
    close()
    return [s for s in out if s]


def command_index(tokens: list[str], seg: list[int]) -> int | None:
    """Position in `seg` of the command word, past assignments and prefix words."""
    n = 0
    while n < len(seg):
        t = strip_grouping(tokens[seg[n]])
        w = word(t)
        if ASSIGN_RE.match(t) or w in PREFIX_WORDS:
            n += 1
        elif w == "env":
            n += 1
            while n < len(seg) and (
                tokens[seg[n]].startswith("-") or "=" in tokens[seg[n]]
            ):
                n += 2 if tokens[seg[n]] in ENV_VALUE_OPTS else 1
        elif w in WRAPPERS:
            value_opts, skip = WRAPPERS[w]
            n += 1
            while n < len(seg) and tokens[seg[n]].startswith("-"):
                n += 2 if tokens[seg[n]] in value_opts else 1
            n += skip  # timeout's duration, flock's lock file
        else:
            return n
    return None


def coarse_targets(
    tokens: list[str],
    bases: list[tuple[Path, ...]],
    shell: list[tuple[Path, ...]] | None = None,
) -> tuple[list[tuple[int, Target]], set[int]]:
    """Redirect targets, plus every token when a mutating word is in the command.

    This is the 0.4.2 rule and stays command-wide: `rm`, `sed -i`, `git
    checkout` anywhere make every path token a target. A redirect is opened
    by the shell before the command runs, in the shell's own directory, so
    `git -C x show ... > tests/a` writes tests/a where the shell is: `shell`
    holds those bases (git -C and env -C not followed).
    """
    found, used = redirect_targets(tokens)
    out = [
        (i, t)
        for i, tok in found
        for t in targets(
            [strip_grouping(tok)],
            tuple(dict.fromkeys((*bases[i], *(shell[i] if shell else ())))),
        )
    ]
    if not is_mutating(tokens):
        return out, used
    near = {
        i
        for seg in segments(tokens)
        if is_mutating([tokens[j] for j in seg])
        for i in seg
    }
    for i, tok in enumerate(tokens):
        if i not in used:
            for t in targets([strip_grouping(tok)], bases[i]):
                # outside the mutating command only the 0.4.2 file match applies
                out.append((i, t if i in near else replace(t, file_only=True)))
    return out, used


def is_mutating(tokens: list[str]) -> bool:
    """True when a mutating word (rm, sed -i, git checkout, ...) is among `tokens`."""
    words = [word(t) for t in tokens]
    if any(w in MUTATING_WORDS for w in words):
        return True
    if any(w in INPLACE_TOOLS for w in words) and any(
        f.startswith(INPLACE_FLAGS) for f in tokens
    ):
        return True
    if "git" in words:
        i = words.index("git")
        return any(w in GIT_MUTATING for w in words[i + 1 :])
    return False


def stale_sources(
    coarse: list[tuple[int, Target]], per_seg: list[tuple[set[int], list[Target]]]
) -> list[Target]:
    """Patch files that another part of the same command also writes."""
    out: list[Target] = []
    for seg_ix, found in per_seg:
        if not any(t.source for t in found):
            continue  # nothing this command read can go stale
        written = {t.path for i, t in coarse if i not in seg_ix}
        written |= {
            t.path for ix, ts in per_seg if ix is not seg_ix for t in ts if not t.source
        }
        out += [
            Target(t.path, unknown=True)
            for t in found
            if t.source and t.path in written
        ]
    return out


# A here-doc header that is one lone cat or tee and nothing else (E5)
DATA_HEREDOC_RE = re.compile(
    r"^\s*(?:cat|tee)(?:\s+[^\s|&;<>()`$]+|\s+\d*>>?\s*[^\s|&;<>()`$]+)*"
    r"\s+<<(-?)\s*(?:'(\w+)'|\"(\w+)\"|(\w+))"
    r"(?:\s+[^\s|&;<>()`$]+|\s+\d*>>?\s*[^\s|&;<>()`$]+)*\s*$"
)


def quote_after(line: str, quote: str) -> str:
    """The open quote ("", "'" or '"') at the end of `line`, starting inside `quote`."""
    escaped = False
    for ch in line:
        if escaped:
            escaped = False
        elif ch == "\\" and quote != "'":
            escaped = True
        elif quote:
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
    return quote


def drop_data_heredocs(command: str) -> str:
    """`command` without the bodies of here-docs that only feed a lone cat or tee.

    Such a body is text written to a file the redirect or tee names, not words
    the shell runs or a command consumes (E5). A body stays when its header has
    anything else (pipes, other commands, a second here-doc), or when an
    unquoted delimiter lets $( ) or backticks in it run.
    """
    lines = command.split("\n")
    out: list[str] = []
    quote = ""  # a header inside a multi-line quote is only text
    i = 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        m = None if quote else DATA_HEREDOC_RE.match(line)
        quote = quote_after(line, quote)
        if not m or line.count("<<") != 1:
            continue
        strip_tabs = m.group(1) == "-"
        quoted = m.group(4) is None
        delim = m.group(2) or m.group(3) or m.group(4)
        end = next(
            (
                j
                for j in range(i, len(lines))
                if (lines[j].lstrip("\t") if strip_tabs else lines[j]) == delim
            ),
            None,
        )
        if end is None:
            continue
        body = lines[i:end]
        if not quoted and any("$(" in b or "`" in b for b in body):
            continue
        i = end  # keep the delimiter line, drop the body
    return "\n".join(out)


def write_targets(command: str, cwd: Path, root: Path, depth: int = 0) -> list[Target]:
    """Absolute paths a Bash command may change.

    `root` is the safety floor for directory moves the reader cannot follow:
    the shell's repository root, or the shell directory outside any repo.
    Each way bash may read the comments and line continuations counts (E7).
    """
    out = [t for v in normalize(command) for t in read_targets(v, cwd, root, depth)]
    return list(dict.fromkeys(out))


def read_targets(command: str, cwd: Path, root: Path, depth: int) -> list[Target]:
    """write_targets of a command already normalized."""
    command = drop_data_heredocs(command)
    tokens = split(command)
    bases = token_bases(tokens, cwd, root, command)
    try:
        subs = substitutions(command)
    except (Unbalanced, RecursionError):
        subs = None  # a substitution that never closes or nests too deep: judge every word (E6)
    if depth > MAX_DEPTH or subs is None:
        return [
            t
            for i, tok in enumerate(tokens)
            for piece in dict.fromkeys([strip_grouping(tok), *PIECES_RE.split(tok)])
            if piece
            for t in targets([piece], bases[i], ancestor=True)
        ]
    shell = token_bases(tokens, cwd, root, command, tool_moves=False)
    coarse, used = coarse_targets(tokens, bases, shell)
    per_seg = [
        (set(seg), command_targets(tokens, seg, used, bases, root, depth))
        for seg in segments(tokens)
    ]
    out = [t for _, t in coarse] + [t for _, ts in per_seg for t in ts]
    out += stale_sources(coarse, per_seg)  # what the hook read may be replaced
    # a substitution runs in a directory the shell reaches at that point
    here = tuple(dict.fromkeys(b for bs in bases for b in bs)) or (cwd,)
    texts, writer, edits = stdin_scripts(tokens, used)
    out += fragments(edits, here)  # `printf 'w tests/x' | ed f`: commands it runs
    texts += [t for seg in segments(tokens) for t in runner_texts(tokens, seg, used)]
    out += [
        t
        for sub in [*subs, *texts]
        for b in here
        for t in write_targets(sub, b, root, depth + 1)
    ]
    # `echo tests/x | xargs sh -c 'rm "$@"'`: the input may be a target
    out += [t for i in writer for t in targets([strip_grouping(tokens[i])], bases[i])]
    return list(dict.fromkeys(out))


def stdin_scripts(
    tokens: list[str], used: set[int]
) -> tuple[list[str], list[int], list[str]]:
    """(Texts to judge as scripts, tokens input may carry to a writer, words
    fed to a line editor) (E8).

    Per pipeline: a shell reading its script from input, or input (a pipe,
    here-string, here-doc, `< <( )`) reaching anything that runs text (a
    shell, eval, source, at) makes every command-looking word a script.
    `xargs` and `parallel` run their command with the words fed to them.
    """
    by_first = {seg[0]: seg for seg in segments(tokens)}
    texts: list[str] = []
    writer: list[int] = []
    edits: list[str] = []
    for stages in pipelines(tokens, SEPARATORS):
        hit = False
        left: list[str] = []
        for k, stage in enumerate(stages):
            mine = [by_first[i] for i in stage if i in by_first]
            calls = [c for seg in mine if (c := seg_call(tokens, seg, used))]
            fed = k > 0 or any(FEED_RE.match(tokens[i]) for i in stage)
            fed |= any(c[2].startswith("<(") for c in calls)
            hit |= any(direct_input(c) for c in calls)
            hit |= fed and any(runs_text(c[0]) for c in calls)
            words = left + here_words(tokens, stage) if fed else []
            texts += xargs_texts(tokens, stage, used, words)
            edits += words if any(edits_input(c) for c in calls) else []
            left += fed_words([(c[0], c[1]) for c in calls]) + here_words(tokens, stage)
        if hit:
            ix = [i for st in stages for i in st]
            joined = [
                " ".join(a)
                for c in calls_of(tokens, by_first, ix, used)
                for a in (c[1], c[1][1:])
            ]
            texts += script_texts([tokens[i] for i in ix], joined)
            if is_mutating([p for i in ix for p in PIECES_RE.split(tokens[i]) if p]):
                writer += ix
    return texts, writer, edits


def edits_input(call: tuple[str, list[str], str]) -> bool:
    """True for ed / ex, or vim in ex mode, which run commands read from input."""
    name, args, _ = call
    if name in ED_WORDS:
        return True
    return name in VIM_WORDS and bool({"e", "E", "s"} & short_flags(args))


def direct_input(call: tuple[str, list[str], str]) -> bool:
    """True when a shell call reads its script from input, not from -c."""
    name, args, stdin = call
    return reads_input(name, args, stdin) and inner_script(shell_of(name), args) is None


def shell_of(name: str) -> str:
    """`bash` for a command name built at run time, else the name."""
    return "bash" if name.startswith(("$", "`")) else name


def calls_of(
    tokens: list[str], by_first: dict[int, list[int]], ix: list[int], used: set[int]
) -> list[tuple[str, list[str], str]]:
    segs = [by_first[i] for i in ix if i in by_first]
    return [c for seg in segs if (c := seg_call(tokens, seg, used))]


def seg_call(
    tokens: list[str], seg: list[int], used: set[int]
) -> tuple[str, list[str], str] | None:
    """(command name, arguments without redirects, stdin) of one simple command."""
    stdin, in_used = input_redirects(tokens, seg)
    n = command_index(tokens, seg)
    tail = [] if n is None else seg[n:]
    rest = [strip_grouping(tokens[i]) for i in tail if i not in used | in_used]
    if sudo_shell(tokens, seg if n is None else seg[:n]):
        return "bash", (["-c", " ".join(rest)] if rest else []), stdin
    if not rest:
        return None
    return word(rest[0]), rest[1:], stdin


def sudo_shell(tokens: list[str], ix: list[int]) -> bool:
    """True when `sudo -s`, `-i`, `--shell` or `--login` runs the rest through a shell."""
    after = False
    for i in ix:
        t = tokens[i]
        if word(t) == "sudo":
            after = True
        elif after and t.startswith("-"):
            if t in ("--shell", "--login") or (
                not t.startswith("--") and {"s", "i"} & set(t[1:])
            ):
                return True
    return False


def command_targets(
    tokens: list[str],
    seg: list[int],
    used: set[int],
    bases: list[tuple[Path, ...]],
    root: Path,
    depth: int,
) -> list[Target]:
    """Targets of one simple command: inner scripts, then the per-command readers."""
    n = command_index(tokens, seg)
    if n is None:
        return []
    ci = seg[n]
    stdin, in_used = input_redirects(tokens, seg)
    arg_ix = [i for i in seg[n + 1 :] if i not in used | in_used]
    args = tuple(strip_grouping(tokens[i]) for i in arg_ix)
    here = bases[arg_ix[0]] if arg_ix else bases[ci]  # after `git -C`
    name = word(tokens[ci])
    if sudo_shell(tokens, seg[:n]):  # `sudo -s 'rm x'`: the words run in a shell
        text = " ".join((strip_grouping(tokens[ci]), *args))
        return [t for b in here for t in write_targets(text, b, root, depth + 1)]
    script = inner_script(shell_of(name), args)
    if script is not None:
        texts = [script]
        if is_shell(name) and script in args:  # `sh -c 'rm "$1"' _ x`
            texts.append(with_params(script, args[args.index(script) + 1 :]))
        return [
            t for s in texts for b in here for t in write_targets(s, b, root, depth + 1)
        ]
    call = Call(
        name=name,
        args=args,
        bases=here,
        fallback=tuple(dict.fromkeys((*here, root))),
        stdin=stdin,
        rest=tuple(tokens[ci + 1 :]),
    )
    out = segment_targets(call)
    if name == "find":
        for s in find_exec_scripts(args):
            out += [t for b in here for t in write_targets(s, b, root, depth + 1)]
    return out
