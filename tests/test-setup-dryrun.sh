#!/usr/bin/env bash
# H3: sos:setup's pre-approval steps (--check, --dry-run) write nothing to the target repo.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
APPLY="$PLUGIN/standards/apply.sh"
[ -f "$APPLY" ] || { echo "  FAIL apply.sh missing"; echo "PASS=0 FAIL=1"; exit 1; }

R="$(mk_repo)"
printf '[project]\nname = "demo"\nversion = "0.1.0"\n' > "$R/pyproject.toml"
git -C "$R" add -A && git -C "$R" commit -qm init
snapshot() { (cd "$R" && find . -path ./.git -prune -o -print | LC_ALL=C sort | xargs -I{} sh -c 'if [ -f "{}" ]; then shasum "{}"; else echo "{}"; fi'); }
before="$(snapshot)"

echo "S1 --check on a fresh repo reports, writes nothing"
bash "$APPLY" --check --target "$R" </dev/null >/dev/null 2>&1
rc=$?
[ "$rc" -ne 0 ] && ok "--check exit non-zero without manifest (rc=$rc)" || bad "--check exit 0 on fresh repo"
[ "$(snapshot)" = "$before" ] && ok "--check wrote nothing" || bad "--check changed files"

echo "S2 --dry-run for each level writes nothing"
for level in slim standard; do
  out="$(bash "$APPLY" --dry-run --yes --level "$level" --lang python --target "$R" </dev/null 2>&1)"
  rc=$?
  [ "$rc" -eq 0 ] && ok "dry-run $level exit 0" || bad "dry-run $level exit $rc: $(printf '%s' "$out" | tail -3)"
  [ "$(snapshot)" = "$before" ] && ok "dry-run $level wrote nothing" || bad "dry-run $level changed files"
done

echo "S3 real apply (after approval) does write"
bash "$APPLY" --yes --level slim --lang python --target "$R" </dev/null >/dev/null 2>&1
[ "$(snapshot)" != "$before" ] && ok "apply wrote files" || bad "apply wrote nothing"
bash "$APPLY" --check --target "$R" </dev/null >/dev/null 2>&1
expect "--check exit 0 right after apply" 0 "$?"

echo "S4 setup skill asks about the import-linter placeholder for python (B9)"
SKILL="$PLUGIN/skills/setup/SKILL.md"
grep -q 'root_package = "app"' "$SKILL" && ok "skill names the placeholder" || bad "skill does not mention root_package placeholder"
grep -q '\[tool.importlinter\]' "$SKILL" && ok "skill offers removing [tool.importlinter]" || bad "skill does not offer removing [tool.importlinter]"

rm -rf "$R"

echo "S5 setup step 0: CLAUDE.md and HANDOFF.md are made when missing and kept byte for byte when present"
for level in slim standard; do
  E="$(mk_repo)"
  out="$(bash "$APPLY" --dry-run --yes --level "$level" --lang python --target "$E" </dev/null 2>&1)"
  printf '%s' "$out" | grep -q '생성: CLAUDE.md' && printf '%s' "$out" | grep -q '생성: HANDOFF.md' \
    && ok "$level dry-run lists CLAUDE.md and HANDOFF.md" || bad "$level dry-run does not list them"
  bash "$APPLY" --yes --level "$level" --lang python --target "$E" </dev/null >/dev/null 2>&1
  [ -s "$E/CLAUDE.md" ] && [ -s "$E/HANDOFF.md" ] && ok "$level empty repo: both files made" || bad "$level empty repo: missing files"
  [ -d "$E/docs/adr" ] && [ -d "$E/docs/features" ] && ok "$level empty repo: docs/adr and docs/features made" || bad "$level: docs folders missing"
  if [ "$level" = slim ]; then
    grep -q '@AGENTS.md' "$E/CLAUDE.md" && bad "slim CLAUDE.md imports AGENTS.md it does not install" || ok "slim CLAUDE.md has no AGENTS.md import"
  fi
  printf '\n- project note\n' >>"$E/CLAUDE.md"
  bash "$APPLY" --check --target "$E" </dev/null >/dev/null 2>&1
  expect "$level --check exit 0 after editing CLAUDE.md" 0 "$?"
  rm -rf "$E"

  K="$(mk_repo)"
  printf '# mine\nkeep me\n' >"$K/CLAUDE.md"
  printf '# my handoff\n' >"$K/HANDOFF.md"
  sum_before="$(cat "$K/CLAUDE.md" "$K/HANDOFF.md" | shasum)"
  out="$(bash "$APPLY" --dry-run --yes --level "$level" --lang python --target "$K" </dev/null 2>&1)"
  printf '%s' "$out" | grep -q '유지 (이미 있음): CLAUDE.md' && ok "$level dry-run says CLAUDE.md is kept" || bad "$level dry-run: no keep line"
  bash "$APPLY" --yes --level "$level" --lang python --target "$K" </dev/null >/dev/null 2>&1
  [ "$(cat "$K/CLAUDE.md" "$K/HANDOFF.md" | shasum)" = "$sum_before" ] \
    && ok "$level existing repo: both files byte for byte" || bad "$level existing repo: files changed"
  rm -rf "$K"
done
summary
