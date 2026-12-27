#!/usr/bin/env bash
# The SessionEnd save hook (plugins/sos/hooks/resume_save.py): the last 「열린 작업」 block of an ending session goes
# into HANDOFF.md, one section per session, with a device mark. Cases TC-002 … TC-004 of
# docs/features/2026-12-27_auto-continue: the personal hook's tests (H1 … H23) ported, then the fixes — only
# sections this session was shown are replaced (shown record), and another device's sections are never shown nor
# removed. Usage: test-resume-save.sh [TC-prefix]; a prefix that matches no case exits 1.
# shellcheck source=SCRIPTDIR/_resume_lib.sh
. "$(dirname "$0")/_resume_lib.sh"

BLOCK1=$'본문 설명이야.\n\n상태: 커밋 ✗\n\n열린 작업 (이 세션)\n  1. 새 스킬 이름 정하기 (결정 대기)\n  2. 맥 pull·import (사용자)'
BLOCK2=$'다른 답.\n\n열린 작업 (이 세션)\n  1. 12-10 12:37 — 리눅스 export 확인 (예정)'
BLOCK_A=$'열린 작업 (이 세션)\n  1. 답 모양 머지할지 정하기 (결정 대기)\n  2. 리눅스 pull·import (사용자)'
BLOCK_B=$'열린 작업 (이 세션)\n  1. 중복 세션 닫을지 (결정 대기)'
BLOCK_C=$'열린 작업 (이 세션)\n  1. 합친 목록의 일 (결정 대기)'
# tr <name> <text...>: a transcript file under $RT holding one assistant record per text
tr_of() { local f="$RT/$1.jsonl"; shift; : >"$f"; local t; for t in "$@"; do add_assistant "$f" "$t"; done; printf '%s' "$f"; }

