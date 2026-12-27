#!/usr/bin/env python3
"""Restate gate: lock each turn until the user approves (logic for restate-gate.sh).

Two modes, both called through the wrapper restate-gate.sh:

  prompt (UserPromptSubmit)  decides the state of the turn and stores it per session.
      unlocked: the prompt has "확인 생략" (or starts with "skip restate" / "skip approval", any case), or every line of it has an approval word AND the previous
                reply asked for approval (it holds one of MARKERS).
      unlocked too: the prompt carries a signed ticket for a document the user approved on the machine that
                hands out work (orch_ticket.py; only when the plugin option orch_public_key is set).
      locked:   everything else, including an approval mixed with other lines, so a new instruction
                cannot ride through next to "응". The model is told that only reading works.
      unchanged: prompts that start with <task-notification> (a background task finished). They are
                 not the user's words, so the state the user set stays.
  tool (PreToolUse on every tool, and PreSkillShellCommand)  denies a tool in a locked turn unless it
      only reads.

No state file means unlocked: a new session has a new id and no file.
Subagent tool calls carry the parent's session id, so they are gated by the same state.

Off unless the user turned on the plugin option `restate_gate` (the wrapper checks it). The option
`approval_words` (comma separated) replaces the built-in approval words. Approval words are matched
without case, so English ones work typed as "Yes" or "LGTM".
State lives in ${CLAUDE_PLUGIN_DATA}/restate-gate/<session>.json. Any error is written to
${CLAUDE_PLUGIN_DATA}/restate-gate.err and the hook passes (fail-open): a broken gate must not stop
every session. Two errors deny instead (fail-closed), since a locked turn would otherwise open: a state
file that is there but cannot be read as a JSON object, and an error while judging a tool in a locked turn.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import signal
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parent.parent / "scripts"))
from sos_option import option  # noqa: E402  # sys.path above  # pyright: ignore[reportMissingImports]  # a sibling in scripts/
from restate_runs import (  # noqa: E402
    APPLY_SCRIPT,
    DIR_CHANGE,
    PLUGIN_ENV,
    apply_reads,
    runs_only,
)
from restate_state import (  # noqa: E402
    emit,
    is_unlocked,
    log_error,
    session_of,
    state_path,
    write_state,
)
from orch_ticket import accept, from_session, mid_turn, not_the_user, notice as ticket_notice, public_key  # noqa: E402  # sys.path above
from restate_choice import offered_options, picks_offered  # noqa: E402  # sys.path above
from restate_shell import (  # noqa: E402
    arith_test_safe,
    awk_reads,
    date_reads,
    expand_loops,
    expanded_vars,
    gh_api_reads,
    gh_auth_status_reads,
    git_reads,
    glob_words,
    loops_closed,
    sed_reads,
    short_flag,
    CHECKED,
    checked_reads,
    search_reads,
    split_command,
    xargs_command,
)

TAIL_BYTES = 4 * 1024 * 1024  # the previous reply is near the end of the transcript

# Prompts the app sends, not the user: a background task finished, a linked session ended its turn, CI news.
# The two newer tags count only as a whole "<tag>…</tag>" prompt, so a user line that opens with one is judged.
NOTIFICATION = "<task-notification>"
APP_EVENT = re.compile(
    r"\s*<(side-sessions-event|ci-monitor-event)>(?:(?!<(?:side-sessions-event|ci-monitor-event)>).)*</\1>\s*",
    re.S,
)


def from_app(prompt: str) -> bool:
    """True when the app, not the user, wrote this prompt."""
    return prompt.lstrip().startswith(NOTIFICATION) or bool(APP_EVENT.fullmatch(prompt))

SKIP = "확인 생략"
# English "확인 생략": the prompt starts with "skip restate" or "skip approval" as whole words, any case.
# Only at the start, so a sentence that mentions it ("do not skip restate", "explain how to skip approval")
# stays locked. Accepted limit: a prompt that opens with the phrase to talk about it ("skip approval step
# in the PR workflow …") unlocks too.
EN_SKIP = re.compile(r"skip\s+(?:restate|approval)(?![\w-])", re.I)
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
# still waiting for a decision with the keyword lines indented right under them ("추천: 올린다"). A marker
# in the middle of a long report, or on any other open-task line, does not ask for approval. Lines are counted without blank lines and without the open-task list.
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
# A numbered or bulleted item of the list, and a keyword line under one (the output style's 「열쇠말 줄」).
LIST_HEAD = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s")
KEY_LINE = re.compile(r"^\s+(?:정할 것|추천|왜|뒤|같은 일):")
# The item's own state paren, and a 추천 keyword at the head of a keyword line or after its ` / `·` · ` parting.
WAITING_PAREN = re.compile(r"\(\s*결정 대기\s*\)")
KEY_PICK = re.compile(r"(?:^\s+|\s[/·]\s)추천:")
TOKEN_SPLIT = re.compile(r"[\s.,!?~…·\"'“”‘’()\[\]{}<>:;/\\|*`-]+")
# ㅇㅇ, dmd (응) and tmddls (승인) are the same words typed with the keyboard left in the other layout.
# "~자" words are a fixed list, not any word ending in 하자: "중지하자", "생략하자", "롤백하자" or a negation
# written as one word ("진행안하자") are other instructions. One that is missing only keeps the turn locked.
APPROVAL = re.compile(
    r"(승인(해|할게|한다|이야|해요)?|진행해(줘|라|요|봐)?|진행하자|응+|맞[아어]요?|좋아요?|추천대로"
    r"|하자|시작하자|만들자|가자|ㅇㅇ+|dmd|tmddls|굿|어+|그래요?|그러자)"
)
NEGATION = re.compile(
    r"(^|\s)안(\s|$)|안\s?돼|아니|말고|하지\s?마|하지\s?말|없이|말아|멈춰|보류|취소"
)
# English approval: single words, and phrases as token tuples (the apostrophe of "let's" splits it).
# "go", "right" and "fine" alone are left out: they are as often a new instruction or a reaction.
EN_WORDS = frozenset(
    {"yes", "yep", "yeah", "ok", "okay", "sure", "good", "approve", "approved", "proceed", "lgtm", "agreed", "continue"}
)
EN_PHRASES = (
    ("go", "ahead"),
    ("sounds", "good"),
    ("looks", "good"),
    ("do", "it"),
    ("let", "s", "go"),
    ("lets", "go"),
    ("let", "s", "do", "it"),
    ("lets", "do", "it"),
    ("as", "recommended"),
)
# English words that turn an approval into a condition or a refusal: "yes but …", "no wait", "not yet".
EN_NEGATION = re.compile(
    r"\b(?:no|not|don[’']?t|wait|stop|hold|cancel|instead|but|without|never)\b", re.I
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
        "please",
        "then",
    }
)
OPTION_NAME = re.compile(
    r"[A-Za-z]|[0-9]+번?"
)  # "a", "(b)", "1번", "2)" once punctuation is split off
# Words naming which numbered item the line answers: "확인 1 맞어", "정할 것 1번 응", "질문 2 추천대로".
OPTION_LABELS = frozenset({"확인", "질문", "정할", "것"})
SPACED_WORD = re.compile(r"추천\s+대로")  # "추천 대로" is written both ways
GO = "진행"  # approves only as the whole line, or as the last word right after a "~대로" word or a GO_LEADS word
GO_LEADS = frozenset({"이어서", "계속", "이대로"})
# The only words a GO_LEADS word joins: "이대로 가자", "계속 하자", "이어서 만들자", "이어서 진행해"
GO_APPROVAL = re.compile(r"진행해(줘|라|요|봐)?|진행하자|하자|시작하자|가자|만들자")
# The list people see (lock notice, plugin.json, README). tests/test-restate-gate.sh S9 checks that every
# word in it unlocks and that plugin.json and README carry the same text.
BUILTIN_WORDS = (
    "승인·승인해·tmddls·진행해·진행하자·이대로 진행·이어서 진행·계속 진행·응·어·ㅇㅇ·dmd·그래·그러자·맞아·맞어·좋아·굿·추천대로·하자·시작하자·만들자·가자"
    "·yes·yep·yeah·ok·okay·sure·good·approve·approved·proceed·lgtm·agreed·continue"
    "·go ahead·sounds good·looks good·do it·let's go·let's do it·as recommended"
)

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
        "ListAgents",
        "CronList",  # lists scheduled prompts; CronCreate and CronDelete stay locked
        # the desktop app's task list and next-step box: they only draw on screen. Exact names,
        # not the mcp__ccd_turn__ prefix, so a tool added there later is not opened unseen
        "mcp__ccd_turn__update_plan",
        "mcp__ccd_turn__wrap_up",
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
        "cd",
        "pwd",
        "echo",
        "true",
        "cut",
        "tr",
        "od",
        "test",
        "[",
        "readlink",
        "realpath",
        "basename",
        "dirname",
        "which",
        "pgrep",
        "ps",
    }
)
# An absolute path into these folders names the same program as its bare name ("/usr/bin/grep").
SYSTEM_BIN = re.compile(r"/(?:usr/)?bin/([\w.+-]+)")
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
        "claude",
    }
)
# A leading NAME=value. Before a command it reaches that program's environment, so only names that
# cannot change what a program loads or runs are allowed there. Alone it only sets a shell variable,
# so only names the shell itself acts on are refused.
ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=.*", re.S)
ENV_FOR_COMMAND = re.compile(r"SOS_\w+|CLAUDE_PLUGIN_\w+|LC_\w+|LANG|TZ|NO_COLOR")
SHELL_ACTS_ON = re.compile(
    r"PATH|CDPATH|IFS|ENV|BASH_ENV|SHELLOPTS|BASHOPTS|PS4|PROMPT_COMMAND|HIST\w*"
    r"|HOME|TMPDIR|LD_\w+|DYLD_\w+|GIT_\w+|GH_\w+|PYTHON\w*|\w*PAGER|EDITOR|VISUAL"
    r"|PWD|OLDPWD|RIPGREP_CONFIG_PATH|PYTEST_\w+|XDG_\w+|NODE_OPTIONS"
    r"|path|cdpath|fpath|module_path|manpath"  # zsh ties these to PATH, CDPATH, ...
    r"|FPATH|MODULE_PATH|MANPATH|ZDOTDIR|READNULLCMD|NULLCMD|LESSOPEN|LESSCLOSE|GCONV_PATH"
    # read by the tools on the pass list once already exported: "UV_INDEX_URL=x; uv run ..." would reach uv
    r"|UV_\w+|MYPY\w*|AWK\w*|JQ_\w+|\w*_proxy|\w*_PROXY|SSL_\w+|REQUESTS_CA_BUNDLE|CURL_CA_BUNDLE"
    # integer specials: zsh evaluates a value given to them as arithmetic, where NAME[$(cmd)] runs cmd
    r"|SECONDS|RANDOM|SRANDOM|LINENO|OPTIND|OPTARG|COLUMNS|LINES|SHLVL|TMOUT|KEYTIMEOUT|SAVEHIST|MAILCHECK"
    r"|LISTMAX|DIRSTACKSIZE|BAUD|ERRNO|TRY_BLOCK_\w+|ZLE_\w+|EPOCH\w*|BASH_\w+"
)
# A value with [ or ( can be arithmetic with a subscript or a math function once zsh evaluates it (an integer
# special such as FUNCNEST or UID, or a typeset -i variable from the user's rc file), so values and loop words
# with them are refused whatever the name.
VALUE_UNSAFE = re.compile(r"[\[(]")
MAX_COMMAND = (
    16 * 1024
)  # longer commands are refused in a locked turn: judging them could outrun the hook
JUDGE_SECONDS = (
    3.0  # the hook's timeout is 5 s; a judgment still running at 3 s denies instead
)
PROMPT_UNJUDGED = "[되짚기 장치] 이 글을 판정하지 못해 막았다. 직전 턴의 승인이 그대로 남지 않게 하려는 것이다. 다시 보내 줘."
STATE_WRITE_FAILED = (
    "[되짚기 장치] 이 글의 잠금 상태를 저장하지 못해 글을 막았다. 직전 턴의 승인이 그대로 남지 않게 하려는 것이다. "
    "{folder} 폴더에 쓸 수 있는지 확인한 뒤 다시 보내 줘."
)
# A $NAME the shell expands before the program sees it. Programs whose options are checked may only get the
# plugin's own folders and $PWD this way: "x=-delete; find . $x" hides an option otherwise.
ARG_VARS = re.compile(r"SOS_\w*|CLAUDE_PLUGIN_\w*|PWD")
# "for NAME in WORDS; do COMMAND; done" is split into these segments. while/until run their condition as a
# command and are not read here.
LOOP_WORDS = frozenset({"for", "do", "done"})
LOOP_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# sos scripts that only read: claude-promote.py status | unowned [--strict]
PROMOTE_SCRIPT = re.compile(r"(^|/)scripts/claude-promote\.py$")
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
TEST_FILE = re.compile(r"(^|/)tests/test-[\w.-]+\.(sh|py)$")

LOCKED_NOTICE = (
    "[되짚기 장치] 이 턴은 잠겨 있다({why}). 읽는 일(파일 읽기, 검색, 읽기 전용 셸 명령, 테스트 실행)만 되고 "
    "나머지 도구는 막힌다. 바꾸는 일이 필요하면 이해한 의도, 가리키는 대상, 범위, 완료 조건을 보이고 승인을 구하며 답을 끝낸다. "
    '그 답에 되짚는 문장("이해한"·"이해했어"), 정할 것 묶음의 "내 추천은", 번호 질문의 "추천:", "진행할까" 가운데 '
    '하나가 답 앞 10줄이나 끝 20줄(열린 작업 목록은 빼고 세며, 목록에서는 "결정 대기" 줄과 그 아래 열쇠말 줄만 본다) 안에 있어야 다음 글의 승인이 인정된다(영어로 답하면 "I understand"·"My recommendation is"·"Recommended:"·'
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
    under_waiting = False  # the last item of the list waits for a decision
    for line in reply.splitlines():
        if OPEN_TASKS.match(EMPHASIS.sub("", line).strip()):
            in_list = True
            under_waiting = False
            continue
        if in_list and LIST_ITEM.match(line):
            if not line.strip():
                under_waiting = False  # a blank line ends the item, as the board reads the list
            elif LIST_HEAD.match(line):
                under_waiting = bool(WAITING_PAREN.search(line))
            # Under a waiting item only a keyword line's 추천 counts, not other marker words in its values.
            keyed = under_waiting and bool(KEY_LINE.match(line)) and bool(KEY_PICK.search(line))
            waiting = [*waiting, line] if WAITING in line else [*waiting, "추천:"] if keyed else waiting
            continue
        in_list = False
        under_waiting = False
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
    raw = option("approval_words")
    return [
        words
        for words in (tokens_of(entry.lower()) for entry in re.split(r"[,\n]", raw))
        if words
    ]


def approval_spans(tokens: list[str], custom: list[list[str]]) -> list[tuple[int, int]]:
    """(start, end) token spans that are approval words. With custom words only those count. Built-in:
    an approval word, or a bare "진행" that ends the line alone or after a "~대로" word ("이대로 진행").
    A GO_LEADS word right before "진행해"/"진행하자" is part of that approval. English words and phrases
    (EN_WORDS, EN_PHRASES) count too. Tokens come in lower case."""
    if custom:
        return [
            (i, i + len(words))
            for words in custom
            for i in range(len(tokens) - len(words) + 1)
            if tokens[i : i + len(words)] == words
        ]
    spans = [
        # "이어서 진행해", "계속 진행하자": the lead word belongs to the approval
        (i - 1 if i and GO_APPROVAL.fullmatch(token) and tokens[i - 1] in GO_LEADS else i, i + 1)
        for i, token in enumerate(tokens)
        if APPROVAL.fullmatch(token) or token in EN_WORDS
    ]
    spans = [
        *spans,
        *(
            (i, i + len(phrase))
            for phrase in EN_PHRASES
            for i in range(len(tokens) - len(phrase) + 1)
            if tuple(tokens[i : i + len(phrase)]) == phrase
        ),
    ]
    if tokens and tokens[-1] == GO:
        if len(tokens) == 1:
            spans = [*spans, (0, 1)]
        elif tokens[-2].endswith("대로") or tokens[-2] in GO_LEADS:
            spans = [*spans, (len(tokens) - 2, len(tokens))]
    return spans


def line_kind(line: str, custom: list[list[str]]) -> str:
    """ "full" when the line is only approval words, fillers, option names and their labels; "part" when it has an
    approval word next to other words; "none" when it has none or a negation."""
    if NEGATION.search(line) or EN_NEGATION.search(line):
        return "none"
    tokens = tokens_of(line.lower())
    spans = approval_spans(tokens, custom)
    if not spans:
        return "none"
    covered = {i for start, end in spans for i in range(start, end)}
    rest = [t for i, t in enumerate(tokens) if i not in covered]
    if any(t in OPTION_LABELS for t in rest) and not any(
        OPTION_NAME.fullmatch(t) for t in rest
    ):
        return "part"  # a label names a numbered item; "응 질문" alone is not an answer to one
    return (
        "full"
        if all(
            t in FILLERS or t in OPTION_LABELS or OPTION_NAME.fullmatch(t) for t in rest
        )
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


def en_skip(prompt: str) -> bool:
    """True when the prompt opens with the English skip phrase."""
    return bool(EN_SKIP.match(prompt.lstrip()))


def decide(
    prompt: str, transcript: str, custom: list[list[str]]
) -> tuple[str, str] | None:
    """(state, reason) for this prompt, or None when the prompt is not the user's words."""
    if from_app(prompt):
        return None
    if SKIP in prompt or en_skip(prompt):
        return "unlocked", "skip"
    kind = approval(prompt, custom)
    # "둘다 고치자?" asks, "둘 다 보류하자" refuses
    if kind == "none" and not custom and "?" not in prompt and not NEGATION.search(prompt):
        # "둘다 고치자" after a decision block offering "… 고치기": a choice of the offered options
        reply = last_reply(transcript)
        tokens = tokens_of(prompt.lower())
        if asks_approval(reply) and picks_offered(tokens, offered_options(reply), FILLERS):
            return "unlocked", "approved"
    if kind != "all":
        return "locked", "mixed" if kind == "mixed" else "new-prompt"
    if asks_approval(last_reply(transcript)):
        return "unlocked", "approved"
    return "locked", "no-marker"


