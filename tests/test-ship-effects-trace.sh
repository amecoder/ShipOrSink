#!/usr/bin/env bash
# Backend evidence, task T3: sos_effects.py run turns the spans a HEAD scenario
# writes to $SOS_EFFECTS_SPANS (OTLP JSON or a plain list of
# {service, name, span_id, parent_id, start}) into a Mermaid sequenceDiagram
# on that AC: one arrow per child span of another service, parent service ->
# child service, labelled with the span name, in start order. No or an empty
# span file reads 「N/A: OpenTelemetry 없음」; a broken one 「스팬을 읽지 못했어」
# and leaves the status as it is.
# Usage: test-ship-effects-trace.sh [TC-prefix]   e.g. TC-010 runs every AC-10 case.
# A prefix that matches no case exits 1, so an empty run never reads as a pass.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
# shellcheck source=SCRIPTDIR/_effects_lib.sh
. "$(dirname "$0")/_effects_lib.sh"
CUR=""

# trace_repo PY: a repo whose HEAD changes src/api.py and whose fake recorder
# has one scenario per key of the Python dict expression PY ("AC-01 x": spans);
# a spans value of None writes no span file. Every scenario prints the same
# effects. Leaves the work tree committed.
trace_repo() {
  fx_init
  python3 - "$R/fx.json" "$1" <<'EOF'
import json, sys
cases = eval(sys.argv[2], {"null": None, "true": True, "false": False})
out = {"response": {"status": 200}, "db_rows": {}, "events": [], "outbound_http": []}
sc = {}
for name, spans in cases.items():
    sc[name] = {"out": out} if spans is None else {"out": out, "spans": spans}
json.dump({"list": list(cases), "scenarios": sc}, open(sys.argv[1], "w"), ensure_ascii=False)
EOF
  touch_api; fx_commit
}

# trq AC EXPR: EXPR over the trace object `t` of that AC (JSON unless a string)
trq() { rq "(lambda t: $2)(next(a for a in r['acs'] if a['id'] == '$1').get('trace') or {})"; }
state_is() { is "$1 trace.state" "$2" "$(trq "$1" 't.get("state")')"; }
trace_says() { trq "$1" '__import__("json").dumps(t, ensure_ascii=False)' | grep -qF -- "$2"; }

# arrows AC: parse the AC's trace.mermaid with a strict sequenceDiagram grammar
# (participant lines and ->> lines only; message and label text without a raw
# ; # < > " % or newline except entity codes such as #59;). Prints the arrows as
# JSON [[from label, to label, text]] with entities decoded, or INVALID: why.
arrows() {
  trq "$1" 't.get("mermaid") or ""' | python3 -c '
import json, re, sys
text = sys.stdin.read().rstrip("\n")
lines = text.split("\n")
TEXT = r"(?:[^#;<>\"%\n]|#\w+;)+"
ID = r"[A-Za-z_][A-Za-z0-9_]*"
RESERVED = {"end", "participant", "actor", "as", "loop", "alt", "else", "opt", "par",
            "and", "rect", "note", "box", "critical", "option", "break", "autonumber",
            "activate", "deactivate", "title", "link", "links", "create", "destroy",
            "over", "properties", "details"}
dec = lambda s: re.sub(r"#(\d+);", lambda m: chr(int(m.group(1))), s)
if not lines or lines[0] != "sequenceDiagram":
    sys.exit(print("INVALID: first line " + repr(lines[:1])))
names, out = {}, []
for ln in lines[1:]:
    m = re.fullmatch(r"  participant (" + ID + r")(?: as (" + TEXT + r"))?", ln)
    if m:
        if m.group(1).lower() in RESERVED or m.group(1) in names:
            sys.exit(print("INVALID: participant id " + m.group(1)))
        names[m.group(1)] = dec(m.group(2)) if m.group(2) else m.group(1)
        continue
    m = re.fullmatch(r"  (" + ID + r")->>(" + ID + r"): (" + TEXT + r")", ln)
    if m and m.group(1) in names and m.group(2) in names:
        out.append([names[m.group(1)], names[m.group(2)], dec(m.group(3))])
        continue
    sys.exit(print("INVALID: line " + repr(ln)))
print(json.dumps(out, ensure_ascii=False))
'
}
arrows_have() { arrows "$1" | grep -qF -- "$2"; }
no_raw_semicolon() { ! trq "$1" 't.get("mermaid") or ""' | sed -E 's/#[0-9A-Za-z]+;//g' | grep -q ';'; }
arrows_are() { is "$1 arrows" "$2" "$(arrows "$1")"; }
# results_lack TEXT: no file under the results folder holds TEXT
results_lack() { ! grep -rqF -- "$1" "$(dirname "$(fx_result_path)")"; }

