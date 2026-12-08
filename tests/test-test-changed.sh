#!/usr/bin/env bash
# scripts/test_changed.py: pick only the tests related to the changed files.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
TC="$ROOT/scripts/test_changed.py"
[ -f "$TC" ] || { echo "  FAIL missing: $TC"; echo "PASS=0 FAIL=1"; exit 1; }

R="$(mk_repo)"; trap 'rm -rf "$R"' EXIT
mkdir -p "$R/tests" "$R/plugins/sos/scripts" "$R/plugins/sos/standards/python" "$R/docs" "$R/.github/workflows"
printf 'MARKDOWNLINT_CLI2_VERSION: "0.23.2"\n' > "$R/.github/workflows/ci.yml"
printf 'ok() { :; }\n' > "$R/tests/_lib.sh"
printf 'load helpers\n' > "$R/tests/helpers.bash"
printf 'python3 "$PLUGIN/scripts/foo.py"\n' > "$R/tests/test-foo.sh"
printf 'bash "$PLUGIN/scripts/user.py"\n' > "$R/tests/test-user.sh"
printf 'echo other\n' > "$R/tests/test-other.sh"
printf '@test x { grep ruff.toml; }\n' > "$R/tests/lint.bats"
printf '@test y { true; }\n' > "$R/tests/enforcement-python.bats"
printf '@test z { true; }\n' > "$R/tests/enforcement-pythonish.bats"
printf 'x = 1\n' > "$R/plugins/sos/scripts/foo.py"
printf 'from foo import x\n' > "$R/plugins/sos/scripts/user.py"
printf 'y = 2\n' > "$R/plugins/sos/scripts/lonely.py"
printf '[tool]\n' > "$R/plugins/sos/standards/python/ruff.toml"
git -C "$R" add -A && git -C "$R" commit -qm base && git -C "$R" branch -q base
git -C "$R" checkout -qb work

pick() { python3 "$TC" --root "$R" --base base --list; }
has() { printf '%s' "$OUT" | grep "^$1" | grep -qw -- "$2"; }

echo "T1 a changed module selects its tests and its importers' tests"
echo 'x = 2' > "$R/plugins/sos/scripts/foo.py"
OUT="$(pick)"; RC=$?
expect "--list exits 0" 0 "$RC"
has '셸 테스트' test-foo.sh && ok "selects the test naming foo.py" || bad "no test-foo.sh: $OUT"
has '셸 테스트' test-user.sh && ok "selects the test of a file importing foo" || bad "no test-user.sh: $OUT"
has '셸 테스트' test-other.sh && bad "selected an unrelated test" || ok "leaves unrelated tests out"
printf '%s' "$OUT" | grep -q '^bats 0개' && ok "no bats for a script change" || bad "bats: $OUT"
git -C "$R" checkout -q -- .

echo "T2 uncommitted, untracked, and committed changes all count"
git -C "$R" commit -q --allow-empty -m noop
echo 'y = 3' > "$R/plugins/sos/scripts/lonely.py"
OUT="$(pick)"
printf '%s' "$OUT" | grep -q '경고: plugins/sos/scripts/lonely.py' && ok "warns about a file no test mentions" || bad "no warning: $OUT"
git -C "$R" checkout -q -- .
echo 'z' > "$R/tests/test-new.sh"
OUT="$(pick)"
has '셸 테스트' test-new.sh && ok "an untracked test runs itself" || bad "untracked: $OUT"
rm "$R/tests/test-new.sh"
echo 'x = 9' > "$R/plugins/sos/scripts/foo.py"; git -C "$R" commit -qam "edit foo"
OUT="$(pick)"
has '셸 테스트' test-foo.sh && ok "a committed change counts" || bad "committed: $OUT"
git -C "$R" reset -q --hard base

echo "T3 shared helpers and standards"
echo '# c' >> "$R/tests/_lib.sh"
OUT="$(pick)"
printf '%s' "$OUT" | grep -q '^셸 테스트 3개' && ok "_lib.sh runs every shell test" || bad "_lib: $OUT"
git -C "$R" checkout -q -- .
echo '# c' >> "$R/tests/helpers.bash"
OUT="$(pick)"
printf '%s' "$OUT" | grep -q '^bats 3개' && ok "helpers.bash runs every bats" || bad "helpers: $OUT"
git -C "$R" checkout -q -- .
echo 'line-length = 99' >> "$R/plugins/sos/standards/python/ruff.toml"
OUT="$(pick)"
has 'bats' lint.bats && ok "a standards file selects the bats naming it" || bad "lint.bats: $OUT"
has 'bats' enforcement-python.bats && ok "a standards file selects its language bats" || bad "lang bats: $OUT"
has 'bats' enforcement-pythonish.bats && bad "matched a longer language name" || ok "language match is a whole word"
git -C "$R" checkout -q -- .

echo "T4 markdown"
echo '# doc' > "$R/docs/note.md"; echo '# readme' > "$R/plugins/sos/standards/python/README.md"
OUT="$(pick)"
has 'markdownlint' docs/note.md && ok "a changed .md is linted" || bad "md: $OUT"
printf '%s' "$OUT" | grep -q '경고: docs/note.md' && bad "warned about a doc" || ok "docs need no test"
has 'bats' enforcement-python.bats && ok "a standards README still selects its language bats" || bad "readme: $OUT"
rm -rf "$R/docs/note.md" "$R/plugins/sos/standards/python/README.md"

echo "T5 running"
echo 'exit 3' > "$R/tests/test-foo.sh"; git -C "$R" commit -qam "failing test"
OUT="$(python3 "$TC" --root "$R" --base base 2>&1)"; RC=$?
expect "a failing selected test fails the run" 1 "$RC"
printf '%s' "$OUT" | grep -q '실패: test-foo.sh' && ok "names the failing test" || bad "message: $OUT"
git -C "$R" reset -q --hard base
echo 'exit 0' > "$R/tests/test-foo.sh"
OUT="$(python3 "$TC" --root "$R" --base base 2>&1)"; RC=$?
expect "passing selected tests pass" 0 "$RC"
OUT="$(python3 "$TC" --root "$R" --base nope --list 2>&1)"; RC=$?
expect "an unknown base fails loudly" 1 "$RC"

echo "T6 the repo rule points at it"
grep -q 'test_changed.py' "$ROOT/CLAUDE.md" && ok "CLAUDE.md names test_changed.py" || bad "CLAUDE.md lacks it"
grep -q '머지 직전' "$ROOT/CLAUDE.md" && ok "CLAUDE.md keeps the full run before merge" || bad "CLAUDE.md lacks the full run"

echo "T7 sos TDD steps and quick mode run related tests, the full suite stays at ship"
TDD="$PLUGIN/references/implement-tdd.md"; QM="$PLUGIN/references/quick-mode.md"
grep -q '관련 테스트만\*\* 실행하여' "$TDD" && ok "RED runs related tests" || bad "RED wording"
grep -q '모든 테스트를 실행' "$TDD" && bad "TDD still runs every test" || ok "TDD no longer runs every test"
grep -q '반복마다 전체 테스트를 돌리지 않는다' "$QM" && ok "quick mode loop runs related tests" || bad "quick mode wording"
grep -q '전체 테스트' "$PLUGIN/skills/ship/SKILL.md" && ok "ship keeps the full run" || bad "ship lost the full run"

summary
