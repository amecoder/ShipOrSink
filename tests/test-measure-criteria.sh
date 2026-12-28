#!/usr/bin/env bash
# measure-check.py criteria (plugins/sos/scripts, logic in measure_criteria.py): reads the 「완료 기준요건」 table of
# a MEASURE.md, and with --run runs each check command without a shell from the repository root and fills the
# result column. Also the design check's new section rule. Cases: TC-001 … TC-007 of
# docs/features/2026-12-27_completion-criteria.
# Usage: test-measure-criteria.sh [TC-prefix]   e.g. TC-004 runs only the AC-04 cases.
# A prefix that matches no case exits 1, so an empty run never reads as a pass.
# shellcheck source=SCRIPTDIR/_measure_lib.sh
. "$(dirname "$0")/_measure_lib.sh"
TMPS=()
trap 'rm -rf "${TMPS[@]}"' EXIT
HEAD_ROW='| # | 기준요건 | 확인 명령 | 통과 기준 |'
SEP='|---|---|---|---|'
OLD_MC="$ROOT/tests/fixtures/measure/measure-check-fc21908.py"   # measure-check.py before this feature (fc21908)

# crepo: a fresh git repo with docs/features/x/; sets R (repo) and D (its MEASURE.md path)
crepo() {
  R="$(mk_repo)"; TMPS+=("$R")
  mkdir -p "$R/docs/features/x"
  D="$R/docs/features/x/MEASURE.md"
}
# cdoc <criteria body lines...>: write $D with that 「완료 기준요건」 body (one argument per line)
cdoc() { measure_doc design "$(printf '%s\n' "$@")" >"$D"; }
# mcr <args...>: run measure-check.py; sets OUT, ERR and RC
mcr() {
  local e; e="$(mktemp "${TMPDIR:-/tmp}/sos-mcr.XXXXXX")"
  OUT="$(python3 "$MEASURE_CHECK" "$@" 2>"$e")"; RC=$?
  ERR="$(cat "$e")"; rm -f "$e"
}
run_d() { mcr criteria "$D" --run "$@"; }
# row <id>: the output table line of that row
row() { grep -E "^\| $1( |\()" <<<"$OUT" | head -1; }
# cells <line>: number of cells (escaped \| is no border)
cells() { local s="${1//\\|/$'\x01'}"; awk -F'|' '{print NF-2}' <<<"$s"; }
# result_of <id>: the last cell of that row
result_of() {
  local s; s="$(row "$1")"; s="${s//\\|/$'\x01'}"
  awk -F'|' '{print $(NF-1)}' <<<"$s" | sed 's/\x01/\\|/g; s/^ *//; s/ *$//'
}
starts() { case "$1" in "$2"*) return 0 ;; *) return 1 ;; esac; }

tc_001_1() {
  crepo
  cdoc '| # | 기준요건 | 확인 명령 | 통과 기준 | 결과 |' '|---|---|---|---|---|' \
    '| K1 (AC-01) | 하나 | `true` | exit 0 | |' \
    '| K2 | 둘 | `false` | exit 1 | |' \
    '| K3 | 셋 | — | 수동 | 사람이 봤다 |'
  mcr criteria "$D"; is "exit 0" 0 "$RC"
  chk "header row" grep -qxF '| # | 기준요건 | 확인 명령 | 통과 기준 | 결과 |' <<<"$OUT"
  is "rows in order" "K1,K2,K3" "$(grep -oE '^\| K[0-9]+' <<<"$OUT" | sed 's/^| //' | paste -sd, -)"
  is "K1 not measured yet" "아직 재지 않음" "$(result_of K1)"
  is "K2 not measured yet" "아직 재지 않음" "$(result_of K2)"
  chk "K3 keeps the person's result" contains "$(result_of K3)" "사람이 봤다"
  chk "no CRITERIA line without --run" lacks "$OUT" "CRITERIA"
}
tc_001_2() {
  local before; crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 만든다 | `touch made.txt` | exit 0 |'
  before="$(sha256sum "$D")"
  mcr criteria "$D"; is "exit 0" 0 "$RC"
  chk "the command did not run" test ! -e "$R/made.txt"
  is "the file is unchanged" "$before" "$(sha256sum "$D")"
}
tc_001_3() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 기계 | `true` | exit 0 |' '| K2 | 사람 | | 수동 |'
  mcr criteria "$D"; is "exit 0" 0 "$RC"
  chk "manual row without a result column" contains "$(result_of K2)" "수동 — 사람이 적는다"
}

