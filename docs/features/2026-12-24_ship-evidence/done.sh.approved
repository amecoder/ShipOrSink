#!/usr/bin/env bash
# done.sh — completion check for "ship-evidence" (docs/features/2026-12-24_ship-evidence). One AC = one check line.
# Frozen copy: done.sh.frozen. Any edit after freeze must be reported with a reason.
# Each test script takes a TC prefix and runs only the cases of that AC; a prefix that matches no case exits 1.
# The tasks land as separate PRs: a test file of a later task does not exist yet. That must read as FAIL (rc 1),
# not as "not runnable" (rc 127), or the stealth done-check takes the whole script for broken. RUN does that.
set -u
root=$(git rev-parse --show-toplevel 2>/dev/null) || exit 2
cd "$root" || exit 2
EXPECTED=19   # number of check lines below (MANUAL lines excluded)
LIMIT=31      # seconds per check; EXPECTED * LIMIT = 589 <= 600 (Bash tool timeout 600000 ms)
LOG_DIR="${TMPDIR:-/tmp}/done-ship-evidence"; mkdir -p "$LOG_DIR" || exit 2
pass=0; fail=0; error=0
# shellcheck disable=SC2016  # expanded by the inner bash, not here
RUN='[ -f "$0" ] || { echo "test file missing: $0"; exit 1; }; exec bash "$0" "$@"'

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

check AC-01 bash -c "$RUN" tests/test-ship-evidence.sh TC-001
check AC-02 bash -c "$RUN" tests/test-ship-evidence.sh TC-002
check AC-03 bash -c "$RUN" tests/test-ship-evidence.sh TC-003
check AC-04 bash -c "$RUN" tests/test-ship-evidence.sh TC-004
check AC-05 bash -c "$RUN" tests/test-ship-evidence.sh TC-005
check AC-06 bash -c "$RUN" tests/test-ship-evidence.sh TC-006
check AC-07 bash -c "$RUN" tests/test-ship-evidence-pr.sh TC-007
check AC-08 bash -c "$RUN" tests/test-ship-evidence-pr.sh TC-008
check AC-09 bash -c "$RUN" tests/test-ship-evidence-pr.sh TC-009
check AC-10 bash -c "$RUN" tests/test-ship-evidence-pr.sh TC-010
check AC-11 env SOS_EVIDENCE_REAL=1 bash -c "$RUN" tests/test-ship-evidence-mask.sh TC-011
check AC-12 bash -c "$RUN" tests/test-ship-evidence-mask.sh TC-012
check AC-13 bash -c "$RUN" tests/test-ship-evidence.sh TC-013
check AC-14 bash -c "$RUN" tests/test-ship-evidence-wiring.sh TC-014
check AC-15 bash -c "$RUN" tests/test-ship-evidence-wiring.sh TC-015
check AC-16 bash -c "$RUN" tests/test-ship-evidence-wiring.sh TC-016
check AC-17 bash -c "$RUN" tests/test-ship-evidence-wiring.sh TC-017
check AC-18 bash -c "$RUN" tests/test-ship-evidence-wiring.sh TC-018
check AC-19 bash -c "$RUN" tests/test-ship-evidence-wiring.sh TC-019
echo "MANUAL AC-20"   # needs user approval at SPEC: real GitHub PR in a throwaway private repo, checked by eye

echo "DONE $pass/$EXPECTED"
total=$((pass + fail + error))
[ "$total" -eq "$EXPECTED" ] || { echo "ERROR ran $total checks, EXPECTED $EXPECTED"; exit 2; }
[ "$error" -eq 0 ] || exit 2
[ "$fail" -eq 0 ]
