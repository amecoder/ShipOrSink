from __future__ import annotations

# sed scripts and awk programs, read for the files they write.
#
# sed: the file operands of the w/W/r/R commands and the s///w flag are
# targets, and the text of an e command is scanned for path-like fragments;
# the rest of the script (patterns, replacements) is not a path. awk: the
# expression after `>`, `>>` is a file target; the command strings after `|`
# and `|&`, before `| getline` and inside system() are scanned for
# fragments. String literals are concatenated and variables resolved from
# -v, operand assignments (`f=tests/x`) and `name = "..."` in the program.
# Script files (sed -f, awk -f) are not read.

import os
import re
from collections.abc import Sequence

from sos_shell_cmds import Call, Target, fragments, operands, option_values, targets

SED_VALUE_OPTS = frozenset(
    {"-e", "-f", "-l", "--expression", "--file", "--line-length"}
)
SED_S_FLAGS = frozenset("gpIiMme0123456789")
SED_FILE_CMDS = frozenset("wWrR")
AWK_VALUE_OPTS = frozenset(
    {"-F", "-v", "-f", "-i", "-l", "-E"}
    | {"--field-separator", "--assign", "--file", "--include", "--load", "--exec"}
)
AWK_STR = r'"(?:[^"\\]|\\.)*"'
AWK_PART_RE = re.compile(r"\s*\(?\s*(?:(" + AWK_STR + r")|([A-Za-z_]\w*)\b(?!\s*\())")
AWK_SET_RE = re.compile(r"\b([A-Za-z_]\w*)\s*=(?!=)\s*(" + AWK_STR + r")")
AWK_VAR_RE = re.compile(r"^([A-Za-z_]\w*)=(.*)$", re.DOTALL)
AWK_SYSTEM_RE = re.compile(r"\bsystem\s*\(")
AWK_GETLINE_RE = re.compile(
    r"((?:" + AWK_STR + r"|[A-Za-z_]\w*)(?:\s*(?:" + AWK_STR + r"|[A-Za-z_]\w*))*)"
    r"\s*\|&?\s*getline"
)
AWK_INCLUDE_RE = re.compile(r"@include\s+\"([^\"]*)\"")
INPLACE_NAMES = frozenset({"inplace", "inplace.awk"})


def skip_delimited(text: str, i: int, delim: str) -> int:
    """Index after the unescaped `delim` closing the part that starts at `i`."""
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == delim:
            return i + 1
        i += 1
    return i


def line_end(text: str, i: int) -> int:
    end = text.find("\n", i)
    return len(text) if end < 0 else end


def sed_s_command(text: str, i: int) -> tuple[int, str | None]:
    """(index after an s command at text[i], its w file or None)."""
    if i + 1 >= len(text):
        return len(text), None
    d = text[i + 1]
    i = skip_delimited(text, i + 2, d)
    i = skip_delimited(text, i, d)
    while i < len(text) and text[i] in SED_S_FLAGS:
        i += 1
    if i < len(text) and text[i] == "w":
        end = line_end(text, i + 1)
        return end, text[i + 1 : end].strip()
    return i, None


def sed_parts(script: str) -> tuple[list[str], list[str]]:
    """(file operands, e command texts) of one sed script."""
    files: list[str] = []
    runs: list[str] = []
    i = 0
    while i < len(script):
        ch = script[i]
        if ch in "/\\":  # an address: /re/ or \cREc
            start = i + 1 if ch == "/" else i + 2
            i = skip_delimited(
                script, start, "/" if ch == "/" else script[i + 1 : i + 2]
            )
        elif ch in "sy":
            i, w = sed_s_command(script, i)
            files += [w] if ch == "s" and w else []
        elif ch in SED_FILE_CMDS or ch == "e":
            end = line_end(script, i + 1)
            arg = script[i + 1 : end].strip()
            (files if ch != "e" else runs).append(arg)
            i = end
        elif ch in "aic#":  # text or a comment to the end of the line
            i = line_end(script, i + 1)
        elif ch in ":btT":  # a label ends at `;` or the end of the line
            semi = script.find(";", i + 1)
            i = min(line_end(script, i + 1), semi if semi >= 0 else len(script))
        else:
            i += 1
    return [f for f in files if f], runs