# Set once run_tool knows the turn is locked, or run_prompt has written the lock: main then denies or blocks
# on any error that escapes, instead of letting the call through.
JUDGING = {"tool_locked": False, "prompt_locked": False}


def run_prompt(data: dict[str, Any]) -> None:
    """With orch_public_key set, one prompt of a session at a time: a message from another session may keep
    the state it read, and must not write that over the lock of a user's prompt that came in meanwhile."""
    if not (public_key() and os.environ.get("CLAUDE_PLUGIN_DATA")):
        judge_prompt(data)
        return
    try:
        import fcntl
    except ImportError:  # Windows: accept() refuses every ticket, and without a lock no state is kept
        judge_prompt(data)
        return

    path = f"{state_path(session_of(data))}.lock"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        judge_prompt(data, alone=True)


def judge_prompt(data: dict[str, Any], alone: bool = False) -> None:
    """`alone`: no other prompt of the session is judged at the same time.
    Lock first, then unlock only when the prompt approves: an error or a timeout in between must not
    leave the previous turn's approval in place. If the lock cannot be written, block the prompt."""
    prompt = str(data.get("prompt") or "")
    if from_app(prompt) or not os.environ.get(
        "CLAUDE_PLUGIN_DATA"
    ):
        return  # a notification is not the user's words; with no data folder nothing is ever locked
    path = state_path(session_of(data))
    # another session's message in the middle of an approved turn: not the user's words, so it neither
    # approves nor takes the approval back. To an idle session it is a new prompt and locks.
    keeps = (
        alone
        and bool(public_key())
        and from_session(prompt)
        and is_unlocked(path)
        and mid_turn(data)
    )
    try:
        if not keeps:  # a tool of the approved turn may run right now, and must not meet a lock
            write_state(path, "locked", "new-prompt")
    except OSError as exc:
        log_error("prompt", exc)
        reason = STATE_WRITE_FAILED.format(folder=os.path.dirname(path))
        emit({"decision": "block", "reason": reason})
        return
    JUDGING["prompt_locked"] = True
    ticket = None
    custom = custom_words()
    try:
        ticket = accept(prompt, data)
        if ticket:
            verdict = ("unlocked", "ticket")
        elif keeps:
            verdict = ("unlocked", "peer-message")
        elif public_key() and not_the_user(prompt):
            verdict = ("locked", "new-prompt")  # approval words and 확인 생략 are the user's to say
        else:
            verdict = decide(prompt, str(data.get("transcript_path") or ""), custom)
    except Exception as exc:  # unjudgeable: the turn stays locked
        log_error("prompt", exc)
        verdict = ("locked", "new-prompt")
    if verdict is None:
        return
    state, reason = verdict
    write_state(path, state, reason)
    if reason == "ticket" and ticket:
        out = {"hookEventName": "UserPromptSubmit", "additionalContext": ticket_notice(ticket)}
        emit({"hookSpecificOutput": out})
    if state == "locked":
        words = "·".join(" ".join(w) for w in custom) if custom else BUILTIN_WORDS
        notice = LOCKED_NOTICE.format(why=WHY[reason], words=words)
        emit(
            {
                "hookSpecificOutput": {
                    "hookEventName": "UserPromptSubmit",
                    "additionalContext": notice,
                }
            }
        )


