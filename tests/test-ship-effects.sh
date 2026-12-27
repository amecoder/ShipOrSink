#!/usr/bin/env bash
# Backend evidence, task T1: sos_effects.py run sorts the changed files, runs the
# AC scenarios of the project's effects.sh (faked here) at the merge-base and at
# HEAD in exported copies, normalizes and masks the effects, and records the
# diff bound to HEAD.
# Usage: test-ship-effects.sh [TC-prefix]   e.g. TC-004 runs only the AC-04 cases.
# A prefix that matches no case exits 1, so an empty run never reads as a pass.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
# shellcheck source=SCRIPTDIR/_effects_lib.sh
. "$(dirname "$0")/_effects_lib.sh"
CUR=""

# one scenario's effects; $1 = response status, $2 = order state
order_out() {
  printf '{"response": {"status": %s, "body": {"id": "@UUID", "created_at": "@NOW"}}, "db_rows": {"orders": [{"id": 1, "state": "%s"}]}, "events": [{"type": "order.created"}], "outbound_http": [{"method": "POST", "url": "http://pay.test/charge"}]}' "$1" "$2"
}
# two_scenarios <status> <state>: fx.json with AC-01 and AC-02 playing order_out
two_scenarios() {
  local o; o="$(order_out "$1" "$2")"
  fx_json "{\"list\": [\"AC-01 주문 만들기\", \"AC-02 주문 취소\", \"smoke\"], \"scenarios\": {\"AC-01 주문 만들기\": {\"out\": $o}, \"AC-02 주문 취소\": {\"out\": $o}, \"smoke\": {\"out\": $o}}}"
}
# base with scenarios at 200/new, then HEAD changes api.py and plays 201/paid
changed_pair() {
  fx_init; two_scenarios 200 new; git -C "$R" add -A; git -C "$R" commit -q --amend --no-edit
  git -C "$R" branch -qf main HEAD; BASE="$(git -C "$R" rev-parse main)"
  touch_api; two_scenarios 201 paid; fx_commit
}
na_case() {  # na_case: exit 0, EFFECTS N/A, status N/A, recorder never ran a scenario
  is "exit 0" 0 "$RC"
  chk "last line EFFECTS N/A" last_starts "EFFECTS N/A"
  chk "status N/A" status_is "N/A"
  chk "recorder not called" no_calls
}
skip_case() {  # skip_case <reason>
  is "exit 0" 0 "$RC"
  chk "last line EFFECTS SKIP" last_starts "EFFECTS SKIP"
  chk "last line says $1" last_has "$1"
  chk "details say $1" details_has "$1"
  chk "status SKIP" status_is SKIP
}
row_is() {  # row_is <ac> <section> <path> <before> <after>: that diff row is recorded
  rq "any(x['section']=='$2' and x.get('path')=='$3' and json.dumps(x.get('before'))=='$4' and json.dumps(x.get('after'))=='$5' for a in r['acs'] if a['id']=='$1' for x in a['rows'])" \
    | grep -qx true
}
no_diff_row() {  # no_diff_row <ac> <section>: the section has the one 「차이 없음」 row
  rq "[x.get('path') for a in r['acs'] if a['id']=='$1' for x in a['rows'] if x['section']=='$2']" | grep -qx '\[null\]'
}
rq() {  # same as the lib's, with json in scope for row_is
  python3 - "$(fx_result_path)" "$1" <<'EOF'
import json, sys
try:
    r = json.load(open(sys.argv[1], encoding="utf-8"))
except (OSError, ValueError):
    sys.exit(3)
v = eval(sys.argv[2], {"r": r, "json": json})
print(json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v)
EOF
}

# --- AC-01: no backend file changed -------------------------------------------

tc_001_1() {
  changed_pair; git -C "$R" reset -q --hard main
  printf '# app v2\n' > "$R/README.md"; fx_commit
  : > "$FK/fx.log"; fx_run run main
  na_case
}
tc_001_2() {
  changed_pair; git -C "$R" reset -q --hard main
  printf 'export const Button = () => <button>go</button>;\n' > "$R/src/Button.tsx"; fx_commit
  : > "$FK/fx.log"; fx_run run main
  na_case
}
tc_001_3() {
  changed_pair; git -C "$R" reset -q --hard main
  : > "$FK/fx.log"; fx_run run main
  na_case
}

