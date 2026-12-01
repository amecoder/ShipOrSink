#!/usr/bin/env bash
# UserPromptSubmit: check the decision block of the previous reply (logic: decision_shape.py).
# Off unless the user turned on the plugin option decision_shape (/plugin configure sos@shiporsink);
# Claude Code passes it as CLAUDE_PLUGIN_OPTION_DECISION_SHAPE. When off this exits before Python starts.
# Never blocks: always exit 0, because a non-zero exit from UserPromptSubmit can block the prompt.
case "${CLAUDE_PLUGIN_OPTION_DECISION_SHAPE:-}" in
  true|1|yes|on) ;;
  *) exit 0 ;;
esac
python3 "$(dirname "$0")/decision_shape.py" 2>/dev/null
exit 0
