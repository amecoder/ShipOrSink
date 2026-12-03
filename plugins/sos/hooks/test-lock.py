#!/usr/bin/env python3
from __future__ import annotations

# PreToolUse hook: keep locked tests read-only during sos:build / sos:done.
#
# Lock file: <git dir>/sos/test-lock (one pattern per line, `dir/` or glob).
# - No lock -> allow everything (exit 0).
# - Locked test file edits (Edit/Write/MultiEdit/NotebookEdit or a Bash
#   command that writes it) -> exit 2, unless docs/TEST-LEDGER.md has a
#   human-approved row for that file whose `commit` cell is still empty.
#   Once `commit` is filled the approval is used and the file locks again.
# - Any agent edit that adds an approved row to the ledger -> exit 2.
#   Approval columns are filled by a human outside the agent. The one
#   exception: filling only the empty `commit` cell of an approved row with
#   a commit hash.
# Unparseable input or a cwd outside git passes (nothing to protect).

import json
import re
import shlex
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sos_ledger import (  # noqa: E402  # pyright: ignore[reportMissingImports]
    EMPTY_CELLS,
    LEDGER_REL,
    LedgerRow,
    approved_row_keys,
    approved_rows,
    lock_patterns,
    matches,
    open_approved_files,
    relative,
    repo_paths,
)

FILE_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
MUTATING_WORDS = frozenset(
    {"rm", "mv", "cp", "truncate", "tee", "dd", "install", "unlink", "shred"}
)
INPLACE_FLAGS = ("-i", "--in-place")
INPLACE_TOOLS = frozenset({"sed", "perl", "gsed", "ruby"})
GIT_MUTATING = frozenset({"rm", "mv", "checkout", "restore", "apply"})
# [fd or &] > or >> [&] [target]; group 3 "&" means a fd duplication like 2>&1
REDIRECT_RE = re.compile(r"^(\d*|&)(>>?)(&?)(.*)$")
DISCARD_TARGETS = frozenset({"/dev/null", "/dev/stdout", "/dev/stderr"})
COMMIT_HASH_RE = re.compile(r"^[0-9a-f]{7,40}$")
SEPARATORS = frozenset({"&&", "||", ";", "|", "|&", "&"})
CD_WORDS = frozenset({"cd", "pushd"})
# Any word that may change the shell directory, wherever it appears in the command
DIR_WORD_RE = re.compile(r"(?<![\w./-])(?:cd|pushd|popd)(?![\w./-])")
UNSAFE_DIR_CHARS = frozenset("$`~*?[&|;()<>{}")
# A command name built at run time ($x, `...`, eval) may be a cd the parser cannot see
DYNAMIC_RE = re.compile(r"[$`]|(?<![\w./-])eval(?![\w./-])")
# git and env options that take the next token as their value
GIT_VALUE_OPTS = frozenset(
    {"-C", "-c", "--namespace", "--super-prefix", "--config-env"}
    | {"--git-dir", "--work-tree", "--exec-path"}
)
ENV_VALUE_OPTS = frozenset(
    {"-u", "--unset", "-a", "--argv0", "-S", "--split-string", "-C", "--chdir"}
)
ENV_MOVES = ("-C", "--chdir", "-S", "--split-string")  # -S may hide a cd in its string


def block(msg: str) -> None:
    print(f"[sos test-lock] {msg}", file=sys.stderr)
    sys.exit(2)


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def new_content(tool: str, inp: dict[str, Any], current: str) -> str:
    """Content of the file after the tool runs."""
    if tool == "Write":
        return str(inp.get("content", ""))
    edits = inp.get("edits") if tool == "MultiEdit" else [inp]
    text = current
    for e in edits or []:
        old, new = str(e.get("old_string", "")), str(e.get("new_string", ""))
        if e.get("replace_all"):
            text = text.replace(old, new)
        else:
            text = text.replace(old, new, 1)
    return text


def is_commit_fill(old: LedgerRow, new: LedgerRow) -> bool:
    """True when `new` differs from `old` only by filling `commit` with a hash."""
    if [k for k, _ in old.cells] != [k for k, _ in new.cells]:
        return False
    for (key, before), (_, after) in zip(old.cells, new.cells):
        if key == "commit":
            if before not in EMPTY_CELLS or not COMMIT_HASH_RE.match(after):
                return False
        elif before != after:
            return False
    return True


