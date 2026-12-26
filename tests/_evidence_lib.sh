#!/usr/bin/env bash
# shellcheck disable=SC2034  # R, FK, BASE, RC, OUT, ERR, LAST are read by the test scripts
# Fakes for the ship evidence step (sos_evidence.py): a fake `npx` that plays
# Playwright and a fake `gh` that reports a version. No network, no real browser.
#
# Contract the fakes keep (sos_evidence.py is written against it):
# - Both live in $EV_FAKE/bin as `npx` and `gh`. Runs put that folder first on
#   a PATH that holds no other gh or npx, and also export SOS_EVIDENCE_NPX and
#   SOS_EVIDENCE_GH pointing at them.
# - npx: every call appends its arguments, shell-quoted on one line, to
#   $EV_FAKE/npx.log and its SOS_EVIDENCE_* environment to $EV_FAKE/npx-env.log.
#   A call without --no-install fails (it would fetch from the registry).
#   `npx --no-install playwright --version`  prints "Version 1.57.0", or fails
#     when $EV_FAKE/pw-version holds "fail".
#   `npx --no-install playwright test [--config F] [--grep RE] [--grep-invert RE] [--list]`
#     plays the tests listed in $EV_FAKE/tests.tsv (title<TAB>passed|failed),
#     filtered by --grep/--grep-invert (Python re, which reads the JS patterns
#     sos uses). --list prints them Playwright style ("[evidence] › file › title"),
#     or a JSON report without results when --reporter json is given.
#     A real run writes, under $SOS_EVIDENCE_OUT (./test-results when unset):
#       <test-slug>/test-finished-1.png   screenshot of every test (unique PNG)
#       <test-slug>/video.webm            only for titles with @video
#       report.json                       Playwright JSON report; also copied to
#                                         $PLAYWRIGHT_JSON_OUTPUT_FILE / _NAME when set,
#                                         and printed to stdout when --reporter json is given
#     Tests with @video run in project "evidence-video", the others in "evidence".
#     Exit 1 when a test failed or none matched, else 0.
#     $EV_FAKE/mode changes the run: normal | webserver (no report, error, exit 1)
#     | sleep (sleeps 30 s with a child; pids in sleep.pids) | nobrowser
#     ("Executable doesn't exist", exit 1).
# - gh: logs to $EV_FAKE/gh.log; `gh --version` prints the version in
#   $EV_FAKE/gh-version the way gh does. `gh pr create|edit|view` are played by
#   tests/fixtures/evidence/fake_gh.py (see its header). Anything else exits 1.
# Requires _lib.sh to be sourced first.

EV="$PLUGIN/scripts/sos_evidence.py"
EV_TMPS=()
ev_cleanup() {
  local d p
  for d in "${EV_TMPS[@]}"; do
    if [ -f "$d/sleep.pids" ]; then
      while read -r p; do kill -9 "$p" 2>/dev/null; done < "$d/sleep.pids"
    fi
    rm -rf "$d"
  done
}
trap ev_cleanup EXIT

# ev_toolbin DIR: symlinks to the few real tools a run needs, without gh or npx
ev_toolbin() {
  local t p
  mkdir -p "$1"
  for t in git bash sh env cat sleep mkdir rm grep sed sort tr head tail dirname basename perl ls; do
    p="$(command -v "$t")" && ln -sf "$p" "$1/$t"
  done
  # version managers (asdf, pyenv) put shims on PATH that need their own tools: link the real binary
  p="$(python3 -c 'import os, sys; print(os.path.realpath(sys.executable))')" && ln -sf "$p" "$1/python3"
}

ev_write_fakes() {
  local f="$1"
  mkdir -p "$f/bin"
  cat > "$f/bin/npx" <<'EOF'
#!/usr/bin/env bash
F="${EV_FAKE:?EV_FAKE unset}"
{ printf '%q ' "$@"; echo; } >> "$F/npx.log"
{ echo "--- $*"; env | grep '^SOS_EVIDENCE_' | sort; } >> "$F/npx-env.log"
exec python3 "$F/fake_pw.py" "$@"
EOF
  cat > "$f/bin/gh" <<'EOF'
#!/usr/bin/env bash
F="${EV_FAKE:?EV_FAKE unset}"
printf '%s\n' "$*" >> "$F/gh.log"
if [ "${1:-}" = "--version" ]; then
  v="$(cat "$F/gh-version")"
  printf 'gh version %s (2026-01-01)\nhttps://github.com/cli/cli/releases/tag/v%s\n' "$v" "$v"
  exit 0
fi
[ "${1:-}" = "pr" ] && exec python3 "$F/fake_gh.py" "$@"
echo "fake gh: unsupported: $*" >&2
exit 1
EOF
  chmod +x "$f/bin/npx" "$f/bin/gh"
  # the Playwright and gh pr stand-ins live in tests/fixtures/evidence/
  cp "$ROOT/tests/fixtures/evidence/fake_pw.py" "$f/fake_pw.py"
  cp "$ROOT/tests/fixtures/evidence/fake_gh.py" "$f/fake_gh.py"
}

