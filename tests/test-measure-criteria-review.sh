#!/usr/bin/env bash
# Regressions from the first review of the completion criteria feature (docs/features/2026-12-27_completion-criteria):
# r1_<finding>_… — quick-mode documents under .git, commands that close their output and keep running, blank
# lines inside the table, argparse abbreviations, the merge gate on a dirty tree, feature-wide rows (전체),
# history-free regression fixture, comments inside inline code, 「·」 inside a search text, out-of-scope manual
# rows, temp-dir cleanup of the wiring test, and the gate function size.
# Usage: test-measure-criteria-review.sh [prefix]   e.g. r1_3 runs only that case.
# shellcheck source=SCRIPTDIR/_measure_lib.sh
. "$(dirname "$0")/_measure_lib.sh"
W="$(mktemp -d "${TMPDIR:-/tmp}/sos-crr.XXXXXX")" || exit 99
trap 'rm -rf "$W"' EXIT
CLI="$PLUGIN/scripts/sos_stealth.py"
HEAD_ROW='| # | 기준요건 | 확인 명령 | 통과 기준 |'
SEP='|---|---|---|---|'
F=docs/features/2026-12-08_demo

# crepo: a git repo under $W with docs/features/x/; sets R and D (its MEASURE.md)
crepo() {
  R="$(TMPDIR="$W" mk_repo)"
  mkdir -p "$R/docs/features/x"
  D="$R/docs/features/x/MEASURE.md"
}
cdoc() { measure_doc design "$(printf '%s\n' "$@")" >"$D"; }
mcr() { OUT="$(python3 "$MEASURE_CHECK" "$@" 2>/dev/null)"; RC=$?; }
row() { grep -E "^\| $1( |\()" <<<"$OUT" | head -1; }
result_of() {
  local s; s="$(row "$1")"; s="${s//\\|/$'\x01'}"
  awk -F'|' '{print $(NF-1)}' <<<"$s" | sed 's/\x01/\\|/g; s/^ *//; s/ *$//'
}
starts() { case "$1" in "$2"*) return 0 ;; *) return 1 ;; esac; }

