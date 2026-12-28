#!/usr/bin/env bash
# The hooks that hand saved open tasks to a new conversation (plugins/sos/hooks/resume_wake.py, resume_first.py,
# resume_recover.py) and how they step back for the personal hooks. Cases TC-005 … TC-008 of
# docs/features/2026-12-27_auto-continue: the personal tests W1 … W12, F1 … F11 and R1 … R3 ported.
# Usage: test-resume-start.sh [TC-prefix]; a prefix that matches no case exits 1.
# shellcheck source=SCRIPTDIR/_resume_lib.sh
. "$(dirname "$0")/_resume_lib.sh"

LIST=$'열린 작업 (이 세션)\n  1. PR 머지할지 정하기 (결정 대기)\n  2. 훅 테스트 쓰기 (진행 중)'
one_list() { handoff_with "$(section abcd1234-ffff 2026-11-27T14:44:00+09:00 '/clear' "$1" "$DEVICE")"; }

tc_005_1() {  # W1
  one_list "$LIST"; run_wake clear
  is "exit 2" 2 "$RC"
  is "stdout empty" "" "$OUT"
  chk "names HANDOFF" contains "$ERR" 'HANDOFF.md'
  chk "carries the list" contains "$ERR" '훅 테스트 쓰기 (진행 중)'
}
tc_005_2() {  # W2, W9
  one_list $'열린 작업 (이 세션)\n  1. PR 3 시작. 추천: 지금 이어서 하기 · /clear 뒤에 시작 (결정 대기)'; run_wake clear
  is "exit 2" 2 "$RC"
  chk "(진행 중) continues" contains "$ERR" '(진행 중)'
  chk "(예정) only when for a new session" grep -q '(예정).*새 세션' <<<"$ERR"
  chk "(결정 대기) does not start" contains "$ERR" '(결정 대기)'
  chk "stops with the list when nothing to do" grep -q '목록.*멈춘다' <<<"$ERR"
  chk "adds nothing not in the list" grep -q '목록에 없는.*더하지 않는다' <<<"$ERR"
  chk "merges per-session lists" grep -q '세션별 목록.*합쳐' <<<"$ERR"
  chk "/clear 뒤에 시작 starts regardless" grep -q '/clear 뒤에 시작.*표시와 상관없이' <<<"$ERR"
  chk "(사용자) does not start" contains "$ERR" '(사용자)'
  chk "no personal word" lacks "$ERR" '자기야'
}
tc_005_3() {  # W3, W4, W5, W6
  rm -f "$P/HANDOFF.md"; run_wake clear; chk "no HANDOFF: quiet" quiet
  printf '# HANDOFF\n\n## Current State\n' >"$P/HANDOFF.md"; run_wake clear; chk "no markers: quiet" quiet
  one_list '열린 작업: 없음'; run_wake clear; chk "none: quiet" quiet
  one_list "$LIST"
  local s; for s in startup resume compact; do run_wake "$s"; chk "$s: quiet" quiet; done
  RC=0; printf 'not json' | hook_env "$WAKE" >"$RT/out" 2>"$RT/err" || RC=$?; OUT=$(cat "$RT/out"); ERR=$(cat "$RT/err")
  chk "broken input: quiet" quiet
}
tc_005_4() {  # W8, W10
  local eight="" i n=0
  for i in 1 2 3 4 5 6 7 8; do eight="${eight}  ${i}. 항목-${i}-표지 할 일 (결정 대기)"$'\n'; done
  handoff_with "$(section cccccccc-3333 2026-12-18T14:03:00+09:00 '/clear' "열린 작업 (이 세션)"$'\n'"$eight" "$DEVICE")" \
    "$(section dddddddd-4444 2026-12-17T09:04:00+09:00 '닫힘: other' $'열린 작업 (이 세션)\n  1. 옛-세션-표지 할 일 (보류)' "$DEVICE")" \
    "$(section aaaaaaaa-1111 2026-11-28T00:33:00+09:00 '/clear' '열린 작업: 없음' "$DEVICE")"
  run_wake clear
  is "exit 2" 2 "$RC"
  for i in 1 2 3 4 5 6 7 8; do grep -q "항목-${i}-표지" <<<"$ERR" && n=$((n + 1)); done
  is "all eight items" 8 "$n"
  chk "second session too" contains "$ERR" '옛-세션-표지'
  chk "session marker line kept" contains "$ERR" 'open-tasks:session id=cccccccc'
  chk "nothing outside the block" lacks "$ERR" 'Current State'
}
tc_005_5() {  # W11
  local long="" i bytes
  for i in $(seq 1 400); do long="${long}  ${i}. 아주 긴 목록 항목 ${i} 번째 할 일 설명 (예정)"$'\n'; done
  one_list "열린 작업 (이 세션)"$'\n'"$long"; rm -f "$SHOWN"
  run_wake clear
  is "exit 2" 2 "$RC"
  chk "cut notice" contains "$ERR" '잘렸'
  chk "cut notice names the file" contains "$ERR" "HANDOFF.md"
  bytes=$(printf '%s' "$ERR" | wc -c | tr -d ' ')
  chk "message ≤ 9000 B ($bytes)" test "$bytes" -le 9000
  chk "first item there" grep -q '  1\. 아주 긴 목록 항목 1 번째' <<<"$ERR"
  chk "a cut section is not recorded as shown" lacks "$(cat "$SHOWN" 2>/dev/null)" 'abcd1234-ffff'
}
tc_005_6() {  # W12
  one_list $'열린 작업 (이 세션)\n  1. 지금 — 모델 올릴지 정하기 (결정 대기)\n     정할 것: 5.6으로 올릴지 / 추천: 올린다\n\n끝난 일 (이 세션) 1\n  - 리눅스 import 하기'
  run_wake clear
  is "exit 2" 2 "$RC"
  chk "keyword line as is" grep -qxF '     정할 것: 5.6으로 올릴지 / 추천: 올린다' <<<"$ERR"
  chk "done line as is" grep -qxF '  - 리눅스 import 하기' <<<"$ERR"
  one_list $'열린 작업: 없음\n\n끝난 일 (이 세션) 2\n  - 하나\n  - 둘'
  run_wake clear; chk "done only: quiet" quiet
}

