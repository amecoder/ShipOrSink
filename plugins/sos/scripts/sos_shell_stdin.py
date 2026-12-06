from __future__ import annotations

# Shells that read their script from input, for the test-lock hook (E8, 0.4.4).
#
# `bash <<< "rm x"`, `echo 'rm x' | sh`, `. <(echo 'rm x')` and `su <<< …`
# run text the shell reads, not a file the hook can see. sos_shell asks
# reads_input() about each command and, when one reads its script that way
# or when input reaches anything that runs text (a shell, eval, source),
# judges script_texts() of the command as scripts of their own.

import re
import shlex
from collections.abc import Collection, Sequence

from sos_shell_cmds import SHELL_VALUE_OPTS, shell_name
from sos_shell_subst import decode

# besides shells: these run the script they read from input or a file
READERS = frozenset({"source", ".", "at", "batch"})
PARAM_RE = re.compile(r"\$\{([0-9@*])\}|\$([0-9@*])")
XARGS_VALUE_OPTS = frozenset(
    {"-n", "-P", "-L", "-s", "-d", "-E", "-a", "--max-args", "--max-procs"}
    | {"--max-lines", "--max-chars", "--delimiter", "--eof", "--arg-file"}
)
# producers whose operands are the words they print: (command, operands to skip)
FEEDERS = {"echo": 0, "printf": 1, "find": 0, "ls": 0, "grep": 1, "rg": 1, "fd": 0}
COMPOUND_OPEN = frozenset({"while", "until", "for", "if", "case", "{", "("})
COMPOUND_CLOSE = frozenset({"done", "fi", "esac", "}", ")"})
STDIN_FILES = frozenset({"/dev/stdin", "/dev/fd/0", "-"})
# a word a shell may run as a command: it has a space, an operator or an expansion
SCRIPT_LIKE_RE = re.compile(r"[\s;&|<>()`${}\\]")
HERE_STRING_RE = re.compile(r"^\d*<<<")


def is_shell(name: str) -> bool:
    """True for a shell or a command name built at run time ($SHELL, $(which sh))."""
    return shell_name(name) or name.startswith(("$", "`"))


def runs_text(name: str) -> bool:
    """True for a command that runs text as shell code: a shell, eval, source, at."""
    return is_shell(name) or name in READERS or name == "eval"


def reads_input(name: str, args: Sequence[str], stdin: str) -> bool:
    """True when shell `name` (without -c) reads its script from input.

    `args` are its arguments without redirects; `stdin` is what `<` feeds it.
    A word operand is a script file, unless it is the input itself or a
    process substitution. Bundled options ending in o take a value (-euo x).
    """
    if name in ("at", "batch"):
        return not {"-f", "-l", "-r", "-c"} & set(args)
    if not (is_shell(name) or name in READERS):
        return False
    if stdin.startswith("<(") or name in ("su", "runuser"):
        return True
    k = 0
    while k < len(args):
        a = args[k]
        if a in SHELL_VALUE_OPTS:
            k += 2
        elif a == "--":
            return k + 1 == len(args) or from_input(args[k + 1])
        elif a.startswith(("-", "+")) and a != "-":
            short = not a.startswith("--")
            if short and "s" in a[1:]:
                return True  # -s: the words after it are arguments, not a file
            k += 2 if short and a[-1] in "oO" else 1
        else:
            return from_input(a)
    return name not in ("source", ".")  # `source` without a file reads nothing


def from_input(arg: str) -> bool:
    """True when a script operand is the shell's input or a process substitution."""
    return arg in STDIN_FILES or arg.startswith("<(")


def script_texts(words: Sequence[str], joined: Sequence[str]) -> list[str]:
    """Texts to judge as scripts: each word, and each command's joined arguments.

    `echo touch tests/x | sh` runs the joined words; printf and echo -e
    escapes are read both ways.
    """
    texts = [HERE_STRING_RE.sub("", w) for w in words] + list(joined)
    texts += [decode(t) for t in texts]
    return [t for t in dict.fromkeys(texts) if SCRIPT_LIKE_RE.search(t)]


