#!/usr/bin/env bash
# run_to_done (docs/features/2026-12-28_run-to-done): the panel's two switches, the clear request for approved work
# (sos_continue.py request --feature <folder>) with its refusals, what the mod, the restate gate and the context guard
# make of it, the rule notice, and the old suites. RD-00N is AC-0N of SPEC.md.
# RD-005 runs whole old suites (minutes), which a full run has anyway: only when asked for by name.
# Usage: test-run-to-done.sh [RD-NNN]; a prefix that matches no case exits 1. Needs the claude CLI.
# shellcheck source=SCRIPTDIR/_resume_lib.sh
. "$(dirname "$0")/_resume_lib.sh"
SCRIPT="$(cd "$PLUGIN/scripts" && pwd -P)/sos_continue.py"
GATE="$PLUGIN/hooks/restate-gate.sh"
GUARD="$PLUGIN/hooks/context-guard.sh"
RULE="$PLUGIN/hooks/run_to_done.py"
PJ="$PLUGIN/.claude-plugin/plugin.json"
SID=sess-rd-1
want="${1:-RD-}"
ran=0

mod_cases() {  # mod_cases <mod folder> <RD-NNN>: the mod's tests of that prefix all pass, and there is at least one
  local out passed failed
  out="$(env -u CLAUDE_CONFIG_DIR claude plugin test "$ROOT/plugins/$1" 2>&1)"
  passed="$(grep -cE "^\(pass\) $2" <<<"$out")"
  failed="$(grep -E "^\(fail\) $2" <<<"$out")"
  if [ "$passed" -gt 0 ]; then ok "$2 $1: $passed mod tests pass"; else bad "$2 $1: no passing mod test"; fi
  if [ -z "$failed" ]; then ok "$2 $1: no mod test fails"; else bad "$2 $1: failing: $failed"; fi
}

approved() { printf -- '---\ntype: x\nstatus: %s\n---\n\n' "${1:-approved}"; }
# feature <name> [spec status] [measure status] [measure_doc criteria argument]: a feature folder in the project
feature() {
  F="$P/docs/features/$1"; mkdir -p "$F"
  { approved "${2:-approved}"; echo '# 스펙'; } >"$F/SPEC.md"
  { approved "${3:-approved}"; measure_doc design "${4:-}" | awk 'NR == 1 && /^---$/ { skip = 1; next } skip && /^---$/ { skip = 0; next } !skip'; } >"$F/MEASURE.md"
}
transcript() {  # transcript <tokens>
  mkdir -p "$CONF/projects/-x"
  jq -nc --argjson n "$1" '{type:"assistant",message:{id:"m1",model:"claude-test",usage:{input_tokens:$n,output_tokens:5},content:[{type:"text",text:"답"}]}}' \
    >"$CONF/projects/-x/$SID.jsonl"
}
req() {  # req [args...]: run the request script in the project; sets RC and OUT (both streams)
  OUT=$(cd "${AT:-$P}" && env -u ANTHROPIC_MODEL -u CLAUDE_PROJECT_DIR ${PROJ:+CLAUDE_PROJECT_DIR="$PROJ"} HOME="$H" CLAUDE_CONFIG_DIR="$CONF" CLAUDE_PLUGIN_DATA="$DATA" \
    CLAUDE_CODE_ENTRYPOINT=claude-desktop CLAUDE_CODE_SESSION_ID="$SID" CLAUDE_PLUGIN_OPTION_RUN_TO_DONE="${RUN-true}" \
    CLAUDE_PLUGIN_OPTION_AUTO_CONTINUE="${AUTO-false}" CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT=40 \
    CLAUDE_PLUGIN_OPTION_CONTEXT_WINDOW=200k CLAUDE_PLUGIN_OPTION_RESUME_HOOKS=true "$PY" "$SCRIPT" "$@" 2>&1); RC=$?
}
taken() {  # taken <label>: the last run printed one request line
  is "$1: exit 0" 0 "$RC"
  chk "$1: request line" grep -qE "^\[sos-continue\] request id=[0-9a-f]{16} session=$SID\$" <<<"$OUT"
}
refused() {  # refused <reason> <label>: the last run gave that reason and no request line
  is "$2: exit 3" 3 "$RC"
  chk "$2: reason $1" grep -q "^\[sos-continue\] refused reason=$1\$" <<<"$OUT"
  chk "$2: no request line, no traceback" lacks "$OUT" 'request id='
  chk "$2: says why" contains "$OUT" '자동 이어 가기를 하지 않는다: '
}

