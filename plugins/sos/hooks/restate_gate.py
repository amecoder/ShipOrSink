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
      unchanged: prompts the app sends (restate_app); a user line behind a session notice is judged alone.
  tool (PreToolUse on every tool, and PreSkillShellCommand)  denies a tool in a locked turn unless it
      only reads.

No state file means unlocked (a new session). Subagent calls carry the parent's session id and its state.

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
from orch_ticket import (
    accept,
    claims_session,
    from_session,
    mid_turn,
    not_the_user,
    notice as ticket_notice,
    public_key,
)  # noqa: E402  # sys.path above
from restate_approval import BUILTIN_WORDS, custom_words, decide  # noqa: E402  # sys.path above
from restate_app import from_app  # noqa: E402  # sys.path above
from restate_clock import Overrun, log_slow, mark, start_clock, stop_clock  # noqa: E402  # sys.path above
from restate_continue import keep_call, request_command  # noqa: E402  # sys.path above
from restate_tables import (  # noqa: E402  # sys.path above
    FIND_ACTIONS,
    GH_READ,
    PLAIN_COMMANDS,
    READ_TOOL_PREFIXES,
    READ_TOOLS,
    SYSTEM_BIN,
    VERSION_COMMANDS,
)
from restate_notice import (  # noqa: E402  # sys.path above
    DENY_REASON,
    LOCKED_NOTICE,
    PROMPT_UNJUDGED,
    STATE_WRITE_FAILED,
    WHY,
)
from restate_loops import expand_loops, loops_closed  # noqa: E402  # sys.path above
from restate_shell import (  # noqa: E402
    arith_test_safe,
    awk_reads,
    date_reads,
    expanded_vars,
    gh_api_reads,
    gh_auth_status_reads,
    git_reads,
    glob_words,
    sed_reads,
    short_flag,
    CHECKED,
    checked_reads,
    search_reads,
    split_command,
    xargs_command,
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
# A $NAME the shell expands before the program sees it. Programs whose options are checked may only get the
# plugin's own folders and $PWD this way: "x=-delete; find . $x" hides an option otherwise.
ARG_VARS = re.compile(r"SOS_\w*|CLAUDE_PLUGIN_\w*|PWD")
# "for NAME in WORDS; do COMMAND; done" is split into these segments. while/until run their condition as a
# command and are not read here.
LOOP_WORDS = frozenset({"for", "do", "done"})
LOOP_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# sos scripts that only read: claude-promote.py status | unowned [--strict]
PROMOTE_SCRIPT = re.compile(r"(^|/)scripts/claude-promote\.py$")
TEST_FILE = re.compile(r"(^|/)tests/test-[\w.-]+\.(sh|py)$")


# Set once run_tool knows the turn is locked, or run_prompt has written the lock: main then denies or blocks
# on any error that escapes, instead of letting the call through.
JUDGING: dict[str, Any] = {
    "tool_locked": False,
    "prompt_locked": False,
    "reason": "unjudged",
}


def run_prompt(data: dict[str, Any]) -> None:
    """With orch_public_key set, one prompt of a session at a time: a message from another session may keep
    the state it read, and must not write that over the lock of a user's prompt that came in meanwhile."""
    if not (public_key() and os.environ.get("CLAUDE_PLUGIN_DATA")):
        judge_prompt(data)
        return
    try:
        import fcntl
    except (
        ImportError
    ):  # Windows: accept() refuses every ticket, and without a lock no state is kept
        judge_prompt(data)
        return

    path = f"{state_path(session_of(data))}.lock"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        mark("turn")
        judge_prompt(data, alone=True)


def judge_prompt(data: dict[str, Any], alone: bool = False) -> None:
    """`alone`: no other prompt of the session is judged at the same time.
    Lock first, then unlock only when the prompt approves: an error or a timeout in between must not
    leave the previous turn's approval in place. If the lock cannot be written, block the prompt."""
    prompt = str(data.get("prompt") or "")
    # With orch_public_key set, a session's message is judged here: it may carry a ticket, and to an idle
    # session it locks, so that it cannot use an approval left over from the last turn.
    judged = bool(public_key()) and claims_session(prompt)
    if (from_app(prompt) and not judged) or not os.environ.get("CLAUDE_PLUGIN_DATA"):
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
        if (
            not keeps
        ):  # a tool of the approved turn may run right now, and must not meet a lock
            write_state(path, "locked", "new-prompt")
    except OSError as exc:
        log_error("prompt", exc)
        reason = STATE_WRITE_FAILED.format(folder=os.path.dirname(path))
        emit({"decision": "block", "reason": reason})
        return
    ticket = None
    custom: list[list[str]] = []
    try:
        JUDGING["prompt_locked"] = True
        mark("lock")
        custom = custom_words()
        ticket = accept(prompt, data)
        verdict: tuple[str, str] | None
        if ticket:
            verdict = ("unlocked", "ticket")
        elif keeps:
            verdict = ("unlocked", "peer-message")
        elif public_key() and not_the_user(prompt):
            verdict = (
                "locked",
                "new-prompt",
            )  # approval words and 확인 생략 are the user's to say
        else:
            verdict = decide(prompt, str(data.get("transcript_path") or ""), custom)
        stop_clock()
    except Overrun as exc:  # nothing was approved: a turn at work keeps its state, any other stays locked
        log_error("prompt", exc)
        verdict = ("unlocked", "peer-message") if keeps else ("locked", "slow")
    except Exception as exc:  # unjudgeable: the turn stays locked
        log_error("prompt", exc)
        verdict = ("locked", "new-prompt")
    stop_clock()
    if verdict is None:
        return
    state, reason = verdict
    write_state(path, state, reason)
    mark("state")
    JUDGING["reason"] = reason
    if reason == "ticket" and ticket:
        out = {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": ticket_notice(ticket),
        }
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
            len(args) == 3
            and args[:2] == ["plugin", "details"]
            and not args[2].startswith("-")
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
            vars_safe(text, words) and reads_only(words, moved)
            for text, words in copies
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
        if request_command(command):  # the auto-continue request, whole: writes nothing
            return None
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
    if not locked or keep_call(
        data
    ):  # the sos-continue mod's own call, not the model's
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
    if mode == "prompt":
        start_clock()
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
if sys.argv[1:] == ["prompt"]:
    log_slow(JUDGING["reason"])
