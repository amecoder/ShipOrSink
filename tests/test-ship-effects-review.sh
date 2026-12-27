#!/usr/bin/env bash
# Backend evidence: regression tests of the review findings on the T1 PR.
# r1_<n> is the test of [필수] n, s1_<n> of [제안] n (review of 2026-12-27).
# Usage: test-ship-effects-review.sh [prefix]   e.g. r1_3 runs only that case.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
# shellcheck source=SCRIPTDIR/_effects_lib.sh
. "$(dirname "$0")/_effects_lib.sh"
CUR=""

# py CODE: run CODE with scripts/ on sys.path; prints what it prints
py() { python3 -c "import sys; sys.path.insert(0, '$PLUGIN/scripts'); $1"; }

# own_recorder BODY: an effects.sh at the repo root whose scenario part is BODY
own_recorder() {
  printf '#!/usr/bin/env bash\nif [ "$1" = --list ]; then echo "AC-01 x"; exit 0; fi\n%s\n' "$1" > "$R/effects.sh"
}

r1_1_no_temp_file() {  # raw output never goes through a file
  local out
  out="$(py "
import tempfile
def boom(*a, **k): raise AssertionError('temp file')
tempfile.TemporaryFile = tempfile.NamedTemporaryFile = boom
import os, sos_effects
from pathlib import Path
p = sos_effects.capture(['bash', '-c', 'echo out; echo err >&2'], Path('.'), dict(os.environ), 10)
print(p.rc, p.stdout.strip(), p.stderr.strip())
" 2>&1)"
  is "capture keeps output in memory" "0 out err" "$out"
}
r1_2_stderr_not_kept() {  # a failing scenario's stderr is not copied anywhere
  fx_init; touch_api
  own_recorder 'echo "token=sample-stderr-3" >&2; exit 3'; fx_commit
  fx_run run main
  is "exit 1" 1 "$RC"
  chk "stdout has no stderr text" bash -c "! grep -qF sample-stderr-3 <<<\"\$1\"" _ "$OUT$ERR"
  chk "results folder has no stderr text" bash -c "! grep -rqF sample-stderr-3 \"\$1\"" _ "$(dirname "$(fx_result_path)")"
}
r1_3_mask_whole_column() {
  local out
  out="$(py "
from sos_effects_diff import prepare
p = prepare({'response': {'name': 'private-1'}, 'db_rows': {}, 'events': [], 'outbound_http': []}, frozenset({'response'}), frozenset())
print(p.effects['response'])
")"
  is "a column named in the mask list is masked whole" "<가림>" "$out"
}
r1_4_tmpdir_in_repo() {
  fx_init; touch_api
  fx_json "{\"list\": [\"AC-01 x\"], \"scenarios\": {\"AC-01 x\": {\"out\": {\"response\": {}, \"db_rows\": {}, \"events\": [], \"outbound_http\": []}}}}"
  printf 'tmp/\n' > "$R/.gitignore"; fx_commit; mkdir -p "$R/tmp"
  : > "$FK/fx.log"; TMPDIR="$R/tmp" fx_run run main
  is "exit 2" 2 "$RC"
  chk "EFFECTS ERROR" last_starts "EFFECTS ERROR"
  chk "recorder never ran" test ! -s "$FK/fx.log"
}
r1_5_git_env_dropped() {
  fx_init; touch_api
  own_recorder 'printf "{\"response\": {\"git\": \"%s\"}, \"db_rows\": {}, \"events\": [], \"outbound_http\": []}\n" "${GIT_DIR:-none}${GIT_WORK_TREE:-}"'
  fx_commit
  (export GIT_DIR="$R/.git" GIT_WORK_TREE="$R"; fx_run run main)
  is "status PASS" PASS "$(rq 'r["status"]')"
  is "the recorder saw no GIT_DIR" "none" "$(rq "r['acs'][0]['effects']['head']['response']['git']")"
}
prepared_rows() {  # prepared_rows <base json> <head json> [mask]: the diff rows with a path
  py "
import json
from sos_effects_diff import prepare, diff_rows
cols = lambda d: {'response': {}, 'db_rows': {}, 'events': [], 'outbound_http': [], **d}
m = frozenset(json.loads('${3:-[]}'))
b = prepare(cols(json.loads('$1')), m, frozenset())
h = prepare(cols(json.loads('$2')), m, frozenset())
print(json.dumps([r for r in diff_rows(b, h) if r.get('path') is not None], ensure_ascii=False))
"
}
r1_6_tie_rows_keep_numbers() {
  is "rows differing only by id, read in another order: no diff" "[]" \
    "$(prepared_rows '{"response": {"id": 1}, "db_rows": {"orders": [{"id": 1}, {"id": 2}]}}' \
                     '{"response": {"id": 1}, "db_rows": {"orders": [{"id": 2}, {"id": 1}]}}')"
}
r1_7_masked_rows_reordered() {
  is "masked rows read in another order: no masked change" "[]" \
    "$(prepared_rows '{"db_rows": {"t": [{"n": "a", "token": "x"}, {"n": "b", "token": "y"}]}}' \
                     '{"db_rows": {"t": [{"n": "b", "token": "y"}, {"n": "a", "token": "x"}]}}')"
}
r1_8_word_endings_only() {  # D6: "paid" is not an id, "update" is not a time
  local rows
  rows="$(prepared_rows '{"response": {"paid": 100, "update": "a"}}' '{"response": {"paid": 200, "update": "b"}}')"
  chk "paid 100 -> 200 is a diff" grep -qF '"path": "paid"' <<<"$rows"
  chk "update a -> b is a diff" grep -qF '"path": "update"' <<<"$rows"
}
r1_9_type_change() {
  chk "true -> 1 is a diff" grep -qF '"path": "ok"' <<<"$(prepared_rows '{"response": {"ok": true}}' '{"response": {"ok": 1}}')"
}
r1_10_dotted_key() {
  local rows; rows="$(prepared_rows '{"response": {"a.b": 1}}' '{"response": {"a": {"b": 1}}}')"
  chk "{a.b} -> {a:{b}} is a diff" test "$rows" != "[]"
}
r1_11_scope_mixed_name() {
  fx_init; touch_api
  fx_json '{"list": ["AC-01 AC-03 함께"], "scenarios": {"AC-01 AC-03 함께": {"out": {"response": {}, "db_rows": {}, "events": [], "outbound_http": []}}}}'
  fx_commit; stealth3 active pending pending T1
  fx_run run main
  is "only the in-scope AC has an entry" "AC-01" "$(ac_ids)"
}
r1_12_absolute_symlink() {
  fx_init; touch_api; ln -s /etc/hostname "$R/abs-link"; fx_commit
  fx_run run main
  is "exit 2" 2 "$RC"
  chk "EFFECTS ERROR" last_starts "EFFECTS ERROR"
  chk "no traceback" bash -c "! grep -q Traceback <<<\"\$1\"" _ "$ERR"
}
s1_1_base_list_fails() {
  fx_init
  printf '#!/usr/bin/env bash\nexit 5\n' > "$R/effects.sh"
  git -C "$R" add -A; git -C "$R" commit -q --amend --no-edit; git -C "$R" branch -qf main HEAD
  BASE="$(git -C "$R" rev-parse main)"
  fx_recorder "$R"; touch_api
  fx_json '{"list": ["AC-01 x"], "scenarios": {"AC-01 x": {"out": {"response": {}, "db_rows": {}, "events": [], "outbound_http": []}}}}'
  fx_commit; fx_run run main
  is "base --list failing reads 변경 전 실패" "실패" "$(rq "r['acs'][0]['base_state']")"
}
s1_2_nan_fails() {
  fx_init; touch_api
  own_recorder 'echo "{\"response\": {\"v\": NaN}, \"db_rows\": {}, \"events\": [], \"outbound_http\": []}"'
  fx_commit; fx_run run main
  is "NaN is not JSON: FAIL" 1 "$RC"
}
s1_3_no_list_call() {
  fx_init; printf '# v2\n' > "$R/README.md"; fx_commit
  : > "$FK/fx.log"; fx_run run main
  chk "N/A: not even --list ran" test ! -s "$FK/fx.log"
  touch_api; fx_commit; printf 'dirty\n' >> "$R/README.md"
  : > "$FK/fx.log"; fx_run run main
  chk "dirty tree: not even --list ran" test ! -s "$FK/fx.log"
}
s1_4_numeric_ids() {
  is "numeric ids that change per run: no diff" "[]" \
    "$(prepared_rows '{"response": {"id": 17, "order_id": 18}}' '{"response": {"id": 42, "order_id": 43}}')"
}