# --- AC-02: what a backend file is --------------------------------------------

tc_002_1() {
  changed_pair; fx_run run main
  chk "src/api.py: not N/A" status_not "N/A"
}
tc_002_2() {
  changed_pair; git -C "$R" reset -q --hard main
  mkdir -p "$R/server"; printf 'export const app = 1;\n' > "$R/server/app.ts"; fx_commit
  fx_run run main
  chk "server/app.ts: not N/A" status_not "N/A"
  git -C "$R" reset -q --hard main
  mkdir -p "$R/db"; printf 'create table t (id int);\n' > "$R/db/001_init.sql"; fx_commit
  fx_run run main
  chk "db/001_init.sql: not N/A" status_not "N/A"
}
tc_002_3() {
  changed_pair; git -C "$R" reset -q --hard main
  mkdir -p "$R/tests" "$R/pkg"
  printf 'def test_api():\n    assert True\n' > "$R/tests/test_api.py"
  printf 'test("x", () => {});\n' > "$R/src/api.test.ts"
  printf 'package pkg\n' > "$R/pkg/api_test.go"
  printf 'import pytest\n' > "$R/conftest.py"; fx_commit
  : > "$FK/fx.log"; fx_run run main
  na_case
}
tc_002_4() {
  changed_pair; git -C "$R" reset -q --hard main
  git -C "$R" rm -q src/old.py; fx_commit
  fx_run run main
  chk "deleting src/old.py: not N/A" status_not "N/A"
}

# --- AC-03: nothing to record -------------------------------------------------

tc_003_1() {
  fx_init --no-recorder; touch_api; fx_commit
  fx_run run main
  skip_case "건너뜀: effects.sh 없음"
}
tc_003_2() {
  fx_init; touch_api
  fx_json "{\"list\": [\"smoke\", \"AC-x 오타\"], \"scenarios\": {\"smoke\": {\"out\": $(order_out 200 new)}}}"; fx_commit
  fx_run run main
  skip_case "건너뜀: AC 시나리오 없음"
}
tc_003_3() {
  fx_init --no-recorder; fx_recorder "$R/tools"; mv "$R/tools/effects.sh" "$R/tools/fx.sh"
  cp "$R/tools/fx_data.py" "$R/fx_data.py"
  printf '#!/usr/bin/env bash\nexec python3 "$(dirname "$0")/../fx_data.py" "$@"\n' > "$R/tools/fx.sh"
  printf '{"effects": {"script": "tools/fx.sh"}}\n' > "$R/.sos-evidence.json"
  touch_api; fx_json "{\"list\": [\"AC-01 x\"], \"scenarios\": {\"AC-01 x\": {\"out\": $(order_out 200 new)}}}"; fx_commit
  fx_run run main
  chk "tools/fx.sh was called" grep -qF '"AC-01 x"' "$FK/fx.log"
  chk "status PASS" status_is PASS
}

# --- AC-04: both commits, four columns ----------------------------------------