def with_params(script: str, params: Sequence[str]) -> str:
    """`script` of `sh -c script a0 a1 …` with $0..$9, $@ and $* replaced (A7)."""

    def one(m: re.Match[str]) -> str:
        key = m.group(1) or m.group(2)
        if key in "@*":
            return " ".join(params[1:])
        n = int(key)
        return params[n] if n < len(params) else ""

    return PARAM_RE.sub(one, script)


def option_value(args: Sequence[str], short: str, long: str) -> list[str]:
    """Values of `-x v`, `-abx v`, `-xv`, `--long v` and `--long=v` in `args`."""
    out = []
    for k, a in enumerate(args):
        nxt = args[k + 1] if k + 1 < len(args) else ""
        if a == long or (
            a.startswith("-") and not a.startswith("--") and a.endswith(short)
        ):
            out.append(nxt)
        elif a.startswith(long + "="):
            out.append(a.split("=", 1)[1])
        elif a.startswith("-") and not a.startswith("--") and short in a[1:]:
            out.append(a[a.index(short, 1) + 1 :])
    return [v for v in out if v]


def runner_scripts(name: str, args: Sequence[str]) -> list[str]:
    """Literal strings these commands run as shell code (A6)."""
    if name == "trap":
        return [a for a in args if not a.startswith("-")][:1]
    if name == "env":
        return option_value(args, "S", "--split-string")
    if name in ("flock", "script"):
        return option_value(args, "c", "--command")
    if name == "watch":
        return [" ".join(a for a in args if not a.startswith("-"))]
    if name == "parallel" and ":::" in args:
        k = list(args).index(":::")
        template = next((a for a in args[:k] if not a.startswith("-")), "")
        return xargs_scripts(["-I", "{}", *template.split()], args[k + 1 :])
    return []


def xargs_scripts(args: Sequence[str], fed: Sequence[str]) -> list[str]:
    """Commands `xargs args` runs with the words `fed` to it (Q1).

    `xargs rm` fed `x` runs `rm x`; `xargs -I{} sh -c 'rm {}'` runs the
    command once per word with {} replaced.
    """
    k, rep = 0, ""
    while k < len(args) and args[k].startswith("-"):
        a = args[k]
        if a in ("-I", "--replace"):
            rep, k = (args[k + 1] if k + 1 < len(args) else "{}"), k + 2
            continue
        if a.startswith(("-I", "-i", "--replace=")):
            rep = a.split("=", 1)[1] if "=" in a else (a[2:] or "{}")
        k += 2 if a in XARGS_VALUE_OPTS else 1
    cmd = list(args[k:]) or ["echo"]
    if not fed:
        return []
    if rep:
        return [" ".join(shlex.quote(t.replace(rep, w)) for t in cmd) for w in fed]
    return [" ".join(shlex.quote(t) for t in [*cmd, *fed])]


def fed_words(calls: Sequence[tuple[str, Sequence[str]]]) -> list[str]:
    """Words producers on the left of a pipe print: echo/printf arguments, find/ls paths."""
    out: list[str] = []
    for name, args in calls:
        if name not in FEEDERS:
            continue
        ops = [a for a in args if not a.startswith("-")][FEEDERS[name] :]
        out += [w for a in ops for w in a.split()]
    return out


def pipelines(
    tokens: Sequence[str], separators: Collection[str]
) -> list[list[list[int]]]:
    """Token indexes of each pipeline's stages; a compound command stays whole (B2)."""
    out: list[list[list[int]]] = []
    stages: list[list[int]] = []
    cur: list[int] = []
    depth = 0
    for i, t in enumerate(tokens):
        depth += (t in COMPOUND_OPEN) - (t in COMPOUND_CLOSE and depth > 0)
        if depth == 0 and t in ("|", "|&"):
            stages, cur = [*stages, cur], []
        elif depth == 0 and t in separators:
            out.append([*stages, cur])
            stages, cur = [], []
        else:
            cur.append(i)
    out.append([*stages, cur])
    return [[st for st in p if st] for p in out if any(p)]
