#!/usr/bin/env python3
"""Restate gate: lock each turn until the user approves (logic for restate-gate.sh).

Two modes, both called through the wrapper restate-gate.sh:

  prompt (UserPromptSubmit)  decides the state of the turn and stores it per session.
      unlocked: the prompt has "확인 생략", or every line of it has an approval word AND the previous
                reply asked for approval (it holds one of MARKERS).
      locked:   everything else, including an approval mixed with other lines, so a new instruction
                cannot ride through next to "응". The model is told that only reading works.
      unchanged: prompts that start with <task-notification> (a background task finished). They are
                 not the user's words, so the state the user set stays.
  tool (PreToolUse on every tool, and PreSkillShellCommand)  denies a tool in a locked turn unless it
      only reads.

No state file means unlocked: a new session has a new id and no file.
Subagent tool calls carry the parent's session id, so they are gated by the same state.

Off unless the user turned on the plugin option `restate_gate` (the wrapper checks it). The option
`approval_words` (comma separated) replaces the built-in approval words.
State lives in ${CLAUDE_PLUGIN_DATA}/restate-gate/<session>.json. Any error is written to
${CLAUDE_PLUGIN_DATA}/restate-gate.err and the hook passes (fail-open): a broken gate must not stop
every session.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from restate_runs import (  # noqa: E402
    APPLY_SCRIPT,
    DIR_CHANGE,
    PLUGIN_ENV,
    apply_reads,
    runs_only,
)

TAIL_BYTES = 4 * 1024 * 1024  # the previous reply is near the end of the transcript
UNSAFE = re.compile(r"[^\w.-]")

NOTIFICATION = "<task-notification>"
SKIP = "확인 생략"
# The previous reply asked for approval when it has one of these
# (decision block, numbered question, restatement, "진행할까?").
MARKERS = ("내 추천은", "추천:", "이해했어", "이해한", "진행할까")
# The same markers when the reply is written in English, matched without case.
EN_MARKERS = re.compile(
    r"\b(?:i understand|i understood|my recommendation is|recommended:|shall i proceed)",
    re.I,
)
# Markers count only where an approval request sits: the first HEAD_LINES lines (a restatement opens
# the reply), the last TAIL_LINES lines (a decision block or "진행할까?" closes it), and open-task lines
# still waiting for a decision. A marker in the middle of a long report, or on any other open-task line,
# does not ask for approval. Lines are counted without blank lines and without the open-task list.
HEAD_LINES = 10
TAIL_LINES = 20
WAITING = "결정 대기"
# The list head is a line of its own: "열린 작업 (이 세션)", "열린 작업: 없음", "Open tasks (this session)",
# matched after dropping markdown emphasis and a heading mark ("**열린 작업** (이 세션)", "## 열린 작업").
OPEN_TASKS = re.compile(
    r"^(?:#+\s*)?(?:열린 작업|open tasks)\s*(?:\([^)]*\)|:\s*(?:없음|none)?)?\.?$", re.I
)
EMPHASIS = re.compile(r"[*_]")
# Lines of the list under the head: blank, indented, numbered or bulleted.
LIST_ITEM = re.compile(r"^(?:\s*$|\s+\S|\s*(?:\d+[.)]|[-*•])\s)")
TOKEN_SPLIT = re.compile(r"[\s.,!?~…·\"'“”‘’()\[\]{}<>:;/\\|*`-]+")
APPROVAL = re.compile(
    r"(승인(해|할게|한다|이야|해요)?|진행해(줘|라|요|봐)?|진행하자|응+|맞[아어]요?|좋아요?|추천대로|\S*하자)"
)
NEGATION = re.compile(
    r"(^|\s)안(\s|$)|안\s?돼|아니|말고|하지\s?마|하지\s?말|없이|말아|멈춰|보류|취소"
)
# Words that may stand next to an approval word without making the line a new instruction.
FILLERS = frozenset(
    {
        "그럼",
        "바로",
        "지금",
        "네",
        "예",
        "요",
        "너",
        "그렇게",
        "그대로",
        "해",
        "줘",
        "봐",
    }
)
OPTION_NAME = re.compile(
    r"[A-Za-z]|[0-9]+번?"
)  # "a", "(b)", "1번", "2)" once punctuation is split off
SPACED_WORD = re.compile(r"추천\s+대로")  # "추천 대로" is written both ways
GO = "진행"  # approves only as the whole line, or as the last word right after a "~대로" word
BUILTIN_WORDS = "승인·진행해·진행하자·이대로 진행·응·맞아·맞어·좋아·추천대로·하자"

READ_TOOLS = frozenset(
    {
        "Read",
        "Grep",
        "Glob",
        "LSP",
        "ToolSearch",
        "WebSearch",
        "WebFetch",
        "Skill",
        "Agent",
    }
)
READ_TOOL_PREFIXES = ("mcp__context7__",)
PLAIN_COMMANDS = frozenset(
    {
        "cat",
        "head",
        "tail",
        "grep",
        "ls",
        "wc",
        "jq",
        "diff",
        "cmp",
        "stat",
        "date",
        "cd",
        "pwd",
        "echo",
        "true",
        "cut",
        "tr",
        "od",
        "test",
        "[",
    }
)
# Known tools that only print their version for a lone --version (-V for python).
VERSION_COMMANDS = frozenset(
    {
        "python3",
        "python",
        "node",
        "npm",
        "git",
        "gh",
        "uv",
        "bats",
        "rg",
        "fd",
        "jq",
        "yq",
        "ruff",
        "shellcheck",
        "bash",
    }
)
GIT_READ = frozenset(
    {
        "status",
        "log",
        "diff",
        "show",
        "rev-list",
        "ls-remote",
        "fetch",
        "ls-files",
        "ls-tree",
        "rev-parse",
    }
)
# Options that only say where the repository is: --git-dir=X, --work-tree X, ...
GIT_LOCATION = ("--git-dir", "--work-tree")
# A leading NAME=value. Before a command it reaches that program's environment, so only names that
# cannot change what a program loads or runs are allowed there. Alone it only sets a shell variable,
# so only names the shell itself acts on are refused.
ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=.*", re.S)
ENV_FOR_COMMAND = re.compile(
    r"SOS_\w+|CLAUDE_PLUGIN_\w+|LC_\w+|LANG|TZ|NO_COLOR|COLUMNS"
)
SHELL_ACTS_ON = re.compile(
    r"PATH|CDPATH|IFS|ENV|BASH_ENV|SHELLOPTS|BASHOPTS|PS4|PROMPT_COMMAND|HIST\w*"
    r"|HOME|TMPDIR|LD_\w+|DYLD_\w+|GIT_\w+|GH_\w+|PYTHON\w*|\w*PAGER|EDITOR|VISUAL"
)
AWK_UNSAFE = re.compile(r"system|getline|[>|]")
# sos scripts that only read: claude-promote.py status | unowned [--strict]
PROMOTE_SCRIPT = re.compile(r"(^|/)scripts/claude-promote\.py$")
GIT_BRANCH_FLAGS = frozenset(
    {"--show-current", "-a", "--all", "-r", "--remotes", "-v", "-vv", "--list", "-l"}
)
GIT_LIST_ONLY = frozenset(
    {"stash", "worktree"}
)  # read only as "<sub> list" (stash also "show")
GIT_CAT_FILE_FLAGS = frozenset(
    {"-p", "-t", "-s", "-e"}
)  # --textconv/--filters run configured drivers
# Long options that write a file or run a program; git accepts unique prefixes, so match the prefix.
GIT_UNSAFE_PREFIXES = ("--ou", "--up", "--ex")  # --output · --upload-pack · --exec
GH_READ = (
    ("pr", "view"),
    ("pr", "list"),
    ("pr", "checks"),
    ("pr", "diff"),
    ("repo", "view"),
    ("release", "view"),
    ("release", "list"),
    ("issue", "view"),
    ("issue", "list"),
    ("run", "view"),
    ("run", "list"),
)
# gh api sends GET unless one of these sets a method or a request body.
GH_API_WRITE_SHORT = frozenset("XfF")
GH_API_WRITE_LONG = ("--method", "--field", "--raw-field", "--input")
FIND_ACTIONS = frozenset(
    {
        "-exec",
        "-execdir",
        "-ok",
        "-okdir",
        "-delete",
        "-fprint",
        "-fprint0",
        "-fprintf",
        "-fls",
    }
)
# xargs options that take a value (GNU and BSD); the value is attached ("-n1") or the next argument ("-n 1").
XARGS_VALUE_LETTERS = frozenset("nLPsdEIaJRS")
XARGS_VALUE_LONG = frozenset(
    {
        "--max-args",
        "--max-lines",
        "--max-procs",
        "--max-chars",
        "--arg-file",
        "--delimiter",
        "--eof",
        "--replace",
        "--process-slot-var",
    }
)
# sed scripts that only print or substitute. A /regex/ address or s/// part cannot hold another command,
# and the s flags exclude w (write a file) and e (run the pattern space as a command).
SED_ADDR = r"(?:[0-9$]+|/[^/\n]*/)"
SED_PRINT = re.compile(rf"{SED_ADDR}(?:,(?:{SED_ADDR}|[0-9$+]+))?p")
SED_SUB = re.compile(r"s/[^/\n]*/[^/\n]*/[gpI0-9]*")
TEST_FILE = re.compile(r"(^|/)tests/test-[\w.-]+\.(sh|py)$")
SAFE_REDIRECT = re.compile(r"\s*(/dev/null|&[12])(?=[\s;|&]|$)")

LOCKED_NOTICE = (
    "[되짚기 장치] 이 턴은 잠겨 있다({why}). 읽는 일(파일 읽기, 검색, 읽기 전용 셸 명령, 테스트 실행)만 되고 "
    "나머지 도구는 막힌다. 바꾸는 일이 필요하면 이해한 의도, 가리키는 대상, 범위, 완료 조건을 보이고 승인을 구하며 답을 끝낸다. "
    '그 답에 되짚는 문장("이해한"·"이해했어"), 정할 것 묶음의 "내 추천은", 번호 질문의 "추천:", "진행할까" 가운데 '
    '하나가 답 앞 10줄이나 끝 20줄(열린 작업 목록은 빼고 세며, 목록에서는 "결정 대기" 줄만 본다) 안에 있어야 다음 글의 승인이 인정된다(영어로 답하면 "I understand"·"My recommendation is"·"Recommended:"·'
    '"Shall I proceed"). 사용자가 {words} 로 답하면 풀린다. '
    '승인으로 보이는 글인데 풀리지 않았으면 바꾸지 말고 "이해한 대로 진행할까?"라고 묻는다. '
    "바꾸는 것이 없는 질문과 조회에는 바로 답한다."
)
WHY = {
    "new-prompt": "사용자의 새 글이고 승인하는 말이 없다",
    "mixed": "승인하는 말과 다른 내용이 한 글에 섞여 있다. 섞인 내용까지 되짚고 다시 승인받는다",
    "no-marker": "승인하는 말은 있지만 직전 답이 승인을 구하는 답이 아니었다",
}
DENY_REASON = (
    "[되짚기 장치] 막았다: {what}. 이 턴은 잠겨 있어서 사용자의 승인을 받기 전에는 읽는 일만 된다. "
    "우회하지 않는다. 이해한 의도, 가리키는 대상, 범위, 완료 조건을 보이고 승인을 구하며 답을 끝낸다. "
    "사용자가 승인하는 말로 답하면 다음 턴에 풀린다. 읽기만 하는 명령이 막힌 것이면 그 사실을 알린다."
)


def data_path(name: str) -> str:
    """A path under ${CLAUDE_PLUGIN_DATA}, the plugin's own data folder."""
    root = os.environ.get("CLAUDE_PLUGIN_DATA")
    if not root:
        raise RuntimeError("CLAUDE_PLUGIN_DATA is not set")
    return os.path.join(root, name)


