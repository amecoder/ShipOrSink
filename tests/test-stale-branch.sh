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
printf 'm\n' >>"$R/a.txt" && git -C "$R" commit -qam "main: only a"
printf 'm\n' >>"$R/b.txt" && git -C "$R" commit -qam "main: only b"
git -C "$R" checkout -q feature
run --base main
expect "overlap exit" 1 "$RC"
grep -q 'a.txt' <<<"$OUT" && grep -q 'b.txt' <<<"$OUT" && ok "both files listed" || bad "files not all listed: $OUT"
# each file lists the base commit that changed it, and not the other one
a_block="$(sed -n '/^  a\.txt$/,/^  b\.txt$/p' <<<"$OUT")"
grep -q 'main: only a' <<<"$a_block" && ! grep -q 'main: only b' <<<"$a_block" \
  && ok "a.txt lists its own base commit" || bad "per-file base commits wrong: $OUT"
grep -A2 '^  b\.txt$' <<<"$OUT" | grep -q 'main: only b' && ok "b.txt lists its own base commit" || bad "b.txt commit missing: $OUT"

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

echo "B10 a rename on either side still overlaps with the old path"
repo
git -C "$R" checkout -qb feature
git -C "$R" mv a.txt renamed.txt && git -C "$R" commit -qm "feature: rename a"
git -C "$R" checkout -q main
printf 'm\n' >>"$R/a.txt" && git -C "$R" commit -qam "main: a"
git -C "$R" checkout -q feature
run --base main
[ "$RC" = 1 ] && grep -q 'a.txt' <<<"$OUT" && ok "branch-side rename overlaps" || bad "branch rename missed rc=$RC: $OUT"
repo
git -C "$R" checkout -qb feature
printf 'f\n' >>"$R/a.txt" && git -C "$R" commit -qam "feature: a"
git -C "$R" checkout -q main
git -C "$R" mv a.txt renamed.txt && git -C "$R" commit -qm "main: rename a"
git -C "$R" checkout -q feature
run --base main
[ "$RC" = 1 ] && grep -q 'a.txt' <<<"$OUT" && ok "base-side rename overlaps" || bad "base rename missed rc=$RC: $OUT"

echo "B11 non-ASCII and spaced file names are shown as they are, with their base commit"
repo
git -C "$R" config core.quotePath true # the default; a global quotePath=false must not hide a regression
printf 'x\n' >"$R/계획 문서.md" && git -C "$R" add -A && git -C "$R" commit -qm "add plan"
git -C "$R" checkout -qb feature
printf 'f\n' >>"$R/계획 문서.md" && git -C "$R" commit -qam "feature: plan"
git -C "$R" checkout -q main
printf 'm\n' >>"$R/계획 문서.md" && git -C "$R" commit -qam "main: plan edit"
git -C "$R" checkout -q feature
run --base main
expect "non-ASCII overlap exit" 1 "$RC"
grep -qF '  계획 문서.md' <<<"$OUT" && ok "name shown unquoted" || bad "name quoted or missing: $OUT"
grep -q 'main: plan edit' <<<"$OUT" && ok "its base commit shown" || bad "base commit missing for non-ASCII name: $OUT"

echo "B12 an option without a value or an unknown argument: exit 2, no hang"
repo
OUT="$(timeout 10 bash "$GUARD" --repo "$R" --base 2>&1)"
expect "--base without value" 2 "$?"
OUT="$(timeout 10 bash "$GUARD" --repo 2>&1)"
expect "--repo without value" 2 "$?"
OUT="$(timeout 10 bash "$GUARD" --nope 2>&1)"
expect "unknown argument" 2 "$?"

echo "B13 without --base it follows origin/HEAD when that is set"
repo
git -C "$R" checkout -qb develop
git -C "$R" checkout -qb feature
printf 'f\n' >>"$R/a.txt" && git -C "$R" commit -qam "feature: a"
git -C "$R" checkout -q develop
printf 'd\n' >>"$R/a.txt" && git -C "$R" commit -qam "develop: a"
git -C "$R" checkout -q feature
git -C "$R" update-ref refs/remotes/origin/develop "$(git -C "$R" rev-parse develop)"
git -C "$R" update-ref refs/remotes/origin/main "$(git -C "$R" rev-parse main)"
git -C "$R" symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/develop
run
[ "$RC" = 1 ] && grep -q 'origin/develop' <<<"$OUT" && ok "origin/HEAD (develop) used" || bad "origin/HEAD ignored rc=$RC: $OUT"

