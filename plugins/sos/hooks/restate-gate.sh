#!/usr/bin/env bash
# Restate gate wrapper (logic: restate_gate.py). Usage: restate-gate.sh prompt|tool
#   prompt — UserPromptSubmit: lock the turn until the user approves.
#   tool   — PreToolUse (every tool) and PreSkillShellCommand: deny non-reading tools while locked.
# On by default; off only when the plugin option restate_gate is false (/plugin configure sos@shiporsink).
# Claude Code passes it as CLAUDE_PLUGIN_OPTION_RESTATE_GATE; empty or unset means the default (on).
# When off this exits before Python starts.
# Skipped in `claude -p` and SDK sessions (CLAUDE_CODE_ENTRYPOINT=sdk-*): nobody is there to approve.
# Never blocks on its own failure: always exit 0; restate_gate.py logs errors and passes, except a state
# file that is there but unreadable, which denies in tool mode (a locked turn must not open on it).
case "${CLAUDE_PLUGIN_OPTION_RESTATE_GATE:-}" in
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
      { [ -e "$F" ] || [ -L "$F" ]; } || exit 0
      [ -f "$F" ] && grep -q '"state": "unlocked"' "$F" && ! grep -q '"state": "locked"' "$F" && exit 0
      ;;
  esac
  printf '%s' "$INPUT" | python3 "$PY" tool 2>/dev/null
  exit 0
fi
python3 "$PY" "$MODE" 2>/dev/null
exit 0
