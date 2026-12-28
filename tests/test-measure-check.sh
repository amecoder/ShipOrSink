#!/usr/bin/env bash
# measure-check.py (plugins/sos/scripts): the design, result and table commands read a MEASURE.md and judge
# it by exit code only — 0 complete, 1 incomplete or unreadable (fail-closed). Cases: TC-002, TC-003, TC-007.
# Usage: test-measure-check.sh [TC-prefix]   e.g. TC-003 runs only the AC-03 cases.
# A prefix that matches no case exits 1, so an empty run never reads as a pass.
# shellcheck source=SCRIPTDIR/_measure_lib.sh
. "$(dirname "$0")/_measure_lib.sh"
W="$(mktemp -d "${TMPDIR:-/tmp}/sos-mcheck.XXXXXX")" || exit 99
trap 'rm -rf "$W"' EXIT

# doc <name> [result|design]: write a complete MEASURE.md to $W/<name> and print the path
doc() { measure_doc "${2:-result}" >"$W/$1"; echo "$W/$1"; }
# edit <file> <python expression on s>: rewrite the file with the expression's value
edit() { python3 - "$1" "$2" <<'EOF'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
s = eval(sys.argv[2])
open(p, "w", encoding="utf-8").write(s)
EOF
}
# section <name> <text>: replace the body of section `## <name>` (up to the next `## `) with text
section() { edit "$1" "__import__('re').sub(r'(## $2\n)(?:(?!## ).*\n?)*', lambda m: m.group(1) + '\n' + '''$3''' + '\n\n', s)"; }

tc_002_1() {
  local f; f="$(doc d1 design)"
  mc design "$f"; is "complete design: exit 0" 0 "$RC"
}
tc_002_2() {
  local f="$W/t2"
  cat >"$f" <<'EOF'
# <기능> — 측정 문서

## 가설

<이 변경이 무엇을 어떻게 바꾸는지, 반증할 수 있는 한 문장>

## 기준선

<!-- 바꾸기 전에 실제로 잰 값과 그 명령 -->
- <`명령`> → <값>

## 판정 기준

<채택과 기각을 가르는 값>

## 측정 방법

<AC 번호와 전후 같은 명령>

## 결과

<ship 전에 다시 잰 값>
EOF
  mc design "$f"; is "template only: exit 1" 1 "$RC"
  local w; for w in 가설 기준선 '판정 기준' '측정 방법'; do chk "names $w" contains "$ERR" "$w"; done
}
tc_002_3() {
  local f; f="$(doc d3 design)"
  edit "$f" "__import__('re').sub(r'## 판정 기준\n(?:(?!## ).*\n?)*', '', s)"
  mc design "$f"; is "no 판정 기준 section: exit 1" 1 "$RC"
  chk "names 판정 기준" contains "$ERR" "판정 기준"
}
tc_002_4() {
  local f; f="$(doc d4 design)"
  section "$f" 기준선 '- 지금 FAIL=3 이다'
  mc design "$f"; is "baseline without a command: exit 1" 1 "$RC"
  chk "names 기준선" contains "$ERR" "기준선"
  chk "says the command is missing" contains "$ERR" "명령"
}
tc_002_5() {
  local f; f="$(doc d5 design)"
  section "$f" 기준선 '- `bash tests/x2.sh` 를 돌린다'
  mc design "$f"; is "baseline without a value outside the code: exit 1" 1 "$RC"
  chk "names 기준선" contains "$ERR" "기준선"
  chk "says the value is missing" contains "$ERR" "값"
}
tc_002_6() {
  local f; f="$(doc d6 design)"
  section "$f" '측정 방법' '- `bash tests/x.sh` 를 전후에 돌린다'
  mc design "$f"; is "method without an AC number: exit 1" 1 "$RC"
  chk "names 측정 방법" contains "$ERR" "측정 방법"
}
tc_002_7() {
  local f; f="$(doc d7 design)"
  section "$f" 가설 '<!-- 한 문장으로 쓴다
     반증할 수 있게 -->

'
  mc design "$f"; is "hypothesis with only a comment: exit 1" 1 "$RC"
  chk "names 가설" contains "$ERR" "가설"
}
tc_002_8() {
  mc design "$W/none.md"; is "missing file: exit 1" 1 "$RC"
  chk "missing file: says why" test -n "$ERR"
  mkdir -p "$W/adir"
  mc design "$W/adir"; is "a folder: exit 1" 1 "$RC"
  chk "a folder: says why" test -n "$ERR"
}
tc_002_9() {
  local f before c; f="$(doc d9)"; before="$(sha256sum "$f")"
  for c in design result table; do mc "$c" "$f"; done
  is "the file is unchanged" "$before" "$(sha256sum "$f")"
}

