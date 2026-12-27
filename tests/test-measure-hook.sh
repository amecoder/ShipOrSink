#!/usr/bin/env bash
# The measure check hook (plugins/sos/hooks/measure-check.sh, logic in measure_check.py): on each new prompt it
# reads the previous reply and tells the model when an approval-seeking reply lacks the 가설:·측정:·기준: lines
# or a completion report lacks 채택·기각. It never blocks. Cases: TC-009, TC-010, TC-011.
# Usage: test-measure-hook.sh [TC-prefix]   e.g. TC-010 runs only the AC-10 cases.
# A prefix that matches no case exits 1, so an empty run never reads as a pass.
# shellcheck source=SCRIPTDIR/_measure_lib.sh
. "$(dirname "$0")/_measure_lib.sh"
HOOK="$PLUGIN/hooks/measure-check.sh"
W="$(mktemp -d "${TMPDIR:-/tmp}/sos-mhook.XXXXXX")" || exit 99
trap 'rm -rf "$W"' EXIT
HEAD='[sos 측정 검사]'

# mk_transcript <file> <text of the last reply>: an older reply first, so only the last one is checked
mk_transcript() {
  python3 - "$1" "$2" <<'EOF'
import json, sys
rows = [
  {"type": "user", "message": {"role": "user", "content": "첫 질문"}},
  {"type": "assistant", "message": {"id": "m1", "content": [{"type": "text", "text": "예전 답이야. 내가 이해한 대로라면 이걸 바꾸는 거야. 이대로 진행할까?"}]}},
  {"type": "user", "message": {"role": "user", "content": "둘째 질문"}},
  {"type": "assistant", "message": {"id": "m2", "content": [{"type": "text", "text": sys.argv[2]}]}},
  {"type": "assistant", "message": {"id": "m2", "content": [{"type": "tool_use", "name": "Bash", "input": {}}]}},
]
with open(sys.argv[1], "w", encoding="utf-8") as fh:
    for row in rows:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
EOF
}
# hook <reply> [switch value]: run the hook on a transcript whose last reply is <reply>; sets OUT and RC
hook() {
  local t="$W/t.$RANDOM.jsonl"
  mk_transcript "$t" "$1"
  hook_on "$t" "${2-true}"
}
# hook_on <transcript path> [switch value] [stdin text]: sets OUT and RC
hook_on() {
  local input="${3:-}"
  [ -n "$input" ] || input="$(printf '{"hook_event_name":"UserPromptSubmit","prompt":"응","transcript_path":"%s"}' "$1")"
  OUT="$(printf '%s' "$input" | CLAUDE_PLUGIN_OPTION_MEASURE_CHECK="${2-true}" bash "$HOOK" 2>/dev/null)"; RC=$?
}
silent() { is "exit 0" 0 "$RC"; is "no output" "" "$OUT"; }
reported() { is "exit 0" 0 "$RC"; chk "notice head" contains "$OUT" "$HEAD"; }

ASK_HEAD='README 의 설치 절을 고치는 일이야. 내가 이해한 대로라면 설치 명령 두 줄을 새 판으로 바꾸는 거야.'
ASK_TAIL='이대로 진행할까?'
THREE='가설: 설치 명령을 바꾸면 새 판이 깔린다
측정: `bash tests/test-install.sh`
기준: PASS 가 전과 같고 FAIL=0'
DONE_HEAD='설치 절을 고쳤어. 새 판 명령이 들어갔어.

**반영 후 결과**'

