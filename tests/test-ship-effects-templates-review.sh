#!/usr/bin/env bash
# Backend evidence T4, review round 1: regressions found by the review of the
# example effects recorders (plugins/sos/standards/common/testing-templates/effects/).
# No container runs: the harnesses' pure functions run on canned data, against
# tiny local fakes (an HTTP server that answers 400, a pipe read slowly), or the
# Kotlin source is checked for the guard (no Kotlin compiler in the test run).
# Usage: test-ship-effects-templates-review.sh [r1_N]
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
export PYTHONDONTWRITEBYTECODE=1
CUR=""
TPL="$PLUGIN/standards/common/testing-templates/effects"
PY_DIR="$TPL/python"
TS_H="$TPL/typescript/effects-harness.ts"
KT_H="$TPL/kotlin/EffectsHarness.kt"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/sos-tplr.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

chk() { local d=$1; shift; if "$@"; then ok "$CUR $d"; else bad "$CUR $d"; fi; }
pyrun() {
  python3 - "$PY_DIR" "$1" <<'EOF'
import sys
sys.path.insert(0, sys.argv[1])
exec(sys.argv[2], {"__name__": "check"})
EOF
}
# tsrun CODE: run CODE as an ES module with `h` = the TypeScript harness
tsrun() {
  (cd "$WORK" && node --input-type=module -e "const h = await import(process.argv[1]);
$1" "$TS_H")
}
kt_has() { [ -f "$KT_H" ] && grep -qE -- "$1" "$KT_H"; }
kt_lacks() { [ -f "$KT_H" ] && ! grep -qE -- "$1" "$KT_H"; }

# --- r1_1: a large effects JSON reaches a slow reader whole ----------------------------------
ts_big_write() {
  tsrun '
const big = { response: { status: 200, body: "x".repeat(4 * 1024 * 1024) }, db_rows: {}, events: [], outbound_http: [] };
const name = Object.keys(h.SCENARIOS)[0];
process.exitCode = await h.main([name], async () => big);
process.exit(process.exitCode);' 2>/dev/null | python3 -c '
import json, sys, time
time.sleep(1)
d = json.loads(sys.stdin.read())
sys.exit(0 if len(d["response"]["body"]) == 4 * 1024 * 1024 else 1)'
}
# process.exit( only as an unref'd fallback timer, which never cuts a pending write short
ts_no_hard_exit() { [ -f "$TS_H" ] && ! grep -E 'process\.exit\(' "$TS_H" | grep -qv 'unref()' && grep -qF 'process.exitCode' "$TS_H"; }
r1_1() {
  chk "4 MiB effects JSON arrives whole at a slow pipe reader" ts_big_write
  chk "the entry point sets process.exitCode; process.exit() only as an unref fallback" ts_no_hard_exit
}

# --- r1_2: Kotlin app port ------------------------------------------------------------------
r1_2() {
  chk "no fixed app port 18080" kt_lacks '18080'
  chk "the app port is a free ephemeral one (ServerSocket(0))" kt_has 'ServerSocket\(0\)'
  chk "a failed app start fails the scenario" kt_has 'the app did not start'
}

# --- r1_3: Kotlin consumer without assignment ----------------------------------------------
r1_3() {
  chk "no partition assignment fails the scenario" kt_has 'no partition assignment'
}

# --- r1_4: admin calls answered with a non-2xx status fail the scenario ---------------------
py_admin_400() {
  pyrun '
import http.server, threading
import effects_harness as h
class H(http.server.BaseHTTPRequestHandler):
    def _no(self):
        self.send_response(400); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"no")
    do_POST = do_GET = _no
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}"
for f, args in ((h.admin_post, (url + "/__admin/mappings", {})), (h.admin_get, (url + "/__admin/requests",))):
    try:
        f(*args)
    except Exception as e:
        assert "400" in str(e), e
        continue
    raise AssertionError(f.__name__ + " accepted 400")
srv.shutdown()
'
}
ts_admin_400() {
  tsrun '
import("node:http").then(async ({ createServer }) => {
  const srv = createServer((req, res) => { req.resume(); req.on("end", () => res.writeHead(400).end("no")); });
  await new Promise((r) => srv.listen(0, "127.0.0.1", r));
  const url = `http://127.0.0.1:${srv.address().port}`;
  for (const call of [() => h.adminPost(`${url}/__admin/mappings`, {}), () => h.adminGet(`${url}/__admin/requests`)]) {
    let failed = false;
    try { await call(); } catch (e) { failed = String(e).includes("400"); }
    if (!failed) { srv.close(); process.exitCode = 1; return; }
  }
  srv.close();
});' 2>/dev/null
}
r1_4() {
  chk "python: 400 from WireMock admin raises" py_admin_400
  chk "typescript: 400 from WireMock admin rejects" ts_admin_400
  chk "kotlin: admin calls check for 2xx" kt_has 'adminPost|adminGet'
  chk "kotlin: stubs go through the checked call" kt_has 'adminPost\("\$mock/__admin/mappings"'
}