def sed_targets(c: Call) -> list[Target]:
    """Files a sed script writes or reads by name, fragments of its e commands."""
    scripts = option_values(c.args, "-e", "--expression")
    if not scripts and not option_values(c.args, "-f", "--file"):
        scripts = operands(c.args, SED_VALUE_OPTS)[:1]
    out: list[Target] = []
    for s in scripts:
        files, runs = sed_parts(s)
        out += targets(files, c.bases) + fragments(runs, c.bases)
    return out


def awk_string(literal: str) -> str:
    return re.sub(r"\\(.)", r"\1", literal[1:-1])


def awk_expr(text: str, i: int, names: dict[str, str]) -> str | None:
    """Concatenated value of the strings and known variables starting at text[i]."""
    parts: list[str] = []
    while (m := AWK_PART_RE.match(text, i)) is not None:
        if m.group(1):
            parts.append(awk_string(m.group(1)))
        elif m.group(2) == "getline":
            break
        elif m.group(2) in names:
            parts.append(names[m.group(2)])
        i = m.end()
    return "".join(parts) or None


def awk_redirects(program: str) -> list[tuple[str, int]]:
    """(operator, index after it) for each `>`, `>>`, `|`, `|&` outside strings."""
    out: list[tuple[str, int]] = []
    i = 0
    while i < len(program):
        ch = program[i]
        if ch == '"':
            i = skip_delimited(program, i + 1, '"')
            continue
        if ch == ">" and program[i + 1 : i + 2] != "=":
            n = 2 if program[i + 1 : i + 2] == ">" else 1
            out.append((">", i + n))
            i += n
            continue
        if ch == "|" and program[i + 1 : i + 2] != "|":
            n = 2 if program[i + 1 : i + 2] == "&" else 1
            out.append(("|", i + n))
            i += n
            continue
        i += 1
    return out


def awk_names(c: Call, program: str, ops: Sequence[str]) -> dict[str, str]:
    """Variables set by -v, operand assignments and `name = "..."` in the program."""
    names: dict[str, str] = {}
    for v in [*option_values(c.args, "-v", "--assign"), *ops]:
        if m := AWK_VAR_RE.match(v):
            names[m.group(1)] = m.group(2)
    for m in AWK_SET_RE.finditer(program):
        names.setdefault(m.group(1), awk_string(m.group(2)))
    return names


def awk_program_targets(program: str, names: dict[str, str], c: Call) -> list[Target]:
    """Files an awk program writes, fragments of the commands it runs."""
    files: list[str] = []
    runs: list[str] = []
    for op, i in awk_redirects(program):
        value = awk_expr(program, i, names)
        if value:
            (files if op == ">" else runs).append(value)
    for m in AWK_SYSTEM_RE.finditer(program):
        runs += [v for v in [awk_expr(program, m.end(), names)] if v]
    for m in AWK_GETLINE_RE.finditer(program):
        runs += [v for v in [awk_expr(m.group(1), 0, names)] if v]
    return targets(files, c.bases) + fragments(runs, c.bases)


def awk_targets(c: Call) -> list[Target]:
    """Targets of an awk program, and the files `-i inplace` rewrites."""
    ops = operands(c.args, AWK_VALUE_OPTS)
    from_file = option_values(c.args, "-f", "--file") or option_values(
        c.args, "-E", "--exec"
    )
    program, files = ("", ops) if from_file else ((ops or [""])[0], ops[1:])
    out = awk_program_targets(program, awk_names(c, program, files), c)
    includes = option_values(c.args, "-i", "--include")
    includes += AWK_INCLUDE_RE.findall(program)
    if INPLACE_NAMES & {os.path.basename(x) for x in includes}:
        out += targets([f for f in files if not AWK_VAR_RE.match(f)], c.bases)
    return out