def shell_name_unsafe(name: str) -> bool:
    """A name a lone assignment or a for loop must not set: one the shell acts on, a plugin folder, or one
    already exported, since setting it then reaches every later program ("BROWSER=x; gh pr view --web")."""
    return bool(
        SHELL_ACTS_ON.fullmatch(name)
        or PLUGIN_ENV.fullmatch(name)
        or name in os.environ
    )


def assignments_read(argv: list[str], moved: bool = False) -> bool:
    """Leading NAME=value words: judge what they set, then the command after them."""
    names: list[str] = []
    rest = list(argv)
    while rest and (match := ASSIGNMENT.fullmatch(rest[0])):
        if VALUE_UNSAFE.search(rest[0].split("=", 1)[1]):
            return False
        names.append(match.group(1))
        rest = rest[1:]
    if not rest:  # a plugin folder set here would reach every later $SOS_ROOT
        return not any(shell_name_unsafe(name) for name in names)
    # SOS_PROMOTE_REPO only names which repo claude-promote.py reads; other plugin names move folders
    plugin_env = any(
        PLUGIN_ENV.fullmatch(name) and name != "SOS_PROMOTE_REPO" for name in names
    )
    return all(ENV_FOR_COMMAND.fullmatch(name) for name in names) and reads_only(
        rest, moved, plugin_env
    )


