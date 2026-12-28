#!/usr/bin/env bash
# keep_on_clear (docs/features/2026-12-28_clear-keep): the sos-continue mod's own tests per TC
# (plugins/sos-continue/hooks/keep.test.ts, names start with CK-NNN), the restate gate's exception for the mod's own
# calls, the two options, the wording around them, and the old suites.
# CK-009 runs whole old suites (minutes), which a full run has anyway: only when asked for by name.
# Usage: test-clear-keep.sh [CK-NNN]; a prefix that matches no case exits 1. Needs the claude CLI.
# shellcheck source=SCRIPTDIR/_resume_lib.sh
. "$(dirname "$0")/_resume_lib.sh"
MOD="$ROOT/plugins/sos-continue"
GATE="$PLUGIN/hooks/restate-gate.sh"
want="${1:-CK-}"
ran=0

mod_cases() {  # mod_cases <CK-NNN>: the mod tests of that prefix all pass, and there is at least one
  local out passed failed
  out="$(env -u CLAUDE_CONFIG_DIR claude plugin test "$MOD" 2>&1)"
  passed="$(grep -cE "^\(pass\) $1" <<<"$out")"
  failed="$(grep -E "^\(fail\) $1" <<<"$out")"
  if [ "$passed" -gt 0 ]; then ok "$1: $passed mod tests pass"; else bad "$1: no passing mod test"; fi
  if [ -z "$failed" ]; then ok "$1: no mod test fails"; else bad "$1: failing: $failed"; fi
}

gate() {  # gate <mode> <input json>: sets OUT and RC
  OUT=$(env CLAUDE_CODE_ENTRYPOINT=cli CLAUDE_PLUGIN_OPTION_RESTATE_GATE=true CLAUDE_PLUGIN_OPTION_APPROVAL_WORDS= \
    CLAUDE_CONFIG_DIR=/nonexistent/sos-test-config CLAUDE_PLUGIN_DATA="$DATA" CLAUDE_PLUGIN_ROOT="$PLUGIN" \
    bash "$GATE" "$1" <<<"$2" 2>/dev/null); RC=$?
}
call() {  # call <tool_use_id> <tool> <input json>
  gate tool "$(jq -nc --arg u "$1" --arg n "$2" --argjson i "$3" --arg c "$P" \
    '{hook_event_name:"PreToolUse",session_id:"k1",tool_use_id:$u,tool_name:$n,tool_input:$i,cwd:$c}')"
}
denied() { [ "$RC" -eq 0 ] && jq -e '.hookSpecificOutput.permissionDecision == "deny"' <<<"$OUT" >/dev/null 2>&1; }
passed() { [ "$RC" -eq 0 ] && [ -z "$OUT" ]; }

ck_006() {
  local mine=toolu_plugin_5ab428340acc model=toolu_01CN4CsbgZE3 c
  : >"$RT/t.jsonl"; add_assistant "$RT/t.jsonl" '작업 보고야.'
  gate prompt "$(jq -nc --arg t "$RT/t.jsonl" '{hook_event_name:"UserPromptSubmit",session_id:"k1",prompt:"다음 거 해 줘",transcript_path:$t}')"
  is "turn locked" locked "$(jq -r .state "$DATA/restate-gate/k1.json")"
  call $mine Bash '{"command":"sleep 57600","run_in_background":true}'; chk "the mod's sleep passes" passed
  call $mine TaskStop '{"task_id":"b1"}'; chk "the mod's TaskStop passes" passed
  call $model Bash '{"command":"sleep 57600","run_in_background":true}'; chk "the model's sleep stays denied" denied
  call $model TaskStop '{"task_id":"b1"}'; chk "the model's TaskStop stays denied" denied
  for c in 'sleep 5; rm x' 'sleep 5 && touch x' 'sleep $(touch x)' $'sleep 5\ntouch x' 'sleep 5 > x' 'touch x'; do
    call $mine Bash "$(jq -nc --arg c "$c" '{command:$c,run_in_background:true}')"; chk "a mod's other command stays denied: ${c@Q}" denied
  done
  call $mine Bash '{"command":"sleep 5"}'; chk "a mod's foreground sleep stays denied" denied
  call $mine Write '{"file_path":"x","content":""}'; chk "a mod's Write stays denied" denied
}

ck_008() {
  local pj="$PLUGIN/.claude-plugin/plugin.json"
  chk "keep_on_clear is a boolean, off by default" jq -e '.userConfig.keep_on_clear | .type == "boolean" and .default == false' "$pj"
  chk "keep_hours is a number, 8 by default" jq -e '.userConfig.keep_hours | .type == "number" and .default == 8' "$pj"
  chk "README explains keep_on_clear" grep -qE '^\| `keep_on_clear` \|' "$ROOT/README.md"
  chk "README explains keep_hours" grep -qE '^\| `keep_hours` \|' "$ROOT/README.md"
  chk "mods skill names it" grep -qE '^\| `continue` \|.*`keep_on_clear`' "$PLUGIN/skills/mods/SKILL.md"
  chk "mod manifest names it" jq -e '.description | contains("keep_on_clear")' "$MOD/.claude-plugin/plugin.json"
  chk "the guard does not count it" grep -q 'sos-keep' "$PLUGIN/hooks/context_guard.py"
  chk "the output style does not count it" grep -q 'sos-keep' "$PLUGIN/output-styles/beginner-friendly.md"
  chk "auto_continue's text does not count it" jq -e '.userConfig.auto_continue.description | contains("[sos-keep]")' "$pj"
}

ck_009() {
  local t log
  for t in sos-clear auto-continue auto-continue-review restate-gate; do
    log="$RT/$t.log"
    if bash "$ROOT/tests/test-$t.sh" >"$log" 2>&1; then ok "test-$t.sh passes"; else bad "test-$t.sh: $(grep -E '^  FAIL' "$log" | head -3)"; fi
  done
}

command -v claude >/dev/null 2>&1 || { bad "claude CLI not found"; summary; exit; }
for n in 001 002 003 004 005 006 007 008 009; do
  case "CK-$n" in "$want"*) ;; *) continue ;; esac
  [ "$n" != 009 ] || [ "$want" = CK-009 ] || continue
  ran=1; echo "== CK-$n"
  case $n in
    006) ck_006 ;;
    008) ck_008 ;;
    009) ck_009 ;;
    *) mod_cases "CK-$n" ;;
  esac
done
[ "$ran" -eq 1 ] || { bad "no case matches $want"; }
summary
