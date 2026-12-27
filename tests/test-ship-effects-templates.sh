#!/usr/bin/env bash
# Backend evidence, task T4: the example effects recorders under
# plugins/sos/standards/common/testing-templates/effects/ (python, typescript,
# kotlin). Each has an effects.sh (bash -n, --list, a scenario name) and a
# harness that starts the database with Testcontainers (TypeScript and Kotlin
# Kafka too), builds outbound_http from the WireMock journal
# (GET /__admin/requests) and says to use test data only. The README of the
# folder writes down the recorder contract.
# No container runs here: the harnesses keep their output building in pure
# functions, which run on canned data and must give what sos_effects.py and
# sos_effects_trace.py accept.
# Usage: test-ship-effects-templates.sh [TC-prefix]   e.g. TC-011 runs every AC-11 case.
# A prefix that matches no case exits 1, so an empty run never reads as a pass.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
CUR=""
TPL="$PLUGIN/standards/common/testing-templates/effects"
PY_H="$TPL/python/effects_harness.py"
TS_H="$TPL/typescript/effects-harness.ts"
KT_H="$TPL/kotlin/EffectsHarness.kt"
# one root for every temp folder, removed on exit (tmp runs in $(…) subshells, which cannot add to a list)
TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/sos-tpl.XXXXXX")"
trap 'rm -rf "$TMP_ROOT"' EXIT
tmp() { mktemp -d "$TMP_ROOT/d.XXXXXX"; }
# no __pycache__ in the template folder (py_compile writes under the prefix)
export PYTHONDONTWRITEBYTECODE=1 PYTHONPYCACHEPREFIX="$TMP_ROOT/pycache"

chk() { local d=$1; shift; if "$@"; then ok "$CUR $d"; else bad "$CUR $d"; fi; }
has() { [ -f "$1" ] && grep -qF -- "$2" "$1"; }
has_i() { [ -f "$1" ] && grep -qiF -- "$2" "$1"; }

# canned WireMock journal (newest first, as /__admin/requests returns it) with
# a bearer header built at run time, so no secret-looking literal is committed
JOURNAL_PY='
import json, secrets
tok = ".".join("eyJ" + secrets.token_urlsafe(12) for _ in range(3))
SECRET = tok
journal = {"requests": [
  {"id": "2", "request": {"method": "GET", "url": "/accounts/7?expand=1",
     "headers": {"Authorization": "Bearer " + tok, "Accept": "application/json"},
     "body": "", "loggedDate": 2000},
   "responseDefinition": {"status": 200}, "wasMatched": True},
  {"id": "1", "request": {"method": "POST", "url": "/charges",
     "headers": {"Content-Type": "application/json", "Cookie": "sid=" + tok},
     "body": json.dumps({"amount": 1200, "card": "tok_test"}), "loggedDate": 1000},
   "responseDefinition": {"status": 201}, "wasMatched": True}]}
'

# --- TC-011-1 ----------------------------------------------------------------------------------
tc_011_1() {  # the template folder
  local f
  for f in python/effects.sh python/effects_harness.py typescript/effects.sh typescript/effects-harness.ts \
           kotlin/effects.sh kotlin/EffectsHarness.kt kotlin/effects.gradle.kts README.md; do
    chk "has $f" test -s "$TPL/$f"
  done
}