def state_path(session: str) -> str:
    return os.path.join(data_path("restate-gate"), f"{UNSAFE.sub('_', session)}.json")


def last_reply(transcript: str) -> str:
    """Text of the last assistant message that has text, joined across its streamed parts."""
    if not transcript or not os.path.isfile(transcript):
        return ""
    size = os.path.getsize(transcript)
    with open(transcript, "rb") as fh:
        fh.seek(max(0, size - TAIL_BYTES))
        raw = fh.read().decode("utf-8", errors="ignore")
    last_id: Any = None
    texts: list[str] = []
    for line in raw.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue  # the first line of the tail may be cut
        if not isinstance(entry, dict) or entry.get("type") != "assistant":
            continue
        msg = entry.get("message") or {}
        parts = [
            c.get("text", "")
            for c in msg.get("content") or []
            if isinstance(c, dict) and c.get("type") == "text"
        ]
        if not any(p.strip() for p in parts):
            continue
        mid = msg.get("id")
        if mid is None or mid != last_id:
            last_id, texts = mid, []
        texts = [*texts, *parts]
    return "".join(texts)


def marker_zone(reply: str) -> str:
    """The parts of the reply where an approval marker counts (see HEAD_LINES)."""
    body: list[str] = []
    waiting: list[str] = []
    in_list = False
    for line in reply.splitlines():
        if OPEN_TASKS.match(EMPHASIS.sub("", line).strip()):
            in_list = True
            continue
        if in_list and LIST_ITEM.match(line):
            waiting = [*waiting, line] if WAITING in line else waiting
            continue
        in_list = False
        body = [*body, line]
    lines = [line for line in body if line.strip()]
    return "\n".join(lines[:HEAD_LINES] + lines[HEAD_LINES:][-TAIL_LINES:] + waiting)


