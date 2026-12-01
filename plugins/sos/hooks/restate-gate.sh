#!/usr/bin/env bash
# Restate gate wrapper (logic: restate_gate.py). Usage: restate-gate.sh prompt|tool
#   prompt — UserPromptSubmit: lock the turn until the user approves.
#   tool   — PreToolUse (every tool) and PreSkillShellCommand: deny non-reading tools while locked.
# Off unless the user turned on the plugin option restate_gate (/plugin configure sos@shiporsink);
# Claude Code passes it as CLAUDE_PLUGIN_OPTION_RESTATE_GATE. When off this exits before Python starts.
# Skipped in `claude -p` and SDK sessions (CLAUDE_CODE_ENTRYPOINT=sdk-*): nobody is there to approve.
# Never blocks on its own failure: always exit 0; restate_gate.py logs errors and passes.
case "${CLAUDE_PLUGIN_OPTION_RESTATE_GATE:-}" in
  true|1|yes|on) ;;
  *) exit 0 ;;
esac
case "${CLAUDE_CODE_ENTRYPOINT:-}" in sdk-*) exit 0 ;; esac
MODE="${1:-}"
PY="$(dirname "$0")/restate_gate.py"

if [ "$MODE" = tool ]; then
  INPUT=$(cat 2>/dev/null) || INPUT=""
  STATE_DIR="${CLAUDE_PLUGIN_DATA:+$CLAUDE_PLUGIN_DATA/restate-gate}"
  # Fast path: this runs on every tool call, so skip Python when the session is not locked.
  # A session id jq cannot read, or one with unusual characters, is left to Python.
  SID=$(printf '%s' "$INPUT" | jq -r '.session_id // empty' 2>/dev/null) || SID=""
  case "$SID" in
    ""|*[!A-Za-z0-9_.-]*) ;;
    *) { [ -n "$STATE_DIR" ] && [ -f "$STATE_DIR/$SID.json" ] && grep -q locked "$STATE_DIR/$SID.json"; } || exit 0 ;;
  esac
  printf '%s' "$INPUT" | python3 "$PY" tool 2>/dev/null
  exit 0
fi
python3 "$PY" "$MODE" 2>/dev/null
exit 0
