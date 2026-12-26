#!/usr/bin/env bash
# Every place sos runs Codex or agy points at the run rule (references/external-review.md):
# outside the Claude Code sandbox, Codex's own read-only sandbox kept. The debate script
# names a sandbox failure as such instead of a bare exit code.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
RULE="$PLUGIN/references/external-review.md"
DEBATE="$PLUGIN/scripts/sos-debate.py"
PY="$(python3 -c 'import sys; print(sys.executable)')"

echo "X1 the run rule exists and says what to do"
if [ -f "$RULE" ]; then
  ok "external-review.md exists"
  for w in 'dangerouslyDisableSandbox: true' '-s read-only' 'Read-only file system' 'not logged in' 'bubblewrap' 'Seatbelt'; do
    grep -qF -- "$w" "$RULE" && ok "rule names: $w" || bad "rule misses: $w"
  done
else
  bad "external-review.md missing"
fi

echo "X2 every doc that runs Codex or agy links the rule"
SITES="$(grep -rlE 'codex (exec|review)|codex-advisor|sos-debate\.py|독립 (리뷰|모델)\((codex|예: codex)' "$PLUGIN" --include=*.md | grep -vF "$RULE" | sort)"
[ -n "$SITES" ] && ok "found call sites" || bad "no call site found"
for f in $SITES; do
  grep -qF 'external-review.md' "$f" && ok "links rule: ${f#"$PLUGIN"/}" || bad "no link to rule: ${f#"$PLUGIN"/}"
done

echo "X3 the rule lists every call site"
for f in $SITES; do
  case "$f" in */references/*) n="$(basename "$f")" ;; */skills/*) n="sos:$(basename "$(dirname "$f")")" ;; *) n="$f" ;; esac
  grep -qF -- "$n" "$RULE" && ok "listed: $n" || bad "not listed in rule: $n"
done

echo "X4 a sandbox failure in the debate says to run outside the sandbox"
Q="$(mktemp "${TMPDIR:-/tmp}/sos-xr.XXXXXX")"; echo "A or B?" > "$Q"
P="$(mktemp -d "${TMPDIR:-/tmp}/sos-xr.XXXXXX")"
printf '#!/bin/sh\necho "Error: Read-only file system (os error 30)" >&2\nexit 1\n' > "$P/codex"
printf '#!/bin/sh\necho "agy: not logged in" >&2\nexit 1\n' > "$P/agy"
chmod +x "$P/codex" "$P/agy"
OUT="$(PATH="$P:/usr/bin:/bin" "$PY" "$DEBATE" "$Q")"
printf '%s' "$OUT" | "$PY" -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if "샌드박스 밖" in d["answers"]["codex"]["error"] else 1)' \
  && ok "codex sandbox hint" || bad "codex error: $OUT"
printf '%s' "$OUT" | "$PY" -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if "샌드박스 밖" in d["answers"]["agy"]["error"] else 1)' \
  && ok "agy sandbox hint" || bad "agy error: $OUT"
printf '#!/bin/sh\necho "model overloaded" >&2\nexit 1\n' > "$P/codex"
OUT="$(PATH="$P:/usr/bin:/bin" "$PY" "$DEBATE" "$Q")"
printf '%s' "$OUT" | "$PY" -c 'import json,sys; d=json.load(sys.stdin); sys.exit(1 if "샌드박스 밖" in d["answers"]["codex"]["error"] else 0)' \
  && ok "no hint for other failures" || bad "hint on unrelated error: $OUT"
rm -rf "$Q" "$P"

echo "X5 doctor tells to check the Codex login outside the sandbox"
grep -qF 'external-review.md' "$PLUGIN/skills/doctor/SKILL.md" && ok "doctor links rule" || bad "doctor misses rule"

summary