def asks_approval(reply: str) -> bool:
    zone = marker_zone(reply)
    return any(marker in zone for marker in MARKERS) or bool(EN_MARKERS.search(zone))


def tokens_of(text: str) -> list[str]:
    return [token for token in TOKEN_SPLIT.split(text) if token]


def custom_words() -> list[list[str]]:
    """Approval words from the plugin option approval_words, each as its tokens. Empty means built-in."""
    raw = os.environ.get("CLAUDE_PLUGIN_OPTION_APPROVAL_WORDS", "")
    return [
        words
        for words in (tokens_of(entry) for entry in re.split(r"[,\n]", raw))
        if words
    ]


def approval_spans(tokens: list[str], custom: list[list[str]]) -> list[tuple[int, int]]:
    """(start, end) token spans that are approval words. With custom words only those count. Built-in:
    an approval word, or a bare "진행" that ends the line alone or after a "~대로" word ("이대로 진행")."""
    if custom:
        return [
            (i, i + len(words))
            for words in custom
            for i in range(len(tokens) - len(words) + 1)
            if tokens[i : i + len(words)] == words
        ]
    spans = [(i, i + 1) for i, token in enumerate(tokens) if APPROVAL.fullmatch(token)]
    if tokens and tokens[-1] == GO:
        if len(tokens) == 1:
            spans = [*spans, (0, 1)]
        elif tokens[-2].endswith("대로"):
            spans = [*spans, (len(tokens) - 2, len(tokens))]
    return spans


