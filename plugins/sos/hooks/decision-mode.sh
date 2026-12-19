#!/usr/bin/env bash
# UserPromptSubmit: tell the model how to ask when the user has several things to decide.
# The plugin option decision_mode (/plugin configure sos@shiporsink) is read from settings.json on every run
# (option.sh). An output style cannot read plugin options, so this notice carries it.
#   one   (default) one decision block per reply; the rest wait in the open-tasks list as (결정 대기)
#   batch all decision blocks in one reply, numbered
# Empty, unset, an unsubstituted placeholder or any other value means one. A run nobody can answer
# (claude -p and the SDK: CLAUDE_CODE_ENTRYPOINT=sdk-*) is batch. sos:grill follows grill_mode instead.
# Plain bash: it runs on every prompt. Never blocks: always exit 0.
cat >/dev/null 2>&1 # read stdin so the writer never meets a closed pipe
# trim ASCII whitespace at both ends only (decision_shape.py reads it the same way)
# shellcheck source=SCRIPTDIR/option.sh
. "$(dirname "$0")/option.sh" 2>/dev/null
mode=$(sos_option decision_mode "${CLAUDE_PLUGIN_OPTION_DECISION_MODE:-}" 2>/dev/null | LC_ALL=C tr '[:upper:]' '[:lower:]' |
  LC_ALL=C sed 's/^[[:space:]]*//; s/[[:space:]]*$//')
case "$mode" in one | batch) ;; *) mode=one ;; esac
case "${CLAUDE_CODE_ENTRYPOINT:-}" in sdk-*) mode='batch' ;; esac
if [ "$mode" = one ]; then
  msg='decision_mode=one. 사용자가 정할 것이 여럿이면 이번 답에는 정할 것 묶음을 하나만 쓴다. 다른 결정을 가장 많이 여는 것부터 묻고, 남은 결정은 열린 작업에 (결정 대기)로 남겼다가 답을 받으면 다음 것을 묻는다.'
else
  msg='decision_mode=batch. 사용자가 정할 것이 여럿이면 한 답에 모두 묻고, 정할 것 묶음에 번호를 붙여 반복한다.'
fi
msg="[sos 정할 것 묻기] $msg sos:grill 로 캐묻는 동안에는 grill_mode 를 따른다."
printf '{"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","additionalContext":"%s"}}\n' "$msg"
exit 0