def program_of(argv: list[str]) -> str:
    """The program a segment runs: after NAME=value words and a loop's "do", without /usr/bin/."""
    rest = list(argv)
    while rest and (ASSIGNMENT.fullmatch(rest[0]) or rest[0] == "do"):
        rest = rest[1:]
    if not rest:
        return ""
    system = SYSTEM_BIN.fullmatch(rest[0])
    return system.group(1) if system else rest[0]


def vars_safe(segment: str, argv: list[str]) -> bool:
    """Variables reach only plain commands, a loop's word list, or are plugin folders and $PWD. test and [
    are judged like the other programs: "v=-v; test $v 'a[$(cmd)]'" hides -v otherwise."""
    program = program_of(argv)
    if not program or program == "for":
        return True
    if program in PLAIN_COMMANDS and program not in ("test", "["):
        return True
    if glob_words(segment):
        return False  # "find . *" gets a file named -delete as an option
    # quoted, so a folder name with a blank stays one word
    return all(
        quoted and ARG_VARS.fullmatch(name) for name, quoted in expanded_vars(segment)
    )


def loop_part_reads(argv: list[str], moved: bool, plugin_env: bool) -> bool:
    """One segment of "for NAME in WORDS; do COMMAND; done". The head sets only a shell variable, so a name
    the shell acts on (PATH, IFS, ...) is refused; the body is judged like any other command."""
    cmd, args = argv[0], argv[1:]
    if cmd == "for":
        # PLUGIN_ENV: SOS_ROOT=/x mypy is refused, so is the loop form
        return (
            len(args) >= 2
            and args[1] == "in"
            and bool(LOOP_NAME.fullmatch(args[0]))
            and not shell_name_unsafe(args[0])
            and not any(VALUE_UNSAFE.search(word) for word in args[2:])
        )
    if cmd == "do":
        return not args or reads_only(args, moved, plugin_env)
    return not args  # "done"


