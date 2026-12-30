#!/usr/bin/env bash
# Restate gate wrapper (logic: restate_gate.py). Usage: restate-gate.sh prompt|tool
#   prompt — UserPromptSubmit: lock the turn until the user approves.
#   tool   — PreToolUse (every tool) and PreSkillShellCommand: deny non-reading tools while locked.
# On by default; off only when the plugin option restate_gate is false (/plugin configure sos@shiporsink).
# option.sh reads it from settings.json on every run; empty or unset means the default (on).
# When off this exits before Python starts.
# Skipped in `claude -p` and SDK sessions (CLAUDE_CODE_ENTRYPOINT=sdk-*): nobody is there to approve.
# Never blocks on its own failure: always exit 0; restate_gate.py logs errors and passes, except a state
# file that is there but unreadable, which denies in tool mode (a locked turn must not open on it).
# shellcheck source=SCRIPTDIR/option.sh
. "$(dirname "$0")/option.sh" 2>/dev/null
case "$(sos_option restate_gate "${CLAUDE_PLUGIN_OPTION_RESTATE_GATE:-}" 2>/dev/null)" in
  [Ff][Aa][Ll][Ss][Ee] | 0 | [Nn][Oo] | [Oo][Ff][Ff]) exit 0 ;;
esac
case "${CLAUDE_CODE_ENTRYPOINT:-}" in sdk-*) exit 0 ;; esac
MODE="${1:-}"
PY="$(dirname "$0")/restate_gate.py"

if [ "$MODE" = tool ]; then
  INPUT=$(cat 2>/dev/null) || INPUT=""
  STATE_DIR="${CLAUDE_PLUGIN_DATA:+$CLAUDE_PLUGIN_DATA/restate-gate}"
  # Fast path: this runs on every tool call, so skip Python when there is no state file (a new session)
  # or a regular one that says unlocked. Anything else there (a folder, a broken file) goes to Python.
  # A session id jq cannot read, or one with unusual characters, is left to Python.
  SID=$(printf '%s' "$INPUT" | jq -r '.session_id // empty' 2>/dev/null) || SID=""
  case "$SID" in
    ""|*[!A-Za-z0-9_.-]*) ;;
    *)
      [ -n "$STATE_DIR" ] || exit 0
      F="$STATE_DIR/$SID.json"
      # a state folder that cannot be searched answers "no file" for every name: leave it to Python
      if [ ! -d "$STATE_DIR" ] || [ -x "$STATE_DIR" ]; then
        { [ -e "$F" ] || [ -L "$F" ]; } || exit 0
        [ -f "$F" ] && grep -q '"state": "unlocked"' "$F" && ! grep -q '"state": "locked"' "$F" && exit 0
      fi
      ;;
  esac
  # Here the state file is there and does not say unlocked (or the session id was unusual). If Python itself
  # fails (missing, broken install, killed), deny: the turn may be locked and nothing judged the tool.
  OUT=$(printf '%s' "$INPUT" | python3 "$PY" tool 2>/dev/null); RC=$?
  if [ "$RC" -ne 0 ]; then
    printf '%s\n' '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"[되짚기 장치] 판정 프로그램이 실행되지 않아 잠긴 턴의 도구를 막았다. python3 이 동작하는지 확인한다."}}'
    exit 0
  fi
  [ -z "$OUT" ] || printf '%s\n' "$OUT"
  exit 0
fi
# whole seconds: how long the shell and Python took to start, for the record of slow prompts (restate_clock.py)
SOS_GATE_START=$(date +%s); export SOS_GATE_START
OUT=$(python3 "$PY" "$MODE" 2>/dev/null); RC=$?
if [ "$MODE" = prompt ] && [ "$RC" -ne 0 ]; then
  # the lock for this prompt was not written, so the last approval would carry over: block the prompt
  printf '%s\n' '{"decision":"block","reason":"[되짚기 장치] 판정 프로그램이 실행되지 않아 글을 막았다. python3 이 동작하는지 확인한다."}'
  exit 0
fi
[ -z "$OUT" ] || printf '%s\n' "$OUT"
exit 0