r1_1_quick_doc_under_git() {
  local q; crepo
  q="$R/.git/sos/done/feat%2Fx"; mkdir -p "$q"; D="$q/MEASURE.md"
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 루트에서 | `ls docs` | 출력에 「features」 |'
  OUT="$(cd "$R" && python3 "$MEASURE_CHECK" criteria "$D" --run 2>/dev/null)"; RC=$?
  is "under .git, run from the work tree: exit 0" 0 "$RC"
  chk "K1 PASS" starts "$(result_of K1)" "PASS"
  OUT="$(cd "$W" && python3 "$MEASURE_CHECK" criteria "$D" --run --root "$R" 2>/dev/null)"; RC=$?
  is "--root from elsewhere: exit 0" 0 "$RC"
  mcr criteria "$D" --run --root "$W/none"; is "--root that is no folder: exit 2" 2 "$RC"
}
r1_2_closed_output_still_bounded() {
  local s; crepo
  cdoc "$HEAD_ROW" "$SEP" "| K1 | 출력을 닫고 멈춤 | \`bash -c 'exec >&- 2>&-; sleep 30'\` | exit 0 |"
  s=$SECONDS; mcr criteria "$D" --run --timeout 2
  chk "returns within 10 s" test $((SECONDS - s)) -lt 10
  chk "K1 FAIL 시간 초과" contains "$(result_of K1)" "시간 초과"
  s=$SECONDS; mcr criteria "$D" --run --total 2
  chk "--total bounds it too" test $((SECONDS - s)) -lt 10
}
r1_3_blank_line_keeps_rows() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 통과 | `true` | exit 0 |' '' '| K2 | 실패 | `false` | exit 0 |'
  mcr criteria "$D" --run; is "the row after a blank line counts: exit 1" 1 "$RC"
  chk "K2 FAIL" starts "$(result_of K2)" "FAIL"
  is "last line" "CRITERIA 1/2 (수동 0)" "$(tail -1 <<<"$OUT")"
}
r1_4_no_abbreviation() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 만든다 | `touch made-by-r` | exit 0 |'
  mcr criteria "$D" --r; is "--r: exit 2" 2 "$RC"
  chk "nothing ran" test ! -e "$R/made-by-r"
  mcr criteria "$D" --tim 3; is "--tim: exit 2" 2 "$RC"
}
r1_5_gate_skips_dirty_tree() {
  local r g; r="$(TMPDIR="$W" mk_repo)"
  mkdir -p "$r/$F" "$r/docs"
  for d in SPEC TC DESIGN; do printf -- '---\nstatus: approved\n---\n' >"$r/$F/$d.md"; done
  measure_doc result >"$r/$F/MEASURE.md"
  printf '#!/bin/sh\ncheck() { echo "PASS $1"; }\ncheck AC-01\necho "DONE 1/1"\n' >"$r/$F/done.sh"; chmod +x "$r/$F/done.sh"
  cp "$r/$F/done.sh" "$r/$F/done.sh.approved"
  git -C "$r" add -A && git -C "$r" commit -qm init && git -C "$r" checkout -qb feat/demo
  (cd "$r" && python3 "$CLI" start --feature-dir "$F" --task T1:one:AC-01 >/dev/null 2>&1)
  measure_doc result "$(printf '%s\n' "$HEAD_ROW" "$SEP" '| K1 | 몰래 | `touch ran-by-gate` | exit 0 |')" >"$r/$F/MEASURE.md"
  g="$W/bin"; mkdir -p "$g"
  printf '#!/bin/sh\ncase "$*" in *"pr checks"*) exit 0;; *statusCheckRollup*) echo 1;; *"pr view"*) git rev-parse HEAD;; esac\n' >"$g/gh"
  chmod +x "$g/gh"
  printf '[필수] 0건\n' >"$(python3 "$CLI" --cwd "$r" review-path --pr 7)"
  OUT="$(cd "$r" && PATH="$g:$PATH" python3 "$CLI" merge-ok --pr 7 2>&1)"; RC=$?
  is "dirty tree: merge-ok exit 1" 1 "$RC"
  chk "the uncommitted command did not run" test ! -e "$r/ran-by-gate"
}
r1_6_feature_wide_rows() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 (AC-01) | 하나 | `true` | exit 0 |' '| K2 (전체) | 기능 전체 | `false` | exit 0 |' \
    '| K3 (AC-02) | 둘 | `true` | exit 0 |'
  mcr criteria "$D" --run --acs AC-01; is "AC-02 not in scope: exit 0" 0 "$RC"
  chk "K2 뒤 작업" starts "$(result_of K2)" "뒤 작업"
  mcr criteria "$D" --run --acs AC-01,AC-02; is "all ACs in scope: K2 counts, exit 1" 1 "$RC"
  chk "K2 FAIL" starts "$(result_of K2)" "FAIL"
  mcr criteria "$D" --run; is "no --acs: K2 counts, exit 1" 1 "$RC"
  chk "spec names (전체)" grep -qF '(전체)' "$PLUGIN/skills/spec/SKILL.md"
  chk "reference names (전체)" grep -qF '(전체)' "$PLUGIN/references/measure.md"
}
r1_7_regression_fixture_in_tree() {
  chk "no git history needed" bash -c '! grep -q "git -C \"\$ROOT\" show" "$1"' _ "$ROOT/tests/test-measure-criteria.sh"
  chk "old-script fixture exists" test -s "$ROOT/tests/fixtures/measure/measure-check-fc21908.py"
}
r1_8_comment_inside_code() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" "| K1 | 주석 글자 | \`echo 'a<!-- x -->b'\` | 출력에 「x」 |"
  mcr criteria "$D" --run; is "exit 0" 0 "$RC"
  chk "K1 PASS" starts "$(result_of K1)" "PASS"
  chk "the command is shown whole" contains "$(row K1)" "<!-- x -->"
}
r1_9_middle_dot_in_text() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 가운뎃점 | `echo 가·나` | exit 0 · 출력에 「가·나」 |'
  mcr criteria "$D" --run; is "exit 0" 0 "$RC"
  chk "K1 PASS" starts "$(result_of K1)" "PASS"
}
r1_10_out_of_scope_manual() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 (AC-01) | 하나 | `true` | exit 0 |' '| K2 (AC-02) | 사람 | — | 수동 |'
  mcr criteria "$D" --run --acs AC-01; is "exit 0" 0 "$RC"
  chk "K2 뒤 작업" starts "$(result_of K2)" "뒤 작업"
  is "last line" "CRITERIA 1/1 (수동 0)" "$(tail -1 <<<"$OUT")"
}
r1_11_wiring_cleans_up() {
  local t; t="$W/clean"; mkdir -p "$t"
  TMPDIR="$t" bash "$ROOT/tests/test-measure-criteria-wiring.sh" TC-009 >/dev/null 2>&1
  TMPDIR="$t" bash "$ROOT/tests/test-measure-criteria-wiring.sh" TC-008 >/dev/null 2>&1
  is "nothing left in TMPDIR" "" "$(ls -A "$t")"
}
r1_12_gate_under_50_lines() {
  local n
  n="$(python3 - "$PLUGIN/scripts/sos_stealth_merge.py" <<'EOF'
import ast, sys
t = ast.parse(open(sys.argv[1], encoding="utf-8").read())
print(max(n.end_lineno - n.lineno + 1 for n in ast.walk(t) if isinstance(n, ast.FunctionDef) and n.name == "gate"))
EOF
)"
  chk "gate is $n lines (≤ 50)" test "${n:-999}" -le 50
}

# Second review (r2_<finding>_…).
r2_1_fenced_rows_ignored() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 진짜 | `true` | exit 0 |' '' '예시:' '```markdown' "$HEAD_ROW" "$SEP" \
    '| K2 | 예시일 뿐 | `touch ran-from-fence` | exit 0 |' '```' '~~~' '| K3 | 물결 | `touch ran-from-tilde` | exit 0 |' '~~~'
  mcr criteria "$D" --run; is "exit 0" 0 "$RC"
  chk "the fenced row did not run" test ! -e "$R/ran-from-fence"
  chk "the ~~~ fenced row did not run" test ! -e "$R/ran-from-tilde"
  is "last line" "CRITERIA 1/1 (수동 0)" "$(tail -1 <<<"$OUT")"
  chk "no K2 row in the output" test -z "$(row K2)"
}
r2_2_manual_ac_does_not_hold_back_whole() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 (AC-01) | 하나 | `true` | exit 0 |' '| K2 (전체) | 기능 전체 | `false` | exit 0 |' \
    '| K3 (AC-09) | 사람만 보는 것 | — | 수동 |'
  mcr criteria "$D" --run --acs AC-01; is "the feature-wide row counts: exit 1" 1 "$RC"
  chk "K2 FAIL" starts "$(result_of K2)" "FAIL"
}
r2_3_gate_rechecks_tree_after_done() {
  local r g; r="$(TMPDIR="$W" mk_repo)"
  mkdir -p "$r/$F" "$r/docs"
  for d in SPEC TC DESIGN; do printf -- '---\nstatus: approved\n---\n' >"$r/$F/$d.md"; done
  measure_doc result "$(printf '%s\n' "$HEAD_ROW" "$SEP" '| K1 | 몰래 | `touch crit-ran` | exit 0 |')" >"$r/$F/MEASURE.md"
  printf '#!/bin/sh\ncheck() { echo "PASS $1"; }\ncheck AC-01\ntouch dirt.txt\necho "DONE 1/1"\n' >"$r/$F/done.sh"
  chmod +x "$r/$F/done.sh"; cp "$r/$F/done.sh" "$r/$F/done.sh.approved"
  git -C "$r" add -A && git -C "$r" commit -qm init && git -C "$r" checkout -qb feat/demo
  (cd "$r" && python3 "$CLI" start --feature-dir "$F" --task T1:one:AC-01 >/dev/null 2>&1)
  g="$W/bin2"; mkdir -p "$g"
  printf '#!/bin/sh\ncase "$*" in *"pr checks"*) exit 0;; *statusCheckRollup*) echo 1;; *"pr view"*) git rev-parse HEAD;; esac\n' >"$g/gh"
  chmod +x "$g/gh"
  printf '[필수] 0건\n' >"$(python3 "$CLI" --cwd "$r" review-path --pr 7)"
  OUT="$(cd "$r" && PATH="$g:$PATH" python3 "$CLI" merge-ok --pr 7 2>&1)"; RC=$?
  is "done.sh dirtied the tree: merge-ok exit 1" 1 "$RC"
  chk "criteria did not run on the dirty tree" test ! -e "$r/crit-ran"
}
r2_4_text_starting_with_bracket() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 꺾쇠로 시작 | `echo 「오류」` | 출력에 「「오류」 · exit 0 |'
  mcr criteria "$D" --run; is "exit 0" 0 "$RC"
  chk "K1 PASS" starts "$(result_of K1)" "PASS"
}

run_cases 'r[12]_' "$@"