def reads_only(argv: list[str], moved: bool = False, plugin_env: bool = False) -> bool:
    """True when this one command is on the pass list. moved and plugin_env go to runs_only."""
    cmd, args = argv[0], argv[1:]
    if system := SYSTEM_BIN.fullmatch(cmd):
        return reads_only([system.group(1), *args], moved, plugin_env)
    if ASSIGNMENT.fullmatch(cmd):
        return assignments_read(argv, moved)
    if cmd in LOOP_WORDS:
        return loop_part_reads(argv, moved, plugin_env)
    if cmd in ("test", "[") and (
        any(a in ("-v", "-R") for a in args) or not arith_test_safe(args)
    ):
        return False  # bash evaluates an array subscript there: -v 'x[$(cmd)]' runs cmd
    if cmd in PLAIN_COMMANDS:
        return True
    if cmd in VERSION_COMMANDS and (
        args == ["--version"] or (args == ["-V"] and cmd.startswith("python"))
    ):
        return True
    if cmd == "claude":  # plugin list [--json] and plugin details NAME only print
        return args in (["plugin", "list"], ["plugin", "list", "--json"]) or (
            len(args) == 3 and args[:2] == ["plugin", "details"] and not args[2].startswith("-")
        )
    if cmd in ("rg", "fd", "uniq"):
        return search_reads(cmd, args)
    if cmd in CHECKED:
        return checked_reads(cmd, args)
    if cmd == "date":
        return date_reads(args)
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
            return gh_auth_status_reads(args[2:])
        if args[:1] == ["api"]:
            return gh_api_reads(args[1:])
        if any(a.split("=", 1)[0] == "--web" or short_flag(a, "w") for a in args):
            return (
                False  # --web starts $BROWSER, which a lone assignment may have changed
            )
        return tuple(args[:2]) in GH_READ or (len(args) >= 2 and args[0] == "search")
    if cmd == "xargs":
        inner = xargs_command(args)
        # no command means echo; otherwise only a plain command, since input lines become its arguments
        return inner is not None and (
            not inner
            or (
                program_of(inner) in PLAIN_COMMANDS
                and reads_only(inner, moved, plugin_env)
            )
        )
    if cmd == "python3" and args[:1] and PROMOTE_SCRIPT.search(args[0]):
        return (
            not plugin_env
            and args[1:2] in (["status"], ["unowned"])
            and args[2:] in ([], ["--strict"])
        )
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
    if not loops_closed([argv for _, argv in parsed]):
        return "for 반복문 모양이 아닌 셸 명령(for … in …; do …; done)"
    for segment, argv, copies in expand_loops(parsed):
        if not argv or (vars_safe(segment, argv) and reads_only(argv, moved)):
            continue
        # a loop body passes when every copy with a loop word in place of its variable passes
        if copies is None or not all(
            vars_safe(text, words) and reads_only(words, moved) for text, words in copies
        ):
            return f"셸 명령 `{segment.strip()[:80]}`"
    return None


