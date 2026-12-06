from __future__ import annotations

# Shells that read their script from input, for the test-lock hook (E8, 0.4.4).
#
# `bash <<< "rm x"`, `echo 'rm x' | sh`, `. <(echo 'rm x')` and `su <<< …`
# run text the shell reads, not a file the hook can see. sos_shell asks
# reads_input() about each command and, when one reads its script that way
# or when input reaches anything that runs text (a shell, eval, source),
# judges script_texts() of the command as scripts of their own.

import re
from collections.abc import Sequence

from sos_shell_cmds import SHELL_VALUE_OPTS
from sos_shell_subst import decode

INPUT_SHELLS = frozenset(
    {"bash", "sh", "zsh", "dash", "ksh", "fish", "ash", "mksh", "rbash"}
    | {"csh", "tcsh", "yash", "posh", "oksh", "su", "source", "."}
)
STDIN_FILES = frozenset({"/dev/stdin", "/dev/fd/0", "-"})
# a word a shell may run as a command: it has a space, an operator or an expansion
SCRIPT_LIKE_RE = re.compile(r"[\s;&|<>()`${}\\]")
HERE_STRING_RE = re.compile(r"^\d*<<<")


def runs_text(name: str) -> bool:
    """True for a command that runs text as shell code: a shell, eval, source."""
    return name in INPUT_SHELLS or name == "eval" or name.startswith("$")


def reads_input(name: str, args: Sequence[str], stdin: str) -> bool:
    """True when shell `name` (without -c) reads its script from input.

    `args` are its arguments without redirects; `stdin` is what `<` feeds it.
    A word operand is a script file, unless it is the input itself or a
    process substitution. Bundled options ending in o take a value (-euo x).
    """
    if not (name in INPUT_SHELLS or name.startswith("$")):
        return False
    if stdin.startswith("<(") or name == "su":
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