tc_004_1() {
  changed_pair; fx_run run main
  is "exit 0" 0 "$RC"
  chk "last line EFFECTS PASS" last_starts "EFFECTS PASS"
  is "acs" "AC-01,AC-02" "$(ac_ids)"
  chk "AC-01 response status 200 -> 201" row_is AC-01 response status 200 201
  chk "AC-01 db_rows state new -> paid" row_is AC-01 db_rows 'orders[0].state' '"new"' '"paid"'
  chk "AC-01 events: 차이 없음" no_diff_row AC-01 events
  chk "AC-01 outbound_http: 차이 없음" no_diff_row AC-01 outbound_http
  is "AC-01 scenario name" "AC-01 주문 만들기" "$(rq "[a['scenario'] for a in r['acs'] if a['id']=='AC-01'][0]")"
}
outside_tree() {  # every scenario call ran in a folder outside the repo
  python3 - "$FK/fx.log" "$R" <<'EOF'
import json, os, sys
calls = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
root = os.path.realpath(sys.argv[2])
assert calls, "no calls"
for c in calls:
    cwd = os.path.realpath(c["cwd"])
    assert not (cwd == root or cwd.startswith(root + os.sep)), cwd
EOF
}
sides_once() {  # each scenario ran once with SIDE=base and once with SIDE=head
  python3 - "$FK/fx.log" <<'EOF'
import collections, json, sys
calls = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
runs = collections.Counter((c["args"][0], c["env"].get("SOS_EFFECTS_SIDE")) for c in calls if c["args"] != ["--list"])
want = {(s, side) for s in ("AC-01 주문 만들기", "AC-02 주문 취소") for side in ("base", "head")}
assert set(runs) == want and all(v == 1 for v in runs.values()), runs
EOF
}
tc_004_2() {
  changed_pair; fx_run run main
  chk "calls ran outside the work tree" outside_tree
  chk "base and head once per scenario, smoke never" sides_once
  is "work tree clean" "" "$(git -C "$R" status --porcelain)"
}
tc_004_3() {
  changed_pair
  fx_json "{\"list\": [\"AC-01 AC-02 한 번에\"], \"scenarios\": {\"AC-01 AC-02 한 번에\": {\"out\": $(order_out 201 paid)}}}"; fx_commit
  fx_run run main
  is "acs" "AC-01,AC-02" "$(ac_ids)"
  is "same scenario" '["AC-01 AC-02 한 번에", "AC-01 AC-02 한 번에"]' "$(rq "[a['scenario'] for a in r['acs']]")"
}
tc_004_4() {
  changed_pair
  fx_json "{\"list\": [\"AC-10 열 번째\"], \"scenarios\": {\"AC-10 열 번째\": {\"out\": $(order_out 201 paid)}}}"; fx_commit
  fx_run run main
  is "acs" "AC-10" "$(ac_ids)"
}
tc_004_5() {
  changed_pair; printf 'dirty\n' >> "$R/README.md"
  : > "$FK/fx.log"; fx_run run main
  is "exit 2" 2 "$RC"
  chk "last line EFFECTS ERROR" last_starts "EFFECTS ERROR"
  chk "recorder not called" no_calls
}

# --- AC-05: fixed placeholders --------------------------------------------------

volatile_out() {  # times, UUIDs and numeric ids that change on every call; rows shuffled
  printf '{"response": {"status": 201, "body": {"id": "@UUID", "created_at": "@NOW", "note": "at @NOW"}}, "db_rows": {"orders": {"@shuffle": [{"id": "@UUID", "state": "a", "updatedAt": "@NOW"}, {"id": "@UUID", "state": "b", "updatedAt": "@NOW"}]}}, "events": [{"type": "order.created", "timestamp": "@NOW"}], "outbound_http": []}'
}
tc_005_1() {
  fx_init; touch_api
  fx_json "{\"list\": [\"AC-01 x\"], \"scenarios\": {\"AC-01 x\": {\"out\": $(volatile_out)}}}"; fx_commit
  fx_run run main; local one; one="$(rq "json.dumps([a['effects']['head'] for a in r['acs']], sort_keys=True, ensure_ascii=False)")"
  fx_run run main; local two; two="$(rq "json.dumps([a['effects']['head'] for a in r['acs']], sort_keys=True, ensure_ascii=False)")"
  chk "first run recorded" test -n "$one"
  is "two runs of one commit are the same bytes" "$one" "$two"
  chk "time placeholder" grep -qF '<시각>' <<<"$one"
  chk "id placeholder" grep -qF '<ID-1>' <<<"$one"
}
tc_005_2() {
  fx_init; fx_json "{\"list\": [\"AC-01 x\"], \"scenarios\": {\"AC-01 x\": {\"out\": $(volatile_out)}}}"
  git -C "$R" add -A; git -C "$R" commit -q --amend --no-edit; git -C "$R" branch -qf main HEAD
  BASE="$(git -C "$R" rev-parse main)"; touch_api; fx_commit
  fx_run run main
  local s
  for s in response db_rows events outbound_http; do chk "$s: 차이 없음" no_diff_row AC-01 "$s"; done
}
tc_005_3() {
  fx_init; touch_api
  fx_json '{"list": ["AC-01 x"], "scenarios": {"AC-01 x": {"out": {"response": {}, "db_rows": {"orders": [{"id": "0b7e7d0c-1111-4222-8333-944455556666"}]}, "events": [{"order_id": "0b7e7d0c-1111-4222-8333-944455556666"}], "outbound_http": []}}}}'
  fx_commit; fx_run run main
  is "same value, same placeholder" '["<ID-1>", "<ID-1>"]' \
    "$(rq "[a['effects']['head']['db_rows']['orders'][0]['id'], a['effects']['head']['events'][0]['order_id']] if (a := r['acs'][0]) else None")"
}
tc_005_4() {
  fx_init; touch_api
  fx_json '{"list": ["AC-01 x"], "scenarios": {"AC-01 x": {"out": {"response": {}, "db_rows": {"orders": {"@shuffle": [{"id": 1, "s": "a"}, {"id": 2, "s": "b"}, {"id": 3, "s": "c"}, {"id": 4, "s": "d"}]}}, "events": [], "outbound_http": []}}}}'
  fx_commit
  local runs=""
  for _ in 1 2 3 4; do fx_run run main; runs+="$(rq "json.dumps(r['acs'][0]['effects']['head']['db_rows'], sort_keys=True)")"$'\n'; done
  is "row order stable over 4 runs" 1 "$(printf '%s' "$runs" | sed '/^$/d' | sort -u | wc -l | tr -d ' ')"
}

