#!/usr/bin/env bash
# Ship evidence step, task T1: sos_evidence.py run sorts the changed files,
# checks the tools, runs the AC scenarios through Playwright (faked here) and
# records the result bound to HEAD; plus the evidence-only Playwright template.
# Usage: test-ship-evidence.sh [TC-prefix]   e.g. TC-003 runs only the AC-03 cases.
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

main() {
  local pat fn n=0
  pat="$(printf '%s' "${1:-}" | tr 'A-Z-' 'a-z_')"
  for fn in $(declare -F | awk '{print $3}' | grep '^tc_[0-9]' | sort); do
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