# --- second review (r2_<n> = [필수] n of the re-review) ---------------------

empty_json='{\"response\": {}, \"db_rows\": {}, \"events\": [], \"outbound_http\": []}'
r2_1_background_child() {  # a child left in the background keeps the pipe: still a PASS, quickly
  fx_init; touch_api
  own_recorder "(sleep 20) & echo \"$empty_json\"; exit 0"; fx_commit
  local s; s=$(date +%s); SOS_EFFECTS_TIMEOUT=15 fx_run run main
  is "PASS" PASS "$(rq 'r["status"]')"
  chk "done within 10 s" test $(( $(date +%s) - s )) -lt 10
}
r2_2_own_session_child() {  # a child in a session of its own holds the pipe past the limit
  chk "setsid is here (the case needs it)" command -v setsid
  fx_init; touch_api
  own_recorder "setsid sleep 20 & echo \"$empty_json\"; exit 0"; fx_commit
  local s; s=$(date +%s); SOS_EFFECTS_TIMEOUT=4 fx_run run main
  is "PASS" PASS "$(rq 'r["status"]')"
  chk "done within 10 s" test $(( $(date +%s) - s )) -lt 10
}
r2_4_masked_db_reordered() {
  is "db_rows masked whole, rows read in another order: no diff" "[]" \
    "$(prepared_rows '{"db_rows": {"t": [{"n": "a"}, {"n": "b"}]}}' '{"db_rows": {"t": [{"n": "b"}, {"n": "a"}]}}' '["db_rows"]')"
}
r3_1_stray_writer_kept_out() {  # a stray writer after the end does not grow memory
  local pidf out
  pidf="$(mktemp "${TMPDIR:-/tmp}/sos-fx-pid.XXXXXX")"; FX_TMPS+=("$pidf")
  out="$(py "
import os, resource, time, sos_effects
from pathlib import Path
cmd = 'setsid bash -c \"echo \$\$ > $pidf; exec yes\" & until [ -s $pidf ]; do sleep 0.05; done; echo done'
p = sos_effects.capture(['bash', '-c', cmd], Path('.'), dict(os.environ), 10)
a = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
time.sleep(2)
b = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
print('grew' if b - a > 100 * 1024 else 'flat', len(p.stdout) <= sos_effects.MAX_OUTPUT)
" 2>&1)"
  [ -s "$pidf" ] && kill "$(cat "$pidf")" 2>/dev/null
  chk "the stray writer was up (else the case measures nothing)" test -s "$pidf"
  is "memory flat after capture, output capped" "flat True" "$out"
}
# --- review of the fix (r4_<n> = [필수] n of the review of 70b65a7) --------