# --- TC-011-2 ----------------------------------------------------------------------------------
# pinned SH: every *_VERSION line of SH has a `# renovate:` line right above it, and there is one
pinned() {
  awk '/^[[:space:]]*#/ { prev = $0; next }
       /^[[:space:]]*[A-Z0-9_]+_VERSION=/ { n++; if (prev !~ /^[[:space:]]*# renovate: datasource=[a-z-]+ depName=[^ ]+/) bad++ }
       { prev = $0 }
       END { exit !(n >= 1 && bad == 0) }' "$1"
}
# covered PATH: a Renovate customManager file pattern matches PATH (relative to the repo root)
covered() {
  python3 - "$ROOT/renovate.json" "$1" <<'EOF'
import json, re, sys
cfg = json.load(open(sys.argv[1], encoding="utf-8"))
pats = [p for m in cfg.get("customManagers", []) for p in m.get("managerFilePatterns", [])]
sys.exit(0 if any(re.search(p.strip("/"), sys.argv[2]) for p in pats) else 1)
EOF
}
in_pins() { grep -qF "plugins/sos/standards/common/testing-templates/effects/$1/effects.sh" "$ROOT/tests/pins.bats"; }
# lists LANG: `bash effects.sh --list` in a copy of the folder prints two or more names, each with an AC ID
lists() {
  local d out
  d="$(tmp)"; cp -R "$TPL/$1/." "$d/"
  out="$(cd "$d" && bash effects.sh --list 2>/dev/null)" || return 1
  [ "$(printf '%s\n' "$out" | grep -c .)" -ge 2 ] || return 1
  ! printf '%s\n' "$out" | grep -vqE '\bAC-[0-9]+\b'
}
# refuses LANG ARGS...: effects.sh exits non-zero with nothing on stdout
refuses() {
  local d lang=$1 out rc; shift
  [ -f "$TPL/$lang/effects.sh" ] || return 1
  d="$(tmp)"; cp -R "$TPL/$lang/." "$d/"
  out="$(cd "$d" && env SOS_EFFECTS_SIDE=head bash effects.sh "$@" 2>/dev/null)"; rc=$?
  [ "$rc" -ne 0 ] && [ -z "$out" ]
}
tc_011_2() {  # the three effects.sh
  local l
  for l in python typescript kotlin; do
    chk "$l effects.sh passes bash -n" bash -n "$TPL/$l/effects.sh"
    chk "$l effects.sh handles --list" has "$TPL/$l/effects.sh" "--list"
    chk "$l versions sit in annotated *_VERSION lines" pinned "$TPL/$l/effects.sh"
    chk "$l effects.sh is in tests/pins.bats" in_pins "$l"
    chk "$l effects.sh is read by Renovate" covered "plugins/sos/standards/common/testing-templates/effects/$l/effects.sh"
  done
  chk "python --list runs without containers" lists python
  chk "typescript --list runs without containers" lists typescript
  chk "python refuses an unknown scenario" refuses python "AC-99 없는 시나리오"
  chk "typescript refuses an unknown scenario" refuses typescript "AC-99 없는 시나리오"
  chk "python refuses no argument" refuses python
  chk "kotlin passes --list to the harness" has "$KT_H" '"--list"'
}

# --- TC-011-3 ----------------------------------------------------------------------------------
# pyrun CODE: run CODE with the harness and sos scripts importable; JOURNAL_PY is defined first
pyrun() {
  python3 - "$TPL/python" "$PLUGIN/scripts" "$1" <<'EOF'
import sys
sys.path[:0] = [sys.argv[1], sys.argv[2]]
exec(sys.argv[3], {"__name__": "check"})
EOF
}
py_outbound() {
  pyrun "$JOURNAL_PY"'
import effects_harness as h
out = h.outbound_from_journal(journal)
assert isinstance(out, list) and len(out) == 2, out
assert [o["method"] for o in out] == ["POST", "GET"], out        # oldest first
assert out[0]["path"] == "/charges" and out[0]["status"] == 201, out
assert out[0]["body"] == {"amount": 1200, "card": "tok_test"}, out
assert out[1]["path"] == "/accounts/7" and out[1]["query"] == {"expand": ["1"]}, out
assert SECRET not in json.dumps(out), "a credential header reached the effects"
'
}
py_defensive() {
  pyrun '
import effects_harness as h
for bad in (None, "x", 3, [], {"requests": "x"}, {"requests": [1, "x", None, {}, {"request": "x"},
            {"request": {"method": 5, "url": None, "headers": [1], "body": {"x": 1}}}]}):
    out = h.outbound_from_journal(bad)
    assert isinstance(out, list), (bad, out)
'
}
py_shape() {
  pyrun "$JOURNAL_PY"'
import effects_harness as h
from sos_effects_diff import check_shape, prepare
eff = h.build_effects(
    {"status": 201, "headers": {"content-type": "application/json", "set-cookie": "x"}, "body": b"{\"id\": 1}"},
    {"orders": [{"id": 1, "status": "paid"}]},
    [{"topic": "order.created", "value": {"id": 1}}],
    h.outbound_from_journal(journal))
assert set(eff) == {"response", "db_rows", "events", "outbound_http"}, eff
assert check_shape(eff) is None, check_shape(eff)
assert eff["response"]["status"] == 201 and eff["response"]["body"] == {"id": 1}, eff
assert "set-cookie" not in json.dumps(eff).lower(), eff
json.dumps(eff)
prepare(eff, frozenset(), frozenset())
'
}
py_rows() {
  pyrun '
import datetime, decimal, uuid
import effects_harness as h
v = h.jsonable({"at": datetime.datetime(2026, 1, 2, 3, 4, 5), "n": decimal.Decimal("1.50"),
                "u": uuid.UUID(int=1), "b": b"\x00\x01", "d": datetime.date(2026, 1, 2)})
import json; json.dumps(v)
assert v["n"] == "1.50" and v["u"] == "00000000-0000-0000-0000-000000000001", v
for bad in ("orders; drop table x", "a b", "", "1x"):
    try:
        h.table_sql(bad)
    except ValueError:
        continue
    raise AssertionError("table name not refused: " + bad)
assert "\"orders\"" in h.table_sql("orders")
'
}
py_spans() {
  local d; d="$(tmp)"
  pyrun '
from pathlib import Path
import effects_harness as h
from sos_effects_trace import trace_of
p = Path("'"$d"'") / "spans.json"
rows = h.span_rows([
    {"service": "api", "name": "POST /orders", "span_id": "a1", "parent_id": None, "start": 1, "peer": None},
    {"service": "api", "name": "POST /charges", "span_id": "a2", "parent_id": "a1", "start": 2, "peer": "payments"},
])
h.write_spans(str(p), rows)
t = trace_of(p)
assert t["state"] == "ok", t
assert "api->>payments" in t["mermaid"].replace(" ", ""), t
h.write_spans("", rows)  # no SOS_EFFECTS_SPANS: nothing is written, nothing breaks
'
}
tc_011_3() {  # the Python harness
  chk "py_compile passes" python3 -m py_compile "$PY_H"
  chk "uses testcontainers" has "$PY_H" "testcontainers"
  chk "reads the WireMock journal" has "$PY_H" "__admin/requests"
  chk "says to use test data only" has "$PY_H" "시험용 데이터만"
  chk "uses FastAPI" has "$PY_H" "fastapi"
  chk "uses Postgres" has_i "$PY_H" "PostgresContainer"
  chk "outbound_http from the journal, oldest first, no credentials" py_outbound
  chk "a broken journal never raises" py_defensive
  chk "effects JSON has the shape sos_effects.py checks" py_shape
  chk "rows become JSON and table names are checked" py_rows
  chk "spans go to SOS_EFFECTS_SPANS in a form sos_effects_trace reads" py_spans
}

# --- TC-011-4 ----------------------------------------------------------------------------------
ts_shape() {
  local d; d="$(tmp)"
  pyrun "$JOURNAL_PY"'
json.dump(journal, open("'"$d"'/journal.json", "w")); open("'"$d"'/secret", "w").write(SECRET)
' || return 1
  (cd "$d" && node --input-type=module -e '
import { readFileSync, writeFileSync } from "node:fs";
const h = await import(process.argv[1]);
const journal = JSON.parse(readFileSync("journal.json", "utf8"));
const out = h.outboundFromJournal(journal);
for (const bad of [null, "x", 3, [], { requests: "x" }, { requests: [1, "x", null, {}, { request: "x" }] }]) {
  if (!Array.isArray(h.outboundFromJournal(bad))) throw new Error("broken journal");
}
const eff = h.buildEffects({ status: 201, body: "{\"id\": 1}" }, { orders: [{ id: 1 }] },
  [{ topic: "order.created", value: { id: 1 } }], out);
writeFileSync("eff.json", JSON.stringify(eff));
' "$TS_H") || return 1
  pyrun '
import json
from sos_effects_diff import check_shape
eff = json.load(open("'"$d"'/eff.json"))
assert check_shape(eff) is None, eff
out = eff["outbound_http"]
assert [o["method"] for o in out] == ["POST", "GET"], out
assert out[0]["body"] == {"amount": 1200, "card": "tok_test"}, out
assert open("'"$d"'/secret").read() not in json.dumps(eff), "credential leaked"
'
}
tc_011_4() {  # the TypeScript and Kotlin harnesses
  local h
  for h in "$TS_H" "$KT_H"; do
    chk "$(basename "$h") uses testcontainers" has_i "$h" "testcontainers"
    chk "$(basename "$h") reads the WireMock journal" has "$h" "__admin/requests"
    chk "$(basename "$h") says to use test data only" has "$h" "시험용 데이터만"
    chk "$(basename "$h") starts Kafka" has "$h" "KafkaContainer"
    chk "$(basename "$h") starts Postgres" has_i "$h" "PostgreSqlContainer"
    chk "$(basename "$h") writes spans to SOS_EFFECTS_SPANS" has "$h" "SOS_EFFECTS_SPANS"
  done
  chk "TypeScript output functions give the effects shape" ts_shape
}

# --- TC-011-5 ----------------------------------------------------------------------------------
tc_011_5() {  # README.md: the recorder contract
  local r="$TPL/README.md" w
  for w in "--list" SOS_EFFECTS_SIDE SOS_EFFECTS_SPANS SOS_EFFECTS_REPO response db_rows events outbound_http \
           "## 입력" "## 출력" "## 환경 변수" "## 종료 코드" "시험용 데이터만" "__admin/requests"; do
    chk "README has $w" has "$r" "$w"
  done
  chk "README gives the exit codes" grep -qE '^\| *`?0`? *\|' "$r"
}

main() {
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

main "$@"
