#!/usr/bin/env bash
# done.sh — completion check for "completion-criteria" (docs/features/2026-12-27_completion-criteria). One AC = one check line.
# Frozen copy: done.sh.frozen. Any edit after freeze must be reported with a reason.
# Each test script takes a TC prefix and runs only the cases of that AC; a prefix that matches no case exits 1.
# Before the tests exist a missing file must read as FAIL (rc 1), not as "not runnable" (rc 127). RUN does that.
# Not a stealth run: LIMIT is per check and the whole script may take longer than 600 s (AC-11 runs old suites).
set -u
root=$(git rev-parse --show-toplevel 2>/dev/null) || exit 2
cd "$root" || exit 2
EXPECTED=12   # number of check lines below (MANUAL lines excluded)
LIMIT=400     # seconds per check; AC-11 runs the stealth suites (about 150 s)
LOG_DIR="${TMPDIR:-/tmp}/done-completion-criteria"; mkdir -p "$LOG_DIR" || exit 2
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

check AC-01 bash -c "$RUN" tests/test-measure-criteria.sh TC-001
check AC-02 bash -c "$RUN" tests/test-measure-criteria.sh TC-002
check AC-03 bash -c "$RUN" tests/test-measure-criteria.sh TC-003
check AC-04 bash -c "$RUN" tests/test-measure-criteria.sh TC-004
check AC-05 bash -c "$RUN" tests/test-measure-criteria.sh TC-005
check AC-06 bash -c "$RUN" tests/test-measure-criteria.sh TC-006
check AC-07 bash -c "$RUN" tests/test-measure-criteria.sh TC-007
check AC-08 bash -c "$RUN" tests/test-measure-criteria-wiring.sh TC-008
check AC-09 bash -c "$RUN" tests/test-measure-criteria-wiring.sh TC-009
check AC-10 bash -c "$RUN" tests/test-measure-criteria-wiring.sh TC-010
check AC-11 bash -c "$RUN" tests/test-measure-criteria-wiring.sh TC-011
check AC-12 bash -c "$RUN" tests/test-measure-criteria-wiring.sh TC-012

echo "DONE $pass/$EXPECTED"
total=$((pass + fail + error))
[ "$total" -eq "$EXPECTED" ] || { echo "ERROR ran $total checks, EXPECTED $EXPECTED"; exit 2; }
[ "$error" -eq 0 ] || exit 2
[ "$fail" -eq 0 ]
