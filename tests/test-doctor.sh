#!/usr/bin/env bash
# D: sos-doctor.py finds missing command-line tools and prints how to install them.
# Required: git bash python3 jq (exit 1 when one is missing). Optional: gh codex agy playwright ast-grep (exit 0).
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
DOCTOR="$PLUGIN/scripts/sos-doctor.py"
PY="$(python3 -c 'import sys; print(sys.executable)')"  # the real binary, not a version-manager shim that needs PATH
[ -f "$DOCTOR" ] || { echo "  FAIL script missing: $DOCTOR"; echo "PASS=0 FAIL=1"; exit 1; }

TMPS=()
trap 'rm -rf "${TMPS[@]}"' EXIT

# fake_path <tool...>: a temp dir holding only the named tools, as stub scripts
fake_path() {
  local d t
  d="$(mktemp -d "${TMPDIR:-/tmp}/sos-doctor.XXXXXX")"
  TMPS+=("$d")
  for t in "$@"; do
    printf '#!/bin/sh\necho "%s 9.9.9"\n' "$t" > "$d/$t"
    chmod +x "$d/$t"
  done
  echo "$d"
}

run() { # path os [args...] — prints output, sets RC
  local p="$1" os="$2"; shift 2
  OUT="$(PATH="$p" SOS_DOCTOR_OS="$os" "$PY" "$DOCTOR" "$@" 2>&1)"; RC=$?
}

echo "D1 everything present: exit 0, nothing missing"
P="$(fake_path git bash python3 jq gh codex agy playwright ast-grep)"
run "$P" linux-apt
expect "all present" 0 "$RC"
printf '%s\n' "$OUT" | grep -q '없음' && bad "reports a missing tool: $OUT" || ok "no tool reported missing"

echo "D2 a required tool missing: exit 1, named with its install command"
P="$(fake_path git bash python3 gh codex agy playwright)"
run "$P" linux-apt
expect "jq missing" 1 "$RC"
printf '%s\n' "$OUT" | grep 'jq' | grep -q '없음' && ok "jq reported missing" || bad "jq not reported: $OUT"
printf '%s\n' "$OUT" | grep -q 'sudo apt-get install -y jq' && ok "apt install hint" || bad "no apt hint: $OUT"
run "$P" darwin
printf '%s\n' "$OUT" | grep -q 'brew install jq' && ok "brew install hint" || bad "no brew hint: $OUT"

echo "D3 only optional tools missing: exit 0, still reported with the feature that needs them"
P="$(fake_path git bash python3 jq)"
run "$P" linux-apt
expect "optional missing" 0 "$RC"
for t in gh codex agy playwright ast-grep; do
  printf '%s\n' "$OUT" | grep "$t" | grep -q '없음' && ok "$t reported missing" || bad "$t not reported"
done
printf '%s\n' "$OUT" | grep -q 'npm install -g @openai/codex' && ok "codex hint" || bad "no codex hint"

echo "D4 --json: machine-readable for the stealth start check"
P="$(fake_path git bash python3 jq codex)"
run "$P" linux-apt --json
expect "json exit" 0 "$RC"
res="$(printf '%s' "$OUT" | "$PY" -c '
import json, sys
d = json.load(sys.stdin)
t = {x["name"]: x for x in d["tools"]}
ok = (d["required_missing"] == [] and t["codex"]["found"] and not t["agy"]["found"]
      and t["jq"]["required"] and not t["agy"]["required"] and any("debate" in u for u in t["agy"]["used_by"]))
print("ok" if ok else d)')"
[ "$res" = "ok" ] && ok "json fields" || bad "json: $res"

echo "D5 the version line of a found tool is shown"
P="$(fake_path git bash python3 jq)"
run "$P" linux-apt
printf '%s\n' "$OUT" | grep 'jq' | grep -q '9.9.9' && ok "version shown" || bad "no version: $OUT"

echo "D6 unknown OS: no guessed command, points to the tool's own docs"
P="$(fake_path git bash python3)"
run "$P" other
printf '%s\n' "$OUT" | grep -q 'apt-get\|brew install' && bad "guessed a package manager: $OUT" || ok "no guessed command"
printf '%s\n' "$OUT" | grep -q 'https://jqlang.org' && ok "jq docs link" || bad "no docs link: $OUT"

echo "D7 skill and README list every tool the script checks, with the same required/optional split"
out="$("$PY" - "$DOCTOR" "$PLUGIN/skills/doctor/SKILL.md" "$ROOT/README.md" <<'PY2'
import importlib.util, re, sys
spec = importlib.util.spec_from_file_location("doctor", sys.argv[1]); m = importlib.util.module_from_spec(spec)
sys.modules["doctor"] = m; spec.loader.exec_module(m)
problems = []
for doc in sys.argv[2:]:
    rows = [l for l in open(doc).read().splitlines() if l.startswith("| `")]
    for tool in m.TOOLS:
        row = next((r for r in rows if f"`{tool.name}`" in r), None)
        want = "필수" if tool.required else "선택"
        if row is None or want not in row:
            problems.append(f"{doc.rsplit('/', 1)[-1]}:{tool.name}")
print(",".join(problems) or "ok")
PY2
)"
[ "$out" = "ok" ] && ok "skill and README tables match TOOLS" || bad "tables differ: $out"

echo "D8 probes that fail: non-zero shim, version on stderr only, no answer"
P="$(fake_path git bash python3)"
printf '#!/bin/sh\necho "shim: no version set" >&2\nexit 3\n' > "$P/jq"; chmod +x "$P/jq"
printf '#!/bin/sh\necho "gh 2.0 (stderr)" >&2\n' > "$P/gh"; chmod +x "$P/gh"
printf '#!/bin/sh\nexec %s 5\n' "$(command -v sleep)" > "$P/codex"; chmod +x "$P/codex"
OUT="$(PATH="$P" SOS_DOCTOR_OS=linux-apt SOS_DOCTOR_TIMEOUT=1 "$PY" "$DOCTOR" 2>&1)"; RC=$?
printf '%s\n' "$OUT" | grep 'jq' | grep -q 'exit 3' && ok "non-zero shim shows its exit code" || bad "shim: $OUT"
printf '%s\n' "$OUT" | grep 'gh' | grep -q 'gh 2.0 (stderr)' && ok "stderr version shown" || bad "stderr: $OUT"
printf '%s\n' "$OUT" | grep 'codex' | grep -q 'no answer' && ok "hanging probe times out" || bad "timeout: $OUT"

echo "D9 --json with a required tool missing: exit 1 and the name in required_missing; dnf hints"
P="$(fake_path git bash python3)"
run "$P" linux-dnf --json
expect "json exit when jq missing" 1 "$RC"
res="$(printf '%s' "$OUT" | "$PY" -c 'import json,sys; d=json.load(sys.stdin); t={x["name"]:x for x in d["tools"]}; print("ok" if d["required_missing"]==["jq"] and t["jq"]["install"]=="sudo dnf install -y jq" else d)')"
[ "$res" = "ok" ] && ok "required_missing and dnf hint" || bad "json: $res"

summary