tc_002_1() {  # H1
  reset_handoff
  local t; t=$(tr_of t1 $'예전 답\n\n열린 작업 (이 세션)\n  1. 오래된 일 (보류)' "$BLOCK1")
  run_save clear "$t"
  is "exit 0" 0 "$RC"
  chk "last block both lines" grep -q '2. 맥 pull·import (사용자)' "$P/HANDOFF.md"
  chk "older block not saved" lacks "$(cat "$P/HANDOFF.md")" '오래된 일'
  chk "text outside the block not saved" lacks "$(cat "$P/HANDOFF.md")" '상태: 커밋'
  local s c; s=$(grep -n 'open-tasks:start' "$P/HANDOFF.md" | cut -d: -f1); c=$(grep -n '^## Current State' "$P/HANDOFF.md" | cut -d: -f1)
  chk "block before Current State" test "${s:-99}" -lt "${c:-0}"
  chk "session id first 8" grep -q '세션 abcd1234' "$P/HANDOFF.md"
  chk "body kept" grep -q '^- 다음' "$P/HANDOFF.md"
}
tc_002_2() {  # H2, H3
  reset_handoff
  run_save clear "$(tr_of t1 "$BLOCK1")"
  run_save clear "$(tr_of t2 "$BLOCK2")"
  is "one marker pair" 1 "$(grep -c 'open-tasks:start' "$P/HANDOFF.md")"
  chk "replaced by the new block" grep -q '리눅스 export 확인' "$P/HANDOFF.md"
  chk "old block gone" lacks "$(cat "$P/HANDOFF.md")" '새 스킬 이름'
  local r
  for r in logout other; do
    reset_handoff; run_save "$r" "$(tr_of t1 "$BLOCK1")"
    chk "$r end saves" grep -q '새 스킬 이름 정하기' "$P/HANDOFF.md"
  done
}
tc_002_3() {  # H4, H5
  reset_handoff; run_save clear "$(tr_of t2 "$BLOCK2")"
  local before; before=$(cat "$P/HANDOFF.md")
  run_save clear "$(tr_of t4 '그냥 잡담 답이야.')"
  is "no block leaves the file" "$before" "$(cat "$P/HANDOFF.md")"
  reset_handoff
  local t="$RT/t5.jsonl"; : >"$t"
  add_assistant "$t" "$BLOCK2"
  add_assistant "$t" $'형식 예시:\n```\n열린 작업 (이 세션)\n  1. 예시 항목 (예정)\n```\n끝.'
  add_assistant "$t" $'열린 작업 (이 세션)\n  1. 서브에이전트 일 (진행 중)' true
  run_save clear "$t"
  chk "real block saved" grep -q '리눅스 export 확인' "$P/HANDOFF.md"
  chk "fenced example ignored" lacks "$(cat "$P/HANDOFF.md")" '예시 항목'
  chk "sidechain ignored" lacks "$(cat "$P/HANDOFF.md")" '서브에이전트 일'
}
tc_002_4() {  # H6, H7, H9
  reset_handoff; run_save clear "$(tr_of t2 "$BLOCK2")"
  run_save clear "$(tr_of t6 $'다 끝났어.\n\n열린 작업: 없음')"
  chk "none replaces" grep -q '열린 작업: 없음' "$P/HANDOFF.md"
  chk "old list gone" lacks "$(cat "$P/HANDOFF.md")" '리눅스 export 확인'
  rm -f "$P/HANDOFF.md"
  run_save clear "$(tr_of t1 "$BLOCK1")"
  chk "created with a title" grep -q '^# HANDOFF' "$P/HANDOFF.md"
  chk "created with the list" grep -q '새 스킬 이름' "$P/HANDOFF.md"
  RC=0; printf 'not json' | hook_env "$SAVE" >"$RT/out" 2>"$RT/err" || RC=$?; ERR=$(cat "$RT/err")
  is "broken input exit 0" 0 "$RC"; chk "broken input no traceback" no_trace
  run_save clear "$RT/none.jsonl"; is "missing transcript exit 0" 0 "$RC"
  printf '[1,2]' | hook_env "$SAVE" >/dev/null 2>"$RT/err"; RC=$?; ERR=$(cat "$RT/err")
  is "array input exit 0" 0 "$RC"; chk "array input no traceback" no_trace
}
tc_002_5() {  # H11, H15, H16
  local ta tb t6 i
  ta=$(tr_of ta "$BLOCK_A"); tb=$(tr_of tb "$BLOCK_B"); t6=$(tr_of t6 $'열린 작업: 없음')
  reset_handoff
  run_save other "$ta" aaaaaaaa-1111; run_save clear "$tb" bbbbbbbb-2222
  is "both sessions kept" 3 "$(items)"
  chk "session and date shown" grep -q "세션 bbbbbbbb.*$(date +%Y-%m-%d)" "$P/HANDOFF.md"
  run_save other "$t6" bbbbbbbb-2222
  is "own list removed, other stays" 2 "$(items)"
  chk "no none line while others remain" lacks "$(cat "$P/HANDOFF.md")" '열린 작업: 없음'
  reset_handoff
  for i in 1 2 3 4; do
    run_save other "$(tr_of "tx$i" $'열린 작업 (이 세션)\n  1. 동시 종료 '"$i"$' (예정)')" "5555555$i-0000" &
  done
  wait
  is "four concurrent ends" 4 "$(items)"
}
# levels <file>: "ok" when no heading outside fenced code skips a level
levels() {
  python3 - "$1" <<'PY'
import re, sys
prev, fence = 0, False
for n, line in enumerate(open(sys.argv[1], encoding="utf-8"), 1):
    if re.match(r"\s*(```|~~~)", line):
        fence = not fence
    m = None if fence else re.match(r"(#{1,6}) ", line)
    if m:
        if prev and len(m.group(1)) > prev + 1:
            print(f"{n}: {line.rstrip()}"); sys.exit()
        prev = len(m.group(1))
print("ok")
PY
}
tc_002_6() {  # H14, H17
  reset_handoff
  python3 - "$P/HANDOFF.md" <<'PY'
import sys
p = sys.argv[1]
old = open(p, encoding="utf-8").read()
block = ("<!-- open-tasks:start -->\n### 직전 세션 열린 작업 — /clear 시점 자동 저장 (2026-11-28 00:33 · 세션 b61a0b42)\n\n"
         "열린 작업 (이 세션)\n  1. 옛 형식의 일 (결정 대기)\n<!-- open-tasks:end -->\n\n")
open(p, "w", encoding="utf-8").write(old.replace("## Current State", block + "## Current State", 1))
PY
  run_save other "$(tr_of ta "$BLOCK_A")" aaaaaaaa-1111
  is "legacy block kept and new added" 3 "$(items)"
  chk "legacy session named" grep -q '세션 b61a0b42' "$P/HANDOFF.md"
  reset_handoff; run_save other "$(tr_of ta "$BLOCK_A")" aaaaaaaa-1111; run_save clear "$(tr_of tb "$BLOCK_B")" bbbbbbbb-2222
  is "no skipped heading level" ok "$(levels "$P/HANDOFF.md")"
  chk "block ## and two ### sessions" test "$(grep -c '^### 세션 ' "$P/HANDOFF.md")" -eq 2
  handoff_with "$(section dddddddd-4444 2099-01-01T00:00:00+09:00 '닫힘: other' $'열린 작업 (이 세션)\n  1. 옛 단계 절의 일 (예정)')"
  sed -i 's/^### 세션 dddddddd/#### 세션 dddddddd/' "$P/HANDOFF.md"
  run_save other "$(tr_of ta "$BLOCK_A")" aaaaaaaa-1111
  chk "old #### rewritten" lacks "$(cat "$P/HANDOFF.md")" '#### 세션'
  chk "old section content kept" grep -q '옛 단계 절의 일' "$P/HANDOFF.md"
}
done_block() { awk '/^끝난 일 \(이 세션\) [0-9]+$/{f=1; print; next} f && /^  - /{print; next} {f=0}' "$P/HANDOFF.md"; }
tc_002_7() {  # H18 … H21
  reset_handoff
  local t db
  t=$(tr_of te $'열린 작업 (이 세션)\n  1. 지금 — 일-가 하기 (결정 대기)\n  2. 지금 — 일-나 하기 (사용자)\n  3. 지금 — 문구가 바뀔 일 (사용자)\n  4. 지금 — 일-다 하기 (진행 중)' \
    $'보고야.\n\n끝냄: 일-가 하기\n끝냄: 일-나 하기\n\n---\n\n열린 작업 (이 세션)\n  1. 지금 — 표현을 고친 같은 일 (사용자)\n  2. 지금 — 일-다 하기 (진행 중)' \
    $'- 끝냄: 일-다 하기  \n끝냄: 일-가 하기\n\n열린 작업 (이 세션)\n  1. 지금 — 표현을 고친 같은 일 (사용자)')
  run_save other "$t" eeeeeeee-5555
  db=$(done_block)
  is "count line" '끝난 일 (이 세션) 3' "$(head -1 <<<"$db")"
  is "newest first, names only" $'  - 일-가 하기\n  - 일-다 하기\n  - 일-나 하기' "$(sed -n '2,4p' <<<"$db")"
  chk "unmarked drop not counted" lacks "$(cat "$P/HANDOFF.md")" '문구가 바뀔 일'
  reset_handoff
  t="$RT/ti.jsonl"; : >"$t"
  add_assistant "$t" $'열린 작업 (이 세션)\n  1. 빠질 일 (예정)\n  2. 남을 일 (예정)'
  add_assistant "$t" $'앞으로 `끝냄: <일 이름>` 줄을 쓸게.\n답에 끝냄: 이라고 적는 거야.\n끝냄:\n```\n끝냄: 예시\n```'
  add_assistant "$t" '끝냄: 서브에이전트 일' true
  add_assistant "$t" $'열린 작업 (이 세션)\n  1. 남을 일 (예정)'
  run_save other "$t" 77777777-1111
  is "no done line for non-marks" "" "$(done_block)"
  reset_handoff
  t="$RT/tf.jsonl"; : >"$t"
  local i; for i in 1 2 3 4 5 6 7; do add_assistant "$t" "끝냄: 일곱-$i 하기"; done
  add_assistant "$t" $'열린 작업 (이 세션)\n  1. 지금 — 남은-일 하기 (결정 대기)'
  run_save other "$t" ffffffff-6666
  db=$(done_block)
  is "seven counted" '끝난 일 (이 세션) 7' "$(head -1 <<<"$db")"
  is "five names" 5 "$(grep -c '^  - ' <<<"$db")"
  t=$(tr_of tg $'다 끝났어.\n\n끝냄: 하나\n끝냄: 둘\n\n열린 작업: 없음')
  reset_handoff; run_save other "$(tr_of ta "$BLOCK_A")" aaaaaaaa-1111; run_save other "$t" 99999999-7777
  is "other lists stay with none + done" 2 "$(items)"
  is "done kept beside none" '끝난 일 (이 세션) 2' "$(head -1 <<<"$(done_block)")"
}
tc_002_8() {  # H22, H23
  reset_handoff
  run_save other "$(tr_of th $'열린 작업 (이 세션)\n  1. 지금 — 모델 올릴지 정하기 (결정 대기)\n     정할 것: 5.6으로 올릴지 / 추천: 올린다\n     왜: 새 모델이 나왔어\n  2. 지금 — 다른 일 (사용자)')" 88888888-8888
  chk "keyword line kept" grep -qxF '     정할 것: 5.6으로 올릴지 / 추천: 올린다' "$P/HANDOFF.md"
  is "two numbered items" 2 "$(items)"
  reset_handoff
  run_save other "$(tr_of tj $'열린 작업 (이 세션)\n1. 왼쪽 끝 일 하나 (예정)\n   메모 줄\n2. 왼쪽 끝 일 둘 (사용자)\n10. 왼쪽 끝 일 열 (보류)\n이어지는 본문이야.')" 66666666-2222
  is "flush list items" 3 "$(items)"
  chk "memo line kept" grep -qx '   메모 줄' "$P/HANDOFF.md"
  chk "text after the list left out" lacks "$(cat "$P/HANDOFF.md")" '이어지는 본문'
}
tc_002_9() {
  reset_handoff
  DEV=boxa run_save other "$(tr_of ta "$BLOCK_A")" aaaaaaaa-1111
  chk "marker carries device" grep -qE '^<!-- open-tasks:session id=aaaaaaaa-1111 saved=[^ ]+ device=boxa -->$' "$P/HANDOFF.md"
  DEV='bad device!' run_save other "$(tr_of ta "$BLOCK_A")" aaaaaaaa-1111
  chk "an invalid SOS_DEVICE falls back to the platform" grep -qE 'device=(linux|mac|windows) -->$' "$P/HANDOFF.md"
}

