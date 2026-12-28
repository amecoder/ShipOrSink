#!/usr/bin/env bash
# One switch for approved work (docs/features/2026-12-28_one-switch): run_to_done starts a stealth run, the run clears
# its conversation when it fills up and goes on in the next one, and it ends where SPEC.md's `until:` says.
# OS-00N is AC-0N of SPEC.md. OS-009 runs whole old suites (minutes): only when asked for by name.
# Usage: test-one-switch.sh [OS-NNN]; a prefix that matches no case exits 1. Needs the claude CLI.
# shellcheck source=SCRIPTDIR/_resume_lib.sh
. "$(dirname "$0")/_resume_lib.sh"
SCRIPTS="$(cd "$PLUGIN/scripts" && pwd -P)"
CLI="$SCRIPTS/sos_stealth.py"
REQ="$SCRIPTS/sos_continue.py"
LOOP="$PLUGIN/hooks/stealth_loop.py"
HAND="$PLUGIN/hooks/stealth_handoff.py"
GUARD="$PLUGIN/hooks/stealth_guard.py"
RULE="$PLUGIN/hooks/run_to_done.py"
F=docs/features/2026-12-28_demo
want="${1:-OS-}"
ran=0

mod_cases() {  # mod_cases <mod folder> <OS-NNN>: the mod's tests of that prefix all pass, and there is at least one
  local out passed failed
  out="$(env -u CLAUDE_CONFIG_DIR claude plugin test "$ROOT/plugins/$1" 2>&1)"
  passed="$(grep -cE "^\(pass\) $2" <<<"$out")"; failed="$(grep -E "^\(fail\) $2" <<<"$out")"
  if [ "$passed" -gt 0 ]; then ok "$2 $1: $passed mod tests pass"; else bad "$2 $1: no passing mod test"; fi
  if [ -z "$failed" ]; then ok "$2 $1: no mod test fails"; else bad "$2 $1: failing: $failed"; fi
}
# repo [head lines of SPEC.md after the status]: sets R, a repository on feat/demo with an approved feature, a bare origin
repo() {
  R="$RT/r$((ran * 1000 + RANDOM))"; mkdir -p "$R/$F"; git init -q -b main "$R"
  git -C "$R" config user.email t@example.com; git -C "$R" config user.name t; git -C "$R" config commit.gpgsign false
  for d in TC DESIGN; do printf -- '---\nstatus: approved\n---\n' >"$R/$F/$d.md"; done
  printf -- '---\nstatus: approved\n%s---\n# 스펙\n' "${1-$'until: merge\n'}" >"$R/$F/SPEC.md"
  measure_doc design >"$R/$F/MEASURE.md"
  printf '#!/bin/sh\ncheck() { echo "PASS $1"; }\ncheck AC-01\ncheck AC-02\necho "DONE 2/2"\n' >"$R/$F/done.sh"; cp "$R/$F/done.sh" "$R/$F/done.sh.approved"
  git -C "$R" add -A; git -C "$R" commit -qm init
  git init -q --bare "$R.git"; git -C "$R" remote add origin "$R.git"; git -C "$R" push -q origin main; git -C "$R" remote set-head origin main
  git -C "$R" checkout -qb feat/demo
}
start() { OUT=$(cd "$R" && CLAUDE_PLUGIN_OPTION_RUN_TO_DONE="${RUN-true}" python3 "$CLI" start --feature-dir "$F" "${@:---task=T1:one:AC-01,AC-02}" 2>&1); RC=$?; }
cli() { OUT=$(cd "$R" && PATH="${G:+$G:}$PATH" python3 "$CLI" "$@" 2>&1); RC=$?; }
st() { python3 "$CLI" --cwd "$R" status | jq -r "$1"; }
set_state() { local p; p=$(cd "$R" && python3 "$CLI" path); jq "$1" "$p" >"$p.x" && mv "$p.x" "$p"; }
guard() {  # guard <command>: 0 passes, 2 blocked
  jq -nc --arg c "$1" --arg d "$R" '{tool_name:"Bash",tool_input:{command:$c},cwd:$d}' | python3 "$GUARD" >/dev/null 2>&1; echo $?
}
filled() {  # filled <tokens> [extra line]: the session's transcript
  mkdir -p "$CONF/projects/-x"; T="$CONF/projects/-x/${SID:-s1}.jsonl"
  jq -nc --argjson n "$1" '{type:"assistant",message:{id:"m1",model:"claude-test",usage:{input_tokens:$n,output_tokens:5},content:[{type:"text",text:"답"}]}}' >"$T"
}
# hub <pr state> <release tag shown>: a gh that answers for the repository R
hub() {
  G="$RT/gh"; mkdir -p "$G"
  cat >"$G/gh" <<SH
#!/bin/sh
case "\$*" in
  *"pr checks"*) exit 0 ;;
  *statusCheckRollup*) echo 1 ;;
  *mergeCommit*) [ "$1" = MERGED ] && git -C "$R" rev-parse origin/main ;;
  *headRefOid*) git rev-parse HEAD ;;
  *"release view"*) [ -n "$2" ] && echo "$2" ;;
