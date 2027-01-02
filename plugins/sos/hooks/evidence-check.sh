#!/usr/bin/env bash
# UserPromptSubmit: give a question that asks for a conclusion a checklist before the answer (logic: evidence_check.py).
# On by default; off only when the plugin option evidence_check is false (/plugin configure sos@shiporsink).
# option.sh reads it from settings.json on every run; empty or unset means the default (on).
# Also off in claude -p and the SDK (CLAUDE_CODE_ENTRYPOINT=sdk-*): a script's prompt is not a person's question.
# When off this exits before Python starts.
# Never blocks: always exit 0, because a non-zero exit from UserPromptSubmit can block the prompt.
case "${CLAUDE_CODE_ENTRYPOINT:-}" in sdk-*) exit 0 ;; esac
# shellcheck source=SCRIPTDIR/option.sh
. "$(dirname "$0")/option.sh" 2>/dev/null
case "$(sos_option evidence_check "${CLAUDE_PLUGIN_OPTION_EVIDENCE_CHECK:-}" 2>/dev/null)" in
  [Ff][Aa][Ll][Ss][Ee] | 0 | [Nn][Oo] | [Oo][Ff][Ff]) exit 0 ;;
esac
python3 "$(dirname "$0")/evidence_check.py" 2>/dev/null
exit 0