def line_kind(line: str, custom: list[list[str]]) -> str:
    """ "full" when the line is only approval words, fillers and option names; "part" when it has an
    approval word next to other words; "none" when it has none or a negation."""
    if NEGATION.search(line):
        return "none"
    tokens = tokens_of(line)
    spans = approval_spans(tokens, custom)
    if not spans:
        return "none"
    covered = {i for start, end in spans for i in range(start, end)}
    rest = [t for i, t in enumerate(tokens) if i not in covered]
    return (
        "full"
        if all(t in FILLERS or OPTION_NAME.fullmatch(t) for t in rest)
        else "part"
    )


def approval(prompt: str, custom: list[list[str]]) -> str:
    """ "all" when every non-empty line is only an approval, "mixed" when an approval stands next to
    other words or other lines, "none" otherwise."""
    lines = [
        SPACED_WORD.sub("추천대로", line)
        for line in prompt.splitlines()
        if line.strip()
    ]
    kinds = [line_kind(line, custom) for line in lines]
    if all(kind == "full" for kind in kinds) and kinds:
        return "all"
    return "none" if all(kind == "none" for kind in kinds) else "mixed"


def decide(
    prompt: str, transcript: str, custom: list[list[str]]
) -> tuple[str, str] | None:
    """(state, reason) for this prompt, or None when the prompt is not the user's words."""
    if prompt.lstrip().startswith(NOTIFICATION):
        return None
    if SKIP in prompt:
        return "unlocked", "skip"
    kind = approval(prompt, custom)
    if kind != "all":
        return "locked", "mixed" if kind == "mixed" else "new-prompt"
    if asks_approval(last_reply(transcript)):
        return "unlocked", "approved"
    return "locked", "no-marker"