esac
SH
  chmod +x "$G/gh"
}
heard() {  # heard <text> [type]: something recorded now in the transcript
  jq -nc --arg t "$1" --arg k "${2:-attachment}" --arg at "$(date -u +%Y-%m-%dT%H:%M:%S.999Z)" '{type:$k,timestamp:$at,attachment:{type:"hook_additional_context",content:[$t]}}' >>"$T"
}
hookenv() {
  env -u ANTHROPIC_MODEL -u CLAUDE_PROJECT_DIR HOME="$H" CLAUDE_CONFIG_DIR="$CONF" CLAUDE_PLUGIN_DATA="$DATA" CLAUDE_CODE_SESSION_ID="${SID:-s1}" \
    CLAUDE_CODE_ENTRYPOINT="${ENTRY:-claude-desktop}" CLAUDE_PLUGIN_OPTION_RUN_TO_DONE="${RUN-true}" CLAUDE_PLUGIN_OPTION_AUTO_CONTINUE=false \
    CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT=40 CLAUDE_PLUGIN_OPTION_CONTEXT_WINDOW=200k CLAUDE_PLUGIN_OPTION_RESUME_HOOKS=true "$@"
}
stop() {  # stop [session]: the Stop hook; OUT is its reason, empty when the turn may end
  OUT=$(jq -nc --arg s "${1:-s1}" --arg c "$R" --arg t "$T" '{hook_event_name:"Stop",session_id:$s,cwd:$c,transcript_path:$t}' | hookenv "$PY" "$LOOP" stop 2>&1 | jq -r '.reason // empty' 2>&1)
}
say() { jq -nc --arg s "${2:-s1}" --arg c "$R" --arg p "$1" '{hook_event_name:"UserPromptSubmit",session_id:$s,cwd:$c,prompt:$p}' | hookenv "$PY" "$LOOP" prompt; }
request() { OUT=$(cd "$R" && hookenv "$PY" "$REQ" request --feature "${1:-$R/$F}" 2>&1); RC=$?; }
hand() {  # hand <end|start> <session> [reason or source] [cwd]
  local ev=SessionEnd key=reason; [ "$1" = end ] || { ev=SessionStart; key=source; }
  OUT=$(jq -nc --arg e "$ev" --arg s "$2" --arg k "$key" --arg v "${3:-clear}" --arg c "${4:-$R}" '{hook_event_name:$e,session_id:$s,cwd:$c,($k):$v}' |
    hookenv "$PY" "$HAND" "$1" 2>&1); RC=$?
}
wake() {
  OUT=$(jq -nc --arg s "$1" --arg c "$R" --arg t "$T" '{hook_event_name:"SessionStart",source:"clear",session_id:$s,cwd:$c,transcript_path:$t}' |
    SOS_STEALTH_WAKE_SECONDS=1 hookenv "$PY" "$HAND" wake 2>&1); RC=$?
}
running() { repo "${1-$'until: merge\n'}"; start; is "started" 0 "$RC"; filled 1000; stop; is "bound" s1 "$(st .session_id)"; }

