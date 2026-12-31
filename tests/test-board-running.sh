#!/usr/bin/env bash
# What runs and why a clear did not come, on the work board (docs/features/2027-01-01_board-running): the tests of
# sos-board and sos-continue whose names start with a BR number. Usage: test-board-running.sh [BR-prefix]; a prefix
# with no passing test, or any failing test of that prefix, fails. Needs the claude CLI.
# shellcheck source=tests/_lib.sh
. "$(dirname "$0")/_lib.sh"
unset CLAUDE_CONFIG_DIR   # the kit stubs every engine call; the developer's own config is fine
pre="${1:-BR-}"
command -v claude >/dev/null 2>&1 || { bad "claude CLI not found"; summary; exit; }
out=""
for m in sos-board sos-continue; do
  got="$(claude plugin test "$ROOT/plugins/$m" 2>&1)"; rc=$?
  if grep -qE '^ *[0-9]+ pass$' <<<"$got"; then ok "$m suite ran (rc=$rc)"; else bad "$m suite did not run: $(tail -3 <<<"$got")"; fi
  out+="$got"$'\n'
done
passed="$(grep -cE "^\(pass\) $pre" <<<"$out")"
failed="$(grep -E "^\(fail\) $pre" <<<"$out")"
if [ "$passed" -gt 0 ]; then ok "$pre: $passed tests pass"; else bad "$pre: no passing test"; fi
if [ -z "$failed" ]; then ok "$pre: none fail"; else bad "$pre: $(wc -l <<<"$failed") failing: $failed"; fi
summary