# ev_init "title<TAB>status" ...: a repo on branch feat/x (main = base commit)
# with an e2e spec holding those titles, and fresh fakes. Sets R, FK, BASE.
ev_init() {
  local line title
  R="$(mk_repo)"; EV_TMPS+=("$R")
  FK="$(mktemp -d "${TMPDIR:-/tmp}/sos-evfake.XXXXXX")"; EV_TMPS+=("$FK")
  ev_write_fakes "$FK"
  ev_toolbin "$FK/tools"
  echo "2.107.0" > "$FK/gh-version"
  : > "$FK/npx.log"; : > "$FK/npx-env.log"; : > "$FK/tests.tsv"
  mkdir -p "$R/src" "$R/e2e"
  printf '# app\n' > "$R/README.md"
  printf 'def api():\n    return 1\n' > "$R/src/api.py"
  printf 'export const Login = () => <button>login</button>;\n' > "$R/src/Login.tsx"
  printf '.app { color: black; }\n' > "$R/src/app.css"
  printf '<template><div>old</div></template>\n' > "$R/src/Old.vue"
  printf '{\n  "name": "app",\n  "private": true,\n  "devDependencies": { "@playwright/test": "1.57.0" }\n}\n' > "$R/package.json"
  {
    echo 'import { test, expect } from "@playwright/test";'
    for line in "$@"; do
      title="${line%%$'\t'*}"
      printf '%s\n' "$line" >> "$FK/tests.tsv"
      printf 'test("%s", async ({ page }) => { await page.goto("/"); await expect(page).toHaveTitle(/app/); });\n' "$title"
    done
  } > "$R/e2e/evidence.spec.ts"
  git -C "$R" add -A && git -C "$R" commit -qm base
  BASE="$(git -C "$R" rev-parse main)"
  git -C "$R" checkout -qb feat/x
}

ev_commit() { git -C "$R" add -A && git -C "$R" commit -qm "${1:-change}"; }

# ev_run ARGS...: run sos_evidence.py in $R with the fakes; sets RC, OUT (stdout), ERR, LAST
ev_run() {
  local env_args=(PATH="$FK/bin:$FK/tools" EV_FAKE="$FK" SOS_EVIDENCE_NPX="$FK/bin/npx")
  [ -x "$FK/bin/gh" ] && env_args+=(SOS_EVIDENCE_GH="$FK/bin/gh")
  if [ ! -f "$EV" ]; then
    RC=127; OUT=""; ERR="sos_evidence.py missing: $EV"; LAST=""
    echo "    ($ERR)"
    return
  fi
  (cd "$R" && env -u SOS_EVIDENCE_GH "${env_args[@]}" perl -e '
    my $t = shift; my $pid = fork; exit 127 unless defined $pid;
    if (!$pid) { setpgrp(0, 0); exec { $ARGV[0] } @ARGV or exit 127 }
    $SIG{ALRM} = sub { kill "TERM", -$pid; sleep 1; kill "KILL", -$pid; exit 142 };
    alarm $t; waitpid $pid, 0; exit($? & 127 ? 128 + ($? & 127) : $? >> 8);' \
    "${EV_LIMIT:-20}" python3 "$EV" "$@" >"$FK/out" 2>"$FK/err")
  RC=$?
  OUT="$(cat "$FK/out")"; ERR="$(cat "$FK/err")"
  LAST="$(printf '%s\n' "$OUT" | sed '/^[[:space:]]*$/d' | tail -n 1)"
}

# ev_result_path: where the evidence result of HEAD against main lives
ev_result_path() {
  local gd head
  gd="$(git -C "$R" rev-parse --path-format=absolute --git-common-dir)"
  head="$(git -C "$R" rev-parse HEAD)"
  echo "$gd/sos/results/$head/evidence@$BASE.json"
}

# rq EXPR: evaluate a Python expression over the result JSON bound to `r`; prints it.
# Exit 3 when the result file is missing or not JSON.
rq() {
  python3 - "$(ev_result_path)" "$1" <<'EOF'
import json, sys
try:
    r = json.load(open(sys.argv[1], encoding="utf-8"))
except (OSError, ValueError):
    sys.exit(3)
v = eval(sys.argv[2], {"r": r})
print(json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v)
EOF
}

# pw_test_runs: the npx calls that ran tests (not --version, not --list)
pw_test_runs() { grep -E '(^| )test( |$)' "$FK/npx.log" | grep -v -- '--list' || true; }