gate() {
  OUT=$(env CLAUDE_CODE_ENTRYPOINT=cli CLAUDE_PLUGIN_OPTION_RESTATE_GATE=true CLAUDE_PLUGIN_OPTION_APPROVAL_WORDS= CLAUDE_PLUGIN_OPTION_RUN_TO_DONE="${RUN-true}" \
    CLAUDE_CONFIG_DIR=/nonexistent/sos-test-config CLAUDE_PLUGIN_DATA="$DATA" CLAUDE_PLUGIN_ROOT="$PLUGIN" \
    bash "$GATE" "$1" <<<"$2" 2>/dev/null); RC=$?
}
lock() {
  : >"$RT/t.jsonl"; add_assistant "$RT/t.jsonl" '작업 보고야.'
  gate prompt "$(jq -nc --arg t "$RT/t.jsonl" '{hook_event_name:"UserPromptSubmit",session_id:"r1",prompt:"다음 거 해 줘",transcript_path:$t}')"
  is "turn locked" locked "$(jq -r .state "$DATA/restate-gate/r1.json")"
}
gbash() { gate tool "$(jq -nc --arg c "$1" --arg d "$P" '{hook_event_name:"PreToolUse",session_id:"r1",tool_name:"Bash",tool_input:{command:$c},cwd:$d}')"; }
denied() { [ "$RC" -eq 0 ] && jq -e '.hookSpecificOutput.permissionDecision == "deny"' <<<"$OUT" >/dev/null 2>&1; }
passed() { [ "$RC" -eq 0 ] && [ -z "$OUT" ]; }

guard() {  # guard <run_to_done> <auto_continue> [resume_hooks]: what the context guard says at 75 % of a 200k window
  transcript 150000
  printf '{"autoCompactEnabled":false}\n' >"$CONF/settings.json"
  jq -nc --arg t "$CONF/projects/-x/$SID.jsonl" --arg c "$P" '{hook_event_name:"UserPromptSubmit",session_id:"g1",cwd:$c,transcript_path:$t}' |
    env -u ANTHROPIC_MODEL CLAUDE_CONFIG_DIR="$CONF" CLAUDE_PROJECT_DIR="$P" CLAUDE_PLUGIN_DATA="$DATA" TMPDIR="$RT" \
      CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT=40 CLAUDE_PLUGIN_OPTION_CONTEXT_WINDOW=200k CLAUDE_PLUGIN_OPTION_RUN_TO_DONE="$1" \
      CLAUDE_PLUGIN_OPTION_AUTO_CONTINUE="$2" CLAUDE_PLUGIN_OPTION_RESUME_HOOKS="${3:-true}" bash "$GUARD" 2>/dev/null |
    jq -r '.hookSpecificOutput.additionalContext // empty'
  rm -f "$CONF/settings.json"
}

rule() {  # rule <option value> <input json>: the rule notice hook; sets RC and OUT (both streams)
  OUT=$(env HOME="$H" CLAUDE_CONFIG_DIR="$CONF" CLAUDE_PLUGIN_OPTION_RUN_TO_DONE="$1" "$PY" "$RULE" <<<"$2" 2>&1); RC=$?
}

rd_001() {
  chk "run_to_done is a boolean, off by default" jq -e '.userConfig.run_to_done | .type == "boolean" and .default == false' "$PJ"
  chk "README explains run_to_done" grep -qE '^\| `run_to_done` \|' "$ROOT/README.md"
  chk "mods skill names it" grep -qE '^\| `continue` \|.*`run_to_done`' "$PLUGIN/skills/mods/SKILL.md"
  mod_cases sos-board RD-001
}