os_001() {
  local text
  text=$(echo '{"hook_event_name":"UserPromptSubmit","prompt":"x"}' | hookenv "$PY" "$RULE" | jq -r .hookSpecificOutput.additionalContext)
  chk "the rule names the start command" contains "$text" "sos_stealth.py"
  chk "the rule: approved first" contains "$text" 'status: approved'
  chk "the rule: until" contains "$text" 'until:'
  chk "the rule: never approve by itself" contains "$text" '스스로 approved 로 바꾸지 않는다'
  is "off: silent" "" "$(echo '{"hook_event_name":"UserPromptSubmit"}' | RUN=false hookenv "$PY" "$RULE" 2>&1)"
  running
  is "in a run the rule is silent" "" "$(jq -nc --arg c "$R" '{hook_event_name:"UserPromptSubmit",cwd:$c,session_id:"s1"}' | hookenv "$PY" "$RULE" 2>&1)"
  local d
  for d in SPEC TC DESIGN MEASURE; do
    repo; sed -i.b 's/^status: approved/status: draft/' "$R/$F/$d.md"; start; is "$d.md a draft: refused" 1 "$RC"; chk "names $d.md" contains "$OUT" "$d.md"
  done
  repo; sed -i.b 's/^status: approved/status: draft/' "$R/$F/MEASURE.md"
  RUN=false start --switch --task=T1:one:AC-01,AC-02; is "the hook's command checks it without the option" 1 "$RC"
  RUN=false start; is "switch off: MEASURE.md as before" 0 "$RC"
  chk "the rule's command says so" contains "$text" 'start --switch --feature-dir'
  repo; printf -- '---\nstatus: "approved"\nuntil: merge\n---\n' >"$R/$F/SPEC.md"; start; is "a quoted value above until" 0 "$RC"
  repo; printf -- '---\ntags: [ui, api]\nstatus: approved\nuntil: merge\n---\n' >"$R/$F/SPEC.md"; RUN=false start; is "a list on one line above the mark" 0 "$RC"
  repo; printf -- '---\ntags: [org/repo#123, api]\nstatus: approved\nuntil: merge\n---\n' >"$R/$F/SPEC.md"; RUN=false start; is "an issue number in that list is no comment" 0 "$RC"
  repo; printf -- '---\nuntil: merge\ntags: [ui, # api]\nstatus: approved\n]\n---\n' >"$R/$F/SPEC.md"; RUN=false start; is "a list a comment leaves open: not approved" 1 "$RC"
}

os_002() {
  local v
  for v in '' $'until: deploy\n' $'until: merge\nuntil: pr\n' $'note: x\n  until: merge\n' $'note: "예시\nuntil: merge\n  끝"\n'; do repo "$v"; start; is "until ${v@Q}: refused" 1 "$RC"; chk "names until" contains "$OUT" 'until'; done
  repo $'until: pr\n'; start --task=T1:one:AC-01 --task=T2:two:AC-02; is "pr with two tasks: refused" 1 "$RC"
  running $'until: pr\n'; hub OPEN ''
  measure_doc >"$R/$F/MEASURE.md"; git -C "$R" commit -qam result
  cli task T1 --status pr --pr 7; is "pr before the gate: refused" 1 "$RC"
  cli review-path --pr 7; printf '[필수] 0건\n' >"$OUT"
  cli merge-ok --pr 7; is "the gate runs" 0 "$RC"; chk "and gives no merge command" lacks "$OUT" 'gh pr merge 7'
  is "merging stays blocked" 2 "$(guard "gh pr merge 7 --squash --match-head-commit $(git -C "$R" rev-parse HEAD)")"
  cli task T1 --status merged --pr 7; is "merged is no end here" 1 "$RC"
  git -C "$R" commit -q --allow-empty -m more; cli task T1 --status pr --pr 7; is "a commit after the gate: refused" 1 "$RC"
  git -C "$R" reset -q --soft HEAD~1; cli task T1 --status pr --pr 7; is "pr after the gate" 0 "$RC"
  stop; chk "then only the report is left" contains "$OUT" 'STEALTH-REPORT.md'
  cli finish; is "finishes" 0 "$RC"
  running; hub OPEN ''; measure_doc >"$R/$F/MEASURE.md"; git -C "$R" commit -qam result
  cli review-path --pr 7; printf '[필수] 0건\n' >"$OUT"; cli merge-ok --pr 7
  chk "until merge: the gate gives the command" contains "$OUT" 'gh pr merge 7 --squash'
  is "and it passes" 0 "$(guard "gh pr merge 7 --squash --match-head-commit $(git -C "$R" rev-parse HEAD)")"
  cli task T1 --status pr --pr 7; is "until merge: pr is no end" 1 "$RC"
  G=
}

