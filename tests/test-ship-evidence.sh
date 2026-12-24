#!/usr/bin/env bash
# Ship evidence step, task T1: sos_evidence.py run sorts the changed files,
# checks the tools, runs the AC scenarios through Playwright (faked here) and
# records the result bound to HEAD; plus the evidence-only Playwright template.
# Usage: test-ship-evidence.sh [TC-prefix]   e.g. TC-003 runs only the AC-03 cases,
# R101 only the PR #101 review regressions.
# A prefix that matches no case exits 1, so an empty run never reads as a pass.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
# shellcheck source=SCRIPTDIR/_evidence_lib.sh
. "$(dirname "$0")/_evidence_lib.sh"
TEMPLATES="$PLUGIN/standards/common/testing-templates"
# sha256 of testing-templates/playwright.config.ts before this feature (AC-13: it must not change)
PW_CONFIG_SHA=26912ccf08547ce11fc1748f6734f18bbc91fc8435733d59454e8cfc6987574e
TAB="$(printf '\t')"
CUR=""

chk() {  # chk <description> <command...>: ok when the command succeeds
  local d=$1; shift
  if "$@"; then ok "$CUR $d"; else bad "$CUR $d"; fi
}
is() {  # is <description> <expected> <actual>
  if [ "$2" = "$3" ]; then ok "$CUR $1"; else bad "$CUR $1 (expected [$2], got [$3])"; fi
}
last_starts() { case "$LAST" in "$1"*) return 0 ;; *) return 1 ;; esac; }
last_has() { printf '%s' "$LAST" | grep -qF -- "$1"; }
out_has() { printf '%s\n%s\n' "$OUT" "$ERR" | grep -qF -- "$1"; }
npx_empty() { [ ! -s "$FK/npx.log" ]; }
no_test_run() { [ -z "$(pw_test_runs)" ]; }
status_is() { [ "$(rq 'r["status"]')" = "$1" ]; }
status_not() { local s; s="$(rq 'r["status"]')" && [ -n "$s" ] && [ "$s" != "$1" ]; }
ac_ids() { rq '",".join(a["id"] for a in r.get("acs") or [])'; }
details_has() { rq '"\n".join(str(d) for d in r.get("details") or [])' | grep -qF -- "$1"; }
all_no_install() { ! grep -v -- "--no-install" "$FK/npx.log" | grep -q .; }
no_pw_import() { ! grep -qE "^[[:space:]]*import[[:space:]].*@playwright/test|require\\([[:space:]]*.@playwright/test" "$1"; }
not_na_line() { [ -n "$LAST" ] && ! last_starts "EVIDENCE N/A"; }
two_pass() { ev_init "AC-01 로그인 버튼이 보인다${TAB}passed" "AC-02 메뉴가 열린다${TAB}passed"; }
touch_tsx() { printf 'export const Login = () => <button>sign in</button>;\n' > "$R/src/Login.tsx"; }
swiftui() {
  mkdir -p "$R/App"
  printf 'import SwiftUI\n\nstruct ContentView: View {\n  var body: some View { Text("hi") }\n}\n' > "$R/App/ContentView.swift"
}
expect_native_skip() {
  is "exit 0" 0 "$RC"
  chk "last line says 지원 안 함: 네이티브 화면" last_starts "EVIDENCE SKIP"
  chk "last line names the native screen" last_has "지원 안 함: 네이티브 화면"
  chk "details say 지원 안 함: 네이티브 화면" details_has "지원 안 함: 네이티브 화면"
  chk "status SKIP" status_is SKIP
}
# files_ok: every recorded file exists under results/<HEAD>/ with its sha256
files_ok() {
  python3 - "$(ev_result_path)" <<'EOF'
import hashlib, json, os, sys
p = sys.argv[1]
r = json.load(open(p, encoding="utf-8"))
base = os.path.dirname(p)
files = [f for a in r["acs"] for f in a["files"]]
assert files, "no files"
for f in files:
    q = os.path.join(base, f["path"])
    assert os.path.isfile(q), q
    if f.get("sha256"):
        assert hashlib.sha256(open(q, "rb").read()).hexdigest() == f["sha256"], q
EOF
}
skip_reason() {  # skip_reason <text>: exit 0, SKIP with that reason in the last line, no test run
  is "exit 0" 0 "$RC"
  chk "last line EVIDENCE SKIP" last_starts "EVIDENCE SKIP"
  chk "last line says $1" last_has "$1"
  chk "status SKIP" status_is SKIP
  chk "details say $1" details_has "$1"
}