rd_002() {
  transcript 150000
  feature good; req request --feature docs/features/good; taken "relative folder"
  req request --feature "$F"; taken "absolute folder"
  req request --feature "$F/"; taken "trailing slash"
  feature '2026-12-28_한글 이름'; req request --feature "$F"; taken "a name with a space"
  AT="$P/docs" req request --feature "$P/docs/features/good"; taken "from a subfolder"
  git -C "$P" -c user.email=t@example.com -c user.name=t -c commit.gpgsign=false commit -q --allow-empty -m x
  git -C "$P" worktree add -q "$RT/tree" 2>/dev/null; mkdir -p "$RT/tree/docs/features"; cp -r "$P/docs/features/good" "$RT/tree/docs/features/"
  req request --feature "$RT/tree/docs/features/good"; taken "another worktree of this repository"
  mod_cases sos-continue RD-002
  lock
  local a="$P/docs/features/good" c
  for c in "python3 $SCRIPT request --feature $a" "python3 '$SCRIPT' request --feature '$a'" "python3 \"$SCRIPT\" request --feature \"$P/docs/features/2026-12-28_한글 이름\""; do
    gbash "$c"; chk "locked turn lets it through: ${c##*request}" passed
  done
  for c in "python3 $SCRIPT request --feature $a; touch $RT/x" "python3 $SCRIPT request --feature \$(touch $RT/x)" \
    "python3 $SCRIPT request --feature $a > $RT/x" "python3 $SCRIPT request --feature" "python3 $SCRIPT request --feature ''" \
    "python3 $SCRIPT request --feature --x" "python3 $SCRIPT request --feature $a more" "python3 $SCRIPT request --other $a" \
    "python3 $RT/sos_continue.py request --feature $a"; do
    gbash "$c"; chk "stays denied: ${c#*sos_continue.py}" denied
  done
  RUN=false gbash "python3 $SCRIPT request --feature $a"; chk "run_to_done off: stays denied as before" denied
  local m; m=$(guard true false)
  chk "guard names the command" contains "$m" "python3 $SCRIPT request --feature "
  chk "guard: no approved document, ask" contains "$m" '승인된 문서가 없는 일이면'
  chk "guard: each item names the folder" contains "$m" '이어서 할 일마다 그 기능 폴더 경로를 함께 적는다'
  m=$(guard true true)
  chk "guard, both on: the plain command too" contains "$m" "\`python3 $SCRIPT request\`"
  chk "guard, both on: the folder command" contains "$m" "python3 $SCRIPT request --feature "
}