os_003() {
  local v c h rel=$'until: release\nrelease_tag: v1.2.0\n'
  for v in $'until: release\n' $'until: release\nrelease_tag: -f\n' $'until: release\nrelease_tag: a b\n'; do repo "$v"; start; is "tag ${v@Q}: refused" 1 "$RC"; chk "names release_tag" contains "$OUT" release_tag; done
  repo "$rel"; git -C "$R" remote set-head origin -d; start; is "no record of the default branch: no start" 1 "$RC"
  chk "and it says how to record it" contains "$OUT" 'git remote set-head origin -a'
  running $'until: release\nrelease_tag: v1.2.0\n'
  is "before the merge: tag blocked" 2 "$(guard 'git tag v1.2.0 origin/main')"
  is "before the merge: release blocked" 2 "$(guard 'gh release create v1.2.0')"
  hub MERGED ''; cli task T1 --status merged --pr 7; is "merged without the gate: refused" 1 "$RC"
  set_state '.merge_ok = {"7":"x"}'; hub OPEN ''; cli task T1 --status merged --pr 7; is "not merged on GitHub: refused" 1 "$RC"
  hub MERGED ''; cli task T1 --status merged --pr 7; is "merged on GitHub" 0 "$RC"
  h=$(git -C "$R" rev-parse origin/main); is "its commit is kept" "$h" "$(st '.tasks[0].commit')"
  for c in 'git tag v1.2.0 origin/main' "git tag -a v1.2.0 -m 'sos 1.2.0' $h"; do is "passes: $c" 0 "$(guard "$c")"; done
  git -C "$R" tag v1.2.0 feat/demo~0; git -C "$R" commit -q --allow-empty -m "not merged"; git -C "$R" tag -f v1.2.0 >/dev/null
  is "a tag on unmerged work is not pushed" 2 "$(guard 'git push origin v1.2.0')"; is "nor released" 2 "$(guard 'gh release create v1.2.0')"
  git -C "$R" update-ref refs/remotes/origin/master feat/demo
  is "nor pushed when only an old master holds it" 2 "$(guard 'git push origin v1.2.0')"
  git -C "$R" tag -f v1.2.0 origin/main >/dev/null
  git -C "$R" remote set-head origin -d; is "no record of the default branch: nothing is guessed" 2 "$(guard 'git push origin v1.2.0')"
  git -C "$R" update-ref refs/remotes/origin/trunk origin/main; git -C "$R" symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/trunk
  is "passes on a default branch of any name" 0 "$(guard 'git push origin v1.2.0')"; git -C "$R" remote set-head origin main
  for c in 'git push origin v1.2.0' 'git push -q origin refs/tags/v1.2.0'; do is "passes: $c" 0 "$(guard "$c")"; done
  is "no release before the tag is pushed" 2 "$(guard 'gh release create v1.2.0')"
  git -C "$R" push -q origin feat/demo:refs/tags/v1.2.0; is "nor over another commit's tag on the remote" 2 "$(guard 'gh release create v1.2.0')"
  git -C "$R" push -qf origin v1.2.0
  for c in 'gh release create v1.2.0' 'gh release create v1.2.0 --title v1.2.0 --notes-file n.md'; do is "passes: $c" 0 "$(guard "$c")"; done
  for c in 'git tag v1.2.0' 'git tag v9 origin/main' 'git tag -f v1.2.0 origin/main' 'git tag -d v1.2.0' 'git tag v1.2.0 v9 origin/main' 'git push origin :v1.2.0' \
    'git push -f origin v1.2.0' 'git push origin v1.2.0 main' 'git push other v1.2.0' 'git push origin main' 'git push --tags' 'gh release create v9' \
    'gh release create --title v1.2.0 v9' 'gh release create v1.2.0 -R a/b' 'gh release create v1.2.0 --repo=a/b' 'gh release create v1.2.0 --target feat/demo' \
    'gh release delete v1.2.0' 'npm publish' 'docker push x' "cd $RT && gh release create v1.2.0" 'GH_REPO=a/b gh release create v1.2.0' \
    'gh release create v1.2.0; npm publish' "git -C $RT tag v1.2.0 origin/main" 'env GH_REPO=a/b gh release create v1.2.0'; do is "blocked: $c" 2 "$(guard "$c")"; done
  is "blocked with GH_REPO set" 2 "$(GH_REPO=a/b guard 'gh release create v1.2.0')"
  set_state '.tasks[0].commit = "'"$(git -C "$R" rev-parse HEAD)"'"'; is "a merged task the tag does not hold (nothing fetched): blocked" 2 "$(guard 'gh release create v1.2.0')"
  set_state '.tasks[0].commit = "'"$h"'"'
  stop; chk "the loop asks for the release" contains "$OUT" 'v1.2.0'
  chk "after a fetch" contains "$OUT" 'git fetch origin'
  cli finish; is "no finish with the tag alone" 1 "$RC"
  hub MERGED v1.2.0; set_state '.tasks[0].commit = "'"$(git -C "$R" rev-parse HEAD)"'"'; cli finish; is "nor on an older release without this work" 1 "$RC"
  set_state '.tasks[0].commit = "'"$h"'"'
  OUT=$(cd "$R" && GH_REPO=a/b PATH="$G:$PATH" python3 "$CLI" finish 2>&1); is "nor on another repository's word" 1 $?
  cli finish; is "finish after the release" 0 "$RC"
  repo "$rel"; start --task=T1:one:AC-01 --task=T2:two:AC-02; set_state '.merge_ok = {"7":"x"}'; hub MERGED ''; cli task T1 --status merged --pr 7
  cli task T2 --status merged --pr 7; is "another task's PR: refused" 1 "$RC"
  cli finish; is "no finish with a task left" 1 "$RC"
  running "$rel"; set_state '.tasks[0].status = "draft" | .current = null'
  is "a task left as a draft: no release" 2 "$(guard 'gh release create v1.2.0')"
  cli finish; is "and it can finish" 0 "$RC"
  running; set_state '.tasks[0].status = "merged" | .current = null'; is "until merge: no release" 2 "$(guard 'gh release create v1.2.0')"
  G=
}

