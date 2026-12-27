#!/usr/bin/env bash
# Shared helpers for the measure-design tests (test-measure-*.sh): case runner and checks.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/_lib.sh"
CUR=""
MEASURE_CHECK="$PLUGIN/scripts/measure-check.py"

chk() {  # chk <description> <command...>: ok when the command succeeds
  local d=$1; shift
  if "$@"; then ok "$CUR $d"; else bad "$CUR $d"; fi
}
is() {  # is <description> <expected> <actual>
  if [ "$2" = "$3" ]; then ok "$CUR $1"; else bad "$CUR $1 (expected [$2], got [$3])"; fi
}
contains() { grep -qF -- "$2" <<<"$1"; }   # contains <text> <word>
lacks() { ! grep -qF -- "$2" <<<"$1"; }    # lacks <text> <word>

# mc <command> <file>: run measure-check.py; sets OUT (stdout), ERR (stderr) and RC
# shellcheck disable=SC2034  # OUT, ERR and RC are read by the test scripts
mc() {
  local e; e="$(mktemp "${TMPDIR:-/tmp}/sos-mc.XXXXXX")"
  OUT="$(python3 "$MEASURE_CHECK" "$1" "$2" 2>"$e")"; RC=$?
  ERR="$(cat "$e")"; rm -f "$e"
}

# run_cases <function prefix regex> [TC-prefix]: run the matching tc_* functions; none matching exits 1
run_cases() {
  local pat fn n=0
  pat="$(printf '%s' "${2:-}" | tr 'A-Z-' 'a-z_')"
  for fn in $(declare -F | awk '{print $3}' | grep -E "^($1)" | sort); do
    case "$fn" in "$pat"*) ;; *) continue ;; esac
    n=$((n + 1))
    CUR="$(printf '%s' "$fn" | tr 'a-z_' 'A-Z-')"
    echo "$CUR"
    "$fn"
  done
  [ "$n" -gt 0 ] || { echo "  FAIL no case matches '${2:-}'"; echo "PASS=$PASS FAIL=1"; exit 1; }
  summary
}