rd_003() {
  transcript 150000
  AUTO=false req request; refused off "no folder, auto_continue off"
  feature good; RUN=false AUTO=true req request --feature "$F"; refused run-off "run_to_done off"
  req request --feature "$P/docs/features/none"; refused feature-path "no such folder"
  mkdir -p "$P/docs/other"; cp -r "$F" "$P/docs/other/good"; req request --feature "$P/docs/other/good"; refused feature-path "outside docs/features"
  req request --feature "$P/docs/features"; refused feature-path "docs/features itself"
  mkdir -p "$F/sub"; cp "$F"/*.md "$F/sub/"; req request --feature "$F/sub"; refused feature-path "a folder below a feature"
  ln -s "$P/docs/other/good" "$P/docs/features/link"; req request --feature "$P/docs/features/link"; refused feature-path "a link leading outside"
  local o; o=$(mk_repo); mkdir -p "$o/docs/features"; cp -r "$F" "$o/docs/features/"
  req request --feature "$o/docs/features/good"; refused feature-path "another repository"
  AT="$o" PROJ="$P" req request --feature "$o/docs/features/good"; refused feature-path "another repository the shell moved to"; rm -rf "$o"
  req request --feature "$P/docs/features/none/../good"; refused feature-path "a way through a folder that is not there"
  feature nospec; rm "$F/SPEC.md"; req request --feature "$F"; refused feature-docs "no SPEC.md"
  feature nomeasure; rm "$F/MEASURE.md"; req request --feature "$F"; refused feature-docs "no MEASURE.md"
  feature draft draft; req request --feature "$F"; refused feature-approval "SPEC.md is a draft"
  feature draft2 approved draft; req request --feature "$F"; refused feature-approval "MEASURE.md is a draft"
  feature body; printf '# 스펙\n\nstatus: approved\n' >"$F/SPEC.md"; req request --feature "$F"; refused feature-approval "the mark outside the head"
  feature twice; printf -- '---\nstatus: draft\nstatus: approved\n---\n' >"$F/SPEC.md"; req request --feature "$F"; refused feature-approval "two marks that disagree"
  local head n=0
  for head in $'metadata: {\nstatus: approved\n}' $'status: approved\nstatus : draft' $'metadata:\n  status: approved' $'metadata: {\nstatus: approved\n  }' $'title: "x\nstatus: approved\n  "' $'설명:\n  "예시\nstatus: approved\n  "' $'list:\n  - {a: 1,\nstatus: approved\n  }' \
    $'description: "파일: \\"SPEC.md\\" # 예시\nstatus: approved\n  끝"' $'a: &x "b\nstatus: approved\n  "' $'status: approved\n  아님' $'metadata:\n  사용 예시: "문서 상단에\nstatus: approved\n를 입력하세요"' $'a: !!str "b\nstatus: approved\n  "' $'status: approved\n"status": draft'; do
    n=$((n + 1)); feature "yaml$n"; printf -- '---\n%s\n---\n' "$head" >"$F/SPEC.md"; req request --feature "$F"; refused feature-approval "head ${head@Q}"
  done
  feature korean; printf -- '---\ntitle: 검색 & 필터\n# "approved" 는 검토 뒤에만\nstatus: approved\n담당자: 홍길동\ntags: [a, b]\ntitle: "이슈 #123"  # 설명\nrelated:\n  - "a: b"\nnote: |\n  "첫 줄\n  둘째 줄"\n---\n' >"$F/SPEC.md"; req request --feature "$F"; taken "other plain keys beside it"
  feature nodesign; { approved; printf '## 가설\n\n없다\n'; } >"$F/MEASURE.md"; req request --feature "$F"; refused feature-design "the design is not filled"
  feature nocrit approved approved none; req request --feature "$F"; refused feature-criteria "no criteria table"
  feature good; transcript 1000; req request --feature "$F"; refused below "below the threshold"
  req request --feature; is "no folder given: exit 2" 2 "$RC"
  req request --feature a b; is "an extra argument: exit 2" 2 "$RC"
}

rd_004() {
  local p='{"hook_event_name":"UserPromptSubmit","session_id":"s","prompt":"x"}' c='{"hook_event_name":"SessionStart","source":"clear","session_id":"s"}' in text
  for in in "$p" "$c"; do
    rule true "$in"; is "exit 0" 0 "$RC"
    is "names its event" "$(jq -r .hook_event_name <<<"$in")" "$(jq -r .hookSpecificOutput.hookEventName <<<"$OUT")"
    text=$(jq -r .hookSpecificOutput.additionalContext <<<"$OUT")
    for want_text in '다시 승인을 묻지 않' '완료 기준요건' '문서에 없는 결정' '되돌리기 어려운 행동' '세 번' '커밋' '되짚기 장치'; do
      chk "says 「$want_text」" contains "$text" "$want_text"
    done
    for off in false '' off 0; do rule "$off" "$in"; is "off (${off:-unset}): silent" "0:" "$RC:$OUT"; done
  done
  rule true '{"hook_event_name":"SessionStart","source":"startup"}'; is "another start: silent" "0:" "$RC:$OUT"
  rule true '{"hook_event_name":"UserPromptSubmit","agent_id":"a"}'; is "a subagent: silent" "0:" "$RC:$OUT"
  rule true 'not json'; is "broken input: silent" "0:" "$RC:$OUT"
  chk "registered for every prompt" jq -e '[.hooks.UserPromptSubmit[].hooks[] | select(.command | contains("/hooks/run_to_done.py"))] | length == 1' "$PLUGIN/hooks/hooks.json"
  chk "registered for a start by /clear" jq -e '[.hooks.SessionStart[] | select(.matcher == "clear") | .hooks[] | select(.command | contains("/hooks/run_to_done.py"))] | length == 1' "$PLUGIN/hooks/hooks.json"
}

rd_005() {
  local t log
  chk "guard, both off: asks for /clear" contains "$(guard false false)" '직접 실행할 수 없다'
  chk "guard, off: no folder command" lacks "$(guard false true)" '--feature'
  chk "guard, nothing saves the tasks: no command" lacks "$(guard true false false)" 'sos_continue.py'
  local suites=(auto-continue auto-continue-review sos-clear continue-mod context-guard restate-gate clear-keep mods)
  # side by side: each suite works in its own temp folder
  printf '%s\n' "${suites[@]}" | xargs -P 4 -I{} bash -c 'bash "$1/tests/test-$3.sh" >"$2/$3.log" 2>&1; echo $? >"$2/$3.rc"' _ "$ROOT" "$RT" {}
  for t in "${suites[@]}"; do
    log="$RT/$t.log"
    if [ "$(cat "$RT/$t.rc" 2>/dev/null)" = 0 ]; then ok "test-$t.sh passes"; else bad "test-$t.sh: $(grep -E '^  FAIL' "$log" | head -3)"; fi
  done
}

command -v claude >/dev/null 2>&1 || { bad "claude CLI not found"; summary; exit; }
git -C "$P" init -q -b main
for n in 001 002 003 004 005; do
  case "RD-$n" in "$want"*) ;; *) continue ;; esac
  [ "$n" != 005 ] || [ "$want" = RD-005 ] || continue
  ran=1; CUR="RD-$n"; echo "== RD-$n"
  "rd_$n"
done
[ "$ran" -eq 1 ] || bad "no case matches $want"
summary