# --- AC-06: failures --------------------------------------------------------------

fail_case() {
  is "exit 1" 1 "$RC"
  chk "last line EFFECTS FAIL" last_starts "EFFECTS FAIL"
  chk "says sos:done" out_has "sos:done"
  chk "status FAIL" status_is FAIL
}
tc_006_1() {
  changed_pair
  fx_json "{\"list\": [\"AC-01 x\"], \"scenarios\": {\"AC-01 x\": {\"out\": $(order_out 201 paid), \"rc\": 3}}}"; fx_commit
  fx_run run main; fail_case
}
tc_006_2() {
  changed_pair
  fx_json '{"list": ["AC-01 x"], "scenarios": {"AC-01 x": {"raw": "not json\n"}}}'; fx_commit
  fx_run run main; fail_case
  fx_json '{"list": ["AC-01 x"], "scenarios": {"AC-01 x": {"out": {"response": {}, "db_rows": {}, "outbound_http": []}}}}'; fx_commit
  fx_run run main; fail_case
}
tc_006_3() {
  changed_pair
  fx_json "{\"list\": [\"AC-01 x\"], \"scenarios\": {\"AC-01 x\": {\"out\": $(order_out 201 paid), \"sleep\": 10}}}"; fx_commit
  SOS_EFFECTS_TIMEOUT=2 fx_run run main; fail_case
  chk "says 시간 한도" out_has "시간 한도"
}
tc_006_4() {
  fx_init --no-recorder; fx_recorder "$R"; touch_api
  fx_json "{\"list\": [\"AC-01 x\"], \"scenarios\": {\"AC-01 x\": {\"out\": $(order_out 201 paid)}}}"; fx_commit
  fx_run run main
  chk "status PASS" status_is PASS
  is "base_state" "없음" "$(rq "r['acs'][0]['base_state']")"
}
tc_006_5() {
  fx_init
  fx_json "{\"list\": [\"AC-01 x\"], \"scenarios\": {\"AC-01 x\": {\"out\": $(order_out 200 new), \"rc\": 1}}}"
  git -C "$R" add -A; git -C "$R" commit -q --amend --no-edit; git -C "$R" branch -qf main HEAD
  BASE="$(git -C "$R" rev-parse main)"
  touch_api; fx_json "{\"list\": [\"AC-01 x\"], \"scenarios\": {\"AC-01 x\": {\"out\": $(order_out 201 paid)}}}"; fx_commit
  fx_run run main
  chk "status PASS" status_is PASS
  is "base_state" "실패" "$(rq "r['acs'][0]['base_state']")"
}
tc_006_6() {
  changed_pair
  fx_json '{"list": ["AC-01 x"], "scenarios": {"AC-01 x": {"out": {"response": {"status": 201}, "db_rows": {}, "events": [], "outbound_http": null}}}}'; fx_commit
  fx_run run main
  chk "null column is not a FAIL" status_is PASS
}

# --- AC-07: masking ---------------------------------------------------------------