OLD_X=$'열린 작업 (이 세션)\n  1. 엑스-세션 일 (결정 대기)'
OLD_Y=$'열린 작업 (이 세션)\n  1. 와이-세션 일 (예정)'
two_old() {
  handoff_with "$(section xxxxxxxx-1111 2026-12-26T19:30:04+09:00 '닫힘: other' "$OLD_X" "$DEVICE")" \
    "$(section yyyyyyyy-2222 2026-12-26T19:00:00+09:00 '/clear' "$OLD_Y" "$DEVICE")"
}
tc_003_1() {
  two_old
  run_wake clear s3s3s3s3-1111
  is "wake woke" 2 "$RC"
  chk "both shown" contains "$ERR" '와이-세션 일'
  chk "shown record written" grep -q $'^s3s3s3s3-1111\t' "$SHOWN"
  run_save clear "$(tr_of tc "$BLOCK_C")" s3s3s3s3-1111
  is "shown sections replaced by this session's list" 1 "$(items)"
  chk "own list saved" in_block '합친 목록의 일'
  chk "x gone" lacks "$(cat "$P/HANDOFF.md")" '엑스-세션 일'
}
tc_003_2() {
  two_old; rm -f "$SHOWN"
  run_wake clear s3s3s3s3-1111
  # a list saved before this session started arrives after it started (another device pushed it): not shown
  python3 - "$P/HANDOFF.md" "$DEVICE" <<'PY'
import sys
p, dev = sys.argv[1], sys.argv[2]
s = open(p, encoding="utf-8").read()
late = (f"<!-- open-tasks:session id=llllllll-3333 saved=2026-12-26T19:10:00+09:00 device={dev} -->\n"
        "### 세션 llllllll · 저장 (닫힘: other)\n\n열린 작업 (이 세션)\n  1. 늦게-들어온 일 (결정 대기)\n\n")
open(p, "w", encoding="utf-8").write(s.replace("<!-- open-tasks:end -->", late + "<!-- open-tasks:end -->", 1))
PY
  local t; t=$(tr_of tc "$BLOCK_C"); add_clear_start "$t" -1
  run_save clear "$t" s3s3s3s3-1111
  chk "late list kept" in_block '늦게-들어온 일'
  chk "shown list replaced" lacks "$(cat "$P/HANDOFF.md")" '엑스-세션 일'
}
tc_003_3() {
  two_old; rm -f "$SHOWN"
  local t; t="$RT/tc3.jsonl"; : >"$t"; add_clear_start "$t" 1; add_assistant "$t" "$BLOCK_C"
  run_save clear "$t" s4s4s4s4-1111
  is "nothing shown, nothing replaced" 3 "$(items)"
}
tc_003_4() {
  local how
  for how in folder unreadable; do
    two_old; rm -rf "$DATA/resume"; mkdir -p "$DATA/resume"
    if [ "$how" = folder ]; then mkdir -p "$SHOWN"; else printf 's5s5s5s5-1111\t%s\txxxxxxxx-1111\t2026-12-26T19:30:04+09:00\n' "$P/HANDOFF.md" >"$SHOWN"; chmod 000 "$SHOWN"; fi
    run_save clear "$(tr_of tc "$BLOCK_C")" s5s5s5s5-1111
    is "$how: exit 0" 0 "$RC"
    chk "$how: other sections kept" in_block '엑스-세션 일'
    chk "$how: own list saved" in_block '합친 목록의 일'
    chmod 644 "$SHOWN" 2>/dev/null; rm -rf "$SHOWN"
  done
}
tc_003_5() {
  two_old; mkdir -p "$DATA/resume"
  printf 's6s6s6s6-1111\t%s\txxxxxxxx-1111\t2026-12-26T18:00:00+09:00\n' "$P/HANDOFF.md" >"$SHOWN"
  run_save clear "$(tr_of tc "$BLOCK_C")" s6s6s6s6-1111
  chk "re-saved section kept" in_block '엑스-세션 일'
}
tc_003_6() {
  two_old; rm -f "$SHOWN"
  local tp="$RT/derived.jsonl"
  printf '%s\n' '{"type":"derived-from","v":1,"sessionId":"s7s7s7s7-1111","sessions":[{"type":"claude_code_session","id":"xxxxxxxx-1111","via":"clear"}]}' >"$tp"
  run_first "$tp" s7s7s7s7-1111
  chk "first prompt got the lists" contains "$CTX" '엑스-세션 일'
  add_assistant "$tp" "$BLOCK_C"
  run_save other "$tp" s7s7s7s7-1111
  chk "old lists replaced, not duplicated" lacks "$(cat "$P/HANDOFF.md")" '엑스-세션 일'
  is "one list left" 1 "$(items)"
}
tc_004_1() {
  handoff_with "$(section llllllll-1111 2026-12-26T19:30:04+09:00 '닫힘: other' $'열린 작업 (이 세션)\n  1. 리눅스-표지 일 (진행 중)' linux)"
  DEV=mac run_wake clear m1m1m1m1-1111
  chk "linux list not in the mac wake" lacks "$ERR" '리눅스-표지 일'
  is "nothing of this device: quiet" 0 "$RC"
  DEV=mac run_save clear "$(tr_of tc "$BLOCK_C")" m1m1m1m1-1111
  chk "linux list kept" in_block '리눅스-표지 일'
  chk "mac list saved" in_block '합친 목록의 일'
}
tc_004_2() {
  handoff_with "$(section llllllll-1111 2026-12-26T19:30:04+09:00 '닫힘: other' $'열린 작업 (이 세션)\n  1. 리눅스-표지 일 (진행 중)' linux)"
  mkdir -p "$DATA/resume"; printf 'm2m2m2m2-1111\t%s\tllllllll-1111\t2026-12-26T19:30:04+09:00\n' "$P/HANDOFF.md" >"$SHOWN"
  DEV=mac run_save clear "$(tr_of tc "$BLOCK_C")" m2m2m2m2-1111
  chk "another device's section is never removed" in_block '리눅스-표지 일'
}
tc_004_3() {
  handoff_with "$(section uuuuuuuu-1111 2026-12-26T19:30:04+09:00 '닫힘: other' $'열린 작업 (이 세션)\n  1. 표식-없는 일 (진행 중)')" \
    "$(section oooooooo-2222 2026-12-26T19:00:00+09:00 '닫힘: other' $'열린 작업 (이 세션)\n  1. 다른-기기 일 (진행 중)' otherbox)"
  rm -f "$SHOWN"
  run_recover compact
  chk "recover shows the unmarked list" contains "$OUT" '표식-없는 일'
  chk "recover leaves the other device out" lacks "$OUT" '다른-기기 일'
  run_first "$RT/없는-기록.jsonl" u2u2u2u2-1111
  chk "first prompt shows the unmarked list" contains "$CTX" '표식-없는 일'
  chk "first prompt leaves the other device out" lacks "$CTX" '다른-기기 일'
  run_wake clear u1u1u1u1-1111
  chk "wake shows the unmarked list" contains "$ERR" '표식-없는 일'
  chk "wake leaves the other device out" lacks "$ERR" '다른-기기 일'
  run_save clear "$(tr_of tc "$BLOCK_C")" u1u1u1u1-1111
  chk "shown unmarked list replaced" lacks "$(cat "$P/HANDOFF.md")" '표식-없는 일'
  chk "other device kept" in_block '다른-기기 일'
}

tc_004_4() {
  command -v claude >/dev/null 2>&1 || { bad "$CUR claude CLI not found"; return; }
  local out; out=$(env -u CLAUDE_CONFIG_DIR claude plugin test "$ROOT/plugins/sos-board" 2>&1)
  chk "board reads the device mark" grep -q '^(pass) TC-004-4' <<<"$out"
  chk "no failing board test for it" lacks "$out" '(fail) TC-004-4'
}

run_cases 'tc_00[2-4]_' "$@"