def check_ledger_edit(tool: str, inp: dict[str, Any], ledger: Path) -> None:
    current = read_text(ledger)
    after = new_content(tool, inp, current)
    added = approved_row_keys(after) - approved_row_keys(current)
    if not added:
        return
    before_rows = approved_rows(current)
    new_rows = [
        r for r in approved_rows(after) if tuple(v for _, v in r.cells) in added
    ]
    if not all(any(is_commit_fill(o, n) for o in before_rows) for n in new_rows):
        block(
            "TEST-LEDGER.md 의 approved_by·approved_at 칸은 사람이 채운다. "
            "승인 칸을 비운 채로 줄을 추가하고 사람에게 승인을 요청해. "
            "승인된 줄에 에이전트가 고칠 수 있는 것은 빈 commit 칸에 커밋 해시를 적는 것뿐이야."
        )


def redirect_targets(tokens: list[str]) -> tuple[list[tuple[int, str]], set[int]]:
    """((token index, file target) written by redirects, indexes used as redirects)."""
    targets: list[tuple[int, str]] = []
    used: set[int] = set()
    for i, t in enumerate(tokens):
        m = REDIRECT_RE.match(t)
        if not m:
            continue
        used.add(i)
        dup, rest = m.group(3), m.group(4)
        if not rest and i + 1 < len(tokens):
            rest = tokens[i + 1]
            used.add(i + 1)
        if dup and (rest.isdigit() or rest == "-"):
            continue  # 2>&1, >&2, 1>&- : fd duplication, no file written
        if rest and rest not in DISCARD_TARGETS:
            targets.append((i, rest))
    return targets, used


def strip_grouping(token: str) -> str:
    """Drop subshell parens and a trailing `;` glued to a token: `(cd` -> `cd`."""
    return token.lstrip("(").rstrip(");") or token


def literal_dir(token: str) -> bool:
    """True when a directory operand names a fixed path (no expansion, operators, or `-`)."""
    return bool(token) and token != "-" and not UNSAFE_DIR_CHARS & set(token)


def moved(
    bases: tuple[Path, ...], target: str, fallback: tuple[Path, ...]
) -> tuple[Path, ...]:
    """Bases after changing directory to `target`; unknown targets keep every candidate."""
    if literal_dir(target):
        return tuple(dict.fromkeys((b / target).resolve() for b in bases))
    return tuple(dict.fromkeys((*bases, *fallback)))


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


def env_moves(tokens: list[str], i: int) -> bool:
    """True when the env at tokens[i] may change directory (-C, --chdir, -S string)."""
    j = i + 1
    while j < len(tokens) and tokens[j] not in SEPARATORS:
        t = tokens[j]
        if t.startswith(ENV_MOVES):
            return True
        if t.startswith("-"):
            j += 2 if t in ENV_VALUE_OPTS else 1
        elif "=" in t:
            j += 1  # NAME=VALUE before the command
        else:
            break
    return False


