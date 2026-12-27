#!/usr/bin/env bash
# Backend evidence: regression tests of the review findings on the T3 branch
# (sos_effects_trace.py). r1_<n> is the test of [필수] n of the first review,
# r2_<n> of the second one (2026-12-27; r2_3 is its added generic secret rule,
# r2_4 its [제안]), r3_<n> of the third one. Since the third review a masked
# key or an auth scheme word hides everything to the end of the whole name, so
# r2_1 and r2_2 check that the text after a separator is hidden too.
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

# chain NAME...: a repo whose one scenario has the root span api and one child
# span per NAME, each in its own service c<i>, in this order
chain() {
  local py="[{'service': 'api', 'name': 'r', 'span_id': '0', 'parent_id': None, 'start': 0}" i=0 n
  for n in "$@"; do
    i=$((i + 1))
    py="$py, {'service': 'c$i', 'name': $(python3 -c 'import sys; print(repr(sys.argv[1]))' "$n"), 'span_id': '$i', 'parent_id': '$((i - 1))', 'start': $i}"
  done
  spans_repo "{'AC-10 x': $py]}"; fx_commit
  fx_run run main
}
arrows_lack() { chk "picture hides $2" bash -c '! grep -qF -- "$2" <<<"$1"' _ "$(arrows "$1")" "$2"; }
lacks_all() { local x; for x in "$@"; do chk "no $x in results" results_lack "$x"; done; }
arrows_have() { chk "picture shows $2" bash -c 'grep -qF -- "$2" <<<"$1"' _ "$(arrows "$1")" "$2"; }

r2_1_scheme_to_segment_end() {  # after an auth scheme word everything up to , ; | or the end is masked
  chain 'Token Bearer leak-a1' 'ApiKey: leak-a2 leak-a8' 'BEARER   leak-a3 leak-a9 | after' \
    'basic leak-a4, ok' 'Digest username="u" leak-a5' 'Negotiate leak-a6' 'apikey=leak-a7'
  state_is AC-10 ok
  lacks_all leak-a1 leak-a2 leak-a3 leak-a4 leak-a5 leak-a6 leak-a7 leak-a8 leak-a9
  arrows_lack AC-10 "| after"
  arrows_lack AC-10 ", ok"
}
r2_2_markers_not_trusted() {  # a masked key loses its whole value whatever it starts with
  chain 'password=<가림>leak-b1' 'token=<가림> leak-b2' 'secret: <가림-1>leak-b3' 'x_password=leak-b4' \
    'Authorization:<가림>leak-b5' 'API_KEY = leak-b6; ok'
  state_is AC-10 ok
  lacks_all leak-b1 leak-b2 leak-b3 leak-b4 leak-b5 leak-b6
  arrows_lack AC-10 "; ok"
}
r2_3_generic_secret_tokens() {  # long letter+digit tokens are masked; words and route paths stay
  # a JWT-shaped sample is built at run time so no secret-looking literal sits in the repo
  local jh='eyJhbGciOiJIUzI1' jwt
  jwt="${jh}NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.c2lnbmF0dXJl"
  chain "jwt $jwt" \
    'key 0123456789abcdef0123456789abcdef' 'b64 QWxhZGRpbjpvcGVu+/c2VzYW1lMTIzNA==' \
    'GET /reset/a1b2c3d4e5f6a7b8c9d0e1f2' 'ProcessPaymentRequestHandlerForOrders' 'GET /api/v1/orders/{id}/items'
  state_is AC-10 ok
  lacks_all "${jh}NiJ9" 0123456789abcdef0123 QWxhZGRpbjpvcGVu a1b2c3d4e5f6a7b8c9d0
  arrows_have AC-10 "ProcessPaymentRequestHandlerForOrders"
  arrows_have AC-10 "GET /api/v1/orders/{id}/items"
  arrows_have AC-10 "GET /reset/<가림>"
}
r2_4_iso_forms() {  # every form datetime.fromisoformat reads is a start; non-ASCII digits are not
  spans_repo "{'AC-01 week': [{'service': 'a', 'name': 'n', 'span_id': '1', 'parent_id': None, 'start': '2026-W52-7T10:00:00Z'}],
    'AC-02 basic': [{'service': 'a', 'name': 'n', 'span_id': '1', 'parent_id': None, 'start': '20261227T100000Z'}],
    'AC-03 arabic': [{'service': 'a', 'name': 'n', 'span_id': '1', 'parent_id': None, 'start': '٢٠٢٦-12-27'}]}"
  fx_commit
  fx_run run main
  state_is AC-01 ok
  state_is AC-02 ok
  state_is AC-03 깨짐
}

r3_1_key_value_past_separators() {  # a masked key hides the rest of the whole name, whatever separates it
  chain 'password=abc|leak-ra' $'password=abc\r\nleak-rb' $'password=abc\tleak-rc' 'token=a;leak-rd' \
    'secret=a,leak-re' $'password=a\u2028leak-rf' $'password=a\u3000leak-rg' 'x password=a & leak-rh'
  state_is AC-10 ok
  lacks_all leak-ra leak-rb leak-rc leak-rd leak-re leak-rf leak-rg leak-rh
}
r3_2_scheme_past_line_breaks() {  # an auth scheme word hides the rest of the name, line breaks too
  chain $'Bearer\nleak-sa' $'Bearer\r\nleak-sb' $'Basic\tleak-sc' $'Token\u2029leak-sd' 'Bearer;leak-se' \
    $'ApiKey\u00a0leak-sf' 'Negotiate,leak-sg'
  state_is AC-10 ok
  lacks_all leak-sa leak-sb leak-sc leak-sd leak-se leak-sf leak-sg
}
r3_3_mask_key_taken_literally() {  # a mask key with any characters is matched as it is written
  spans_repo "{'AC-10 x': [
    {'service': 'api', 'name': 'r', 'span_id': '1', 'parent_id': None, 'start': 1},
    {'service': 'b', 'name': 'foo&bar=leak-ta', 'span_id': '2', 'parent_id': '1', 'start': 2},
    {'service': 'c', 'name': 'x FOO&BAR: leak-tb', 'span_id': '3', 'parent_id': '2', 'start': 3},
    {'service': 'd', 'name': 'a.b|c=leak-tc', 'span_id': '4', 'parent_id': '3', 'start': 4}]}"
  printf '{"effects": {"mask": ["foo&bar", "a.b|c"]}}\n' > "$R/.sos-evidence.json"
  fx_commit
  fx_run run main
  state_is AC-10 ok
  lacks_all leak-ta leak-tb leak-tc
}
r3_4_key_in_disguise() {  # zero-width and full-width forms of a key are the key
  chain $'pass\u200bword=leak-ua' $'\uff50\uff41\uff53\uff53\uff57\uff4f\uff52\uff44=leak-ub' $'BEAR\u00adER leak-uc'
  state_is AC-10 ok
  lacks_all leak-ua leak-ub leak-uc
}

main() {
  local pat fn n=0
  pat="${1:-}"
  for fn in $(declare -F | awk '{print $3}' | grep -E '^(r1|r2|r3)_[0-9]' | sort); do
    case "$fn" in "$pat"*) ;; *) continue ;; esac
    n=$((n + 1)); CUR="$fn"; echo "$CUR"; "$fn"
  done
  [ "$n" -gt 0 ] || { echo "  FAIL no case matches '${1:-}'"; echo "PASS=$PASS FAIL=1"; exit 1; }
  summary
}
main "$@"
