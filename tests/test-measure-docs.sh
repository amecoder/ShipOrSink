#!/usr/bin/env bash
# Measure design, the text side: the MEASURE.md template (references/measure.md), the skills and references
# that run measure-check.py, the output style's three lines and keywords, and this feature's own MEASURE.md.
# Cases: TC-001, TC-004, TC-005, TC-008, TC-014, TC-015, TC-017.
# Usage: test-measure-docs.sh [TC-prefix]   e.g. TC-005 runs only the AC-05 cases.
# A prefix that matches no case exits 1, so an empty run never reads as a pass.
# shellcheck source=SCRIPTDIR/_measure_lib.sh
. "$(dirname "$0")/_measure_lib.sh"
REF="$PLUGIN/references/measure.md"
SPEC="$PLUGIN/skills/spec/SKILL.md"
TCS="$PLUGIN/skills/tc/SKILL.md"
SHIP="$PLUGIN/skills/ship/SKILL.md"
CYCLE="$PLUGIN/skills/cycle/SKILL.md"
QUICK="$PLUGIN/references/quick-mode.md"
STYLE="$PLUGIN/output-styles/beginner-friendly.md"
OWN="$ROOT/docs/features/2026-12-26_measure-design/MEASURE.md"
W="$(mktemp -d "${TMPDIR:-/tmp}/sos-mdocs.XXXXXX")" || exit 99
trap 'rm -rf "$W"' EXIT

# first_block <file> <heading>: the first fenced block after the line `## <heading>`
first_block() {
  awk -v h="## $2" '$0 == h {on=1; next} on && !in_b && /^```/ {in_b=1; next} in_b && /^```$/ {exit} in_b' "$1" 2>/dev/null
}
# part <file> <heading regex>: the text from that `## ` heading to the next `## ` heading
part() { awk -v h="$2" '$0 ~ h {on=1; next} on && /^## /{exit} on' "$1" 2>/dev/null; }
# line_with <text> <word> <word>: the lines that hold both words
line_with() { grep -F -- "$2" <<<"$1" | grep -F -- "$3"; }
ship_step() {  # ship_step <n>: the text of step n. of the ship 「순서」 section
  part "$SHIP" '^## 순서' | awk -v n="$1" '$0 ~ "^"n"\\. "{p=1; print; next} p && /^[0-9]+\. /{exit} p'
}