def run_prompt(data: dict[str, Any]) -> None:
    custom = custom_words()
    verdict = decide(
        str(data.get("prompt") or ""), str(data.get("transcript_path") or ""), custom
    )
    if verdict is None:
        return
    state, reason = verdict
    path = state_path(str(data.get("session_id") or "unknown"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(
            {
                "state": state,
                "reason": reason,
                "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            },
            fh,
        )
    os.replace(tmp, path)
    if state == "locked":
        words = "·".join(" ".join(w) for w in custom) if custom else BUILTIN_WORDS
        notice = LOCKED_NOTICE.format(why=WHY[reason], words=words)
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "UserPromptSubmit",
                        "additionalContext": notice,
                    }
                },
                ensure_ascii=False,
            )
        )


def split_command(command: str) -> list[str] | None:
    """Segments between unquoted ; & | and newlines. None when the command can write a file or run other code:
    a redirect to anything but /dev/null or a file descriptor, $( ), backticks, a here-document, a subshell."""
    segments: list[str] = []
    buf: list[str] = []
    quote = ""
    i, n = 0, len(command)
    while i < n:
        c = command[i]
        if quote == "'":
            buf.append(c)
            quote = "" if c == "'" else quote
        elif c == "`" or (c == "$" and command[i + 1 : i + 2] == "("):
            return None
        elif c == "\\" and i + 1 < n:
            buf.extend((c, command[i + 1]))
            i += 1
        elif quote == '"':
            buf.append(c)
            quote = "" if c == '"' else quote
        elif c in "'\"":
            quote = c
            buf.append(c)
        elif c == "&" and command[i + 1 : i + 2] == ">":
            pass  # "&>" — the redirect itself is judged on the next character
        elif c == ">":
            target = SAFE_REDIRECT.match(command, i + 1)
            if not target:
                return None
            if buf and buf[-1].isdigit() and (len(buf) == 1 or buf[-2].isspace()):
                buf.pop()  # the file descriptor number glued to the redirect ("2>")
            buf.append(" ")
            i = target.end() - 1
        elif c == "<":
            if command[i + 1 : i + 2] in ("<", "("):
                return None
            buf.append(" ")
        elif c in "()":
            return None
        elif c in ";|&\n":
            segments.append("".join(buf))
            buf = []
        else:
            buf.append(c)
        i += 1
    if quote:
        return None
    return [*segments, "".join(buf)]


def short_flag(arg: str, letters: str) -> bool:
    return (
        arg.startswith("-")
        and not arg.startswith("--")
        and any(ch in arg for ch in letters)
    )


def git_reads(args: list[str]) -> bool:
    rest = list(args)
    while rest and (
        rest[0] in ("-C", "--no-pager", *GIT_LOCATION)
        or rest[0].split("=", 1)[0] in GIT_LOCATION
    ):
        rest = rest[2:] if rest[0] in ("-C", *GIT_LOCATION) else rest[1:]
    if not rest:
        return False
    sub, opts = rest[0], rest[1:]
    if any(o.startswith(GIT_UNSAFE_PREFIXES) for o in opts):
        return False
    flags = [o for o in opts if o.startswith("-")]
    if sub == "branch":
        listing = (
            "--list" in opts or "-l" in opts
        )  # then the other words are name patterns
        return all(o in GIT_BRANCH_FLAGS for o in flags) and (
            listing or len(flags) == len(opts)
        )
    if sub in GIT_LIST_ONLY:
        reads = ("list", "show") if sub == "stash" else ("list",)
        return bool(opts) and opts[0] in reads
    if sub == "cat-file":
        return (
            all(o in GIT_CAT_FILE_FLAGS for o in flags) and len(opts) - len(flags) == 1
        )
    if sub == "remote":
        return opts == ["-v"] or (opts[:1] == ["get-url"] and len(opts) == 2)
    if sub == "check-ignore":
        return "--stdin" not in opts
    return sub in GIT_READ