os_004() {
  running; filled 150000
  stop; chk "full: the loop asks for the clear" contains "$OUT" "sos_continue.py request --feature $R/$F"
  chk "and for the list" contains "$OUT" '열린 작업 (이 세션)'
  request; is "the script takes it" 0 "$RC"; chk "request line" contains "$OUT" 'request id='
  heard '[sos-continue] mod 접수: 이 턴이 끝나고 세션이 쉬면 /clear 를 한 번 실행한다.'
  stop; is "accepted: the turn may end" "" "$OUT"; is "still running" false "$(st .paused)"
  running; stop; chk "not full: the next step as before" contains "$OUT" '다음 단계를 진행해'
  running; filled 150000; RUN=false stop; chk "switch off: no clear" lacks "$OUT" 'sos_continue.py'
  running; filled 150000; ENTRY=cli stop; chk "a terminal: no clear" lacks "$OUT" 'sos_continue.py'
}

os_005() {
  running; set_state '.tasks[0].stage = "ship"'; hand end s1
  hand start s2; is "the new session drives it" s2 "$(st .session_id)"
  chk "it reads the same task and stage" contains "$OUT" '단계 ship'; is "nothing handed over twice" null "$(st .handoff)"
  stop s2; chk "and goes on" contains "$OUT" '다음 단계를 진행해'; stop s1; is "the old session lets go" "" "$OUT"
  running; hand end s1 other; hand start s2; is "ended another way: not handed over" s1 "$(st .session_id)"
  running; hand end s1; hand start s2 startup; is "started another way: not taken" s1 "$(st .session_id)"
  running; hand end s9; hand start s2; is "another session's end hands over nothing" s1 "$(st .session_id)"
  running; hand end s1; git -C "$R" worktree add -q "$R-w" -b side; hand start s2 clear "$R-w"; is "another folder: not taken" s1 "$(st .session_id)"
  running; hand end s1; set_state '.handoff.engine += 1'; hand start s2; is "another window's session: not taken" s1 "$(st .session_id)"
  running; hand end s1; set_state '.handoff.at -= 600'; hand start s2; is "too late: not taken" s1 "$(st .session_id)"
  running; say '잠깐' >/dev/null; hand end s1; hand start s2; is "paused by a person: not taken" s1 "$(st .session_id)"
  running; RUN=false hand end s1; RUN=false hand start s2; is "switch off: not taken" s1 "$(st .session_id)"
  running; T="$RT/new.jsonl"; hand end s1; hand start s2; echo '{"type":"user","message":{"content":"<command-name>/clear</command-name>"}}' >"$T"
  wake s2; is "nothing saved, no turn: the run is woken" 2 "$RC"; chk "and told where it stands" contains "$OUT" 'state.json'
  wake s3; is "another session is not woken" 0 "$RC"; RUN=false wake s2; is "switch off: not woken" 0 "$RC"
  echo '{"type":"user","message":{"content":"<task-notification>"}}' >>"$T"; wake s2; is "a turn began: not woken" "0:" "$RC:$OUT"
  hand start s2 clear "$RT"; is "outside a repository: quiet" "0:" "$RC:$OUT"
  chk "registered on SessionEnd" jq -e '[.hooks.SessionEnd[].hooks[] | select(.command | contains("stealth_handoff.py\" end"))] | length == 1' "$PLUGIN/hooks/hooks.json"
  chk "registered on SessionStart clear" jq -e '[.hooks.SessionStart[] | select(.matcher == "clear") | .hooks[] | select(.command | contains("stealth_handoff.py\" start"))] | length == 1' "$PLUGIN/hooks/hooks.json"
}