tc_002_1() {
  crepo
  measure_doc design none >"$D"
  mcr criteria "$D"; is "no section: exit 2" 2 "$RC"; chk "no section: names it" contains "$ERR" "완료 기준요건"
  cdoc "- 표 대신 글만 있다"
  mcr criteria "$D"; is "no table: exit 2" 2 "$RC"; chk "no table: names the section" contains "$ERR" "완료 기준요건"
  cdoc "$HEAD_ROW" "$SEP"
  mcr criteria "$D"; is "header only: exit 2" 2 "$RC"; chk "header only: names the section" contains "$ERR" "완료 기준요건"
}
tc_002_2() {
  crepo
  cdoc '| # | 기준요건 | 확인 명령 |' '|---|---|---|' '| K1 | 하나 | `true` |'
  mcr criteria "$D"; is "missing column: exit 2" 2 "$RC"
  chk "names 통과 기준" contains "$ERR" "통과 기준"
}
tc_002_3() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| X1 | 번호 틀림 | `true` | exit 0 |' '| K1 | 하나 | `true` | exit 0 |' \
    '| K1 | 같은 번호 | `true` | exit 0 |' '| K2 | 바름 | `true` | exit 0 |'
  mcr criteria "$D"; is "bad rows: exit 1" 1 "$RC"
  chk "X1 row flagged" contains "$(row X1)" "줄 오류"
  chk "duplicate K1 flagged" contains "$(grep -E '^\| K1 ' <<<"$OUT" | sed -n 2p)" "줄 오류"
  is "K2 still listed" "아직 재지 않음" "$(result_of K2)"
  chk "stderr names the bad row" contains "$ERR" "X1"
}
tc_002_4() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 맨 글 | true | exit 0 |' '| K2 | 코드 둘 | `true` `false` | exit 0 |' \
    '| K3 | 바름 | `true` | exit 0 |'
  mcr criteria "$D"; is "bad command cells: exit 1" 1 "$RC"
  chk "K1 names 명령" contains "$(result_of K1)" "명령"
  chk "K2 names 명령" contains "$(result_of K2)" "명령"
  is "K3 fine" "아직 재지 않음" "$(result_of K3)"
}
tc_002_5() {
  local id; crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 글 | `true` | 통과하면 |' '| K2 | exit 둘 | `true` | exit 0 · exit 1 |' \
    '| K3 | 수동 섞임 | `true` | 수동 · exit 0 |' '| K4 | 큰 수 | `true` | exit 300 |' \
    '| K5 | 빈 글 | `true` | 출력에 「」 |' '| K6 | 바름 | `true` | exit 0 · 출력에 「x」 |'
  mcr criteria "$D"; is "bad rules: exit 1" 1 "$RC"
  for id in K1 K2 K3 K4 K5; do chk "$id flagged" contains "$(result_of "$id")" "줄 오류"; done
  is "K6 fine" "아직 재지 않음" "$(result_of K6)"
}
tc_002_6() {
  crepo; cdoc "$HEAD_ROW" "$SEP" '| K1 | 하나 | `true` | exit 0 |'
  mcr criteria "$R/none.md"; is "missing file: exit 2" 2 "$RC"; chk "missing file: says why" test -n "$ERR"
  mcr criteria "$R/docs"; is "a folder: exit 2" 2 "$RC"
  mcr criteria; is "no path: exit 2" 2 "$RC"
  mcr criteria "$D" --bogus; is "unknown flag: exit 2" 2 "$RC"
  mcr criteria "$D" --run --timeout abc; is "--timeout abc: exit 2" 2 "$RC"
  mcr criteria "$D" --run --timeout 0; is "--timeout 0: exit 2" 2 "$RC"
}
tc_002_7() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | A \| B 가 갈린다 | `true` | exit 0 |'
  mcr criteria "$D"; is "exit 0" 0 "$RC"
  is "five cells" 5 "$(cells "$(row K1)")"
  chk "escaped pipe kept" contains "$(row K1)" 'A \| B'
}