tc_009_1() {
  hook "$ASK_HEAD
가설: 설치 명령을 바꾸면 새 판이 깔린다
$ASK_TAIL"
  reported
  chk "names the missing lines" contains "$OUT" "측정:·기준:"
  chk "does not name the present line" lacks "$OUT" "가설:·"
}
tc_009_2() {
  hook "$ASK_HEAD
$THREE
$ASK_TAIL"
  silent
}
tc_009_3() {
  hook "설치 명령은 README 의 두 번째 절에 있어. 판 번호는 plugin.json 의 version 을 따라가고, 그 값을 바꾸면 설치본이 새로 받아."
  silent
}
tc_009_4() {
  hook "무엇을 만들지 내가 이해한 범위를 먼저 적을게. 아직 안 정해진 것을 묻는다.

1. 누가 쓰나?
   추천: 이 저장소를 쓰는 사람
2. 언제 막나?
   추천: ship 직전"
  silent
}
tc_009_5() {
  hook "$ASK_HEAD
\`\`\`
$THREE
\`\`\`
$ASK_TAIL"
  reported
  chk "all three named" contains "$OUT" "가설:·측정:·기준:"
}
tc_009_6() {
  hook "$ASK_HEAD
**가설:** 설치 명령을 바꾸면 새 판이 깔린다
- 측정: \`bash tests/test-install.sh\`
* **기준**: FAIL=0
$ASK_TAIL"
  silent
}
tc_009_7() {
  hook "$ASK_HEAD
$ASK_TAIL

---

열린 작업 (이 세션)
  1. 지금 — 설치 절 고치기 (결정 대기)
     정할 것: 고칠지 / 추천: 고친다
     가설: 설치 명령을 바꾸면 새 판이 깔린다
     측정: \`bash tests/test-install.sh\`
     기준: FAIL=0"
  reported
  chk "all three named" contains "$OUT" "가설:·측정:·기준:"
}

tc_010_1() {
  hook "$DONE_HEAD
설치 시험을 다시 돌렸어. PASS=12 FAIL=0 이야."
  reported
  chk "names 채택" contains "$OUT" "채택"
}
tc_010_2() {
  hook "$DONE_HEAD
채택 — FAIL 전 3 → 후 0
설치 시험을 다시 돌렸어."
  silent
}
tc_010_3() {
  hook "$DONE_HEAD
기각 — FAIL 전 3 → 후 3, 명령을 바꿔도 옛 판이 깔렸어
원인은 캐시야."
  silent
}
tc_010_4() {
  hook "설치 절을 고쳤어. 새 판 명령이 들어갔어.
직접 확인: bash tests/test-install.sh → 결과: PASS=12 FAIL=0"
  reported
}
tc_010_5() {
  hook "$DONE_HEAD
\`\`\`
채택 — FAIL 전 3 → 후 0
\`\`\`
설치 시험을 다시 돌렸어."
  reported
}

tc_011_1() {
  local reg def
  reg="$(jq -r '.hooks.UserPromptSubmit[]?.hooks[]?.command' "$PLUGIN/hooks/hooks.json" 2>/dev/null)"
  chk "registered on UserPromptSubmit" contains "$reg" '${CLAUDE_PLUGIN_ROOT}/hooks/measure-check.sh'
  def="$(jq -r '.userConfig.measure_check | "\(.type) \(.default)"' "$PLUGIN/.claude-plugin/plugin.json" 2>/dev/null)"
  is "userConfig.measure_check boolean, default true" "boolean true" "$def"
  chk "wrapper reads the option with sos_option" grep -q 'sos_option measure_check' "$HOOK"
}
tc_011_2() {
  local v reply="$ASK_HEAD
$ASK_TAIL"
  for v in false 0 off no FALSE; do
    hook "$reply" "$v"; is "switch $v: exit 0" 0 "$RC"; is "switch $v: no output" "" "$OUT"
  done
}
tc_011_3() {
  hook "$ASK_HEAD
$ASK_TAIL" ""
  reported
}
tc_011_4() {
  hook "I understand you want the two install lines in the README replaced with the new version. Shall I proceed?"
  silent
}
tc_011_5() {
  printf 'not json\n{"type":"assistant","message":\n' >"$W/broken.jsonl"
  hook_on "$W/broken.jsonl"; silent
  hook_on "$W/none.jsonl"; silent
  hook_on "$W/none.jsonl" true "not json at all"; silent
}

# Regressions from the PR #123 review (r_mc_<finding>_...).
r_mc_3_short_replies() {  # a short approval ask or report is checked; another short reply stays silent
  hook "README 오타만 고칠게. 이대로 진행할까?"
  reported
  chk "names the missing lines" contains "$OUT" "가설:·측정:·기준:"
  hook "오타 고쳤어.
직접 확인: grep -c 설치 README.md → 2"
  reported
  hook "응, 이해했어. 그렇게 할게."
  silent
  hook "README 두 번째 절이야."
  silent
}
r_mc_9_bold_verdict_line() {  # second review: the verdict line written in bold
  hook "설치 절을 고쳤어.

**반영 후 결과**
**채택 — FAIL 전 3 → 후 0**
설치 시험을 다시 돌렸어.

**개선안**
다음에는 캐시도 지운다."
  silent
}
r_mc_10_empty_result_then_heading() {  # third review: 채택 under the next ## part is not the result's
  hook "설치 절을 고쳤어.

**반영 후 결과**

## 개선안
다음에는 캐시 방식을 채택하자."
  reported
}
r_mc_4_verdict_only_in_result() {  # 채택 in 「수정 사항」 does not count for 「반영 후 결과」
  hook "설치 절을 고쳤어.

**수정 사항**
기존 방식을 채택했어. README 두 줄을 바꿨어.

**반영 후 결과**
설치 시험을 다시 돌렸어. PASS=12 FAIL=0 이야.

**개선안**
다음에는 캐시도 지운다."
  reported
  chk "names 채택" contains "$OUT" "채택"
  hook "설치 절을 고쳤어. 기존 방식을 채택했어.

README 두 줄을 바꿨어.
직접 확인: bash tests/test-install.sh → PASS=12 FAIL=0"
  reported
}
r_mc_8_grill_needs_numbered_questions() {  # one 추천: line without numbered questions is no grill round
  hook "$ASK_HEAD
추천: 새 판 명령만 바꾼다
$ASK_TAIL"
  reported
  chk "names the missing lines" contains "$OUT" "가설:·측정:·기준:"
}

run_cases 'tc_01[01]_|tc_009_|r_mc_' "$@"
