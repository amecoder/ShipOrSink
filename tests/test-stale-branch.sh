#!/usr/bin/env bash
# B: plugins/sos/scripts/stale-branch.sh reports files the branch changed that the base also changed after the
# branch point (exit 1), and passes otherwise or when it cannot check (exit 0, fail-open). sos:ship runs it
# right before pushing; the cycle stealth section and the Stop hook carry the judgment boundaries (D7).
# Cases ported from the personal setup's stale-branch-guard tests. No network: temp repos only.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
GUARD="$PLUGIN/scripts/stale-branch.sh"
[ -f "$GUARD" ] || { echo "  FAIL script missing: $GUARD"; echo "PASS=0 FAIL=1"; exit 1; }
DIRS=()
trap 'rm -rf "${DIRS[@]}"' EXIT

# repo: a repo with a.txt and b.txt on main, path in R
repo() {
  R="$(mk_repo)"
  DIRS+=("$R")
  printf 'line1\n' >"$R/a.txt"
  printf 'x\n' >"$R/b.txt"
  git -C "$R" add -A && git -C "$R" commit -qm init
}
run() { OUT="$(bash "$GUARD" --repo "$R" "$@" 2>&1)"; RC=$?; }

echo "B1 the base changed the same file after the branch point: exit 1 and the file is named"
repo
git -C "$R" checkout -qb feature
printf 'feature\n' >>"$R/a.txt" && git -C "$R" commit -qam "feature: a"
git -C "$R" checkout -q main
printf 'main\n' >>"$R/a.txt" && git -C "$R" commit -qam "main: a"
git -C "$R" checkout -q feature
run --base main
[ "$RC" = 1 ] && grep -q 'a.txt' <<<"$OUT" && ok "overlap found" || bad "overlap missed rc=$RC: $OUT"

echo "B2 different files on each side: exit 0"
repo
git -C "$R" checkout -qb feature
printf 'f\n' >>"$R/a.txt" && git -C "$R" commit -qam "feature: a"
git -C "$R" checkout -q main
printf 'm\n' >>"$R/b.txt" && git -C "$R" commit -qam "main: b"
git -C "$R" checkout -q feature
run --base main
expect "different files pass" 0 "$RC"

echo "B3 no new base commit after the branch point: exit 0"
repo
git -C "$R" checkout -qb feature
printf 'f\n' >>"$R/a.txt" && git -C "$R" commit -qam "feature: a"
run --base main
expect "no base commit passes" 0 "$RC"

echo "B4 after rebasing onto the base: exit 0"
repo
git -C "$R" checkout -qb feature
printf 'f\n' >"$R/c.txt" && git -C "$R" add c.txt && git -C "$R" commit -qm "feature: c"
printf 'f\n' >>"$R/a.txt" && git -C "$R" commit -qam "feature: a"
git -C "$R" checkout -q main
printf 'line0\n' | cat - "$R/a.txt" >"$R/a.new" && mv "$R/a.new" "$R/a.txt" && git -C "$R" commit -qam "main: a top"
git -C "$R" checkout -q feature
run --base main
[ "$RC" = 1 ] && ok "overlap before rebase" || bad "no overlap before rebase rc=$RC"
git -C "$R" rebase -q main >/dev/null 2>&1 && ok "rebase applies cleanly" || bad "rebase failed"
run --base main
expect "rebased branch passes" 0 "$RC"

echo "B5 every overlapping file and the base commit that changed it are listed"
repo
git -C "$R" checkout -qb feature
printf 'f\n' >>"$R/a.txt" && printf 'f\n' >>"$R/b.txt" && git -C "$R" commit -qam "feature: a,b"
git -C "$R" checkout -q main
printf 'm\n' >>"$R/a.txt" && printf 'm\n' >>"$R/b.txt" && git -C "$R" commit -qam "main: a,b"
git -C "$R" checkout -q feature
run --base main
grep -q 'a.txt' <<<"$OUT" && grep -q 'b.txt' <<<"$OUT" && ok "both files listed" || bad "files not all listed: $OUT"
grep -q 'main: a,b' <<<"$OUT" && ok "base commit subject shown" || bad "base commit missing: $OUT"

echo "B6 a file the branch deleted counts as an overlap"
repo
git -C "$R" checkout -qb feature
git -C "$R" rm -q a.txt && git -C "$R" commit -qm "feature: drop a"
git -C "$R" checkout -q main
printf 'm\n' >>"$R/a.txt" && git -C "$R" commit -qam "main: a"
git -C "$R" checkout -q feature
run --base main
expect "deleted file overlap" 1 "$RC"

echo "B7 cannot check: on the base itself, outside git, unknown base, bad argument value: exit 0 (fail-open)"
repo
run --base main
expect "on the base branch" 0 "$RC"
run --base nonexistent
expect "unknown base" 0 "$RC"
N="$(mktemp -d "${TMPDIR:-/tmp}/sos-nogit.XXXXXX")"
DIRS+=("$N")
OUT="$(bash "$GUARD" --repo "$N" --base main 2>&1)"
expect "outside git" 0 "$?"
OUT="$(bash "$GUARD" --repo "$R/missing" 2>&1)"
expect "missing folder" 0 "$?"

echo "B8 without --base it picks origin/main, then main"
repo
git -C "$R" checkout -qb feature
printf 'f\n' >>"$R/a.txt" && git -C "$R" commit -qam "feature: a"
git -C "$R" checkout -q main
printf 'm\n' >>"$R/a.txt" && git -C "$R" commit -qam "main: a"
git -C "$R" checkout -q feature
run
[ "$RC" = 1 ] && ok "default base main finds the overlap" || bad "default base missed rc=$RC: $OUT"
git -C "$R" update-ref refs/remotes/origin/main "$(git -C "$R" rev-parse feature~1)"
run
expect "origin/main wins over main (no base commit there)" 0 "$RC"

echo "B9 sos:ship runs it before pushing; cycle stealth and the Stop hook carry the boundaries"
SHIP="$PLUGIN/skills/ship/SKILL.md"
CYCLE="$PLUGIN/skills/cycle/SKILL.md"
grep -q 'stale-branch.sh' "$SHIP" && ok "ship names stale-branch.sh" || bad "ship does not run the check"
grep -q 'rebase' "$SHIP" && ok "ship says rebase on overlap" || bad "ship has no rebase step"
grep -q 'stale-branch.sh\|겹침' "$CYCLE" && ok "cycle stealth mentions the overlap check" || bad "cycle stealth silent on overlap"
for w in 'MCP' 'ai-ready' '명령으로 실행하지'; do
  grep -q "$w" "$CYCLE" && ok "cycle stealth boundary: $w" || bad "cycle stealth lacks boundary: $w"
  grep -q "$w" "$PLUGIN/hooks/stealth_loop.py" && ok "Stop hook boundary: $w" || bad "Stop hook lacks boundary: $w"
done

summary