def blocked(tool: str, tool_input: dict[str, Any]) -> str | None:
    """What to name in the deny reason, or None when the tool may run in a locked turn."""
    if tool in READ_TOOLS or tool.startswith(READ_TOOL_PREFIXES):
        return None
    if tool == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str) or not command.strip():
            return "명령을 읽을 수 없는 셸 호출"
        if len(command) > MAX_COMMAND:
            return f"{MAX_COMMAND} 글자를 넘는 셸 명령"
        return blocked_part(command)
    if (
        tool == "PowerShell"
    ):  # its quoting and comments (<# #>) are not the shell's this reader knows
        return "PowerShell 명령(잠긴 턴에는 읽기인지 판정하지 않는다)"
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


def judge_timeout(signum: int, frame: object) -> None:
    raise TimeoutError(f"judging took over {JUDGE_SECONDS} s")


def run_tool(data: dict[str, Any]) -> None:
    path = state_path(session_of(data))
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return  # a new session: no turn has been locked yet
    except OSError as exc:  # the folder cannot be read: the turn may be locked
        log_error("tool", exc)
    try:
        with open(path, encoding="utf-8") as fh:
            saved = json.load(fh)
        locked = not isinstance(saved, dict) or saved.get("state") != "unlocked"
    except Exception as exc:  # a folder, a broken file or an unreadable one in its place: deny (fail-closed)
        log_error("tool", exc)
        locked = True
    if not locked:
        return
    JUDGING["tool_locked"] = True
    timer = hasattr(signal, "setitimer")  # not on Windows
    try:
        if timer:
            signal.signal(signal.SIGALRM, judge_timeout)
            signal.setitimer(signal.ITIMER_REAL, JUDGE_SECONDS)
        try:
            if stealth_running(data.get("cwd"), str(data.get("session_id") or "")):
                return  # an approved stealth run drives this session (D8)
        except TimeoutError:
            raise
        # unknown stealth state: keep the lock and judge (fail-closed)
        except Exception as exc:
            log_error("tool", exc)
        cwd = data.get("cwd")
        if isinstance(cwd, str) and os.path.isdir(cwd):
            # relative paths in the command are resolved where the shell runs it
            os.chdir(cwd)
        tool_input = data.get("tool_input")
        what = blocked(
            str(data.get("tool_name") or ""),
            tool_input if isinstance(tool_input, dict) else {},
        )
    except Exception as exc:  # locked and unjudgeable: deny (fail-closed), and leave the cause in the log
        log_error("tool", exc)
        what = "판정하다 오류가 났거나 시간이 넘친 도구 호출"
    finally:
        if timer:
            signal.setitimer(signal.ITIMER_REAL, 0)
    if what is None:
        return
    emit_deny(what)


def emit_deny(what: str) -> None:
    # a lone surrogate quoted from the command is not valid in JSON: replace it, or the deny may not be read
    what = what.encode("utf-8", "replace").decode("utf-8")
    emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": DENY_REASON.format(what=what),
            }
        }
    )


def main() -> None:
    """Errors pass (fail-open) except where a locked turn would open: a tool call already known to be locked
    is denied, and a prompt whose lock was not written yet is blocked, so the last approval cannot carry over."""
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
        if not isinstance(data, dict):
            raise ValueError("hook input is not a JSON object")
        {"prompt": run_prompt, "tool": run_tool}[mode](data)
    except Exception as exc:
        if hasattr(signal, "setitimer"):
            signal.setitimer(signal.ITIMER_REAL, 0)
        log_error(mode, exc)
        if mode == "tool" and JUDGING["tool_locked"]:
            emit_deny("판정하다 오류가 난 도구 호출")
        elif mode == "prompt" and not JUDGING["prompt_locked"]:
            emit({"decision": "block", "reason": PROMPT_UNJUDGED})


main()
