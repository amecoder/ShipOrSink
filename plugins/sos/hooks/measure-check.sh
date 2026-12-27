#!/usr/bin/env bash
# UserPromptSubmit: check the measure lines of the previous reply (logic: measure_check.py).
# On by default; off only when the plugin option measure_check is false (/plugin configure sos@shiporsink).
# option.sh reads it from settings.json on every run; empty or unset means the default (on).
# When off this exits before Python starts.
# Never blocks: always exit 0, because a non-zero exit from UserPromptSubmit can block the prompt.
# shellcheck source=SCRIPTDIR/option.sh
. "$(dirname "$0")/option.sh" 2>/dev/null
case "$(sos_option measure_check "${CLAUDE_PLUGIN_OPTION_MEASURE_CHECK:-}" 2>/dev/null)" in
  [Ff][Aa][Ll][Ss][Ee] | 0 | [Nn][Oo] | [Oo][Ff][Ff]) exit 0 ;;
esac
python3 "$(dirname "$0")/measure_check.py" 2>/dev/null
exit 0
