#!/usr/bin/env bash
# /sos-clear, the clear a person types (docs/features/2026-12-28_sos-clear): the sos-continue mod's own tests per TC
# (plugins/sos-continue/hooks/clear.test.ts, names start with SC-NNN), the wording that sends people to it, the
# removal of the test mod sos-clear-probe, and the old suites around it.
# Usage: test-sos-clear.sh [SC-NNN]; a prefix that matches no case exits 1. Needs the claude CLI.
# shellcheck source=SCRIPTDIR/_resume_lib.sh
. "$(dirname "$0")/_resume_lib.sh"
MOD="$ROOT/plugins/sos-continue"
STYLE="$PLUGIN/output-styles/beginner-friendly.md"
want="${1:-SC-}"
ran=0

# mod_cases <SC-NNN>: the mod tests of that prefix all pass, and there is at least one
mod_cases() {
  local out passed failed
  out="$(env -u CLAUDE_CONFIG_DIR claude plugin test "$MOD" 2>&1)"
  passed="$(grep -cE "^\(pass\) $1" <<<"$out")"
  failed="$(grep -E "^\(fail\) $1" <<<"$out")"
  if [ "$passed" -gt 0 ]; then ok "$1: $passed mod tests pass"; else bad "$1: no passing mod test"; fi
  if [ -z "$failed" ]; then ok "$1: no mod test fails"; else bad "$1: failing: $failed"; fi
}

# guard <auto_continue> <autoCompactEnabled>: what the context guard says at 75 % of a 200k window
guard() {
  local t="$RT/g.jsonl" in
  jq -nc '{type:"user",message:{role:"user",content:"질문"}},
    {type:"assistant",message:{id:"m1",model:"claude-test",content:[{type:"text",text:"답"}],
      usage:{input_tokens:2,cache_creation_input_tokens:1000,cache_read_input_tokens:148998,output_tokens:5}}}' >"$t"
  printf '{"autoCompactEnabled":%s}\n' "$2" >"$CONF/settings.json"
  in=$(jq -nc --arg t "$t" --arg c "$P" '{hook_event_name:"UserPromptSubmit",session_id:"g1",cwd:$c,transcript_path:$t}')
  env -u ANTHROPIC_MODEL CLAUDE_CONFIG_DIR="$CONF" CLAUDE_PROJECT_DIR="$P" CLAUDE_PLUGIN_DATA="$DATA" TMPDIR="$RT" \
    CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT=40 CLAUDE_PLUGIN_OPTION_CONTEXT_WINDOW=200k \
    CLAUDE_PLUGIN_OPTION_AUTO_CONTINUE="$1" CLAUDE_PLUGIN_OPTION_RESUME_HOOKS=true \
    bash "$PLUGIN/hooks/context-guard.sh" <<<"$in" 2>/dev/null | jq -r '.hookSpecificOutput.additionalContext // empty'
  rm -f "$CONF/settings.json"
}

sc_007() {
  mod_cases SC-007
  local m
  for auto in false true; do
    m=$(guard "$auto" false)
    chk "guard, auto_continue $auto: names /sos-clear" contains "$m" '/sos-clear'
    chk "guard, auto_continue $auto: only with the notice" contains "$m" '「[sos-continue] /sos-clear 를 쓸 수 있다」'
    chk "guard, auto_continue $auto: /clear otherwise" contains "$m" '사용자에게 /clear 를 요청한다'
  done
  m=$(guard false true)
  chk "guard, compact only: still speaks" contains "$m" '컨텍스트'
  chk "guard, compact only: asks for no clear" lacks "$m" '/sos-clear'
  chk "output style: which command to ask for" grep -q '「\[sos-continue\] /sos-clear 를 쓸 수 있다」' "$STYLE"
}

sc_009() {
  chk "no probe in the marketplace" jq -e '[.plugins[] | select(.name == "sos-clear-probe")] | length == 0' "$ROOT/.claude-plugin/marketplace.json"
  chk "no probe folder" test ! -e "$ROOT/plugins/sos-clear-probe/hooks"
  chk "README mod row names /sos-clear" grep -qE '^\| `continue` \|.*`/sos-clear`' "$ROOT/README.md"
  chk "mods skill names /sos-clear" grep -qE '^\| `continue` \|.*`/sos-clear`' "$PLUGIN/skills/mods/SKILL.md"
  chk "mod manifest names /sos-clear" jq -e '.description | contains("/sos-clear")' "$MOD/.claude-plugin/plugin.json"
  chk "/sos:mods list names /sos-clear" grep -q '/sos-clear' "$PLUGIN/scripts/sos_mods.py"
  chk "the old Mac test plan is closed" grep -qE '^status: .*그만둠' "$ROOT/docs/plans/2026-12-27_clear-이어하기-맥-시험.md"
}

sc_010() {
  local t log
  for t in mods sos-mods context-guard output-style continue-mod auto-continue-review decision-shape; do
    log="$RT/$t.log"
    if bash "$ROOT/tests/test-$t.sh" >"$log" 2>&1; then ok "test-$t.sh passes"; else bad "test-$t.sh: $(grep -E '^  FAIL' "$log" | head -3)"; fi
  done
}

command -v claude >/dev/null 2>&1 || { bad "claude CLI not found"; summary; exit; }
for n in 001 002 003 004 005 006 007 008 009 010; do
  case "SC-$n" in "$want"*) ;; *) continue ;; esac
  ran=1; echo "== SC-$n"
  case $n in
    007) sc_007 ;;
    009) sc_009 ;;
    010) sc_010 ;;
    *) mod_cases "SC-$n" ;;
  esac
done
[ "$ran" = 1 ] || bad "no case matches $want"
summary