pad_cap='head -c 33554433 /dev/zero | tr "\0" " "'  # one byte past the 32 MiB cap
r4_1_list_past_cap() {  # a --list longer than the cap is a failed list, not a shorter one
  fx_init; touch_api
  printf '#!/usr/bin/env bash\nif [ "$1" = --list ]; then echo "AC-01 x"; %s; echo "AC-02 y"; exit 0; fi\necho "%s"\n' \
    "$pad_cap" "$empty_json" > "$R/effects.sh"; fx_commit
  fx_run run main
  is "FAIL" FAIL "$(rq 'r["status"]')"
}
r4_2_scenario_past_cap() {  # a scenario output longer than the cap is not read as its first part
  fx_init; touch_api
  own_recorder "echo \"$empty_json\"; $pad_cap; echo '{}'"; fx_commit
  fx_run run main
  is "FAIL" FAIL "$(rq 'r["status"]')"
}

main() {
  local pat fn n=0
  pat="${1:-}"
  for fn in $(declare -F | awk '{print $3}' | grep -E '^(r1|r2|r3|r4|s1)_[0-9]' | sort); do
    case "$fn" in "$pat"*) ;; *) continue ;; esac
    n=$((n + 1)); CUR="$fn"; echo "$CUR"; "$fn"
  done
  [ "$n" -gt 0 ] || { echo "  FAIL no case matches '${1:-}'"; echo "PASS=$PASS FAIL=1"; exit 1; }
  summary
}
main "$@"
