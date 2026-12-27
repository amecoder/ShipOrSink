#!/usr/bin/env bash
# done.sh — completion check for "measure-design" (docs/features/2026-12-26_measure-design). One AC = one check line.
# Frozen copy: done.sh.frozen. Any edit after freeze must be reported with a reason.
# Each test script takes a TC prefix and runs only the cases of that AC; a prefix that matches no case exits 1.
# The tasks land as separate PRs: a test file of a later task does not exist yet. That must read as FAIL (rc 1),
# not as "not runnable" (rc 127), or the stealth done-check takes the whole script for broken. RUN does that.
set -u
root=$(git rev-parse --show-toplevel 2>/dev/null) || exit 2
cd "$root" || exit 2
EXPECTED=17   # number of check lines below (MANUAL lines excluded)
LIMIT=34      # seconds per check; EXPECTED * LIMIT = 578 <= 600 (Bash tool timeout 600000 ms)
LOG_DIR="${TMPDIR:-/tmp}/done-measure-design"; mkdir -p "$LOG_DIR" || exit 2
pass=0; fail=0; error=0
# shellcheck disable=SC2016  # expanded by the inner bash, not here
RUN='[ -f "$0" ] || { echo "test file missing: $0"; exit 1; }; exec bash "$0" "$@"'
# shellcheck disable=SC2016  # expanded by the inner bash, not here
RELEASE='v() { jq -r .version "plugins/$1/.claude-plugin/plugin.json"; }
  [ "$(v sos)" = 0.17.0 ] && [ "$(v sos-board)" = 0.15.0 ] && [ "$(v sos-marks)" = 0.15.0 ] || { echo "versions: $(v sos) $(v sos-board) $(v sos-marks)"; exit 1; }
  sec="$(awk "/^## 0\\.17\\.0 /{on=1; next} on && /^## /{exit} on" CHANGELOG.md)"
  grep -q "#116" <<<"$sec" && grep -q "#117" <<<"$sec" || { echo "CHANGELOG 0.17.0 section lacks #116 or #117"; exit 1; }'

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

check AC-01 bash -c "$RUN" tests/test-measure-docs.sh TC-001
check AC-02 bash -c "$RUN" tests/test-measure-check.sh TC-002
check AC-03 bash -c "$RUN" tests/test-measure-check.sh TC-003
check AC-04 bash -c "$RUN" tests/test-measure-docs.sh TC-004
check AC-05 bash -c "$RUN" tests/test-measure-docs.sh TC-005
check AC-06 bash -c "$RUN" tests/test-stealth-run.sh TC-006
check AC-07 bash -c "$RUN" tests/test-measure-check.sh TC-007
check AC-08 bash -c "$RUN" tests/test-measure-docs.sh TC-008
check AC-09 bash -c "$RUN" tests/test-measure-hook.sh TC-009
check AC-10 bash -c "$RUN" tests/test-measure-hook.sh TC-010
check AC-11 bash -c "$RUN" tests/test-measure-hook.sh TC-011
check AC-12 bash -c "$RUN" tests/test-measure-panel.sh TC-012
check AC-13 bash -c "$RUN" tests/test-measure-panel.sh TC-013
check AC-14 bash -c "$RUN" tests/test-measure-docs.sh TC-014
check AC-15 bash -c "$RUN" tests/test-measure-docs.sh TC-015
check AC-16 bash -c "$RELEASE"
check AC-17 bash -c "$RUN" tests/test-measure-docs.sh TC-017
echo "MANUAL AC-18"   # a person looks at the desktop app: the panel detail shows the new fields, and a reply without the three lines gets the notice

echo "DONE $pass/$EXPECTED"
total=$((pass + fail + error))
[ "$total" -eq "$EXPECTED" ] || { echo "ERROR ran $total checks, EXPECTED $EXPECTED"; exit 2; }
[ "$error" -eq 0 ] || exit 2
[ "$fail" -eq 0 ]