tc_001_1() {  # backend and docs only
  two_pass
  printf 'def api():\n    return 2\n' > "$R/src/api.py"; printf '# app v2\n' > "$R/README.md"; ev_commit
  ev_run run main
  is "exit 0" 0 "$RC"
  chk "last line EVIDENCE N/A" last_starts "EVIDENCE N/A"
  chk "status N/A" status_is "N/A"
  chk "npx never called" npx_empty
}
tc_001_2() {  # test files only
  two_pass
  printf 'test("x", () => {});\n' > "$R/src/Button.test.tsx"
  printf 'test("login", async () => {});\n' > "$R/e2e/login.spec.ts"; ev_commit
  ev_run run main
  is "exit 0" 0 "$RC"
  chk "last line EVIDENCE N/A" last_starts "EVIDENCE N/A"
  chk "status N/A" status_is "N/A"
  chk "npx never called" npx_empty
}
tc_001_3() {  # one css line is a screen change
  two_pass
  printf '.app { color: red; }\n' > "$R/src/app.css"; ev_commit
  ev_run run main
  chk "result recorded and not N/A" status_not "N/A"
  chk "last line is not N/A" not_na_line
}
tc_001_4() {  # deleting a screen file is a screen change
  two_pass
  git -C "$R" rm -q src/Old.vue; ev_commit
  ev_run run main
  chk "result recorded and not N/A" status_not "N/A"
  chk "last line is not N/A" not_na_line
}
tc_002_1() {
  two_pass; swiftui; ev_commit
  ev_run run main
  expect_native_skip
  chk "npx never called" npx_empty
}
tc_002_2() {
  two_pass; mkdir -p "$R/ui"
  printf 'package ui\n\nimport androidx.compose.runtime.Composable\n\n@Composable\nfun Home() {}\n' > "$R/ui/Home.kt"; ev_commit
  ev_run run main
  expect_native_skip
  chk "npx never called" npx_empty
}
tc_002_3() {
  two_pass; mkdir -p "$R/lib"
  printf "import 'package:flutter/material.dart';\n\nclass Home extends StatelessWidget {}\n" > "$R/lib/home.dart"; ev_commit
  ev_run run main
  expect_native_skip
  chk "npx never called" npx_empty
}
tc_002_4() {  # Swift and Kotlin that are not screens
  two_pass; mkdir -p "$R/Server" "$R/srv"
  printf 'import Foundation\n\nstruct Api {}\n' > "$R/Server/Api.swift"
  printf 'package srv\n\nfun handler() = 1\n' > "$R/srv/Handler.kt"; ev_commit
  ev_run run main
  is "exit 0" 0 "$RC"
  chk "last line EVIDENCE N/A" last_starts "EVIDENCE N/A"
  chk "status N/A" status_is "N/A"
}
tc_002_5() {  # browser and native together
  ev_init "AC-01 로그인 버튼이 보인다${TAB}passed"
  touch_tsx; swiftui; ev_commit
  ev_run run main
  is "exit 0" 0 "$RC"
  is "AC-01 recorded" "AC-01" "$(ac_ids)"
  is "AC-01 has a file" true "$(rq 'len(r["acs"][0]["files"]) >= 1')"
  chk "details say 지원 안 함: 네이티브 화면" details_has "지원 안 함: 네이티브 화면"
  chk "status SKIP" status_is SKIP
}
tc_003_1() {
  two_pass; touch_tsx; ev_commit
  ev_run run main
  is "exit 0" 0 "$RC"
  chk "last line EVIDENCE PASS" last_starts "EVIDENCE PASS"
  chk "status PASS" status_is PASS
  is "acs" "AC-01,AC-02" "$(ac_ids)"
  is "head is HEAD" "$(git -C "$R" rev-parse HEAD)" "$(rq 'r["head"]')"
  is "every AC has a result" "passed,passed" "$(rq '",".join(str(a.get("result")) for a in r["acs"])')"
  is "every AC has a screenshot" true "$(rq 'all(any(f["kind"] == "screenshot" for f in a["files"]) for a in r["acs"])')"
  chk "files exist with their sha256" files_ok
}
tc_003_2() {  # config outside the tree, --no-install, tree left clean
  two_pass; touch_tsx; ev_commit
  ev_run run main
  local runs; runs="$(pw_test_runs)"
  chk "playwright test ran" test -n "$runs"
  chk "every npx call has --no-install" all_no_install
  chk "config is outside the work tree" python3 - "$R" "$runs" <<'EOF'
import os, shlex, sys
root, runs = os.path.realpath(sys.argv[1]), sys.argv[2].splitlines()
assert runs, "no playwright test run"
for line in runs:
    a = shlex.split(line)
    cfg = [a[i + 1] for i, x in enumerate(a) if x in ("--config", "-c") and i + 1 < len(a)]
    cfg += [x.split("=", 1)[1] for x in a if x.startswith("--config=")]
    assert cfg, line
    for c in cfg:
        p = os.path.realpath(c)
        assert os.path.isabs(c) and not (p + "/").startswith(root + "/"), c
EOF
  is "git status after run" "" "$(git -C "$R" status --porcelain)"
}
tc_003_3() {
  ev_init "AC-01 로그인 버튼이 보인다${TAB}passed" "AC-02 메뉴가 열린다 @video${TAB}passed"
  touch_tsx; ev_commit
  ev_run run main
  is "exit 0" 0 "$RC"
  is "AC-02 has a video" true "$(rq 'any(f["kind"] == "video" for a in r["acs"] if a["id"] == "AC-02" for f in a["files"])')"
  is "AC-01 has no video" false "$(rq 'any(f["kind"] == "video" for a in r["acs"] if a["id"] == "AC-01" for f in a["files"])')"
}
tc_003_4() {  # AC-10 is not AC-1
  ev_init "AC-10 설정 화면이 열린다${TAB}passed"
  touch_tsx; ev_commit
  ev_run run main
  is "exit 0" 0 "$RC"
  is "acs" "AC-10" "$(ac_ids)"
}
tc_003_5() {  # one title, two ACs
  ev_init "AC-01 AC-02 로그인 뒤 메뉴가 보인다${TAB}passed"
  touch_tsx; ev_commit
  ev_run run main
  is "exit 0" 0 "$RC"
  is "acs" "AC-01,AC-02" "$(ac_ids)"
  is "the same file under both" true "$(rq '(lambda s: bool(s[0] & s[1]))([{f["sha256"] for f in a["files"]} for a in r["acs"]])')"
}
tc_003_6() {  # uncommitted change: no evidence
  two_pass; touch_tsx; ev_commit
  printf 'def api():\n    return 3\n' > "$R/src/api.py"
  ev_run run main
  is "exit 2" 2 "$RC"
  chk "last line EVIDENCE ERROR" last_starts "EVIDENCE ERROR"
  chk "no playwright test ran" no_test_run
}
tc_004_1() {
  ev_init "AC-01 로그인 버튼이 보인다${TAB}passed" "AC-02 메뉴가 열린다${TAB}failed"
  touch_tsx; ev_commit
  ev_run run main
  is "exit 1" 1 "$RC"
  chk "last line EVIDENCE FAIL" last_starts "EVIDENCE FAIL"
  chk "output sends back to sos:done" out_has "sos:done"
  chk "status FAIL" status_is FAIL
}
tc_004_2() {  # the app does not start: no report
  two_pass; touch_tsx; ev_commit
  echo webserver > "$FK/mode"
  ev_run run main
  is "exit 1" 1 "$RC"
  chk "last line EVIDENCE FAIL" last_starts "EVIDENCE FAIL"
  chk "output shows the error's last line" out_has "config.webServer was not able to start"
  chk "status FAIL" status_is FAIL
}
tc_004_3() {  # time limit
  two_pass; touch_tsx; ev_commit
  echo sleep > "$FK/mode"
  local start=$SECONDS p alive=""
  export SOS_EVIDENCE_TIMEOUT=1
  EV_LIMIT=15 ev_run run main
  unset SOS_EVIDENCE_TIMEOUT
  chk "ends within 5 seconds" test $((SECONDS - start)) -le 5
  is "exit 1" 1 "$RC"
  chk "last line EVIDENCE FAIL" last_starts "EVIDENCE FAIL"
  chk "status FAIL" status_is FAIL
  sleep 1
  if [ -f "$FK/sleep.pids" ]; then
    while read -r p; do kill -0 "$p" 2>/dev/null && alive="$alive $p"; done < "$FK/sleep.pids"
  fi
  chk "the fake was started" test -f "$FK/sleep.pids"
  is "no child process left" "" "$alive"
}
tc_005_1() {
  two_pass; touch_tsx; ev_commit
  echo 2.45.0 > "$FK/gh-version"
  ev_run run main
  skip_reason "건너뜀: gh 2.45.0"
  chk "no playwright test ran" no_test_run
}
tc_005_2() {
  two_pass; touch_tsx; ev_commit
  echo 2.98.9 > "$FK/gh-version"
  ev_run run main
  skip_reason "건너뜀: gh 2.98.9"
  chk "no playwright test ran" no_test_run
}
tc_005_3() {
  two_pass; touch_tsx; ev_commit
  echo 2.99.0 > "$FK/gh-version"
  ev_run run main
  is "exit 0" 0 "$RC"
  chk "last line EVIDENCE PASS" last_starts "EVIDENCE PASS"
  chk "status PASS" status_is PASS
}
tc_005_4() {
  two_pass; touch_tsx; ev_commit
  rm -f "$FK/bin/gh"
  ev_run run main
  skip_reason "건너뜀: gh 없음"
  chk "no playwright test ran" no_test_run
}
tc_005_5() {
  two_pass; touch_tsx; ev_commit
  echo fail > "$FK/pw-version"
  ev_run run main
  skip_reason "건너뜀: playwright 없음"
  chk "no playwright test ran" no_test_run
}
tc_005_6() {
  ev_init "로그인 버튼이 보인다${TAB}passed" "메뉴가 열린다${TAB}passed"
  touch_tsx; ev_commit
  ev_run run main
  skip_reason "건너뜀: AC 시나리오 없음"
}
tc_005_7() {
  two_pass; touch_tsx; ev_commit
  echo nobrowser > "$FK/mode"
  ev_run run main
  skip_reason "건너뜀: 브라우저 없음"
}
# stealth_state <T1 status> <T2 status> <current>: a running stealth state for feat/x
stealth_state() {
  local gd d
  gd="$(git -C "$R" rev-parse --path-format=absolute --git-common-dir)"
  d="$gd/sos/stealth/feat%2Fx"; mkdir -p "$d"
  cat > "$d/state.json" <<EOF
{"version": 1, "status": "running", "paused": false, "pause_reason": "", "session_id": "",
 "feature_dir": "docs/features/x", "branch": "feat/x",
 "tasks": [
  {"id": "T1", "title": "one", "acs": ["AC-01"], "status": "$1", "stage": "", "retried": false, "pr": null, "note": ""},
  {"id": "T2", "title": "two", "acs": ["AC-02"], "status": "$2", "stage": "", "retried": false, "pr": null, "note": ""}],
 "current": "$3", "stops": 0, "max_stops": 3, "fingerprint": "", "same_count": 0,
 "started_at": "2026-12-24T00:00:00+0000"}
EOF
}
runs_select() {  # runs_select <in> <out>: the test run names <in> and never <out>
  local runs; runs="$(pw_test_runs)"
  [ -n "$runs" ] && printf '%s\n' "$runs" | grep -qF -- "$1" && ! printf '%s\n' "$runs" | grep -qF -- "$2"
}
tc_006_1() {
  two_pass; touch_tsx; ev_commit; stealth_state active pending T1
  ev_run run main
  is "exit 0" 0 "$RC"
  chk "playwright selects AC-01 only" runs_select AC-01 AC-02
  is "acs" "AC-01" "$(ac_ids)"
  is "scope" '["AC-01"]' "$(rq 'r.get("scope", "missing")')"
}
tc_006_2() {
  two_pass; touch_tsx; ev_commit; stealth_state merged active T2
  ev_run run main
  is "exit 0" 0 "$RC"
  is "acs" "AC-01,AC-02" "$(ac_ids)"
  is "scope" '["AC-01", "AC-02"]' "$(rq 'sorted(r.get("scope") or [])')"
}
tc_006_3() {
  two_pass; touch_tsx; ev_commit; stealth_state draft active T2
  ev_run run main
  is "exit 0" 0 "$RC"
  chk "playwright selects AC-02 only" runs_select AC-02 AC-01
  is "acs" "AC-02" "$(ac_ids)"
  is "scope" '["AC-02"]' "$(rq 'r.get("scope", "missing")')"
}
tc_006_4() {
  two_pass; touch_tsx; ev_commit
  ev_run run main
  is "exit 0" 0 "$RC"
  is "acs" "AC-01,AC-02" "$(ac_ids)"
  is "scope is null" "null" "$(rq '"null" if "scope" in r and r["scope"] is None else "not null"')"
}
tc_013_1() {
  local t="$TEMPLATES/playwright.evidence.config.ts"
  chk "template exists" test -f "$t"
  [ -f "$t" ] || return 0
  chk "screenshot mode on" grep -qE 'mode:[[:space:]]*"on"' "$t"
  chk "video split by @video" grep -qF '@video' "$t"
  chk "video on for @video" grep -qE 'video:[[:space:]]*"on"' "$t"
  chk "comment: 시험용 계정" grep -qE '^[[:space:]]*(//|/?\*).*시험용 계정' "$t"
  chk "comment: 고정 데이터" grep -qE '^[[:space:]]*(//|/?\*).*고정 데이터' "$t"
  chk "does not import @playwright/test" no_pw_import "$t"
}
tc_013_2() {
  local got
  got="$(python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$TEMPLATES/playwright.config.ts")"
  is "playwright.config.ts unchanged" "$PW_CONFIG_SHA" "$got"
}

