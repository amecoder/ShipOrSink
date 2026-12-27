#!/usr/bin/env bash
# 완료 측정 설계, task 2 (docs/features/2026-12-26_measure-design): the work board reads the five measure keywords
# (AC-12) and shows them on a task's screen (AC-13). Runs the mod's tests (claude plugin test) and counts the
# `MC-0NN-` lines: an AC passes when at least NEED of its lines pass and none fails, so deleting a test fails it.
#   bash tests/test-measure-panel.sh [TC-012|TC-013]
# shellcheck source=tests/_lib.sh
. "$(dirname "$0")/_lib.sh"
# claude plugin test reads the real config; the mod's tests stub every engine call
unset CLAUDE_CONFIG_DIR
declare -A NEED=([012]=3 [013]=2)
OUT=""; RC=0
if command -v claude >/dev/null 2>&1; then
  OUT="$(cd "$ROOT" && claude plugin test plugins/sos-board 2>&1)"; RC=$?
else
  OUT="(no claude CLI)"; RC=127
fi
check() {  # check NNN
  local n=$1 passed failed
  passed="$(grep -oE "^\(pass\) MC-$n-[0-9]+" <<<"$OUT" | sort -u | grep -c .)"
  failed="$(grep -c "^(fail) MC-$n-" <<<"$OUT")"
  if [ "$RC" -ne 0 ] && ! grep -Eq '^ *[0-9]+ fail$' <<<"$OUT"; then
    bad "TC-$n: the mod's tests did not run (exit $RC)"
  elif [ "$failed" -eq 0 ] && [ "$passed" -ge "${NEED[$n]}" ]; then
    ok "TC-$n: $passed of ${NEED[$n]} MC-$n lines pass, none fail"
  else
    bad "TC-$n: $passed of ${NEED[$n]} MC-$n lines pass, $failed fail"
  fi
}
case "${1:-}" in
  TC-012) check 012 ;;
  TC-013) check 013 ;;
  "") check 012; check 013 ;;
  *) echo "  FAIL no case matches '$1'"; echo "PASS=$PASS FAIL=1"; exit 1 ;;
esac
summary