tc_003_1() {
  local f; f="$(doc r1)"
  mc result "$f"; is "result with a value and 판정: 채택: exit 0" 0 "$RC"
}
tc_003_2() {
  local f; f="$(doc r2)"
  edit "$f" "s.replace('판정: 채택', '판정: 기각')"
  mc result "$f"; is "판정: 기각 is a result too: exit 0" 0 "$RC"
}
tc_003_3() {
  local f; f="$(doc r3 design)"
  mc result "$f"; is "result placeholder only: exit 1" 1 "$RC"
  chk "placeholder: names 결과" contains "$ERR" "결과"
  f="$(doc r3b)"
  edit "$f" "__import__('re').sub(r'## 결과\n(?:(?!## ).*\n?)*', '', s)"
  mc result "$f"; is "no result section: exit 1" 1 "$RC"
  chk "no section: names 결과" contains "$ERR" "결과"
}
tc_003_4() {
  local f; f="$(doc r4)"
  section "$f" 결과 '- `bash tests/x.sh` → FAIL=0'
  mc result "$f"; is "value without 판정: exit 1" 1 "$RC"
  chk "names 판정" contains "$ERR" "판정"
}
tc_003_5() {
  local f; f="$(doc r5)"
  section "$f" 결과 '- 다시 돌려 봤다
판정: 채택'
  mc result "$f"; is "판정 without a value: exit 1" 1 "$RC"
  chk "says the value is missing" contains "$ERR" "값"
}
tc_003_6() {
  local f; f="$(doc r6)"
  section "$f" 기준선 '- 지금 FAIL=3 이다'
  mc result "$f"; is "result fine, baseline without a command: exit 1" 1 "$RC"
  chk "names 기준선" contains "$ERR" "기준선"
}
tc_003_7() {
  local f; f="$(doc r7)"
  section "$f" 결과 '- `bash tests/x.sh` → FAIL=0
판정: 채택
판정: 기각'
  mc result "$f"; is "two verdicts: exit 1" 1 "$RC"
  chk "names 판정" contains "$ERR" "판정"
}

tc_007_1() {
  local f rows; f="$(doc t1)"
  mc table "$f"; is "table: exit 0" 0 "$RC"
  chk "header row" grep -qx '| 항목 | 내용 |' <<<"$OUT"
  rows="$(grep -E '^\| ' <<<"$OUT" | sed 1d | cut -d'|' -f2 | sed 's/^ *//; s/ *$//' | paste -sd, -)"
  is "five rows in order" "가설,기준선,판정 기준,측정 방법,결과" "$rows"
  chk "result row holds the verdict" grep -qE '^\| 결과 \|.*판정: 채택' <<<"$OUT"
}
tc_007_2() {
  local f; f="$(doc t2)"
  section "$f" 가설 'A | B 가 갈린다. 지금은 둘 다 통과한다.'
  mc table "$f"; is "table with a pipe: exit 0" 0 "$RC"
  is "seven table lines" 7 "$(grep -cE '^\|' <<<"$OUT")"
  chk "the pipe is escaped" grep -qF 'A \| B' <<<"$OUT"
}
tc_007_3() {
  local f; f="$(doc t3 design)"
  section "$f" '측정 방법' '- 전후에 돌린다'
  mc table "$f"; is "design incomplete: exit 1" 1 "$RC"
  chk "no table on stdout" lacks "$OUT" "| 항목 |"
}