tc_003_1() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 참 | `true` | exit 0 |' '| K2 | 거짓을 0 으로 | `false` | exit 0 |' \
    '| K3 | 거짓 | `false` | exit 1 |' "| K4 | 셋 | \`python3 -c 'import sys; sys.exit(3)'\` | exit 3 |"
  run_d; is "one FAIL: exit 1" 1 "$RC"
  chk "K1 PASS" starts "$(result_of K1)" "PASS"
  chk "K2 FAIL" starts "$(result_of K2)" "FAIL"
  chk "K2 names exit 1" contains "$(result_of K2)" "exit 1"
  chk "K3 PASS" starts "$(result_of K3)" "PASS"
  chk "K4 PASS" starts "$(result_of K4)" "PASS"
  is "last line" "CRITERIA 3/4 (수동 0)" "$(tail -1 <<<"$OUT")"
}
tc_003_2() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 있음 | `echo hello world` | 출력에 「hello」 |' \
    '| K2 | 없음 | `echo bye` | 출력에 「hello」 |' \
    "| K3 | 오류 쪽 | \`python3 -c 'import sys; sys.stderr.write(\"oops\")'\` | 출력에 「oops」 |"
  run_d; is "exit 1" 1 "$RC"
  chk "K1 PASS" starts "$(result_of K1)" "PASS"
  chk "K2 FAIL" starts "$(result_of K2)" "FAIL"
  chk "K2 says 없음" contains "$(result_of K2)" "없음"
  chk "K3 PASS (stderr counts)" starts "$(result_of K3)" "PASS"
}
tc_003_3() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 둘 다 | `echo hi` | exit 0 · 출력에 「hi」 |' \
    "| K2 | 출력만 | \`bash -c 'echo hi; exit 1'\` | exit 0 · 출력에 「hi」 |"
  run_d; is "exit 1" 1 "$RC"
  chk "K1 PASS" starts "$(result_of K1)" "PASS"
  chk "K2 FAIL" starts "$(result_of K2)" "FAIL"
}
tc_003_4() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 하나 | `true` | exit 0 |' '| K2 | 둘 | `echo ok` | 출력에 「ok」 |' '| K3 | 사람 | — | 수동 |'
  run_d; is "all machine rows PASS: exit 0" 0 "$RC"
  chk "K3 MANUAL" starts "$(result_of K3)" "MANUAL"
  is "last line" "CRITERIA 2/2 (수동 1)" "$(tail -1 <<<"$OUT")"
}
tc_003_5() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 사람 | — | 수동 |' '| K2 | 사람 | | 수동 |'
  run_d; is "only manual rows: exit 1" 1 "$RC"
  is "last line" "CRITERIA 0/0 (수동 2)" "$(tail -1 <<<"$OUT")"
}
tc_003_6() {
  local long; crepo
  long="$(printf 'y%.0s' $(seq 300))"
  cdoc "$HEAD_ROW" "$SEP" "| K1 | 끝 줄 | \`printf 'a\\nlast-line\\n'\` | exit 0 |" "| K2 | 긴 줄 | \`echo $long\` | exit 0 |"
  run_d; is "exit 0" 0 "$RC"
  chk "K1 shows the last line" contains "$(result_of K1)" "last-line"
  chk "K1 shows exit 0" contains "$(result_of K1)" "exit 0"
  chk "K2 cut with …" contains "$(result_of K2)" "…"
  chk "K2 not the whole line" lacks "$(result_of K2)" "$(printf 'y%.0s' $(seq 121))"
}