DERIVED='{"type":"derived-from","v":1,"sessionId":"eeee5555-ffff","sessions":[{"type":"claude_code_session","id":"aaaa1111-2222","via":"clear"}]}'
ROUTE='{"type":"api-request-route","provider":"anthropic","credential":"login","sessionId":"eeee5555-ffff"}'
HUMAN='{"type":"user","message":{"role":"user","content":"이어서"},"origin":{"kind":"human"}}'
ASSIST='{"type":"assistant","message":{"role":"assistant","content":[{"type":"text","text":"네"}]}}'
CLEARHOOK='{"type":"attachment","attachment":{"type":"hook_success","hookName":"SessionStart:clear","exitCode":0}}'
T="$RT/transcript.jsonl"
transcript() { printf '%s\n' "$@" >"$T"; }
FLIST=$'열린 작업 (이 세션)\n  1. 표지-진행-항목 이어 가기 (진행 중) — `/clear` 뒤에 시작\n  2. 표지-결정-항목 정하기 (결정 대기)'
closed_list() { handoff_with "$(section aaaa1111-2222 "${2:-2026-12-22T14:54:56+09:00}" "${3:-닫힘: other}" "$1" "$DEVICE")"; }

tc_006_1() {  # F1, F2
  closed_list "$FLIST"; rm -f "$LOG" "$SHOWN"
  transcript "$DERIVED" "$ROUTE" "$HUMAN"; run_first
  is "exit 0" 0 "$RC"
  chk "UserPromptSubmit JSON" jq -e '.hookSpecificOutput.hookEventName == "UserPromptSubmit"' <<<"$OUT"
  chk "items there" contains "$CTX" '표지-결정-항목'
  chk "the first prompt comes first" contains "$CTX" '첫 글이 먼저'
  chk "marker line kept" contains "$CTX" 'open-tasks:session id=aaaa1111'
  chk "nothing outside the block" lacks "$CTX" 'Current State'
  chk "decision logged" grep -q 'injected' "$LOG"
  rm -f "$SHOWN"; transcript "$DERIVED" "$ROUTE"; run_first
  chk "prompt not yet written: still the first" test -n "$CTX"
}
tc_006_2() {  # F3
  closed_list "$FLIST"; rm -f "$SHOWN"
  transcript "$DERIVED" "$ROUTE" "$HUMAN"; run_first
  local f; f=$(grep '^- ' <<<"$CTX" | grep -v '첫 글이 먼저')
  run_wake clear
  local w; w=$(grep '^- ' <<<"$ERR")
  chk "rule lines exist" test -n "$w"
  is "same rule lines as the wake hook" "$w" "$f"
}
tc_006_3() {  # F4, F4b, F5, F6, F7
  closed_list "$FLIST"; rm -f "$LOG"
  transcript "$DERIVED" "$ROUTE" "$CLEARHOOK" "$HUMAN"; run_first
  chk "/clear command session: quiet" quiet
  is "one clear-command line" 1 "$(grep -c 'skip clear-command' "$LOG" 2>/dev/null || echo 0)"
  transcript "$DERIVED" "$ROUTE" "$CLEARHOOK" "$HUMAN" "$ASSIST" "$HUMAN"; run_first
  chk "later prompt: quiet" quiet
  is "still one line" 1 "$(grep -c 'skip clear-command' "$LOG" 2>/dev/null || echo 0)"
  transcript "$DERIVED" "$ROUTE" "$HUMAN" "$ASSIST" "$HUMAN"; run_first; chk "second prompt: quiet" quiet
  transcript "$ROUTE" "$HUMAN"; run_first; chk "not derived: quiet" quiet
  transcript "${DERIVED/\"clear\"/\"fork\"}" "$ROUTE" "$HUMAN"; run_first; chk "via fork: quiet" quiet
  transcript "$DERIVED" "$ROUTE" "$HUMAN"; rm -f "$P/HANDOFF.md"; run_first; chk "no HANDOFF: quiet" quiet
  closed_list '열린 작업: 없음'; run_first; chk "none: quiet" quiet
}
tc_006_4() {  # F8
  closed_list "$FLIST"; rm -f "$LOG"
  RC=0; printf 'not json' | hook_env "$FIRST" >"$RT/out" 2>"$RT/err" || RC=$?; OUT=$(cat "$RT/out"); ERR=$(cat "$RT/err")
  chk "broken input: quiet" quiet
  rm -f "$SHOWN"; ENTRY=cli run_first "$RT/없는-기록.jsonl"
  chk "missing transcript in a terminal: quiet" quiet
  chk "no-transcript reason logged" grep -q 'no-transcript' "$LOG"
}
tc_006_5() {  # F10
  local nofile="$RT/없는-기록.jsonl"
  rm -f "$SHOWN" "$LOG"
  closed_list "$FLIST" 2026-12-24T14:11:43+09:00
  run_first "$nofile"
  chk "old closed list attached" contains "$CTX" '표지-진행-항목'
  chk "says it may be a new session" contains "$CTX" '새로 연 세션일 수도'
  chk "logged unseen-save" grep -q 'injected unseen-save' "$LOG"
  chk "shown recorded" grep -q 'aaaa1111-2222' "$SHOWN"
  run_first "$nofile"; chk "same list for a second session: quiet" quiet
  closed_list "$FLIST" 2026-12-24T15:00:00+09:00; run_first "$nofile"
  chk "a newly saved list again" test -n "$CTX"
  rm -f "$SHOWN"; closed_list "$FLIST" 2026-12-24T15:00:00+09:00 '/clear'; run_first "$nofile"
  chk "/clear-saved list: quiet (the wake hook owns it)" quiet
  closed_list "$FLIST" 2026-12-24T15:00:00+09:00
  ENTRY=cli run_first "$nofile"; chk "terminal: quiet" quiet
  ENTRY=sdk-cli run_first "$nofile"; chk "claude -p: quiet" quiet
  chk "quiet runs record nothing" test ! -s "$SHOWN"
  transcript "$DERIVED" "$ROUTE" "$HUMAN"; run_first
  chk "transcript path attaches" test -n "$CTX"
  run_first "$nofile"; chk "then not again for the next session" quiet
}
tc_006_6() {  # F11
  rm -f "$SHOWN"
  closed_list $'열린 작업 (이 세션)\n  1. 지금 — 모델 올릴지 정하기 (결정 대기)\n     정할 것: 5.6으로 올릴지 / 추천: 올린다\n\n끝난 일 (이 세션) 1\n  - 리눅스 import 하기'
  run_first "$RT/없는-기록.jsonl"
  chk "keyword line as is" grep -qxF '     정할 것: 5.6으로 올릴지 / 추천: 올린다' <<<"$CTX"
  chk "done line as is" grep -qxF '  - 리눅스 import 하기' <<<"$CTX"
}
# command_rows <command> [hours from now]: what a command typed as the first input leaves in the transcript
command_rows() {
  local ts; ts=$(python3 -c 'import sys; from datetime import datetime, timedelta, timezone; print((datetime.now(timezone.utc) + timedelta(hours=float(sys.argv[1]))).strftime("%Y-%m-%dT%H:%M:%S.000Z"))' "${2:-0}")
  jq -nc --arg ts "$ts" '{type:"user",isMeta:true,timestamp:$ts,message:{role:"user",content:"<local-command-caveat>…</local-command-caveat>"}}'
  jq -nc --arg ts "$ts" --arg c "$1" '{type:"user",timestamp:$ts,message:{role:"user",content:("<command-name>"+$c+"</command-name>\n<command-args></command-args>")}}'
  jq -nc --arg ts "$ts" '{type:"system",subtype:"local_command",timestamp:$ts,content:"<local-command-stdout>ok</local-command-stdout>"}'
}
unclaimed() { rm -rf "$DATA/resume/claims"; }  # the next run is another conversation
late() { closed_list "$FLIST"; rm -f "$SHOWN" "$LOG"; unclaimed; run_late "${1:-startup}"; }
tc_006_7() {  # the app cleared, then a command came first (2026-12-28: /clear, /reload-plugins, and no list)
  local s
  for s in startup resume; do
    transcript "$DERIVED" "$ROUTE" "$(command_rows /reload-plugins)"; late "$s"
    is "$s: exit 2" 2 "$RC"
    chk "$s: carries the list" contains "$ERR" '표지-진행-항목'
    chk "$s: says why this turn started" contains "$ERR" '첫 입력이 명령'
  done
  chk "shown recorded" grep -q 'aaaa1111-2222' "$SHOWN"
  chk "decision logged" grep -q 'late.*woke' "$LOG"
  rm -f "$T"; closed_list "$FLIST"; unclaimed
  { sleep 0.5; transcript "$DERIVED" "$ROUTE" "$(command_rows /reload-plugins)"; } & LATE_WAIT=5 run_late startup; wait
  is "the transcript appears later: exit 2" 2 "$RC"
}
tc_006_8() {  # quiet whenever another hook or the person has it, or this is no cleared session
  local cmd; cmd=$(command_rows /reload-plugins)
  transcript "$DERIVED" "$ROUTE" "$HUMAN"; late; chk "a text came first: quiet" quiet
  transcript "$DERIVED" "$ROUTE" "$cmd" "$HUMAN"; late; chk "a text after the command: quiet" quiet
  transcript "$DERIVED" "$ROUTE" "$cmd" "$ASSIST"; late; chk "already answered: quiet" quiet
  transcript "$DERIVED" "$ROUTE" "$CLEARHOOK" "$cmd"; late; chk "/clear command session: quiet" quiet
  transcript "$DERIVED" "$ROUTE" "$(command_rows /sos-clear)"; late; chk "/sos-clear first: quiet" quiet
  transcript "$DERIVED" "$ROUTE" "$(command_rows /reload-plugins -2)"; late; chk "an old command, reopened: quiet" quiet
  transcript "$DERIVED" "$ROUTE" "$(command_rows /sos:cycle | head -2)"; late; chk "a command that is a prompt: quiet" quiet
  transcript "$DERIVED" "$ROUTE"; late; chk "nothing typed: quiet" quiet
  transcript "$ROUTE" "$cmd"; late; chk "not derived: quiet" quiet
  transcript "$DERIVED" "$ROUTE" "$cmd"
  late clear; chk "source clear: quiet" quiet
  ENTRY=cli late; chk "terminal: quiet" quiet
  RESUME_OPT=false late; chk "option off: quiet" quiet
  unclaimed; rm -f "$P/HANDOFF.md"; run_late startup; chk "no HANDOFF: quiet" quiet
  closed_list '열린 작업: 없음'; run_late startup; chk "none: quiet" quiet
  RC=0; printf 'not json' | hook_env "$LATE" >"$RT/out" 2>"$RT/err" || RC=$?; OUT=$(cat "$RT/out"); ERR=$(cat "$RT/err")
  chk "broken input: quiet" quiet
}
tc_006_9() {  # one hand-over per conversation, whichever hook comes first (review 2026-12-28)
  local cmd; cmd=$(command_rows /reload-plugins)
  transcript "$DERIVED" "$ROUTE" "$cmd"; late
  is "the first start wakes" 2 "$RC"
  run_late resume; chk "opened again before the reply: quiet" quiet
  transcript "$DERIVED" "$ROUTE" "$cmd" "$HUMAN"; run_first; chk "a prompt right after the wake gets no second list" quiet
  chk "and that is logged" grep -q 'skip late-wake' "$LOG"
  transcript "$DERIVED" "$ROUTE" "$cmd"; closed_list "$FLIST"; unclaimed; run_first
  chk "a prompt first: it gets the list" test -n "$CTX"
  run_late startup; chk "then no wake, its row not yet written" quiet
  unclaimed; personal_settings clear-resume-first-prompt.sh; run_first; chk "the personal first-prompt hook has it" quiet
  run_late startup; chk "then no wake either" quiet
  rm -f "$CONF/settings.json"
  transcript "$DERIVED" "$ROUTE" "$cmd" "$(command_rows /sos:cycle | head -2)"; late
  chk "a prompt command after a local one: quiet" quiet
  transcript "$DERIVED" "$ROUTE" "$cmd" "$(command_rows /reload-plugins)"; late; is "two local commands: exit 2" 2 "$RC"
  transcript "$DERIVED" "$ROUTE" "$cmd"; printf '{"type":"user","message":{"role":"us' >>"$T"; late
  chk "a row still being written: quiet" quiet
}
# personal_settings [names...]: the user's settings.json registering those personal hook files
personal_settings() {
  local n hooks="[]"
  for n in "$@"; do hooks=$(jq -c --arg c "bash ~/.claude/hooks/$n" '. + [{matcher:"",hooks:[{type:"command",command:$c}]}]' <<<"$hooks"); done
  jq -n --argjson h "$hooks" '{hooks:{SessionStart:$h}}' >"$CONF/settings.json"
}
tc_007_1() {  # R1, R2, R3
  mkdir -p "$H/.claude/compact-backups"; echo '{}' >"$H/.claude/compact-backups/20261124-000000-other.jsonl"
  reset_handoff; run_recover clear
  is "exit 0" 0 "$RC"
  chk "no backup path" lacks "$OUT" 'compact-backups'
  chk "reminder" contains "$OUT" '리마인더'
  printf '# HANDOFF\n\n<!-- open-tasks:start -->\n## 직전 세션 열린 작업\n\n<!-- open-tasks:session id=a saved=x -->\n### 세션 aaaaaaaa\n\n열린 작업 (이 세션)\n  1. 블록 안의 일 (예정)\n\n<!-- open-tasks:end -->\n\n## ▶ 지금 할 일\n\n지금 할 일 본문\n\n## 지난 기록\n\n지난 본문\n' >"$P/HANDOFF.md"
  run_recover clear
  chk "block items" contains "$OUT" '블록 안의 일'
  chk "next section" contains "$OUT" '지금 할 일 본문'
  chk "stops before the third" lacks "$OUT" '지난 본문'
  RC=0; printf 'not json' | hook_env "$RECOVER" >"$RT/out" 2>"$RT/err" || RC=$?
  is "broken input exit 0" 0 "$RC"
}
tc_007_2() {
  handoff_with "$(section mmmmmmmm-1111 2026-12-26T19:30:04+09:00 '닫힘: other' $'열린 작업 (이 세션)\n  1. 이-기기 일 (진행 중)' "$DEVICE")" \
    "$(section nnnnnnnn-2222 2026-12-26T19:00:00+09:00 '닫힘: other' $'열린 작업 (이 세션)\n  1. 저-기기 일 (진행 중)' farbox)"
  run_recover compact
  chk "own device list" contains "$OUT" '이-기기 일'
  chk "other device left out" lacks "$OUT" '저-기기 일'
  chk "no personal rule sentence" lacks "$OUT" '한글 응답'
  chk "no personal word" lacks "$OUT" '자기야'
}
tc_008_1() {
  personal_settings handoff-open-tasks.sh clear-resume-wake.sh clear-resume-first-prompt.sh session-compact-recover.sh
  reset_handoff; local before; before=$(cat "$P/HANDOFF.md")
  local t="$RT/p.jsonl"; : >"$t"; add_assistant "$t" $'열린 작업 (이 세션)\n  1. 개인-훅-있을-때 일 (진행 중)'
  run_save clear "$t"; chk "save steps back" quiet
  is "HANDOFF untouched" "$before" "$(cat "$P/HANDOFF.md")"
  one_list "$LIST"; rm -f "$SHOWN"
  run_wake clear; chk "wake steps back" quiet
  transcript "$DERIVED" "$ROUTE" "$HUMAN"; run_first; chk "first prompt steps back" quiet
  run_recover clear; chk "recover steps back" quiet
  chk "nothing recorded" test ! -s "$SHOWN"
  rm -f "$CONF/settings.json"
}
tc_008_2() {
  personal_settings handoff-open-tasks.sh
  one_list "$LIST"; run_wake clear
  is "only the save steps back: wake still wakes" 2 "$RC"
  personal_settings handoff-open-tasks.sh clear-resume-wake.sh clear-resume-first-prompt.sh session-compact-recover.sh
  transcript "$DERIVED" "$ROUTE" "$(command_rows /reload-plugins)"; late
  is "no personal hook does the late wake: it still wakes" 2 "$RC"
  printf '{ broken' >"$CONF/settings.json"
  run_wake clear; is "broken settings: sos runs" 2 "$RC"
  rm -f "$CONF/settings.json"
}

run_cases 'tc_00[5-8]_' "$@"
