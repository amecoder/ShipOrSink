#!/usr/bin/env bash
# UserPromptSubmit / PostToolUse: warn when context usage reaches a threshold (logic: context_guard.py).
# Threshold is the plugin option context_guard_pct (/plugin configure sos@shiporsink), read from
# settings.json on every run (option.sh). Empty or unset means the default 40; 0 or anything but an
# integer 1..95 turns it off. When off this exits before Python starts. Never blocks: always exit 0.
# shellcheck source=SCRIPTDIR/option.sh
. "$(dirname "$0")/option.sh" 2>/dev/null
pct="$(sos_option context_guard_pct "${CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT:-}" 2>/dev/null)"
pct="${pct:-40}"
case "$pct" in
  '' | *[!0-9]*) exit 0 ;;
esac
[ "${#pct}" -le 3 ] && [ "$((10#$pct))" -ge 1 ] && [ "$((10#$pct))" -le 95 ] || exit 0
CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT="$pct" python3 "$(dirname "$0")/context_guard.py" 2>/dev/null
exit 0
