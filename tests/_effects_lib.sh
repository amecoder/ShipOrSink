#!/usr/bin/env bash
# shellcheck disable=SC2034  # R, FK, BASE, RC, OUT, ERR, LAST are read by the test scripts
# Helpers for the backend evidence tests (sos_effects.py): a test repo with a
# committed fake effects recorder (tests/fixtures/effects/fx_data.py, see its
# header) and runners. No network, no containers.
# Requires _lib.sh to be sourced first.

FX="$PLUGIN/scripts/sos_effects.py"
FX_TMPS=()
fx_cleanup() { local d; for d in "${FX_TMPS[@]}"; do rm -rf "$d"; done; }
trap fx_cleanup EXIT

# fx_recorder DIR: put effects.sh and fx_data.py into DIR (a folder of the repo)
fx_recorder() {
  mkdir -p "$1"
  cp "$ROOT/tests/fixtures/effects/fx_data.py" "$1/fx_data.py"
  printf '#!/usr/bin/env bash\nexec python3 "$(dirname "$0")/fx_data.py" "$@"\n' > "$1/effects.sh"
  chmod +x "$1/effects.sh"
}

# fx_json JSON: write the fake's fx.json at the repo root
fx_json() { printf '%s\n' "$1" > "$R/fx.json"; }

# fx_init [--no-recorder]: a repo on branch feat/x (main = base commit) with
# src/api.py, README.md, src/Button.tsx and, unless told, the fake recorder.
# Sets R, FK, BASE. fx.json starts with no scenario.
fx_init() {
  R="$(mk_repo)"; FX_TMPS+=("$R")
  FK="$(mktemp -d "${TMPDIR:-/tmp}/sos-fxfake.XXXXXX")"; FX_TMPS+=("$FK")
  : > "$FK/fx.log"
  mkdir -p "$R/src"
  printf '# app\n' > "$R/README.md"
  printf 'def api():\n    return 1\n' > "$R/src/api.py"
  printf 'def old():\n    return 0\n' > "$R/src/old.py"
  printf 'export const Button = () => <button>ok</button>;\n' > "$R/src/Button.tsx"
  [ "${1:-}" = "--no-recorder" ] || fx_recorder "$R"
  fx_json '{"list": [], "scenarios": {}}'
  git -C "$R" add -A && git -C "$R" commit -qm base
  BASE="$(git -C "$R" rev-parse main)"
  git -C "$R" checkout -qb feat/x
}

fx_commit() { git -C "$R" add -A && git -C "$R" commit -qm "${1:-change}"; }
touch_api() { printf 'def api():\n    return 2\n' > "$R/src/api.py"; }