tc_001_1() {
  local t heads
  t="$(first_block "$REF" 틀)"
  heads="$(grep -E '^## ' <<<"$t" | paste -sd, -)"
  is "template sections in order" "## 가설,## 기준선,## 판정 기준,## 측정 방법,## 결과" "$heads"
  printf '%s\n' "$t" >"$W/template.md"
  mc design "$W/template.md"; is "the bare template fails the design check" 1 "$RC"
}
tc_001_2() {
  local w
  for w in '### 가설' '### 기준선' '### 판정 기준' '### 측정 방법' '### 결과'; do
    chk "how to fill: $w" grep -qxF -- "$w" "$REF"
  done
  first_block "$REF" 예시 >"$W/example.md"
  chk "example is not empty" test -s "$W/example.md"
  mc result "$W/example.md"; is "the example passes the result check" 0 "$RC"
}
tc_001_3() {
  local f
  for f in "$SPEC" "$CYCLE" "$QUICK"; do
    chk "$(basename "$(dirname "$f")")/$(basename "$f") points at measure.md" grep -qF 'measure.md' "$f"
    chk "$(basename "$(dirname "$f")")/$(basename "$f") names MEASURE.md" grep -qF 'MEASURE.md' "$f"
  done
}
tc_004_1() {
  chk "spec checks the design before asking approval" test -n "$(line_with "$(grep -F 'measure-check.py' "$SPEC")" 'design' '승인을 구하기 전')"
}
tc_004_2() {
  chk "tc stops when the design check fails" test -n "$(line_with "$(grep -F 'measure-check.py' "$TCS")" 'design' '멈춘다')"
}
tc_005_1() {
  local steps; steps="$(part "$SHIP" '^## 순서')"
  chk "ship runs the result check" test -n "$(line_with "$steps" 'measure-check.py' 'result')"
  local n; n="$(grep -F 'measure-check.py' <<<"$steps" | grep -F result | head -1)"
  n="$(awk -v l="$n" '/^[0-9]+\. /{s=$0} $0 == l {print s; exit}' <<<"$steps" | grep -oE '^[0-9]+')"
  chk "that step says no PR on failure" grep -qF 'PR 을 만들지 않는다' <<<"$(ship_step "${n:-0}")"
}
tc_005_2() {
  chk "PR table has a 측정 row" grep -qE '^ *\| 측정 \|' "$SHIP"
  chk "the table command fills 「가설·검증」" test -n "$(line_with "$(cat "$SHIP")" 'measure-check.py' '가설·검증')"
  chk "names the table command" grep -qE 'measure-check\.py"? table' "$SHIP"
}
tc_005_3() {
  local s3 s4 hit
  s3="$(grep -n -m1 '^## Step 3: Test/QA' "$QUICK" | cut -d: -f1)"
  s4="$(grep -n -m1 '^## Step 4' "$QUICK" | cut -d: -f1)"
  hit="$(grep -n 'measure-check.py' "$QUICK" | grep result | cut -d: -f1 | head -1)"
  chk "result check between Step 3 and Step 4" test "${s3:-0}" -lt "${hit:-0}" -a "${hit:-0}" -lt "${s4:-0}"
}
tc_005_4() {
  chk "step 7 is still 증거" grep -qF '**증거**' <<<"$(ship_step 7)"
  chk "step 8 is still 겹침 검사" grep -qF '**겹침 검사**' <<<"$(ship_step 8)"
  chk "step 8 still reruns 1~7단계" grep -qF '1~7단계' <<<"$(ship_step 8)"
}
tc_008_1() {
  local s w; s="$(part "$STYLE" '^## 작업을 시작할 때')"
  for w in '`가설:`' '`측정:`' '`기준:`'; do chk "approval reply names $w" contains "$s" "$w"; done
  chk "the rule is for approval-seeking replies" contains "$s" "승인을 구하는 답"
}
tc_008_2() {
  local s; s="$(part "$STYLE" '^## 작업 완료 보고')"
  chk "반영 후 결과 first line names 채택·기각" test -n "$(line_with "$s" '첫 줄' '`채택`')"
  chk "names 기각" contains "$s" '`기각`'
  chk "names 전후 수치" contains "$s" "전후 수치"
}
tc_008_3() {
  local s w; s="$(part "$STYLE" '^## 맥락 줄과 열린 작업$')"
  for w in '`가설`' '`기준선`' '`판정`' '`결과`' '`측정 문서`'; do chk "keyword $w" contains "$s" "$w"; done
}
tc_008_4() {
  local s w; s="$(part "$STYLE" '^## 맥락 줄과 열린 작업$')"
  for w in '`정할 것`' '`추천`' '`왜`' '`뒤`' '`같은 일`'; do chk "old keyword $w kept" contains "$s" "$w"; done
  chk "test-output-style.sh passes" bash "$ROOT/tests/test-output-style.sh" >/dev/null 2>&1
}
tc_014_1() {
  local s; s="$(part "$CYCLE" '^## 스텔스')"
  chk "stealth: baseline before building" test -n "$(line_with "$s" '기준선' '구현 전')"
  chk "stealth: result before ship" test -n "$(line_with "$s" '결과' 'ship 전')"
  chk "stealth names measure-check.py" contains "$s" 'measure-check.py'
}
tc_014_2() {
  local q; q="$(cat "$QUICK")"
  chk "quick: baseline before building" test -n "$(line_with "$q" '기준선' '구현 전')"
  chk "quick: result before ship" test -n "$(line_with "$q" '결과' 'ship 전')"
}
tc_015_1() {  # the Task 1 tests and the old tests that read the files Task 1 changes
  local t
  for t in test-measure-check.sh test-measure-hook.sh "test-measure-docs.sh TC-00" "test-measure-docs.sh TC-014" \
           "test-measure-docs.sh TC-017" "test-stealth-run.sh TC-006" "test-ship-evidence-wiring.sh TC-014" \
           "test-ship-evidence-wiring.sh TC-015" test-output-style.sh test-decision-shape.sh test-skill-frontmatter.sh; do
    # shellcheck disable=SC2086  # "<file> <prefix>" splits on purpose
    chk "$t passes" bash -c 'cd "$1" && shift && bash tests/$1 ${2:-} >/dev/null 2>&1' _ "$ROOT" $t
  done
}
tc_017_1() {
  mc result "$OWN"; is "this feature's MEASURE.md passes the result check" 0 "$RC"
  [ "$RC" = 0 ] || echo "$ERR"
}

# Regressions from the PR #123 review (r_mc_<finding>_...).
r_mc_5_commit_result_before_evidence() {  # ship step 2 commits MEASURE.md before going on (step 7 needs a clean tree)
  local s; s="$(ship_step 2)"
  chk "step 2 commits MEASURE.md after the result" test -n "$(line_with "$s" 'MEASURE.md' '커밋한 뒤')"
  chk "step 2 says why: the evidence step" contains "$s" "7단계 증거"
  chk "step 7 is still 증거" grep -qF '**증거**' <<<"$(ship_step 7)"
  chk "step 8 is still 겹침 검사" grep -qF '**겹침 검사**' <<<"$(ship_step 8)"
}

run_cases 'tc_00[1458]_|tc_01[457]_|r_mc_' "$@"