# --- PR #101 review fixes: r101_<n> is the regression test of [필수] n ---
# The fake Playwright is tests/fixtures/evidence/fake_pw.py (switches in its header).
# result_at <head> <base> EXPR: rq over the result of an explicit head and base
result_at() {
  local gd; gd="$(git -C "$R" rev-parse --path-format=absolute --git-common-dir)"
  python3 - "$gd/sos/results/$1/evidence@$2.json" "$3" <<'EOF'
import json, sys
try:
    r = json.load(open(sys.argv[1], encoding="utf-8"))
except (OSError, ValueError):
    sys.exit(3)
v = eval(sys.argv[2], {"r": r})
print(json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v)
EOF
}
not_pass() {  # not_pass: the run did not end in PASS, on stdout or in the result
  chk "last line is not PASS" test -n "$LAST" -a "${LAST#EVIDENCE PASS}" = "$LAST"
  chk "result is not PASS" status_not PASS
}
pids_gone() {  # pids_gone: every pid the fake wrote to sleep.pids is gone
  local p alive=""
  [ -f "$FK/sleep.pids" ] || return 1
  while read -r p; do kill -0 "$p" 2>/dev/null && alive="$alive $p"; done < "$FK/sleep.pids"
  [ -z "$alive" ]
}
paths_of() {  # paths_of <head> <base>: the recorded file paths, one per line
  result_at "$1" "$2" '"\n".join(f["path"] for a in r["acs"] for f in a["files"])'
}
r101_01_unicode_path() {  # a screen file with a Korean name, git quoting paths
  two_pass; git -C "$R" config core.quotePath true
  printf 'export const Page = () => <p>로그인</p>;\n' > "$R/src/로그인.tsx"; ev_commit
  ev_run run main
  chk "result recorded and not N/A" status_not "N/A"
  chk "last line is not N/A" not_na_line
}
r101_02_e2e_dir_src() {  # --e2e-dir pointing at src/ does not hide src/Login.tsx
  two_pass; touch_tsx; ev_commit
  ev_run run main --e2e-dir src
  chk "result recorded and not N/A" status_not "N/A"
  chk "last line is not N/A" not_na_line
  printf '{"e2eDir": "src"}\n' > "$R/.sos-evidence.json"; ev_commit settings
  ev_run run main
  chk "e2eDir src in settings: not N/A" status_not "N/A"
}
r101_03_native_removed() {  # a SwiftUI screen rewritten as plain Foundation code
  two_pass; swiftui; ev_commit screen
  git -C "$R" branch screen-base
  printf 'import Foundation\n\nstruct ContentView {}\n' > "$R/App/ContentView.swift"; ev_commit
  ev_run run screen-base
  is "exit 0" 0 "$RC"
  chk "last line names the native screen" last_has "지원 안 함: 네이티브 화면"
  is "status SKIP" SKIP "$(result_at "$(git -C "$R" rev-parse HEAD)" "$(git -C "$R" rev-parse screen-base)" 'r["status"]')"
}
r101_04_only_dropped() {  # test.only drops AC-02 from the run
  two_pass; touch_tsx; ev_commit
  echo only > "$FK/mode"
  ev_run run main
  not_pass
  chk "the run is told to forbid test.only" grep -qF -- '--forbid-only' "$FK/npx.log"
  is "exit 1" 1 "$RC"
}
r101_04_empty_report() {  # an empty report with exit 0
  two_pass; touch_tsx; ev_commit
  echo empty > "$FK/mode"
  ev_run run main
  not_pass
  is "exit 1" 1 "$RC"
  chk "output names the missing scenarios" out_has "실행 결과에 없어"
}
r101_05_skipped_twin() {  # AC-01 passes once and is skipped once
  ev_init "AC-01 로그인 버튼이 보인다${TAB}passed" "AC-01 로그인 버튼이 다시 보인다${TAB}skipped"
  touch_tsx; ev_commit
  ev_run run main
  not_pass
  chk "details say 실행 안 됨" details_has "실행 안 됨"
}
r101_05_video_missing() {  # @video scenario without a recording
  ev_init "AC-01 로그인 버튼이 보인다${TAB}passed" "AC-02 메뉴가 열린다 @video${TAB}passed"
  touch_tsx; ev_commit
  echo novideo > "$FK/mode"
  ev_run run main
  not_pass
  chk "details say 영상 없음" details_has "영상 없음"
}
r101_06_foreign_file() {  # an attachment outside this run's output folder
  two_pass; touch_tsx; ev_commit
  echo foreign > "$FK/mode"
  ev_run run main
  not_pass
  is "no file kept" 0 "$(rq 'sum(len(a["files"]) for a in r["acs"])')"
}
r101_06_empty_file() {  # an empty screenshot file
  two_pass; touch_tsx; ev_commit
  echo emptyshot > "$FK/mode"
  ev_run run main
  not_pass
  is "no file kept" 0 "$(rq 'sum(len(a["files"]) for a in r["acs"])')"
}
r101_07_tree_changed() {  # the run changes a tracked file
  two_pass; touch_tsx; ev_commit
  echo mutate > "$FK/mode"
  ev_run run main
  is "exit 2" 2 "$RC"
  chk "last line EVIDENCE ERROR" last_starts "EVIDENCE ERROR"
  chk "status ERROR" status_is ERROR
}
r101_07_head_moved() {  # HEAD moves while the run is going
  two_pass; touch_tsx; ev_commit
  local h0 rc; h0="$(git -C "$R" rev-parse HEAD)"
  echo commit > "$FK/mode"
  ev_run run main
  is "exit 2" 2 "$RC"
  chk "last line EVIDENCE ERROR" last_starts "EVIDENCE ERROR"
  is "result of the starting HEAD is ERROR" ERROR "$(result_at "$h0" "$BASE" 'r["status"]')"
  result_at "$(git -C "$R" rev-parse HEAD)" "$BASE" 'r["status"]' >/dev/null; rc=$?
  is "no result for the new HEAD" 3 "$rc"
}
r101_08_no_server_reuse() {  # the evidence config never reuses a running server
  local t="$TEMPLATES/playwright.evidence.config.ts" d got
  d="$(mktemp -d "${TMPDIR:-/tmp}/sos-evcfg.XXXXXX")"; EV_TMPS+=("$d")
  cp "$t" "$d/c.ts"; printf '{"type": "module"}\n' > "$d/package.json"
  printf 'module.exports = { webServer: [{ command: "a", port: 3000, reuseExistingServer: true }, { command: "b", url: "http://x", reuseExistingServer: true }] };\n' > "$d/playwright.config.cjs"
  if command -v node >/dev/null 2>&1; then
    got="$(cd "$d" && SOS_EVIDENCE_PROJECT="$d" SOS_EVIDENCE_TEST_DIR="$d" SOS_EVIDENCE_OUT="$d/o" \
      SOS_EVIDENCE_BASE_CONFIG="$d/playwright.config.cjs" node --no-warnings -e \
      'import(process.argv[1]).then(m => console.log(JSON.stringify([m.default.webServer.map(s => s.reuseExistingServer), m.default.forbidOnly])))' "$d/c.ts")"
    is "servers not reused, test.only forbidden" '[[false,false],true]' "$got"
  else
    chk "reuseExistingServer: false set after the spread" grep -qE '\.\.\.s,.*reuseExistingServer:[[:space:]]*false' "$t"
    chk "forbidOnly: true" grep -qE 'forbidOnly:[[:space:]]*true' "$t"
  fi
}
r101_09_rerun_breaks_off() {  # a PASS, then a rerun killed before it ends
  two_pass; touch_tsx; ev_commit
  ev_run run main
  chk "first run PASS" status_is PASS
  echo sleep > "$FK/mode"
  SOS_EVIDENCE_TIMEOUT=60 EV_LIMIT=3 ev_run run main
  chk "rerun was cut off" test "$RC" -ge 128
  chk "the earlier PASS does not stand" status_not PASS
}
r101_10_two_bases() {  # the same HEAD against two bases keeps both sets of files
  two_pass; touch_tsx; ev_commit first
  git -C "$R" branch rel
  printf 'export const Login = () => <button>log in</button>;\n' > "$R/src/Login.tsx"; ev_commit second
  ev_run run main
  chk "main run PASS" status_is PASS
  ev_run run rel
  local head rel shared; head="$(git -C "$R" rev-parse HEAD)"; rel="$(git -C "$R" rev-parse rel)"
  is "rel run PASS" PASS "$(result_at "$head" "$rel" 'r["status"]')"
  chk "main's files still exist with their sha256" files_ok
  shared="$(sort <(paths_of "$head" "$BASE") <(paths_of "$head" "$rel") | uniq -d)"
  is "no file path shared by the two results" "" "$shared"
}
r101_11_orphan_child() {  # a child ignoring SIGTERM and holding stdout
  two_pass; touch_tsx; ev_commit
  echo orphan > "$FK/mode"
  local start=$SECONDS
  SOS_EVIDENCE_TIMEOUT=1 EV_LIMIT=15 ev_run run main
  chk "ends within 6 seconds" test $((SECONDS - start)) -le 6
  is "exit 1" 1 "$RC"
  chk "status FAIL" status_is FAIL
  sleep 1
  chk "no process of the run left" pids_gone
}
r101_12_empty_e2e() {  # an E2E folder without tests, Playwright failing --list on it
  ev_init; touch_tsx; ev_commit
  : > "$FK/pw-strict"
  ev_run run main
  skip_reason "건너뜀: AC 시나리오 없음"
}
r101_13_version_hangs() {  # `playwright --version` does not return
  two_pass; touch_tsx; ev_commit
  echo sleep > "$FK/pw-version"
  local start=$SECONDS
  SOS_EVIDENCE_TIMEOUT=1 EV_LIMIT=15 ev_run run main
  chk "ends within 5 seconds" test $((SECONDS - start)) -le 5
  is "exit 1" 1 "$RC"
  chk "status FAIL" status_is FAIL
  chk "output sends back to sos:done" out_has "sos:done"
}
r101_14_json_output_env() {  # an inherited PLAYWRIGHT_JSON_OUTPUT_FILE aims at a tracked file
  local strict
  for strict in no yes; do
    two_pass; touch_tsx; ev_commit
    [ "$strict" = yes ] && : > "$FK/pw-strict"
    PLAYWRIGHT_JSON_OUTPUT_FILE="$R/README.md" ev_run run main
    is "README.md untouched (strict=$strict)" "# app" "$(cat "$R/README.md")"
    is "git status after run (strict=$strict)" "" "$(git -C "$R" status --porcelain)"
    chk "status PASS (strict=$strict)" status_is PASS
  done
}