mask_out() {  # $1 = the email sample
  printf '{"response": {"status": 201, "body": {"email": "%s"}}, "db_rows": {"users": [{"id": 1, "EMAIL": "%s"}]}, "events": [], "outbound_http": [{"url": "http://pay.test", "headers": {"Authorization": "Bearer tok-sample-2"}}]}' "$1" "$1"
}
no_sample_anywhere() {  # the results folder of HEAD holds neither sample
  local gd; gd="$(dirname "$(fx_result_path)")"
  ! grep -rqF -e "secret-sample-1" -e "tok-sample-2" "$gd"
}
tc_007_1() {
  fx_init; printf '{"effects": {"mask": ["email"]}}\n' > "$R/.sos-evidence.json"; touch_api
  fx_json "{\"list\": [\"AC-01 x\"], \"scenarios\": {\"AC-01 x\": {\"out\": $(mask_out secret-sample-1@x.test)}}}"; fx_commit
  fx_run run main
  chk "status PASS" status_is PASS
  chk "no sample in the results folder" no_sample_anywhere
  is "masked value" "<가림>" "$(rq "r['acs'][0]['effects']['head']['response']['body']['email']")"
  is "default list masks Authorization" "<가림>" "$(rq "r['acs'][0]['effects']['head']['outbound_http'][0]['headers']['Authorization']")"
}
masked_row() { rq "[x.get('masked') for a in r['acs'] for x in a['rows'] if x.get('path')=='body.email']" | grep -qx '\[true\]'; }
row_has_no_value() { rq "[k for a in r['acs'] for x in a['rows'] if x.get('path')=='body.email' for k in ('before','after') if k in x]" | grep -qx '\[\]'; }
tc_007_2() {
  fx_init; printf '{"effects": {"mask": ["email"]}}\n' > "$R/.sos-evidence.json"
  fx_json "{\"list\": [\"AC-01 x\"], \"scenarios\": {\"AC-01 x\": {\"out\": $(mask_out secret-sample-1@x.test)}}}"
  git -C "$R" add -A; git -C "$R" commit -q --amend --no-edit; git -C "$R" branch -qf main HEAD
  BASE="$(git -C "$R" rev-parse main)"
  touch_api; fx_json "{\"list\": [\"AC-01 x\"], \"scenarios\": {\"AC-01 x\": {\"out\": $(mask_out secret-sample-9@x.test)}}}"; fx_commit
  fx_run run main
  chk "the changed masked path is marked masked" masked_row
  chk "the masked row has no values" row_has_no_value
  chk "no sample in the results folder" no_sample_anywhere
}
tc_007_3() {
  changed_pair
  printf '{"effects": {"maks": []}}\n' > "$R/.sos-evidence.json"; fx_commit
  fx_run run main
  is "unknown key: exit 2" 2 "$RC"; chk "EFFECTS ERROR" last_starts "EFFECTS ERROR"
  printf '{"effects": {"mask": "email"}}\n' > "$R/.sos-evidence.json"; fx_commit
  fx_run run main
  is "mask not a list: exit 2" 2 "$RC"
}
tc_007_4() {
  fx_init; printf '{"effects": {"mask": ["email"], "script": "effects.sh", "volatile": ["rid"]}}\n' > "$R/.sos-evidence.json"
  touch_api; fx_commit
  local out rc
  out="$(cd "$R" && python3 "$PLUGIN/scripts/sos_evidence.py" run main 2>&1)"; rc=$?
  is "screen evidence still reads the settings (exit 0)" 0 "$rc"
  chk "screen evidence N/A" grep -qF "EVIDENCE N/A" <<<"$out"
}

# --- AC-08: stealth scope -----------------------------------------------------------

three_scenarios() {
  fx_init; touch_api; local o; o="$(order_out 201 paid)"
  fx_json "{\"list\": [\"AC-01 a\", \"AC-02 b\", \"AC-03 c\"], \"scenarios\": {\"AC-01 a\": {\"out\": $o}, \"AC-02 b\": {\"out\": $o}, \"AC-03 c\": {\"out\": $o}}}"
  fx_commit
}
called_acs() { fx_calls | python3 -c 'import json,sys; print(",".join(sorted({json.loads(l)["args"][0].split()[0] for l in sys.stdin if l.strip()})))'; }
tc_008_1() {
  three_scenarios; stealth3 merged active pending T2
  fx_run run main
  is "recorder ran AC-01 and AC-02" "AC-01,AC-02" "$(called_acs)"
  is "acs" "AC-01,AC-02" "$(ac_ids)"
  is "scope" '["AC-01", "AC-02"]' "$(rq 'sorted(r.get("scope") or [])')"
}
tc_008_2() {
  three_scenarios
  fx_run run main
  is "acs" "AC-01,AC-02,AC-03" "$(ac_ids)"
}

fx_main "$@"
