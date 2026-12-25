#!/usr/bin/env bash
# Lint-rule promotion (PR 3 of the review-reduction plan): a learning that comes back in a second PR
# and that a machine can catch becomes one lint-rule candidate; after promotion it never comes back.
# Plan: docs/plans/2026-12-19_사람-PR-검토-줄이기-계획.md 「가설과 검증 (빈칸 1)」 ②.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
LEARN="$PLUGIN/scripts/sos_learning.py"
[ -f "$LEARN" ] || { echo "  FAIL sos_learning.py missing: $LEARN"; echo "PASS=0 FAIL=1"; exit 1; }

W="$(mktemp -d "${TMPDIR:-/tmp}/sos-learn.XXXXXX")"
trap 'rm -rf "$W"' EXIT
cd "$W" || exit 99
CAND="docs/solutions/LINT-CANDIDATES.md"
DOC="docs/solutions/debugging/empty-catch-hides-timeout.md"

rec() { OUT="$(python3 "$LEARN" "$@" 2>&1)"; RC=$?; }
seen() { sed -n 's/^seen: //p' "$DOC"; }
candidates() { [ -f "$CAND" ] && grep -c '^| empty-catch-hides-timeout |' "$CAND" || echo 0; }

echo "L1 first occurrence: no file yet, NEW (exit 3); the caller writes it with seen 1"
rec record empty-catch-hides-timeout --pr 11
expect "NEW exit" 3 "$RC"
[ "$OUT" = "NEW" ] && ok "says NEW" || bad "output: $OUT"
mkdir -p docs/solutions/debugging
cat >"$DOC" <<'EOF'
---
title: Do not leave a catch block empty around network calls
date: 2026-12-21
category: docs/solutions/debugging/
problem_type: bug
seen: 1
seen_in: [11]
lintable: true
---

# Do not leave a catch block empty around network calls
EOF
[ "$(seen)" = "1" ] && ok "seen 1" || bad "seen: $(seen)"
[ "$(candidates)" = "0" ] && ok "no candidate yet" || bad "candidates: $(candidates)"

echo "L2 the same PR reported twice (review and done.sh): still seen 1"
rec record empty-catch-hides-timeout --pr 11
expect "SAME exit" 0 "$RC"
[ "$OUT" = "SAME" ] && ok "says SAME" || bad "output: $OUT"
[ "$(seen)" = "1" ] && ok "still seen 1" || bad "seen: $(seen)"
[ "$(candidates)" = "0" ] && ok "still no candidate" || bad "candidates: $(candidates)"

echo "L3 a second PR: seen 2 and exactly one candidate row"
rec record empty-catch-hides-timeout --pr 12
expect "candidate exit" 0 "$RC"
[ "$OUT" = "CANDIDATE empty-catch-hides-timeout" ] && ok "says CANDIDATE" || bad "output: $OUT"
[ "$(seen)" = "2" ] && ok "seen 2" || bad "seen: $(seen)"
grep -q '^seen_in: \[11, 12\]$' "$DOC" && ok "seen_in has both PRs" || bad "seen_in: $(grep seen_in "$DOC")"
[ "$(candidates)" = "1" ] && ok "one candidate" || bad "candidates: $(candidates)"
grep -q '| #11, #12 | candidate |' "$CAND" && ok "row lists the PRs" || bad "row: $(cat "$CAND")"
grep -q '^# Do not leave a catch block empty' "$DOC" && ok "body kept" || bad "body lost"
# the row was written but the learning file was not (a failed write): the retry still reports the candidate
cp "$DOC" "$W/doc.after"
sed -i.bak 's/^seen: 2$/seen: 1/; s/^seen_in: \[11, 12\]$/seen_in: [11]/' "$DOC" && rm -f "$DOC.bak"
rec record empty-catch-hides-timeout --pr 12
[ "$OUT" = "CANDIDATE empty-catch-hides-timeout" ] && ok "retry after a failed write still says CANDIDATE" || bad "retry: $OUT"
[ "$(candidates)" = "1" ] && ok "retry adds no second row" || bad "candidates: $(candidates)"
cmp -s "$DOC" "$W/doc.after" && ok "retry lands on the same file" || bad "doc: $(cat "$DOC")"

echo "L4 promoted, then a third PR: candidate count stays 1, no new candidate"
rec promote empty-catch-hides-timeout --rule no-empty-catch-kotlin
expect "promote exit" 0 "$RC"
grep -q '^promoted_to: no-empty-catch-kotlin$' "$DOC" && ok "promoted_to written" || bad "doc: $(cat "$DOC")"
grep -q '| promoted | no-empty-catch-kotlin |' "$CAND" && ok "row marked promoted" || bad "row: $(cat "$CAND")"
rec record empty-catch-hides-timeout --pr 13
[ "$OUT" = "SEEN 3" ] && ok "counted, not offered again" || bad "output: $OUT"
[ "$(candidates)" = "1" ] && ok "still one candidate row" || bad "candidates: $(candidates)"

echo "L5 not lintable: seen 2 gives no candidate"
OTHER="docs/solutions/conventions/name-flags-after-intent.md"
mkdir -p docs/solutions/conventions
printf -- '---\ntitle: Name flags after intent\nseen: 1\nseen_in: [20]\nlintable: false\n---\n' >"$OTHER"
rec record name-flags-after-intent --pr 21
[ "$OUT" = "SEEN 2" ] && ok "seen 2, no candidate" || bad "output: $OUT"
grep -q 'name-flags-after-intent' "$CAND" && bad "offered a non-lintable learning" || ok "no row"

echo "L6 bad input: exit 2 and nothing written"
rec record 'Bad Slug' --pr 1
expect "bad slug" 2 "$RC"
rec record empty-catch-hides-timeout
expect "missing --pr" 2 "$RC"
printf -- 'no frontmatter\n' >docs/solutions/debugging/broken.md
rec record broken --pr 5
expect "no frontmatter" 2 "$RC"
mkdir -p docs/solutions/best-practices && cp "$DOC" docs/solutions/best-practices/empty-catch-hides-timeout.md
rec record empty-catch-hides-timeout --pr 14
expect "slug in two places" 2 "$RC"
[ "$(seen)" = "3" ] && ok "nothing written on error" || bad "seen: $(seen)"
rm docs/solutions/best-practices/empty-catch-hides-timeout.md

echo "L7 review: a block-list seen_in is refused before anything is written; an indented --- is not the end"
BL="docs/solutions/debugging/block-list.md"
printf -- '---\ntitle: x\nseen: 1\nseen_in:\n  - 11\nlintable: true\n---\nbody\n' >"$BL"
cp "$BL" "$W/block-list.before"
rec record block-list --pr 11
expect "block list refused" 2 "$RC"
cmp -s "$BL" "$W/block-list.before" && ok "file untouched" || bad "file changed: $(cat "$BL")"
IND="docs/solutions/debugging/indented.md"
printf -- '---\ntitle: x\nnote: |\n  a\n  ---\n  b\nseen: 1\nseen_in: [30]\nlintable: false\n---\nbody\n' >"$IND"
rec record indented --pr 31
[ "$OUT" = "SEEN 2" ] && ok "fields after an indented --- are read" || bad "output: $OUT"
[ "$(grep -c '^seen:' "$IND")" = 1 ] && ok "no duplicate seen line" || bad "doc: $(cat "$IND")"

summary