def token_bases(
    tokens: list[str], cwd: Path, root: Path, command: str
) -> list[tuple[Path, ...]]:
    """Directories each token's relative path may be read from.

    Follows `cd`/`pushd` at the start of a segment, restores the directory
    after a `( ... )` subshell, and applies `git -C <dir>` within its segment.
    An unknown target keeps every base seen so far plus the cwd and repo root.
    When the command may change directory in a way this does not follow (cd
    in `$( )`, after `builtin`/`then`, glued operators, or any `$`, backtick
    or `eval` that can build a command name) every token gets all those
    bases, so the repo root stays a floor and no lock is missed.
    """
    fallback = (cwd, root)
    current: tuple[Path, ...] = (cwd,)
    seen: list[Path] = [cwd]
    stack: list[tuple[Path, ...]] = []
    seg_base: tuple[Path, ...] = current
    seg_words: list[str] = []
    out: list[tuple[Path, ...]] = []
    followed = 0
    for i, raw in enumerate(tokens):
        stack.extend([current] * (len(raw) - len(raw.lstrip("("))))
        word = strip_grouping(raw).rsplit("/", 1)[-1]
        out.append(seg_base)
        if not seg_words and word in CD_WORDS | {"popd"} and raw.lstrip("(") == word:
            followed += 1
            target = cd_target(tokens, i) if word != "popd" else ""
            current = moved(current, target, fallback)
            seg_base = current
        elif word == "git":
            for step in git_moves(tokens, i):
                seg_base = moved(seg_base, step, fallback)
        elif word == "env" and env_moves(tokens, i):
            seg_base = moved(seg_base, "", fallback)
        seen.extend(seg_base)
        if raw not in SEPARATORS and raw.strip("({") != "":
            seg_words.append(word)
        if raw in SEPARATORS or raw.endswith(";") or closers(raw):
            for _ in range(closers(raw)):
                current = stack.pop() if stack else current
            seg_base, seg_words = current, []
    if followed != len(DIR_WORD_RE.findall(command)) or DYNAMIC_RE.search(command):
        every = tuple(dict.fromkeys((*seen, *fallback)))
        return [every] * len(tokens)
    return out


def bash_write_targets(command: str, root: Path, cwd: Path | None = None) -> list[str]:
    """Repo-relative paths a Bash command may write.

    A redirect writes only its own target. Other path tokens count only when
    the command itself mutates files (rm, sed -i, git checkout, ...).
    Relative paths are read from the shell's working directory as moved by
    `cd` and `git -C` (see token_bases).
    """
    command = unquoted_newlines_as_separators(command)
    try:
        tokens = shlex.split(command, posix=True)
    except ValueError:
        tokens = command.split()
    words = [strip_grouping(t).rsplit("/", 1)[-1] for t in tokens]
    mutating = any(w in MUTATING_WORDS for w in words)
    mutating |= any(
        w in INPLACE_TOOLS and any(f.startswith(INPLACE_FLAGS) for f in tokens)
        for w in words
    )
    if "git" in words:
        i = words.index("git")
        mutating |= any(w in GIT_MUTATING for w in words[i + 1 :])
    targets, used = redirect_targets(tokens)
    if mutating:
        targets += [(i, t) for i, t in enumerate(tokens) if i not in used]
    bases = token_bases(tokens, cwd or root, root, command)
    rels = (relative(strip_grouping(t), root, b) for i, t in targets for b in bases[i])
    return list(dict.fromkeys(r for r in rels if r))


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except (ValueError, OSError):
        sys.exit(0)
    tool = event.get("tool_name", "")
    inp = event.get("tool_input") or {}
    cwd = Path(event.get("cwd") or ".").resolve()
    repo = repo_paths(cwd)
    if repo is None:
        sys.exit(0)
    root, git_dir = repo
    patterns = lock_patterns(git_dir)
    if patterns is None:
        sys.exit(0)
    ledger = root / LEDGER_REL
    allowed = open_approved_files(read_text(ledger))

    if tool in FILE_TOOLS:
        target = inp.get("file_path") or inp.get("notebook_path") or ""
        rel = relative(str(target), root, cwd)
        if rel is None:
            sys.exit(0)
        if rel == LEDGER_REL:
            check_ledger_edit(tool, inp, ledger)
            sys.exit(0)
        if matches(rel, patterns) and rel not in allowed:
            block(
                f"{rel} 는 잠긴 테스트야. 스펙이 바뀌어 고쳐야 하면 sos:regress 로 "
                "TEST-LEDGER.md 에 줄을 추가하고 사람 승인을 받아. 테스트가 틀렸다고 보이면 멈추고 물어봐."
            )
        sys.exit(0)

    if tool == "Bash":
        for rel in bash_write_targets(str(inp.get("command", "")), root, cwd):
            if rel == LEDGER_REL:
                block(
                    "TEST-LEDGER.md 는 셸 명령으로 고치지 않는다. Edit 도구로 승인 칸을 비운 채 줄을 추가해."
                )
            if matches(rel, patterns) and rel not in allowed:
                block(f"{rel} 는 잠긴 테스트라 셸 명령으로 바꿀 수 없어.")
    sys.exit(0)


if __name__ == "__main__":
    main()