# fx_run ARGS...: run sos_effects.py in $R; sets RC, OUT (stdout), ERR, LAST
fx_run() {
  if [ ! -f "$FX" ]; then
    RC=127; OUT=""; ERR="sos_effects.py missing: $FX"; LAST=""
    echo "    ($ERR)"
    return
  fi
  (cd "$R" && FX_LOG="$FK/fx.log" perl -e '
    my $t = shift; my $pid = fork; exit 127 unless defined $pid;
    if (!$pid) { setpgrp(0, 0); exec { $ARGV[0] } @ARGV or exit 127 }
    $SIG{ALRM} = sub { kill "TERM", -$pid; sleep 1; kill "KILL", -$pid; exit 142 };
    alarm $t; waitpid $pid, 0; exit($? & 127 ? 128 + ($? & 127) : $? >> 8);' \
    "${FX_LIMIT:-25}" python3 "$FX" "$@" >"$FK/out" 2>"$FK/err")
  RC=$?
  OUT="$(cat "$FK/out")"; ERR="$(cat "$FK/err")"
  LAST="$(printf '%s\n' "$OUT" | sed '/^[[:space:]]*$/d' | tail -n 1)"
}

# fx_result_path [check]: where the result of HEAD against main lives (default effects)
fx_result_path() {
  local gd head
  gd="$(git -C "$R" rev-parse --path-format=absolute --git-common-dir)"
  head="$(git -C "$R" rev-parse HEAD)"
  echo "$gd/sos/results/$head/${1:-effects}@$BASE.json"
}

# rq EXPR: a Python expression over the effects result bound to `r`; exit 3 when missing
rq() {
  python3 - "$(fx_result_path)" "$1" <<'EOF'
import json, sys
try:
    r = json.load(open(sys.argv[1], encoding="utf-8"))
except (OSError, ValueError):
    sys.exit(3)
v = eval(sys.argv[2], {"r": r})
print(json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v)
EOF
}

# fx_calls: the recorder calls that ran a scenario (not --list), one JSON line each
fx_calls() { grep -v '"args": \["--list"\]' "$FK/fx.log" || true; }

# stealth3 <T1> <T2> <T3> <current>: a running stealth state for feat/x, task n owns AC-0n
stealth3() {
  local gd d
  gd="$(git -C "$R" rev-parse --path-format=absolute --git-common-dir)"
  d="$gd/sos/stealth/feat%2Fx"; mkdir -p "$d"
  cat > "$d/state.json" <<EOF
{"version": 1, "status": "running", "paused": false, "pause_reason": "", "session_id": "",
 "feature_dir": "docs/features/x", "branch": "feat/x",
 "tasks": [
  {"id": "T1", "title": "one", "acs": ["AC-01"], "status": "$1", "stage": "", "retried": false, "pr": null, "note": ""},
  {"id": "T2", "title": "two", "acs": ["AC-02"], "status": "$2", "stage": "", "retried": false, "pr": null, "note": ""},
  {"id": "T3", "title": "three", "acs": ["AC-03"], "status": "$3", "stage": "", "retried": false, "pr": null, "note": ""}],
 "current": "$4", "stops": 0, "max_stops": 3, "fingerprint": "", "same_count": 0,
 "started_at": "2026-12-27T00:00:00+0000"}
EOF
}

# shared assertions; CUR is the case name set by main
chk() { local d=$1; shift; if "$@"; then ok "$CUR $d"; else bad "$CUR $d"; fi; }
is() { if [ "$2" = "$3" ]; then ok "$CUR $1"; else bad "$CUR $1 (expected [$2], got [$3])"; fi; }
last_starts() { case "$LAST" in "$1"*) return 0 ;; *) return 1 ;; esac; }
last_has() { printf '%s' "$LAST" | grep -qF -- "$1"; }
out_has() { printf '%s\n%s\n' "$OUT" "$ERR" | grep -qF -- "$1"; }
status_is() { [ "$(rq 'r["status"]')" = "$1" ]; }
status_not() { local s; s="$(rq 'r["status"]')" && [ -n "$s" ] && [ "$s" != "$1" ]; }
details_has() { rq '"\n".join(str(d) for d in r.get("details") or [])' | grep -qF -- "$1"; }
no_calls() { [ -z "$(fx_calls)" ]; }
ac_ids() { rq '",".join(a["id"] for a in r.get("acs") or [])'; }

# fx_main PATTERN_ARG: run every tc_* function whose name starts with the prefix
fx_main() {
  local pat fn n=0
  pat="$(printf '%s' "${1:-}" | tr 'A-Z-' 'a-z_')"
  for fn in $(declare -F | awk '{print $3}' | grep -E '^tc_[0-9]' | sort); do
    case "$fn" in "$pat"*) ;; *) continue ;; esac
    n=$((n + 1))
    CUR="$(printf '%s' "$fn" | tr 'a-z_' 'A-Z-')"
    echo "$CUR"
    "$fn"
  done
  [ "$n" -gt 0 ] || { echo "  FAIL no case matches '${1:-}'"; echo "PASS=$PASS FAIL=1"; exit 1; }
  summary
}
