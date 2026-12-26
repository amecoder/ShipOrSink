#!/usr/bin/env python3
from __future__ import annotations

# Stealth debate (D3): ask codex and agy the same question, in parallel, read-only.
#
#   sos-debate.py <question.md>   -> JSON on stdout, exit 0 (1 when the file is missing)
#
# {"question": ..., "answers": {"codex": {"ok", "text", "error"}, "agy": {...}},
#  "fallback": bool, "fallback_hint": str}
# fallback is true when neither tool answered: the caller then asks two Claude
# sub-agents the same question instead. The session model (Claude) decides;
# the caller writes the decision and every opposing view to DECISIONS.md.
# Each CLI runs with its own configured default model; SOS_DEBATE_CODEX_MODEL
# and SOS_DEBATE_AGY_MODEL pick another. SOS_DEBATE_TIMEOUT is seconds (240):
# both CLIs run at once, so the whole call stays inside the Bash tool's 600 s cap.
# A CLI that outlives it is killed with its whole process group.

import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from collections.abc import Callable
from typing import Any

PREAMBLE = (
    "You are one of two independent advisers consulted by an autonomous coding agent. "
    "Do not run commands or change files. Answer the question below: recommend one "
    "option, give the reasons, and name the strongest objection to your own pick.\n\n"
)
HINT = (
    "codex·agy 모두 답하지 못했어. 같은 질문을 Claude 하위 에이전트 두 개에게 "
    "따로 묻고(서로의 답을 보여 주지 않는다), 그 둘을 이 결과 대신 쓴다."
)


def timeout() -> int:
    try:
        return max(30, int(os.environ.get("SOS_DEBATE_TIMEOUT", "240")))
    except ValueError:
        return 240


def result(ok: bool, text: str = "", error: str = "") -> dict[str, Any]:
    return {"ok": ok, "text": text.strip(), "error": error}


# What a CLI prints when the Claude Code sandbox blocks its config folder.
SANDBOX_FS = re.compile(r"read-only file system|os error 30", re.IGNORECASE)
DENIED = re.compile(
    r"permission denied|operation not permitted|os error 1[3]?\b", re.IGNORECASE
)
# macOS names no path: Codex says its app server or PATH aliases were denied.
CONFIG_DIR = re.compile(
    r"\.codex|\.gemini|antigravity|app-server|path aliases", re.IGNORECASE
)
APP_SERVER = re.compile(r"failed to initialize in-process app-server", re.IGNORECASE)
LOGIN = re.compile(r"not logged in|401 unauthorized", re.IGNORECASE)
RULE = "references/external-review.md"
SANDBOX_HINT = (
    f" — Claude Code 샌드박스 안에서 돈 것 같아. 샌드박스 밖에서 다시 돌려 ({RULE})"
)
LOGIN_HINT = (
    " — 로그인이 보이지 않아. 샌드박스 안이었다면 샌드박스 밖에서 다시 돌리고,"
    f" 밖에서도 그러면 로그인을 다시 해 ({RULE})"
)


def hint_for(stderr: str) -> str:
    if (
        SANDBOX_FS.search(stderr)
        or APP_SERVER.search(stderr)
        or (DENIED.search(stderr) and CONFIG_DIR.search(stderr))
    ):
        return SANDBOX_HINT
    if LOGIN.search(stderr):
        return LOGIN_HINT
    return ""


def failed(error: str, stderr: str) -> dict[str, Any]:
    """A failed answer, named as a sandbox failure when stderr looks like one."""
    return result(False, error=f"{error}: {stderr[-300:]}{hint_for(stderr)}")


def run(argv: list[str], stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    """Run in a new session; on timeout kill the whole group, grandchildren too."""
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.DEVNULL if stdin is None else subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        data = None if stdin is None else stdin.encode("utf-8")
        out, err = proc.communicate(input=data, timeout=timeout())
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        # A child that left the group may hold the pipe open: stop waiting.
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.communicate(timeout=5)
        raise
    # Bytes in, decoded here: a non-UTF-8 answer is kept, never a crash.
    return subprocess.CompletedProcess(
        argv,
        proc.returncode,
        out.decode("utf-8", "replace"),
        err.decode("utf-8", "replace"),
    )


def guarded(
    name: str, ask: Callable[[str], dict[str, Any]], prompt: str
) -> dict[str, Any]:
    """One adviser failing in any way is a failed answer, never a crash."""
    try:
        return ask(prompt)
    except subprocess.TimeoutExpired:
        return result(False, error=f"{name} {timeout()}초 초과")
    except Exception as e:  # noqa: BLE001 - the JSON must always be printed
        return result(False, error=f"{name} 실행 실패({type(e).__name__})")


def ask_codex(prompt: str) -> dict[str, Any]:
    exe = shutil.which("codex")
    if exe is None:
        return result(False, error="codex 없음")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "last.txt"
        argv = [exe, "exec", "--skip-git-repo-check", "-s", "read-only", "-o", str(out)]
        if os.environ.get("SOS_DEBATE_CODEX_MODEL"):
            argv += ["-m", os.environ["SOS_DEBATE_CODEX_MODEL"]]
        # "-": the prompt goes through stdin, never past the OS argument limit.
        proc = run([*argv, "-"], stdin=prompt)
        text = (
            out.read_text(encoding="utf-8", errors="replace") if out.is_file() else ""
        )
    if proc.returncode != 0 or not text.strip():
        return failed(f"codex exit {proc.returncode}", proc.stderr)
    return result(True, text)


def ask_agy(prompt: str) -> dict[str, Any]:
    exe = shutil.which("agy")
    if exe is None:
        return result(False, error="agy 없음")
    argv = [exe, "--output-format", "json", "--print-timeout", f"{timeout() - 10}s"]
    if os.environ.get("SOS_DEBATE_AGY_MODEL"):
        argv += ["--model", os.environ["SOS_DEBATE_AGY_MODEL"]]
    proc = run([*argv, f"-p={prompt}"])
    try:
        data = json.loads(proc.stdout or "{}")
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return failed(f"agy exit {proc.returncode}: JSON 아님", proc.stderr)
    text = str(data.get("response") or "")
    # A cut-off or refused turn is no answer (finished_reason set, or an empty response).
    if (
        proc.returncode != 0
        or data.get("status") != "SUCCESS"
        or data.get("finished_reason")
        or not text.strip()
    ):
        return failed(
            f"agy exit {proc.returncode} {data.get('status')} "
            f"{data.get('finished_reason') or 'empty'}",
            proc.stderr,
        )
    return result(True, text)


def main() -> int:
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_file():
        print("usage: sos-debate.py <question.md> (file must exist)", file=sys.stderr)
        return 1
    question = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
    prompt = PREAMBLE + question
    with ThreadPoolExecutor(max_workers=2) as pool:
        codex = pool.submit(guarded, "codex", ask_codex, prompt)
        agy = pool.submit(guarded, "agy", ask_agy, prompt)
        answers = {"codex": codex.result(), "agy": agy.result()}
    fallback = not any(a["ok"] for a in answers.values())
    out = {
        "question": sys.argv[1],
        "answers": answers,
        "fallback": fallback,
        "fallback_hint": HINT if fallback else "",
    }
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