# --- r1_5 / r1_6: odd and broken journal URLs ----------------------------------------------
JOURNAL='{"requests": [
  {"request": {"method": "GET", "url": "http://[", "loggedDate": 3}},
  {"request": {"method": "GET", "url": "/charges?constructor=1&__proto__=2&toString=3", "loggedDate": 2}},
  {"request": {"method": "POST", "url": "/ok", "loggedDate": 1}}]}'
py_journal() {
  pyrun '
import json, os
import effects_harness as h
out = h.outbound_from_journal(json.loads(os.environ["J"]))
assert [o["path"] for o in out][1:] == ["/charges", "http://["], out
assert out[1]["query"] == {"constructor": ["1"], "__proto__": ["2"], "toString": ["3"]}, out
assert out[0]["path"] == "/ok", out
'
}
ts_journal() {
  tsrun '
const out = h.outboundFromJournal(JSON.parse(process.env.J));
const q = JSON.parse(JSON.stringify(out[1]?.query ?? null));
const ok = out.length === 3 && out[0].path === "/ok" && out[1].path === "/charges" && out[2].path === "http://["
  && JSON.stringify(q) === '"'"'{"constructor":["1"],"__proto__":["2"],"toString":["3"]}'"'"';
process.exitCode = ok ? 0 : 1;
if (!ok) console.error(JSON.stringify(out));' 2>/dev/null
}
ts_journal_env() { J="$JOURNAL" ts_journal; }
py_journal_env() { J="$JOURNAL" py_journal; }
r1_5() {
  chk "python: query keys like constructor and __proto__ are kept" py_journal_env
  chk "typescript: query keys like constructor and __proto__ are kept" ts_journal_env
}
r1_6() {
  chk "python: a broken URL keeps its raw path and the other calls" py_journal_env
  chk "typescript: a broken URL keeps its raw path and the other calls" ts_journal_env
  chk "kotlin: a broken URL keeps its raw path" kt_has 'rawUrl'
}

# --- r1_7: the Kafka settle waits a quiet period after the last message ---------------------
ts_quiet() {
  tsrun '
let last = 0;
const t0 = Date.now();
setTimeout(() => (last = Date.now()), 150);
setTimeout(() => (last = Date.now()), 350);
await h.waitQuiet(() => last, 200, 3000);
const took = Date.now() - t0;
process.exitCode = took >= 540 && took < 2000 ? 0 : 1;
if (process.exitCode) console.error("took", took);' 2>/dev/null
}
ts_cap() {
  tsrun '
const t0 = Date.now();
const timer = setInterval(() => {}, 1000);
await h.waitQuiet(() => Date.now(), 200, 600);
clearInterval(timer);
const took = Date.now() - t0;
process.exitCode = took >= 550 && took < 1500 ? 0 : 1;' 2>/dev/null
}
r1_7() {
  chk "waits 1 quiet period after the last message, not after subscribe" ts_quiet
  chk "stops at the overall cap when messages keep coming" ts_cap
}

# --- r1_8: the templates test leaves no temp folder and no __pycache__ ----------------------
no_leftovers() {
  local t="$WORK/tmp" n
  mkdir -p "$t"
  rm -rf "$PY_DIR/__pycache__"
  TMPDIR="$t" bash "$ROOT/tests/test-ship-effects-templates.sh" TC-011-2 >/dev/null 2>&1
  TMPDIR="$t" bash "$ROOT/tests/test-ship-effects-templates.sh" TC-011-3 >/dev/null 2>&1
  n="$(find "$t" -mindepth 1 -maxdepth 1 | wc -l)"
  [ "$n" -eq 0 ] && [ ! -e "$PY_DIR/__pycache__" ]
}
r1_8() {
  chk "no temp folder and no __pycache__ after a run" no_leftovers
}

main() {
  local fn n=0
  for fn in r1_1 r1_2 r1_3 r1_4 r1_5 r1_6 r1_7 r1_8; do
    case "$fn" in "${1:-}"*) ;; *) continue ;; esac
    n=$((n + 1)); CUR="$fn"; echo "$CUR"; "$fn"
  done
  [ "$n" -gt 0 ] || { echo "  FAIL no case matches '${1:-}'"; echo "PASS=$PASS FAIL=1"; exit 1; }
  summary
}

main "$@"
