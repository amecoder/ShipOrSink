#!/usr/bin/env bash
# PreToolUse(Bash): the sos danger guard (logic: danger_guard.py, analyzer: standards/common/hooks/danger.py).
# On by default; off only when the plugin option danger_guard is false (/plugin configure sos@shiporsink).
# Empty or unset means the default (on). option.sh reads settings.json on every run, so turning it on reaches
# open windows at once. Turning it off needs the window's own value too: a run can write that file, and the
# guard must not go off by the hand it watches.
# Fail-closed: if the analyzer cannot run (no python3, a broken file), the command is denied, because a
# hook that dies is treated as a non-blocking error and the command would run unjudged.
# shellcheck source=SCRIPTDIR/option.sh
. "$(dirname "$0")/option.sh" 2>/dev/null
is_off() { case "$1" in [Ff][Aa][Ll][Ss][Ee] | 0 | [Nn][Oo] | [Oo][Ff][Ff]) return 0 ;; *) return 1 ;; esac; }
window="${CLAUDE_PLUGIN_OPTION_DANGER_GUARD:-}"
if is_off "$window" && is_off "$(sos_option danger_guard "$window" 2>/dev/null)"; then exit 0; fi
input="$(cat)"
if out="$(printf '%s' "$input" | python3 "$(dirname "$0")/danger_guard.py" 2>/dev/null)"; then
  [ -z "$out" ] || printf '%s\n' "$out"
  exit 0
fi
printf '%s\n' '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"sos danger guard could not run (it needs python3), so the command could not be judged. To turn the guard off: /plugin configure sos@shiporsink and set danger_guard to false"}}'
exit 0
