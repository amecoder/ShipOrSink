#!/usr/bin/env bash
# The mods (sos-board, sos-marks and sos-continue): each mod's own tests, and what keeps
# sos-board and sos-marks in step.
# Both on at once is checked in a real window: a test cannot load two plugins' hooks modules together (an inline
# plugin is one file, and one plugin cannot hold two plain session.start hooks). Each mod's tests check its half of
# the hand-off instead: sos-marks passes the open tasks list beneath as written, sos-board passes the body beneath
# without it.
# Needs the `claude` CLI (claude plugin test / validate); without it those checks are reported and fail.
# shellcheck source=tests/_lib.sh
. "$(dirname "$0")/_lib.sh"
BOARD="$ROOT/plugins/sos-board"
MARKS="$ROOT/plugins/sos-marks"
CONT="$ROOT/plugins/sos-continue"
# claude plugin test reads the real config; the mods' tests stub every engine call, so the developer's own is fine.
unset CLAUDE_CONFIG_DIR

echo "== shared code"
if cmp -s "$BOARD/hooks/text.ts" "$MARKS/hooks/text.ts"; then ok "text.ts is the same in both mods"; else bad "text.ts differs between the mods"; fi

echo "== versions"
v_board="$(jq -r .version "$BOARD/.claude-plugin/plugin.json")"
v_marks="$(jq -r .version "$MARKS/.claude-plugin/plugin.json")"
v_module="$(sed -n "s/^export const VERSION = '\(.*\)'$/\1/p" "$MARKS/hooks/marks.ts")"
expect "sos-board and sos-marks share a version" "$v_board" "$v_marks"
expect "sos-marks VERSION matches its plugin.json" "$v_marks" "$v_module"

echo "== marketplace"
for m in sos-board sos-marks sos-continue; do
  src="$(jq -r --arg m "$m" '.plugins[] | select(.name == $m) | .source' "$ROOT/.claude-plugin/marketplace.json")"
  expect "marketplace lists $m" "./plugins/$m" "$src"
done

echo "== nothing private, no model calls"
# Names that must not be public cannot be written here either: a developer lists them in SOS_PRIVATE_WORDS (a regex).
private="자기야|/Users/|@(gmail|naver)\.com${SOS_PRIVATE_WORDS:+|$SOS_PRIVATE_WORDS}"
hits="$(grep -rnE -e "$private" "$BOARD" "$MARKS" "$CONT" --include='*.ts' --include='*.tsx' --include='*.json' --include='*.md' | grep -v '/\.claude-plugin/types/' || true)"
if [ -z "$hits" ]; then ok "no personal words in the mods"; else bad "personal words in the mods: $hits"; fi
# Reading the agent list ($.agent.list, sos-continue: no clear while an agent runs) starts and calls nothing.
# A *.test.ts file runs only under the test kit, where such a call meets a stub (running.test.tsx raises a spawn).
calls="$(grep -rnE --exclude='*.test.ts' --exclude='*.test.tsx' '\$\.(model|agent)\b' "$BOARD/hooks" "$MARKS/hooks" "$CONT/hooks" | grep -vE '\$\.agent\.list\(\)' || true)"
if [ -z "$calls" ]; then ok "no model or agent calls"; else bad "model or agent calls: $calls"; fi

if ! command -v claude >/dev/null 2>&1; then
  bad "claude CLI not found: plugin validate and test not run"
  summary
  exit
fi

echo "== validate"
for d in "$BOARD" "$MARKS" "$CONT"; do
  out="$(claude plugin validate "$d" 2>&1)"; rc=$?
  expect "claude plugin validate $(basename "$d")" 0 "$rc"
  [ "$rc" -eq 0 ] || echo "$out" | tail -5
done

echo "== each mod's tests"
for d in "$BOARD" "$MARKS" "$CONT"; do
  out="$(claude plugin test "$d" 2>&1)"; rc=$?
  expect "claude plugin test $(basename "$d") ($(echo "$out" | grep -E '^ *[0-9]+ pass$' | tr -d ' '))" 0 "$rc"
  [ "$rc" -eq 0 ] || echo "$out" | grep -E '^\(fail\)|Expected|Received' | head -10
done

summary
