#!/usr/bin/env python3
"""The for loops of a shell command, for the restate gate: their shape, and the copies of a body that they run.

Split from restate_shell.py to keep that file under the 800-line limit. It calls nothing back in restate_gate.
"""

from __future__ import annotations

import re
import shlex

from restate_shell import VAR_REF, expanded_vars


def loops_closed(parsed: list[list[str]]) -> bool:
    """Every for head has its own do and done, in that order."""
    depth, want = 0, ""
    for argv in parsed:
        word = argv[0] if argv else ""
        if word == "for":
            if want == "do":
                return False
            depth, want = depth + 1, "do"
        elif word == "do":
            if want != "do":
                return False
            want = ""
        elif word == "done":
            if depth == 0 or want == "do":
                return False
            depth -= 1
    return depth == 0 and want == ""


# A loop word the body may get in place of its variable: no blank, quote, glob, $ or brace, so putting it in
# the text gives the shell's own word. Not "=" first: zsh turns an unquoted "=ls" into the path of ls.
LOOP_LITERAL = re.compile(r"[A-Za-z0-9_./:@%+,-][A-Za-z0-9_./:@%+=,-]*")
MAX_LOOP_COMBOS = (
    64  # body copies judged for one segment; more is refused, so the hook stays fast
)


def put_words(segment: str, values: dict[str, str]) -> str:
    """The segment with each $NAME / ${NAME} in `values` replaced by its word, outside single quotes."""
    out: list[str] = []
    quote = ""
    i = 0
    while i < len(segment):
        c = segment[i]
        if quote == "'":
            quote = "" if c == "'" else quote
        elif c == "\\":
            out.append(segment[i : i + 2])
            i += 2
            continue
        elif c == "$":
            ref = VAR_REF.match(segment, i)
            name = (ref.group(1) or ref.group(2) or "") if ref else ""
            if ref and name in values:
                out.append(values[name])
                i = ref.end()
                continue
        elif c in "'\"" and not (quote == '"' and c == "'"):
            quote = "" if quote == c else c
        out.append(c)
        i += 1
    return "".join(out)


LOOP_ASSIGN = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=")


def changed_loops(parsed: list[tuple[str, list[str]]]) -> set[int]:
    """Indexes of for heads whose variable the body sets again: an inner loop of the same name or NAME=…
    ("for r in a; do r=-delete; find . "$r"; done"). Their words no longer say what $r holds."""
    stack: list[tuple[str, int]] = []
    changed: set[int] = set()
    for i, (_, argv) in enumerate(parsed):
        words = argv[1:] if argv[:1] == ["do"] else argv
        if words[:1] == ["for"] and len(words) > 1:
            changed.update(k for name, k in stack if name == words[1])
        set_here = (
            set()
        )  # every leading NAME=value: "x=1 r=-delete find ..." sets r too
        for word in words:
            match = LOOP_ASSIGN.match(word)
            if match is None:
                break
            set_here.add(match.group(1))
        changed.update(k for name, k in stack if name in set_here)
        if argv[:1] == ["for"] and len(argv) > 1:
            stack.append((argv[1], i))
        elif argv[:1] == ["done"] and stack:
            stack.pop()
    return changed


Copies = list[tuple[str, list[str]]]


def expand_loops(
    parsed: list[tuple[str, list[str]]],
) -> list[tuple[str, list[str], Copies | None]]:
    """Each segment with the copies of it a loop runs: one per loop word, the word in place of the variable,
    so "for r in a b; do gh repo view $r; done" can be judged as "gh repo view a" and "gh repo view b".
    Copies is None when the segment uses no loop variable, uses one whose words are not all LOOP_LITERAL or
    that the body sets again, puts a word with "-" in an unquoted variable, or would need more than
    MAX_LOOP_COMBOS copies: then only the segment itself is judged. The caller judges the copies only when
    the segment itself does not pass. The loop shape itself is checked by loops_closed first."""
    changed = changed_loops(parsed)
    stack: list[tuple[str, list[str] | None]] = []
    out: list[tuple[str, list[str], Copies | None]] = []
    for i, (segment, argv) in enumerate(parsed):
        if argv[:1] == ["for"] and len(argv) > 1:
            words = argv[3:]
            literal = i not in changed and all(LOOP_LITERAL.fullmatch(w) for w in words)
            stack.append((argv[1], words if literal else None))
            out.append((segment, argv, None))
            continue
        if argv[:1] == ["done"] and stack:
            stack.pop()
        out.append((segment, argv, loop_copies(segment, dict(stack))))
    return out


def loop_copies(segment: str, bound: dict[str, list[str] | None]) -> Copies | None:
    """The copies of one segment for the loop variables it uses (the inner loop wins in `bound`)."""
    refs = [(n, q) for n, q in expanded_vars(segment) if n in bound]
    if not refs or any(bound[n] is None for n, _ in refs):
        return None
    if any(not q and any("-" in w for w in bound[n] or []) for n, q in refs):
        return None
    combos: list[dict[str, str]] = [{}]
    for name in dict.fromkeys(n for n, _ in refs):
        if len(combos) * len(bound[name] or []) > MAX_LOOP_COMBOS:
            return None  # counted before the copies are made
        combos = [{**c, name: w} for c in combos for w in bound[name] or []]
    copies: Copies = []
    for values in combos:
        text = put_words(segment, values)
        copies.append((text, shlex.split(text)))
    return copies