os_006() {
  running; filled 150000; stop; stop
  chk "refused: the next step" contains "$OUT" '다음 단계를 진행해'; chk "not asked again in this stage" lacks "$OUT" 'sos_continue.py'
  stop; chk "nor at the stop after" lacks "$OUT" 'sos_continue.py'
  set_state '.tasks[0].stage = "ship"'; stop; chk "asked again in the next stage" contains "$OUT" 'sos_continue.py'
  heard '[sos-continue] mod 접수: 이 턴이 끝나고' assistant; sed -i.b 's/hook_additional_context/text/' "$T"; stop; chk "the model's own words are no acceptance" contains "$OUT" '다음 단계를 진행해'
  set_state '.tasks[0].stage = "x"'; stop; heard '[sos-continue] mod 접수: 이 턴이 끝나고' user; sed -i.b 's/hook_additional_context/tool_result/' "$T"
  stop; chk "nor a file that holds the line" contains "$OUT" '다음 단계를 진행해'
  running; is "a subagent's report does not pause the run" "" "$(say $'<agent-message from="a1">\n[Subagent hand-back] 보고\n</agent-message>')"; is "still running" false "$(st .paused)"
  say $'<agent-message from="a1">\n보고\n</agent-message>\n<task-notification>\n끝\n</task-notification>' >/dev/null; is "nor a report with a notice" false "$(st .paused)"
  say $'<agent-message from="a1">\n보고\n</agent-message>\n잠깐만' >/dev/null; is "a person's words after it do" true "$(st .paused)"
  running; is "the mod's note does not pause the run" "" "$(say '[sos-continue] 스텔스 이어 가기: 비우지 않았다(이유).')"; is "still running" false "$(st .paused)"
  say '잠깐 봐 줘' >/dev/null; is "a person's words do" true "$(st .paused)"
  running; filled 150000; SID=s7 request; is "another session's request: refused" 3 "$RC"; request "$R/docs/features"; is "another folder: refused" 3 "$RC"
  mod_cases sos-continue OS-006
}
os_007() { mod_cases sos-continue OS-007; }
os_008() {
  local pj="$PLUGIN/.claude-plugin/plugin.json"
  mod_cases sos-board OS-008
  chk "the option tells what is needed" jq -e '.userConfig.run_to_done.description | contains("until")' "$pj"
  chk "README tells about until" grep -qE '^\| `run_to_done` \|.*`until' "$ROOT/README.md"
  chk "the cycle skill tells about until" grep -q '`until:`' "$PLUGIN/skills/cycle/SKILL.md"
  chk "the spec skill writes until" grep -q '`until:`' "$PLUGIN/skills/spec/SKILL.md"
}
os_009() {
  local t suites=(stealth stealth-run stealth-scope stealth-guard stealth-compact run-to-done auto-continue-review sos-clear clear-keep context-guard restate-gate mods)
  printf '%s\n' "${suites[@]}" | xargs -P 4 -I{} bash -c 'bash "$1/tests/test-$3.sh" >"$2/$3.log" 2>&1 </dev/null; echo $? >"$2/$3.rc"' _ "$ROOT" "$RT" {}
  for t in "${suites[@]}"; do
    if [ "$(cat "$RT/$t.rc" 2>/dev/null)" = 0 ]; then ok "test-$t.sh passes"; else bad "test-$t.sh: $(grep -E '^  FAIL' "$RT/$t.log" | head -3)"; fi
  done
}

command -v claude >/dev/null 2>&1 || { bad "claude CLI not found"; summary; exit; }
for n in 001 002 003 004 005 006 007 008 009; do
  case "OS-$n" in "$want"*) ;; *) continue ;; esac
  [ "$n" != 009 ] || [ "$want" = OS-009 ] || continue
  ran=$((ran + 1)); CUR="OS-$n"; echo "== OS-$n"
  "os_$n"
done
[ "$ran" -gt 0 ] || bad "no case matches $want"
summary
