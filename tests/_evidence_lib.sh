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
#   $EV_FAKE/gh-version the way gh does. Anything else exits 1.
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
echo "fake gh: unsupported: $*" >&2
exit 1
EOF
  chmod +x "$f/bin/npx" "$f/bin/gh"
  cat > "$f/fake_pw.py" <<'EOF'
import json, os, re, struct, subprocess, sys, zlib

F = os.environ["EV_FAKE"]
args = sys.argv[1:]


def read(name, default=""):
    try:
        with open(os.path.join(F, name), encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return default


def opt(name, short=None):
    for i, a in enumerate(args):
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
        if a in (name, short) and i + 1 < len(args):
            return args[i + 1]
    return None


def png(text):
    def chunk(kind, data):
        c = kind + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\x10\x20\x30" * 4 for _ in range(4))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"tEXt", b"Title\x00" + text.encode())
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


if "--no-install" not in args:
    sys.exit("npx: refusing to install from the registry (fake)")
rest = [a for a in args if a != "--no-install"]
if not rest or rest[0] != "playwright":
    sys.exit("fake npx: only playwright")
rest = rest[1:]
if "--version" in rest:
    if read("pw-version", "1.57.0") == "fail":
        sys.exit("npm error could not determine executable to run")
    print("Version " + read("pw-version", "1.57.0"))
    sys.exit(0)
if not rest or rest[0] != "test":
    sys.exit("fake playwright: only test and --version")

tests = []
for line in read("tests.tsv").splitlines():
    if "\t" in line:
        title, status = line.split("\t", 1)
        tests.append((title, status.strip()))
grep, inv = opt("--grep", "-g"), opt("--grep-invert", "-gv")
picked = [(t, s) for t, s in tests
          if (grep is None or re.search(grep, t)) and not (inv and re.search(inv, t))]
rep_json = opt("--reporter") == "json"
spec_file = "evidence.spec.ts"


def project(title):
    return "evidence-video" if "@video" in title else "evidence"


def report(results):
    specs = []
    for n, (title, status, attach, errors) in enumerate(results):
        ok = status == "passed"
        res = [] if status is None else [{
            "workerIndex": 0, "status": status, "duration": 12, "errors": errors,
            "attachments": attach, "retry": 0}]
        specs.append({
            "title": title, "ok": ok or status is None, "tags": re.findall(r"@\w+", title),
            "id": f"t{n}", "file": spec_file, "line": n + 3, "column": 5,
            "tests": [{"projectName": project(title), "projectId": project(title),
                       "expectedStatus": "passed", "timeout": 30000, "annotations": [],
                       "status": "expected" if ok or status is None else "unexpected",
                       "results": res}]})
    bad = sum(1 for r in results if r[1] not in (None, "passed"))
    return {"config": {"projects": [{"name": "evidence"}, {"name": "evidence-video"}]},
            "suites": [{"title": spec_file, "file": spec_file, "line": 0, "column": 0,
                        "specs": specs, "suites": []}],
            "errors": [], "stats": {"expected": len(results) - bad, "unexpected": bad,
                                     "flaky": 0, "skipped": 0}}


if "--list" in rest:
    if rep_json:
        print(json.dumps(report([(t, None, [], []) for t, _ in picked])))
    else:
        print("Listing tests:")
        for n, (t, _) in enumerate(picked):
            print(f"  [{project(t)}] › {spec_file}:{n + 3}:5 › {t}")
        print(f"Total: {len(picked)} tests in 1 file")
    sys.exit(0)

mode = read("mode", "normal")
if mode == "webserver":
    print("[WebServer] Error: listen EADDRINUSE: address already in use :::3000", file=sys.stderr)
    print("Error: Process from config.webServer was not able to start. Exit code: 1", file=sys.stderr)
    sys.exit(1)
if mode == "sleep":
    child = subprocess.Popen(["sleep", "30"])
    with open(os.path.join(F, "sleep.pids"), "w") as fh:
        fh.write(f"{os.getpid()}\n{child.pid}\n")
    child.wait()
    sys.exit(1)
if not picked:
    print("Error: No tests found", file=sys.stderr)
    sys.exit(1)

out = os.environ.get("SOS_EVIDENCE_OUT") or "test-results"
os.makedirs(out, exist_ok=True)
results = []
for n, (title, status) in enumerate(picked):
    slug = re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-")[:40] + f"-{project(title)}-{n}"
    d = os.path.abspath(os.path.join(out, slug))
    os.makedirs(d, exist_ok=True)
    errors, attach = [], []
    if mode == "nobrowser":
        status = "failed"
        msg = ("browserType.launch: Executable doesn't exist at "
               "/ms-playwright/chromium-1200/chrome-linux/chrome")
        errors = [{"message": msg}]
        print(f"  1) {title}\n    Error: {msg}")
    else:
        shot = os.path.join(d, "test-finished-1.png")
        with open(shot, "wb") as fh:
            fh.write(png(f"{title}#{n}"))
        attach.append({"name": "screenshot", "contentType": "image/png", "path": shot})
        if "@video" in title:
            vid = os.path.join(d, "video.webm")
            with open(vid, "wb") as fh:
                fh.write(b"\x1a\x45\xdf\xa3 fake webm " + title.encode())
            attach.append({"name": "video", "contentType": "video/webm", "path": vid})
        if status != "passed":
            errors = [{"message": "Error: expect(locator).toBeVisible() failed"}]
            print(f"  1) {title}\n    Error: expect(locator).toBeVisible() failed")
    results.append((title, status, attach, errors))
doc = json.dumps(report(results))
targets = [os.path.join(out, "report.json")]
targets += [os.environ[k] for k in ("PLAYWRIGHT_JSON_OUTPUT_FILE", "PLAYWRIGHT_JSON_OUTPUT_NAME")
            if os.environ.get(k)]
for t in targets:
    os.makedirs(os.path.dirname(os.path.abspath(t)), exist_ok=True)
    with open(t, "w", encoding="utf-8") as fh:
        fh.write(doc)
if rep_json:
    print(doc)
sys.exit(1 if any(r[1] != "passed" for r in results) else 0)
EOF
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