r101b_1_video_tag_option() {  # @video given as a tag option, not in the title
  ev_init "AC-01 로그인 버튼이 보인다${TAB}passed" "AC-02 메뉴가 열린다${TAB}passed${TAB}@video"
  touch_tsx; ev_commit
  echo novideo > "$FK/mode"
  ev_run run main
  not_pass
  chk "details say 영상 없음" details_has "영상 없음"
  : > "$FK/mode"
  ev_run run main
  chk "with the recording: PASS" status_is PASS
  is "AC-02 keeps a video" 1 "$(rq 'sum(f["kind"] == "video" for a in r["acs"] if a["id"] == "AC-02" for f in a["files"])')"
}
r101b_2_attached_old_png() {  # testInfo.attach of an old PNG, copied into attachments/
  two_pass; touch_tsx; ev_commit
  echo attachold > "$FK/mode"
  ev_run run main
  not_pass
  chk "details say 스크린샷 없음" details_has "스크린샷 없음"
  is "no file kept" 0 "$(rq 'sum(len(a["files"]) for a in r["acs"])')"
}
r101b_3_nested_e2e_route() {  # a service route under src/pages/e2e/ is a screen change
  two_pass
  mkdir -p "$R/src/pages/e2e"
  printf 'export default () => <p>e2e page</p>;\n' > "$R/src/pages/e2e/index.tsx"; ev_commit
  ev_run run main
  chk "result recorded and not N/A" status_not "N/A"
  chk "last line is not N/A" not_na_line
  two_pass; mkdir -p "$R/src/__tests__"
  printf 'export const W = () => <p>w</p>;\n' > "$R/src/__tests__/Widget.tsx"; ev_commit
  ev_run run main
  chk "src/__tests__/ (not at the root): not N/A" status_not "N/A"
  two_pass
  printf 'test("x", () => {});\n' > "$R/e2e/extra.tsx"
  printf 'export const H = () => <p>h</p>;\n' > "$R/src/login.test.tsx"; ev_commit
  ev_run run main
  chk "root e2e/ and .test. files only: N/A" status_is "N/A"
}

r101c_1_underscore_test_route() {  # src/pages/ab_test.tsx is a screen, not a test
  two_pass; mkdir -p "$R/src/pages"
  printf 'export default () => <p>a/b test page</p>;\n' > "$R/src/pages/ab_test.tsx"; ev_commit
  ev_run run main
  chk "ab_test.tsx (service page): not N/A" status_not "N/A"
}

main() {
  local pat fn n=0
  pat="$(printf '%s' "${1:-}" | tr 'A-Z-' 'a-z_')"
  for fn in $(declare -F | awk '{print $3}' | grep -E '^(tc_[0-9]|r101_|r101b_|r101c_)' | sort); do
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