tc_004_1() {
  local s; crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 멈춤 | `sleep 30` | exit 0 |' '| K2 | 다음 | `true` | exit 0 |'
  s=$SECONDS; run_d --timeout 2
  chk "within 10 s" test $((SECONDS - s)) -lt 10
  chk "K1 FAIL" starts "$(result_of K1)" "FAIL"
  chk "K1 says 시간 초과" contains "$(result_of K1)" "시간 초과"
  chk "K2 still PASS" starts "$(result_of K2)" "PASS"
}
tc_004_2() {
  local s; crepo
  cdoc "$HEAD_ROW" "$SEP" "| K1 | 손자 | \`bash -c 'sleep 60 & echo \$! > gc.pid; wait'\` | exit 0 |" \
    "| K2 | 남은 손자 | \`bash -c 'sleep 60 & echo \$! > gc2.pid; echo started'\` | exit 0 |"
  s=$SECONDS; run_d --timeout 2
  chk "within 15 s" test $((SECONDS - s)) -lt 15
  sleep 1
  chk "timed-out grandchild killed" bash -c '! kill -0 "$(cat "$1")" 2>/dev/null' _ "$R/gc.pid"
  chk "K2 PASS though its grandchild held the pipe" starts "$(result_of K2)" "PASS"
  chk "left-behind grandchild killed" bash -c '! kill -0 "$(cat "$1")" 2>/dev/null' _ "$R/gc2.pid"
}
tc_004_3() {
  local s; crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 하나 | `sleep 5` | exit 0 |' '| K2 | 둘 | `sleep 5` | exit 0 |'
  s=$SECONDS; run_d --total 2
  chk "within 10 s" test $((SECONDS - s)) -lt 10
  chk "K1 FAIL" starts "$(result_of K1)" "FAIL"
  chk "K2 FAIL" starts "$(result_of K2)" "FAIL"
  is "exit 1" 1 "$RC"
}
tc_004_4() {
  local res rc kib; crepo
  cdoc "$HEAD_ROW" "$SEP" \
    "| K1 | 큰 출력 | \`python3 -c \"import sys; w=sys.stdout.write; [w('x'*1048575+chr(10)) for _ in range(64)]; print('THE-END')\"\` | 출력에 「THE-END」 |"
  res="$(python3 - "$MEASURE_CHECK" "$D" <<'EOF'
import platform, resource, subprocess, sys
p = subprocess.run([sys.executable, sys.argv[1], "criteria", sys.argv[2], "--run"], capture_output=True)
kib = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
if platform.system() == "Darwin":
    kib //= 1024
sys.stdout.write(f"{p.returncode} {kib}\n" + p.stdout.decode("utf-8", "replace"))
EOF
)"
  rc="$(head -1 <<<"$res" | cut -d' ' -f1)"; kib="$(head -1 <<<"$res" | cut -d' ' -f2)"
  OUT="$(sed 1d <<<"$res")"
  is "64 MiB output: exit 0" 0 "$rc"
  chk "K1 last line THE-END" contains "$(result_of K1)" "THE-END"
  chk "peak memory under 40 MiB (got ${kib} KiB)" test "${kib:-999999}" -lt 40960
}
tc_004_5() {
  local n rows=(); crepo
  for n in 65533 65534 65535 65536 65537; do
    rows+=("| K$((n - 65532)) | 경계 $n | \`python3 -c \"import sys; sys.stdout.write('x'*$n+'NEEDLE')\"\` | 출력에 「NEEDLE」 |")
  done
  cdoc "$HEAD_ROW" "$SEP" "${rows[@]}"
  run_d; is "all five PASS: exit 0" 0 "$RC"
  is "last line" "CRITERIA 5/5 (수동 0)" "$(tail -1 <<<"$OUT")"
}
tc_004_6() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 없는 것 | `no-such-program-sos-x` | exit 0 |' '| K2 | 틀린 줄 | true | exit 0 |' \
    '| K3 | 바름 | `true` | exit 0 |'
  run_d; is "exit 1" 1 "$RC"
  chk "K1 FAIL" starts "$(result_of K1)" "FAIL"
  chk "K1 says 실행할 수 없음" contains "$(result_of K1)" "실행할 수 없음"
  chk "K2 row error" contains "$(result_of K2)" "줄 오류"
  chk "K3 PASS" starts "$(result_of K3)" "PASS"
}