def awk_reads(args: list[str]) -> bool:
    """awk with only -F and -v options and a program that cannot run a command or write a file."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        arg = args[i]
        if arg in ("-F", "-v"):
            i += 2
        elif arg.startswith(("-F", "-v")):
            i += 1
        else:
            return False  # -f runs a program file, -i inplace edits, the rest is not needed to read
    return i < len(args) and not AWK_UNSAFE.search(args[i])


def assignments_read(argv: list[str], moved: bool = False) -> bool:
    """Leading NAME=value words: judge what they set, then the command after them."""
    names: list[str] = []
    rest = list(argv)
    while rest and (match := ASSIGNMENT.fullmatch(rest[0])):
        names = [*names, match.group(1)]
        rest = rest[1:]
    if not rest:
        return not any(SHELL_ACTS_ON.fullmatch(name) for name in names)
    plugin_env = any(PLUGIN_ENV.fullmatch(name) for name in names)
    return all(ENV_FOR_COMMAND.fullmatch(name) for name in names) and reads_only(
        rest, moved, plugin_env
    )


def gh_api_reads(args: list[str]) -> bool:
    for arg in args:
        if arg.startswith("--"):
            if arg.startswith(GH_API_WRITE_LONG):
                return False
        elif arg.startswith("-") and arg[1:2] in GH_API_WRITE_SHORT:
            return False
    return True


def sed_reads(args: list[str]) -> bool:
    """sed -n with a print script, or sed with one substitution, then file names only."""
    if args[:1] == ["-n"]:
        script, files = args[1:2], args[2:]
        ok = bool(script) and bool(SED_PRINT.fullmatch(script[0]))
    else:
        script, files = args[:1], args[1:]
        ok = bool(script) and bool(SED_SUB.fullmatch(script[0]))
    return ok and not any(a.startswith("-") for a in files)


def xargs_command(args: list[str]) -> list[str] | None:
    """The command xargs would run, after its options. None when an option is missing its value."""
    i = 0
    while i < len(args) and args[i].startswith("-") and args[i] != "-":
        arg = args[i]
        i += 1
        if arg == "--":
            break
        if arg.startswith("--"):
            if "=" not in arg and arg in XARGS_VALUE_LONG:
                if i >= len(args):
                    return None
                i += 1
            continue
        for pos, letter in enumerate(arg[1:], start=1):
            if letter in XARGS_VALUE_LETTERS:
                if pos == len(arg) - 1:  # value is the next argument
                    if i >= len(args):
                        return None
                    i += 1
                break
    return args[i:]


def reads_only(argv: list[str], moved: bool = False, plugin_env: bool = False) -> bool:
    """True when this one command is on the pass list. moved and plugin_env go to runs_only."""
    cmd, args = argv[0], argv[1:]
    if ASSIGNMENT.fullmatch(cmd):
        return assignments_read(argv, moved)
    if cmd in PLAIN_COMMANDS:
        return True
    if cmd in VERSION_COMMANDS and (
        args == ["--version"] or (args == ["-V"] and cmd.startswith("python"))
    ):
        return True
    if cmd == "rg":
        return not any(a.startswith(("--pre", "--hostname-bin")) for a in args)
    if cmd == "fd":
        return not any(a.startswith("--exec") or short_flag(a, "xX") for a in args)
    if cmd == "sort":
        return not any(a.startswith("--output") or short_flag(a, "o") for a in args)
    if cmd == "uniq":
        return all(
            a.startswith("-") for a in args
        )  # a second file name would be written
    if cmd == "sed":
        return sed_reads(args)
    if cmd == "awk":
        return awk_reads(args)
    if cmd == "find":
        return not any(a in FIND_ACTIONS for a in args)
    if cmd == "crontab":
        return args == ["-l"]
    if cmd == "command":
        return len(args) >= 2 and args[0] in (
            "-v",
            "-V",
        )  # without -v, "command" runs its argument
    if cmd == "git":
        return git_reads(args)
    if cmd == "gh":
        if args[:2] == ["auth", "status"]:
            return not any(a in ("-t", "--show-token") for a in args[2:])
        if args[:1] == ["api"]:
            return gh_api_reads(args[1:])
        return tuple(args[:2]) in GH_READ or (len(args) >= 2 and args[0] == "search")
    if cmd == "xargs":
        inner = xargs_command(args)
        return inner is not None and (
            not inner or reads_only(inner, moved, plugin_env)
        )  # no command means echo
    if cmd == "python3" and args[:1] and PROMOTE_SCRIPT.search(args[0]):
        return args[1:2] in (["status"], ["unowned"]) and args[2:] in ([], ["--strict"])
    if cmd == "bash" and args[:1] and APPLY_SCRIPT.search(args[0]):
        return apply_reads(args[1:])
    if runs_only(argv, moved, plugin_env):
        return True
    if cmd in ("bash", "python3"):
        suffix = ".sh" if cmd == "bash" else ".py"
        return (
            len(args) == 1
            and args[0].endswith(suffix)
            and bool(TEST_FILE.search(args[0]))
        )
    return False


def blocked_part(command: str) -> str | None:
    """The part of a shell command that is not read-only, or None when the whole command only reads."""
    segments = split_command(command)
    if segments is None:
        return "파일로 내보내기(>), $( ), 백틱, 여기 문서(<<), 괄호 가운데 하나가 든 셸 명령"
    parsed: list[tuple[str, list[str]]] = []
    for segment in segments:
        try:
            parsed.append((segment, shlex.split(segment)))
        except ValueError:
            return f"해석할 수 없는 셸 명령 `{segment.strip()[:80]}`"
    # any word naming cd/pushd/popd counts, even after NAME=value: relative paths then mean another folder
    moved = any(DIR_CHANGE.intersection(argv) for _, argv in parsed)
    for segment, argv in parsed:
        if argv and not reads_only(argv, moved):
            return f"셸 명령 `{segment.strip()[:80]}`"
    return None


def blocked(tool: str, tool_input: dict[str, Any]) -> str | None:
    """What to name in the deny reason, or None when the tool may run in a locked turn."""
    if tool in READ_TOOLS or tool.startswith(READ_TOOL_PREFIXES):
        return None
    if tool in ("Bash", "PowerShell"):
        return blocked_part(str(tool_input.get("command") or ""))
    return f"{tool} 도구"


def stealth_running(cwd: Any, session: str) -> bool:
    """True while an unpaused stealth run of this session drives the branch at `cwd`.

    The run started after the person approved it, and its Stop-hook turns are
    not user prompts, so the lock of the last prompt does not apply (D8).
    """
    if not isinstance(cwd, str) or not os.path.isdir(cwd):
        return False
    sys.path.insert(
        0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
    )
    from sos_stealth import active, load  # pyright: ignore[reportMissingImports]

    found = load(Path(cwd))
    return bool(
        bool(session)
        and found
        and active(found[1])
        and found[1].get("session_id") == session
    )


def run_tool(data: dict[str, Any]) -> None:
    path = state_path(str(data.get("session_id") or "unknown"))
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as fh:
        if json.load(fh).get("state") != "locked":
            return
    if stealth_running(data.get("cwd"), str(data.get("session_id") or "")):
        return
    cwd = data.get("cwd")
    if isinstance(cwd, str) and os.path.isdir(cwd):
        os.chdir(
            cwd
        )  # relative paths in the command are resolved where the shell runs it
    tool_input = data.get("tool_input")
    what = blocked(
        str(data.get("tool_name") or ""),
        tool_input if isinstance(tool_input, dict) else {},
    )
    if what is None:
        return
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": DENY_REASON.format(what=what),
                }
            },
            ensure_ascii=False,
        )
    )


def log_error(mode: str, exc: Exception) -> None:
    try:
        err = data_path("restate-gate.err")
        os.makedirs(os.path.dirname(err) or ".", exist_ok=True)
        with open(err, "a", encoding="utf-8") as fh:
            fh.write(
                f"{time.strftime('%Y-%m-%dT%H:%M:%S%z')} {mode or '?'}: {type(exc).__name__}: {exc}\n"
            )
    except Exception:  # nowhere to write: stay silent, the hook still passes
        pass


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        data = json.loads(sys.stdin.read())
        if not isinstance(data, dict):
            raise ValueError("hook input is not a JSON object")
        {"prompt": run_prompt, "tool": run_tool}[mode](data)
    except Exception as exc:  # fail-open: record the cause, never block
        log_error(mode, exc)


main()