OTLP_CHAIN='{"resourceSpans": [
  {"resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "ledger"}}]},
   "scopeSpans": [{"spans": [{"spanId": "00000000000000c3", "parentSpanId": "00000000000000b2",
     "name": "write", "startTimeUnixNano": "1700000000300000000",
     "attributes": [{"key": "password", "value": {"stringValue": "attr-secret-9"}}]}]}]},
  {"resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "api"}}]},
   "scopeSpans": [{"spans": [{"spanId": "00000000000000a1", "parentSpanId": "",
     "name": "POST /orders", "startTimeUnixNano": "1700000000100000000"}]}]},
  {"resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "payments"}}]},
   "scopeSpans": [{"spans": [{"spanId": "00000000000000b2", "parentSpanId": "00000000000000a1",
     "name": "charge", "startTimeUnixNano": "1700000000200000000"}]}]}]}'
LIST_CHAIN='[{"service": "payments", "name": "charge", "span_id": "b2", "parent_id": "a1", "start": 2},
  {"service": "ledger", "name": "write", "span_id": "c3", "parent_id": "b2", "start": 3},
  {"service": "api", "name": "POST /orders", "span_id": "a1", "parent_id": null, "start": 1}]'
CHAIN='[["api", "payments", "charge"], ["payments", "ledger", "write"]]'

# --- AC-10: trace sequence diagram -------------------------------------------------