tc_005_1() {
  crepo; mkdir -p "$R/docs/features/x/sub"
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 루트에서 | `ls docs` | 출력에 「features」 |'
  (cd "$R/docs/features/x/sub" && mcr criteria ../MEASURE.md --run; echo "$RC" >"$R/rc"; printf '%s' "$OUT" >"$R/out")
  OUT="$(cat "$R/out")"
  is "exit 0" 0 "$(cat "$R/rc")"
  chk "K1 PASS from a subfolder" starts "$(result_of K1)" "PASS"
}
tc_005_2() {
  local id; crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | > | `echo a > m1` | exit 0 |' '| K2 | ; | `touch m2; touch m3` | exit 0 |' \
    '| K3 | && | `true && touch m4` | exit 0 |' '| K4 | $ | `echo $HOME` | exit 0 |' '| K5 | * | `ls *` | exit 0 |' \
    '| K6 | env | `FOO=1 env` | exit 0 |' '| K7 | 파이프 | `touch m5 \| cat` | exit 0 |' '| K8 | 괄호 | `(touch m6)` | exit 0 |' \
    '| K9 | & | `touch m7 &` | exit 0 |' '| K10 | ~ | `ls ~` | exit 0 |' '| K11 | ? | `ls m?` | exit 0 |'
  run_d; is "exit 1" 1 "$RC"
  for id in K1 K2 K3 K4 K5 K6 K7 K8 K9 K10 K11; do chk "$id refused as shell" contains "$(result_of "$id")" "셸"; done
  chk "nothing ran" test -z "$(cd "$R" && ls m* a 2>/dev/null)"
}
tc_005_3() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" "| K1 | 셸을 밝힘 | \`bash -c 'echo a \\| tr a b'\` | 출력에 「b」 |"
  run_d; is "exit 0" 0 "$RC"
  chk "K1 PASS" starts "$(result_of K1)" "PASS"
}
tc_005_4() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 하나 | `true` | exit 0 |' '| K2 | 둘 | `true` | exit 0 |' '| K3 | 사람 | — | 수동 |'
  run_d; is "exit 0" 0 "$RC"
  chk "stderr names the file" contains "$ERR" "$D"
  chk "stderr names the count" contains "$ERR" "명령 2개"
}
tc_005_5() {
  local d; d="$(mktemp -d "${TMPDIR:-/tmp}/sos-nogit.XXXXXX")"; TMPS+=("$d")
  measure_doc design "$(printf '%s\n' "$HEAD_ROW" "$SEP" '| K1 | 하나 | `touch ran` | exit 0 |')" >"$d/MEASURE.md"
  OUT="$(cd "$d" && GIT_CEILING_DIRECTORIES="$(dirname "$d")" python3 "$MEASURE_CHECK" criteria "$d/MEASURE.md" --run 2>/dev/null)"; RC=$?
  is "outside a git repo: exit 2" 2 "$RC"
  chk "nothing ran" test ! -e "$d/ran"
}
tc_005_6() {
  local c; crepo
  cdoc "$HEAD_ROW" "$SEP" "| K1 | 표 깨기 | \`printf '%s\\n' 'a\\|b</details>&<x>'\` | exit 0 |" \
    "| K2 | 제어 문자 | \`printf 'a\\033[31mred\\n'\` | exit 0 |"
  run_d; is "exit 0" 0 "$RC"
  chk "K1 evidence escaped" contains "$(result_of K1)" 'a\|b&lt;/details&gt;&amp;&lt;x&gt;'
  is "K1 five cells" 5 "$(cells "$(row K1)")"
  c="$(row K2)"
  chk "K2 has no ESC" bash -c '! grep -q $'"'"'\x1b'"'"' <<<"$1"' _ "$c"
  chk "K2 keeps the text" contains "$c" "red"
}

TBL6=('| K1 (AC-01) | 하나 | `true` | exit 0 |' '| K2 (AC-02) | 둘 | `false` | exit 0 |' '| K3 | 셋 | `true` | exit 0 |')
tc_006_1() {
  crepo; cdoc "$HEAD_ROW" "$SEP" "${TBL6[@]}"
  run_d --acs AC-01; is "later row skipped: exit 0" 0 "$RC"
  chk "K2 뒤 작업" starts "$(result_of K2)" "뒤 작업"
  is "last line" "CRITERIA 2/2 (수동 0)" "$(tail -1 <<<"$OUT")"
}
tc_006_2() {
  crepo; cdoc "$HEAD_ROW" "$SEP" "${TBL6[@]}"
  run_d --acs AC-02; is "K2 judged: exit 1" 1 "$RC"
  chk "K2 FAIL" starts "$(result_of K2)" "FAIL"
  chk "K1 뒤 작업" starts "$(result_of K1)" "뒤 작업"
}
tc_006_3() {
  crepo; cdoc "$HEAD_ROW" "$SEP" '| K4 (AC-01, AC-03) | 넷 | `true` | exit 0 |'
  run_d --acs AC-03; is "exit 0" 0 "$RC"
  chk "K4 ran" starts "$(result_of K4)" "PASS"
}
tc_006_4() {
  crepo; cdoc "$HEAD_ROW" "$SEP" "${TBL6[@]}"
  run_d --acs foo; is "--acs foo: exit 2" 2 "$RC"
}
tc_006_5() {  # the hundredth AC and on: three digits, not a two-digit prefix of them
  crepo; cdoc "$HEAD_ROW" "$SEP" '| K1 (AC-100) | 백 | `true` | exit 0 |' '| K2 (AC-10, AC-1234) | 열 | `false` | exit 0 |'
  run_d --acs AC-100; is "AC-100 in scope: exit 0" 0 "$RC"
  chk "K1 ran" starts "$(result_of K1)" "PASS"
  chk "AC-10 is not AC-100: K2 뒤 작업" starts "$(result_of K2)" "뒤 작업"
  run_d --acs AC-1234; is "AC-1234 in scope: K2 judged, exit 1" 1 "$RC"
  local bad_id
  for bad_id in AC-1 AC-010 AC-01a; do
    run_d --acs "$bad_id"; is "--acs $bad_id: exit 2" 2 "$RC"
  done
}

tc_007_1() {
  crepo; measure_doc design none >"$D"
  mcr design "$D"; is "old document: design exit 0" 0 "$RC"
  chk "notice" contains "$ERR" "알림"
  chk "notice names the section" contains "$ERR" "완료 기준요건"
}
tc_007_2() {
  crepo; measure_doc design >"$D"
  mcr design "$D"; is "valid section: exit 0" 0 "$RC"
  chk "no notice" lacks "$ERR" "알림"
}
tc_007_3() {
  crepo
  cdoc "$HEAD_ROW" "$SEP" '| K1 | 하나 | `true` | 통과하면 |'
  mcr design "$D"; is "bad row: design exit 1" 1 "$RC"
  chk "names the section" contains "$ERR" "완료 기준요건"
  chk "names the row" contains "$ERR" "K1"
  cdoc "- 표가 없다"
  mcr design "$D"; is "no table: design exit 1" 1 "$RC"
  chk "no table: names the section" contains "$ERR" "완료 기준요건"
}
tc_007_4() {
  local old="$OLD_MC" m c a b n=0
  chk "old script fixture" test -s "$old"
  for m in "$ROOT"/docs/features/*/MEASURE.md; do
    for c in design result; do
      python3 "$old" "$c" "$m" >/dev/null 2>&1; a=$?
      python3 "$MEASURE_CHECK" "$c" "$m" >/dev/null 2>&1; b=$?
      is "$c $(basename "$(dirname "$m")")" "$a" "$b"
      n=$((n + 1))
    done
  done
  chk "compared some documents ($n)" test "$n" -ge 4
}

run_cases 'tc_00[1-7]_' "$@"
