#!/usr/bin/env bash
# The sos-continue mod's own tests (plugins/sos-continue/hooks/continue.test.ts, run by `claude plugin test`), read
# per TC: cases TC-012 and TC-013 of docs/features/2026-12-27_auto-continue carry their TC number at the start of
# the test name. Usage: test-continue-mod.sh [TC-prefix]; a prefix with no passing test, or any failing test of
# that prefix, fails. Needs the claude CLI.
# shellcheck source=tests/_lib.sh
. "$(dirname "$0")/_lib.sh"
MOD="$ROOT/plugins/sos-continue"
unset CLAUDE_CONFIG_DIR   # the kit stubs every engine call; the developer's own config is fine
pre="${1:-TC-01}"
command -v claude >/dev/null 2>&1 || { bad "claude CLI not found"; summary; exit; }
[ -d "$MOD" ] || { bad "mod folder missing: $MOD"; summary; exit; }
out="$(claude plugin test "$MOD" 2>&1)"; rc=$?
passed="$(grep -cE "^\(pass\) $pre" <<<"$out")"
failed="$(grep -E "^\(fail\) $pre" <<<"$out")"
if [ "$passed" -gt 0 ]; then ok "$pre: $passed tests pass"; else bad "$pre: no passing test"; fi
if [ -z "$failed" ]; then ok "$pre: none fail"; else bad "$pre: failing: $failed"; fi
if [ "$rc" -eq 0 ] || [ -n "${1:-}" ]; then ok "suite ran (rc=$rc)"; else bad "suite rc=$rc"; fi
[ "$FAIL" -eq 0 ] || grep -E '^\(fail\)|error|Error' <<<"$out" | head -10
summary
