#!/usr/bin/env bash
# Backend evidence: regression tests of the review findings on the T3 branch
# (sos_effects_trace.py). r1_<n> is the test of [필수] n of the first review
# (2026-12-27).
# Usage: test-ship-effects-trace-review.sh [prefix]   e.g. r1_3 runs only that case.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
# shellcheck source=SCRIPTDIR/_effects_lib.sh
. "$(dirname "$0")/_effects_lib.sh"
CUR=""

EMPTY='{"response": {"status": 200}, "db_rows": {}, "events": [], "outbound_http": []}'

# spans_repo PY: like test-ship-effects-trace.sh trace_repo — one scenario per
# key of the Python dict PY ("AC-01 x": spans written to $SOS_EFFECTS_SPANS)
spans_repo() {
  fx_init
  python3 - "$R/fx.json" "$1" "$EMPTY" <<'EOF'
import json, sys
cases = eval(sys.argv[2], {"null": None})
out = json.loads(sys.argv[3])
sc = {name: {"out": out, "spans": spans} for name, spans in cases.items()}
json.dump({"list": list(cases), "scenarios": sc}, open(sys.argv[1], "w"), ensure_ascii=False)
EOF
  touch_api
}
# trq AC EXPR: EXPR over the trace object `t` of that AC
trq() { rq "(lambda t: $2)(next(a for a in r['acs'] if a['id'] == '$1').get('trace') or {})"; }
state_is() { is "$1 trace.state" "$2" "$(trq "$1" 't.get("state")')"; }
# arrows AC: "from>to:text" per arrow line, participant ids replaced by their labels, entities decoded
arrows() {
  trq "$1" 't.get("mermaid") or ""' | python3 -c '
import re, sys
names, out = {}, []
for ln in sys.stdin.read().split("\n")[1:]:
    m = re.fullmatch(r"  participant (\w+)(?: as (.+))?", ln)
    if m:
        names[m.group(1)] = m.group(2) or m.group(1)
        continue
    m = re.fullmatch(r"  (\w+)->>(\w+): (.*)", ln)
    if m:
        out.append(f"{names.get(m.group(1))}>{names.get(m.group(2))}:{m.group(3)}")
print(re.sub(r"#(\d+);", lambda m: chr(int(m.group(1))), "\n".join(out)))
'
}
results_lack() { ! grep -rqF -- "$1" "$(dirname "$(fx_result_path)")"; }

r1_1_auth_scheme_credential() {  # the credential after Bearer/Basic/Token is masked, not the scheme word
  spans_repo "{'AC-10 x': [
    {'service': 'api', 'name': 'r', 'span_id': '1', 'parent_id': None, 'start': 1},
    {'service': 'auth', 'name': 'Authorization: Bearer example-token-1', 'span_id': '2', 'parent_id': '1', 'start': 2},
    {'service': 'db', 'name': 'call Basic dXNlcjpwYXNzLTI= done', 'span_id': '3', 'parent_id': '2', 'start': 3},
    {'service': 'q', 'name': 'send Token example-token-3', 'span_id': '4', 'parent_id': '3', 'start': 4}]}"
  fx_commit
  fx_run run main
  state_is AC-10 ok
  chk "Bearer credential masked" results_lack example-token-1
  chk "Basic credential masked" results_lack dXNlcjpwYXNzLTI
  chk "Token credential masked" results_lack example-token-3
  is "arrows kept" 3 "$(arrows AC-10 | grep -c '<가림>')"
}
r1_2_strict_start() {  # a start that is not an ASCII number marks that AC broken, the run goes on
  spans_repo "{'AC-01 sup': [{'service': 'a', 'name': 'n', 'span_id': '1', 'parent_id': None, 'start': '²'}],
    'AC-02 inf': '[{\"service\": \"a\", \"name\": \"n\", \"span_id\": \"1\", \"parent_id\": null, \"start\": 1e400}]',
    'AC-03 arabic': [{'service': 'a', 'name': 'n', 'span_id': '1', 'parent_id': None, 'start': '١٢'}]}"
  fx_commit
  fx_run run main
  is "exit 0" 0 "$RC"
  is "status PASS" PASS "$(rq 'r["status"]')"
  state_is AC-01 깨짐
  state_is AC-02 깨짐
  state_is AC-03 깨짐
}
r1_3_spans_path_is_dir() {  # a directory at the span path is a broken span file, never an ERROR
  fx_init
  printf '#!/usr/bin/env bash\nif [ "$1" = --list ]; then echo "AC-01 x"; exit 0; fi\nmkdir -p "$SOS_EFFECTS_SPANS"\necho %q\n' "$EMPTY" > "$R/effects.sh"
  touch_api; fx_commit
  fx_run run main
  is "exit 0" 0 "$RC"
  is "status PASS" PASS "$(rq 'r["status"]')"
  state_is AC-01 깨짐
}
r1_4_masked_services_stay_apart() {  # with service masked, two services are still two participants
  spans_repo "{'AC-10 x': [
    {'service': 'api', 'name': 'r', 'span_id': '1', 'parent_id': None, 'start': 1},
    {'service': 'db', 'name': 'q', 'span_id': '2', 'parent_id': '1', 'start': 2},
    {'service': 'api', 'name': 'back', 'span_id': '3', 'parent_id': '2', 'start': 3}]}"
  printf '{"effects": {"mask": ["service"]}}\n' > "$R/.sos-evidence.json"
  fx_commit
  fx_run run main
  state_is AC-10 ok
  is "arrows between two masked participants" "$(printf '<가림-1>><가림-2>:q\n<가림-2>><가림-1>:back')" "$(arrows AC-10)"
  chk "no service name in the picture" bash -c '! grep -qE "participant (api|db)\b" <<<"$1"' _ "$(trq AC-10 't.get("mermaid") or ""')"
}

main() {
  local pat fn n=0
  pat="${1:-}"
  for fn in $(declare -F | awk '{print $3}' | grep -E '^r1_[0-9]' | sort); do
    case "$fn" in "$pat"*) ;; *) continue ;; esac
    n=$((n + 1)); CUR="$fn"; echo "$CUR"; "$fn"
  done
  [ "$n" -gt 0 ] || { echo "  FAIL no case matches '${1:-}'"; echo "PASS=$PASS FAIL=1"; exit 1; }
  summary
}
main "$@"