tc_010_1() {  # OTLP JSON: services from resource attributes, arrows in start order
  trace_repo "{'AC-10 x': $OTLP_CHAIN}"
  fx_run run main
  is "exit 0" 0 "$RC"
  chk "status PASS" status_is PASS
  state_is AC-10 ok
  arrows_are AC-10 "$CHAIN"
  local m
  m="$(trq AC-10 't.get("mermaid") or ""')"
  chk "participant api, then the two arrows, in this order" python3 -c '
import sys
m = sys.argv[1].split("\n")
want = ["  participant api", "  api->>payments: charge", "  payments->>ledger: write"]
idx = [m.index(w) for w in want]
sys.exit(0 if idx == sorted(idx) else 1)' "$m"
  chk "span attributes are not kept" results_lack attr-secret-9
}
tc_010_2() {  # the plain list shape gives the same arrows
  trace_repo "{'AC-10 x': $LIST_CHAIN}"
  fx_run run main
  is "exit 0" 0 "$RC"
  state_is AC-10 ok
  arrows_are AC-10 "$CHAIN"
}
tc_010_3() {  # no span file, an empty one, or one without spans: N/A
  trace_repo "{'AC-01 none': None, 'AC-02 empty': '', 'AC-03 blank': ' \n', 'AC-04 nospans': '[]', 'AC-05 otlp': '{\"resourceSpans\": []}'}"
  fx_run run main
  is "exit 0" 0 "$RC"
  chk "status PASS" status_is PASS
  local a
  for a in AC-01 AC-02 AC-03 AC-04 AC-05; do
    state_is "$a" 없음
    chk "$a says N/A: OpenTelemetry 없음" trace_says "$a" "N/A: OpenTelemetry 없음"
    is "$a no picture" null "$(trq "$a" 't.get("mermaid")')"
  done
}
tc_010_4() {  # a broken span file is noted, the status stays PASS
  trace_repo "{'AC-10 x': '{\"resourceSpans\": [ not json'}"
  fx_run run main
  is "exit 0" 0 "$RC"
  chk "EFFECTS PASS" last_starts "EFFECTS PASS"
  chk "status PASS" status_is PASS
  state_is AC-10 깨짐
  chk "says 스팬을 읽지 못했어" trace_says AC-10 "스팬을 읽지 못했어"
  is "no picture" null "$(trq AC-10 't.get("mermaid")')"
}
tc_010_5() {  # a child in the same service is no arrow; ; in a name cannot break the picture
  trace_repo "{'AC-10 x': [
    {'service': 'api', 'name': 'root', 'span_id': '1', 'parent_id': None, 'start': 1},
    {'service': 'api', 'name': 'inner', 'span_id': '2', 'parent_id': '1', 'start': 2},
    {'service': 'db', 'name': 'SELECT 1; DROP x', 'span_id': '3', 'parent_id': '2', 'start': 3}]}"
  fx_run run main
  state_is AC-10 ok
  arrows_are AC-10 '[["api", "db", "SELECT 1; DROP x"]]'
  chk "no raw ; outside entity codes" no_raw_semicolon AC-10
}
tc_010_6() {  # wrong shapes and types are a broken file for that AC only, never an abort
  trace_repo "{'AC-01 ints': '[1, 2]', 'AC-02 str': '\"x\"', 'AC-03 noshape': '{\"foo\": 1}',
    'AC-04 nametype': [{'service': 'a', 'name': 5, 'span_id': '1', 'parent_id': None, 'start': 1}],
    'AC-05 starttype': [{'service': 'a', 'name': 'n', 'span_id': '1', 'parent_id': None, 'start': 'soon'}],
    'AC-06 otlptype': {'resourceSpans': [{'resource': 1, 'scopeSpans': 'x'}]},
    'AC-07 nan': '[{\"service\": \"a\", \"name\": \"n\", \"span_id\": \"1\", \"parent_id\": null, \"start\": NaN}]',
    'AC-08 ok': $LIST_CHAIN}"
  fx_run run main
  is "exit 0" 0 "$RC"
  chk "status PASS" status_is PASS
  local a
  for a in AC-01 AC-02 AC-03 AC-04 AC-05 AC-06 AC-07; do state_is "$a" 깨짐; done
  arrows_are AC-08 "$CHAIN"
}
tc_010_7() {  # deeply nested or oversized span files are broken, the run goes on
  fx_init
  python3 - "$R/fx.json" <<'EOF'
import json, sys
out = {"response": {"status": 200}, "db_rows": {}, "events": [], "outbound_http": []}
deep = "[" * 200000 + "]" * 200000
huge = "[" + " " * (9 * 1024 * 1024) + "]"
sc = {"AC-01 deep": {"out": out, "spans": deep}, "AC-02 huge": {"out": out, "spans": huge}}
json.dump({"list": list(sc), "scenarios": sc}, open(sys.argv[1], "w"))
EOF
  touch_api; fx_commit
  fx_run run main
  is "exit 0" 0 "$RC"
  chk "status PASS" status_is PASS
  state_is AC-01 깨짐
  state_is AC-02 깨짐
}
tc_010_8() {  # span and service names cannot inject lines, comments or arrows
  trace_repo "{'AC-10 x': [
    {'service': 'web', 'name': 'r', 'span_id': '1', 'parent_id': None, 'start': 1},
    {'service': 'evil svc; end', 'name': 'a\nparticipant evil\nweb->>evil: pwn', 'span_id': '2', 'parent_id': '1', 'start': 2},
    {'service': 'end', 'name': 'q \"x\" #c %%d --> <b> ->> e', 'span_id': '3', 'parent_id': '2', 'start': 3},
    {'service': 'participant', 'name': '', 'span_id': '4', 'parent_id': '3', 'start': 4}]}"
  fx_run run main
  state_is AC-10 ok
  arrows_are AC-10 '[["web", "evil svc; end", "a participant evil web->>evil: pwn"], ["evil svc; end", "end", "q \"x\" #c %%d --> <b> ->> e"], ["end", "participant", "(이름 없음)"]]'
}
tc_010_9() {  # secrets in names are masked before anything is written; raw spans are not copied
  trace_repo "{'AC-10 x': [
    {'service': 'api', 'name': 'r', 'span_id': '1', 'parent_id': None, 'start': 1,
     'attributes': {'password': 'attr-secret-7'}},
    {'service': 'auth', 'name': 'GET /login?token=tok-secret-5&page=2', 'span_id': '2', 'parent_id': '1', 'start': 2},
    {'service': 'db', 'name': 'at 2026-12-27T10:00:00Z id 3f2b8c1e-8a4b-4c1d-9e2f-0a1b2c3d4e5f', 'span_id': '3', 'parent_id': '2', 'start': 3}]}"
  fx_run run main
  state_is AC-10 ok
  chk "token value is masked in the picture" arrows_have AC-10 "token=<가림>"
  chk "no token value in results" results_lack tok-secret-5
  chk "no attribute value in results" results_lack attr-secret-7
  chk "time and UUID are fixed" arrows_have AC-10 "at <시각> id <ID>"
  chk "no raw span text in stdout" bash -c '! grep -qF tok-secret-5 <<<"$1"' _ "$OUT$ERR"
}
tc_010_10() {  # cycles, missing parents, equal starts, base64 ids, JSONL OTLP, duplicates
  local b64_a b64_b
  b64_a="$(printf '\x00\x00\x00\x00\x00\x00\x00\xa1' | base64)"
  b64_b="$(printf '\x00\x00\x00\x00\x00\x00\x00\xb2' | base64)"
  trace_repo "{'AC-01 cycle': [
      {'service': 'a', 'name': 'x', 'span_id': '1', 'parent_id': '2', 'start': 1},
      {'service': 'b', 'name': 'y', 'span_id': '2', 'parent_id': '1', 'start': 2}],
    'AC-02 orphan': [{'service': 'a', 'name': 'x', 'span_id': '1', 'parent_id': 'gone', 'start': 1}],
    'AC-03 ties': [
      {'service': 'a', 'name': 'root', 'span_id': '1', 'parent_id': None, 'start': 1},
      {'service': 'c', 'name': 'second', 'span_id': '3', 'parent_id': '1', 'start': '5'},
      {'service': 'b', 'name': 'first', 'span_id': '2', 'parent_id': '1', 'start': 5}],
    'AC-04 b64': {'resourceSpans': [
      {'resource': {'attributes': [{'key': 'service.name', 'value': {'stringValue': 'api'}}]},
       'scopeSpans': [{'spans': [{'spanId': '$b64_a', 'name': 'root', 'startTimeUnixNano': 1}]}]},
      {'resource': {'attributes': [{'key': 'service.name', 'value': {'stringValue': 'pay'}}]},
       'scopeSpans': [{'spans': [{'spanId': '$b64_b', 'parentSpanId': '$b64_a', 'name': 'charge', 'startTimeUnixNano': '2'}]}]}]},
    'AC-05 jsonl': '{\"resourceSpans\": [{\"resource\": {\"attributes\": [{\"key\": \"service.name\", \"value\": {\"stringValue\": \"api\"}}]}, \"scopeSpans\": [{\"spans\": [{\"spanId\": \"00000000000000a1\", \"name\": \"root\", \"startTimeUnixNano\": \"1\"}]}]}]}\n{\"resourceSpans\": [{\"resource\": {\"attributes\": [{\"key\": \"service.name\", \"value\": {\"stringValue\": \"pay\"}}]}, \"scopeSpans\": [{\"spans\": [{\"spanId\": \"00000000000000b2\", \"parentSpanId\": \"00000000000000a1\", \"name\": \"charge\", \"startTimeUnixNano\": \"2\"}]}]}]}\n',
    'AC-06 dup': [
      {'service': 'a', 'name': 'x', 'span_id': '1', 'parent_id': None, 'start': 1},
      {'service': 'b', 'name': 'y', 'span_id': '1', 'parent_id': None, 'start': 2}]}"
  FX_LIMIT=40 fx_run run main
  is "exit 0" 0 "$RC"
  arrows_are AC-01 '[["b", "a", "x"], ["a", "b", "y"]]'
  arrows_are AC-02 '[]'
  state_is AC-02 ok
  arrows_are AC-03 '[["a", "c", "second"], ["a", "b", "first"]]'
  arrows_are AC-04 '[["api", "pay", "charge"]]'
  arrows_are AC-05 '[["api", "pay", "charge"]]'
  state_is AC-06 깨짐
}

fx_main "$@"
