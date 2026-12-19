#!/usr/bin/env bash
# sos_option <name> <environment value>: prints a plugin option as it stands now. Sourced by the hook wrappers.
# Claude Code hands a hook its options as environment variables, and a window that is already open keeps the
# ones it started with. So the user's settings.json is read each time, and the environment's value is used
# when the file is missing, broken or silent on the option, when there is no jq, or when managed settings
# exist (an organization may own the option). scripts/sos_option.py reads the same way.
sos_option() {
  local dir="${CLAUDE_CONFIG_DIR:-${HOME:-}/.claude}" value
  if [ -f "$dir/settings.json" ] && [ ! -e "$dir/remote-settings.json" ] &&
    [ ! -e "/Library/Application Support/ClaudeCode/managed-settings.json" ] &&
    [ ! -e /etc/claude-code/managed-settings.json ] &&
    value="$(jq -er --arg k "$1" '.pluginConfigs["sos@shiporsink"].options[$k] | if . == null then halt_error(1) else tostring end' \
      "$dir/settings.json" 2>/dev/null)"; then
    printf '%s' "$value"
  else
    printf '%s' "$2"
  fi
}