# Regressions from the PR #123 review (r_mc_<finding>_...).
r_mc_1_ids_are_not_values() {  # an AC number, a commit hash or code is no measured value
  local f; f="$(doc m1 design)"
  section "$f" 기준선 '- AC-01: `npm test`'
  mc design "$f"; is "baseline with only AC-01 and a command: exit 1" 1 "$RC"
  chk "says the value is missing" contains "$ERR" "값"
  f="$(doc m1b)"
  section "$f" 결과 '- AC-01: 미측정 (c34dd1c 에서)
판정: 채택'
  mc result "$f"; is "result with only AC-01, a hash and 판정: exit 1" 1 "$RC"
  chk "says the re-measured value is missing" contains "$ERR" "값"
}
r_mc_2_ac_with_particle() {  # AC-01을 reads as AC-01; AC-010 is another number
  local f; f="$(doc m2 design)"
  section "$f" '측정 방법' '- AC-01을 `bash tests/x.sh` 로 검증한다'
  mc design "$f"; is "AC-01을: exit 0" 0 "$RC"
  section "$f" '측정 방법' '- AC-010 을 `bash tests/x.sh` 로 검증한다'
  mc design "$f"; is "AC-010 is not AC-NN: exit 1" 1 "$RC"
  section "$f" '측정 방법' '- AC-100 을 `bash tests/x.sh` 로 검증한다'
  mc design "$f"; is "AC-100 is an AC number: exit 0" 0 "$RC"
}
r_mc_6_undecided_verdict() {  # 판정: 채택/기각 is not chosen yet
  local f v; f="$(doc m6)"
  for v in '판정: 채택/기각' '판정: 채택 또는 기각' '판정: 미정'; do
    section "$f" 결과 "- \`bash tests/x.sh\` → FAIL=0
$v"
    mc result "$f"; is "[$v]: exit 1" 1 "$RC"
  done
}
r_mc_9_verdict_with_note() {  # second review: a chosen verdict may carry a note
  local f; f="$(doc m9)"
  section "$f" 결과 "- \`bash tests/x.sh\` → FAIL=3
판정: 기각 (채택 기준 미달)"
  mc result "$f"; is "기각 with a note: exit 0" 0 "$RC"
}
r_mc_10_ac_with_letter() {  # [제안]: AC-01a is not AC-01
  local f; f="$(doc m10 design)"
  section "$f" '측정 방법' '- AC-01a 를 `bash tests/x.sh` 로 잰다'
  mc design "$f"; is "AC-01a: exit 1" 1 "$RC"
}
r_mc_11_undecided_marked_up() {  # third review: bold or 「·」 still leaves the choice open
  local f v; f="$(doc m11)"
  for v in '판정: **채택** / **기각**' '판정: 채택·기각 중 택일'; do
    section "$f" 결과 "- \`bash tests/x.sh\` → FAIL=0
$v"
    mc result "$f"; is "[$v]: exit 1" 1 "$RC"
  done
}
r_mc_7_multiline_comment() {  # a heading or text inside a multi-line comment is no section
  local f; f="$(doc m7 design)"
  edit "$f" "__import__('re').sub(r'## 판정 기준\n', '<!--\n## 판정 기준\n', s).replace('## 측정 방법', '-->\n\n## 측정 방법')"
  mc design "$f"; is "판정 기준 only inside a comment: exit 1" 1 "$RC"
  chk "names 판정 기준" contains "$ERR" "판정 기준"
}

run_cases 'tc_00[237]_|r_mc_' "$@"