echo "B14 when it cannot check it still passes, but says why on stderr"
repo
git -C "$R" checkout -qb feature
ERR="$(bash "$GUARD" --repo "$R" --base nonexistent 2>&1 >/dev/null)"; RC=$?
STDOUT="$(bash "$GUARD" --repo "$R" --base nonexistent 2>/dev/null)"
[ "$RC" = 0 ] && grep -q '건너뜀' <<<"$ERR" && ok "skip reason on stderr" || bad "silent skip rc=$RC: $ERR"
[ -z "$STDOUT" ] && ok "nothing on stdout" || bad "skip reason went to stdout: $STDOUT"
git -C "$R" update-ref refs/remotes/origin/main "$(git -C "$R" rev-parse main)"
git -C "$R" symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/gone
printf 'f\n' >>"$R/a.txt" && git -C "$R" commit -qam "feature: a"
git -C "$R" checkout -q main
printf 'm\n' >>"$R/a.txt" && git -C "$R" commit -qam "main: a"
git -C "$R" update-ref refs/remotes/origin/main "$(git -C "$R" rev-parse main)"
git -C "$R" checkout -q feature
run
[ "$RC" = 1 ] && grep -q 'origin/main' <<<"$OUT" && ok "stale origin/HEAD falls back to origin/main" || bad "stale origin/HEAD not handled rc=$RC: $OUT"

echo "B8b every outcome is recorded for the commit: PASS, FAIL, SKIP"
RESULTS="$PLUGIN/scripts/sos_results.py"
status_of() { sed -n 's/.*"status": "\([^"]*\)".*/\1/p' "$(python3 "$RESULTS" --cwd "$R" path stale-branch "$@")" 2>/dev/null; }
repo
git -C "$R" checkout -qb feature
printf 'f\n' >>"$R/a.txt" && git -C "$R" commit -qam "feature: a"
run --base main
[ "$(status_of --base main)" = PASS ] && ok "no overlap: PASS recorded" || bad "status: $(status_of --base main)"
git -C "$R" checkout -q main
printf 'm\n' >>"$R/a.txt" && git -C "$R" commit -qam "main: a"
git -C "$R" checkout -q feature
run --base main
[ "$(status_of --base main)" = FAIL ] && ok "overlap: FAIL recorded" || bad "status: $(status_of --base main)"
run --base nonexistent
[ "$(status_of)" = SKIP ] && ok "cannot check: SKIP recorded" || bad "status: $(status_of)"
[ "$RC" = 0 ] && ok "a SKIP still exits 0" || bad "skip rc=$RC"

echo "B9 sos:ship runs it before pushing; cycle stealth and the Stop hook carry the boundaries"
SHIP="$PLUGIN/skills/ship/SKILL.md"
CYCLE="$PLUGIN/skills/cycle/SKILL.md"
grep -q 'stale-branch.sh' "$SHIP" && ok "ship names stale-branch.sh" || bad "ship does not run the check"
grep -q 'rebase' "$SHIP" && ok "ship says rebase on overlap" || bad "ship has no rebase step"
grep -q '1~7단계' "$SHIP" && ok "ship reruns steps 1-7 (comment check, review and evidence included) after rebase" || bad "ship does not rerun the review"
grep -q '8단계를 다시' "$SHIP" && ok "ship reruns the overlap check before pushing" || bad "ship does not recheck the overlap"
grep -q '^5\. \*\*주석 검사' "$SHIP" && grep -q '^6\. \*\*독립 리뷰' "$SHIP" && grep -q '^7\. \*\*증거' "$SHIP" && grep -q '^8\. \*\*겹침 검사' "$SHIP" \
  && ok "ship order: test weakening, comment check, review, evidence, overlap" || bad "ship step order changed"
grep -q 'comment-check.py' "$SHIP" && ok "ship names comment-check.py" || bad "ship does not run the comment check"
grep -q 'rebase --abort' "$SHIP" && grep -q 'merge --abort' "$SHIP" && ok "ship aborts a conflicted rebase/merge" || bad "ship leaves a conflicted rebase"
grep -q -- '--abort' "$CYCLE" && ok "cycle stealth aborts on conflict" || bad "cycle stealth does not abort"
grep -q 'stale-branch.sh\|겹침' "$CYCLE" && ok "cycle stealth mentions the overlap check" || bad "cycle stealth silent on overlap"
for w in 'MCP' 'ai-ready' '명령으로 실행하지'; do
  grep -q "$w" "$CYCLE" && ok "cycle stealth boundary: $w" || bad "cycle stealth lacks boundary: $w"
  grep -q "$w" "$PLUGIN/hooks/stealth_loop.py" && ok "Stop hook boundary: $w" || bad "Stop hook lacks boundary: $w"
done

summary
