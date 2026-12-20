#!/usr/bin/env bash
# sos_option <name> <environment value>: prints a plugin option as it stands now. Sourced by the hook wrappers.
# Claude Code hands a hook its options as environment variables, and a window that is already open keeps the
# ones it started with. So the user's settings.json is read each time, and the environment's value is used
# when the file is missing, broken or silent on the option, when there is no jq, or when managed settings
# exist (an organization may own the option). scripts/sos_option.py reads the same way.
# A run can write that file too, so what guards a run does not follow it alone: see danger-guard.sh, and the
# stealth options, which are read from the environment only.
# no_policy <remote-settings.json>: no file, or the empty object Claude Code leaves for an account without an
# organization policy. Anything else in the file counts as a policy.
no_policy() { [ ! -e "$1" ] || tr -d '[:space:]' <"$1" 2>/dev/null | cmp -s - <(printf '{}'); }

sos_option() {
  local dir="${CLAUDE_CONFIG_DIR:-${HOME:-}/.claude}" value
  if [ -f "$dir/settings.json" ] && no_policy "$dir/remote-settings.json" &&
    [ ! -e "/Library/Application Support/ClaudeCode/managed-settings.json" ] &&
    [ ! -e "/Library/Application Support/ClaudeCode/managed-settings.d" ] &&
    [ ! -e "/Library/Managed Preferences/com.anthropic.claudecode.plist" ] &&
    [ ! -e "/Library/Managed Preferences/${USER:-$(id -un)}/com.anthropic.claudecode.plist" ] &&
    [ ! -e /etc/claude-code/managed-settings.json ] && [ ! -e /etc/claude-code/managed-settings.d ] &&
    value="$(jq -er --arg k "$1" '.pluginConfigs["sos@shiporsink"].options[$k] | if type == "null" or type == "object" or type == "array" then halt_error(1) else tostring end' \
      "$dir/settings.json" 2>/dev/null)"; then
    printf '%s' "$value"
  else
    printf '%s' "$2"
  fi
}
