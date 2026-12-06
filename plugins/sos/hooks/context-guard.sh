#!/usr/bin/env bash
# UserPromptSubmit / PostToolUse: warn when context usage reaches a threshold (logic: context_guard.py).
# Off unless the user set the plugin option context_guard_pct to an integer 1..95
# (/plugin configure sos@shiporsink); Claude Code passes it as CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT.
# When off this exits before Python starts. Never blocks: always exit 0.
pct="${CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT:-}"
case "$pct" in
  '' | *[!0-9]*) exit 0 ;;
esac
[ "${#pct}" -le 3 ] && [ "$((10#$pct))" -ge 1 ] && [ "$((10#$pct))" -le 95 ] || exit 0
python3 "$(dirname "$0")/context_guard.py" 2>/dev/null
exit 0
