#!/usr/bin/env bash
# done.sh — completion check for "board-task-map" (docs/features/2026-12-24_board-task-map/SPEC.md).
# One AC = one check line. Each check asks tests/test-board-task-map.sh for that AC alone: the script runs the
# mod's tests (claude plugin test) and reads the TC-0NN lines of that AC, or runs the AC's shell checks.
# Regression ACs (PASS at the baseline is expected): AC-01 AC-02 AC-03 AC-06 AC-09 AC-32.
# Frozen copy: done.sh.frozen. Any edit after freeze must be reported with a reason.
set -u
root=$(git rev-parse --show-toplevel 2>/dev/null) || exit 2
cd "$root" || exit 2
EXPECTED=33   # number of check lines below (MANUAL lines excluded)
LIMIT=15      # seconds per check; EXPECTED * LIMIT = 495 <= 600 (Bash tool timeout 600000 ms)
LOG_DIR="${TMPDIR:-/tmp}/done-board-task-map"; mkdir -p "$LOG_DIR" || exit 2
pass=0; fail=0; error=0

check() {  # check <AC-id> <command...>
  local id=$1 rc; shift
  # run in its own process group; on timeout kill the whole group (grandchildren too) and exit 142
  { perl -e 'my $t = shift; my $pid = fork; exit 127 unless defined $pid;
    if (!$pid) { setpgrp(0, 0); exec { $ARGV[0] } @ARGV or exit 127 }
    $SIG{ALRM} = sub { kill "TERM", -$pid; sleep 1; kill "KILL", -$pid; exit 142 };
    alarm $t; waitpid $pid, 0;
    exit($? & 127 ? 128 + ($? & 127) : $? >> 8);' "$LIMIT" "$@" </dev/null >"$LOG_DIR/$id.log" 2>&1; } 2>/dev/null
  rc=$?
  case $rc in
    0)       echo "PASS $id"; pass=$((pass + 1)) ;;
    126|127) echo "ERROR $id  (rc=$rc, not runnable; log: $LOG_DIR/$id.log)"; error=$((error + 1)) ;;
    142)     echo "FAIL $id  (timeout ${LIMIT}s; log: $LOG_DIR/$id.log)"; fail=$((fail + 1)) ;;
    *)       echo "FAIL $id  (rc=$rc; log: $LOG_DIR/$id.log)"; fail=$((fail + 1)) ;;
  esac
}

AC=tests/test-board-task-map.sh

# T0: what #98 finished, checked again, and the file sizes
check AC-01 bash "$AC" AC-01
check AC-02 bash "$AC" AC-02
check AC-03 bash "$AC" AC-03
# T1: keyword lines, read and taught
check AC-04 bash "$AC" AC-04
check AC-05 bash "$AC" AC-05
check AC-06 bash "$AC" AC-06
check AC-07 bash "$AC" AC-07
check AC-08 bash "$AC" AC-08
check AC-09 bash "$AC" AC-09
check AC-35 bash "$AC" AC-35   # added 2026-12-24 by user decision: keyword-line 추천 unlocks
# T2: the handoff file's session id and done block
check AC-10 bash "$AC" AC-10
check AC-11 bash "$AC" AC-11
check AC-12 bash "$AC" AC-12
# T3: the first screen and the map screen
check AC-13 bash "$AC" AC-13
check AC-14 bash "$AC" AC-14
check AC-15 bash "$AC" AC-15
check AC-16 bash "$AC" AC-16
check AC-17 bash "$AC" AC-17
# T4: the four explanations
check AC-18 bash "$AC" AC-18
check AC-19 bash "$AC" AC-19
# T5: the task screen's fields and buttons
check AC-20 bash "$AC" AC-20
check AC-21 bash "$AC" AC-21
check AC-22 bash "$AC" AC-22
check AC-23 bash "$AC" AC-23
check AC-24 bash "$AC" AC-24
# T6: the map's groups, lines, drawing and tree
check AC-25 bash "$AC" AC-25
check AC-26 bash "$AC" AC-26
check AC-27 bash "$AC" AC-27
check AC-28 bash "$AC" AC-28
check AC-29 bash "$AC" AC-29
check AC-30 bash "$AC" AC-30
# T7: versions, release notes and the suites around the mods
check AC-31 bash "$AC" AC-31
check AC-32 bash "$AC" AC-32
echo "MANUAL AC-33"   # to be approved by the user at SPEC: the desktop app after /reload-plugins, by eye
echo "MANUAL AC-34"   # to be approved by the user at SPEC: the terminal after /reload-plugins, by eye

echo "DONE $pass/$EXPECTED"
total=$((pass + fail + error))
[ "$total" -eq "$EXPECTED" ] || { echo "ERROR ran $total checks, EXPECTED $EXPECTED"; exit 2; }
[ "$error" -eq 0 ] || exit 2
[ "$fail" -eq 0 ]
