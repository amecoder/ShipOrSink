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
  for f in CLAUDE.md HANDOFF.md; do
    [ "$(printf '%s' "$out" | grep -c "생성: $f")" = 1 ] && ok "$level dry-run lists $f once" \
      || bad "$level dry-run lists $f more than once"
  done
  bash "$APPLY" --yes --level "$level" --lang python --target "$E" </dev/null >/dev/null 2>&1
  [ -s "$E/CLAUDE.md" ] && [ -s "$E/HANDOFF.md" ] && ok "$level empty repo: both files made" || bad "$level empty repo: missing files"
  [ -d "$E/docs/adr" ] && [ -d "$E/docs/features" ] && ok "$level empty repo: docs/adr and docs/features made" || bad "$level: docs folders missing"
  if [ "$level" = slim ]; then
    grep -q '@AGENTS.md' "$E/CLAUDE.md" && bad "slim CLAUDE.md imports AGENTS.md it does not install" || ok "slim CLAUDE.md has no AGENTS.md import"
  fi
  grep -qE '^(CLAUDE|HANDOFF)\.md' "$E/.dev-standards.manifest" && bad "$level: start files tracked in the manifest" \
    || ok "$level: start files not in the manifest"
  printf '\n- project note\n' >>"$E/CLAUDE.md"
  rm "$E/HANDOFF.md"
  out="$(bash "$APPLY" --check --target "$E" </dev/null 2>&1)"
  expect "$level --check exit 0 after editing CLAUDE.md and removing HANDOFF.md" 0 "$?"
  printf '%s' "$out" | grep -qE '(MODIFIED|MISSING|OUTDATED).*(CLAUDE|HANDOFF)' && bad "$level --check reports start files: $out" \
    || ok "$level --check says nothing about the start files"
  rm -rf "$E"

  K="$(mk_repo)"
  printf '# mine\nkeep me\n' >"$K/CLAUDE.md"
  printf '# my handoff\n' >"$K/HANDOFF.md"
  sum_before="$(cat "$K/CLAUDE.md" "$K/HANDOFF.md" | shasum)"
  out="$(bash "$APPLY" --dry-run --yes --level "$level" --lang python --target "$K" </dev/null 2>&1)"
  printf '%s' "$out" | grep -q '유지 (이미 있음): CLAUDE.md' && ok "$level dry-run says CLAUDE.md is kept" || bad "$level dry-run: no keep line"
  printf '%s' "$out" | grep -qE '업데이트: (CLAUDE|HANDOFF)\.md' && bad "$level dry-run also says it updates a start file" \
    || ok "$level dry-run does not also update the start files"
  # interactive run without --yes: no overwrite question may come (answer y to anything)
  yes y 2>/dev/null | bash "$APPLY" --level "$level" --lang python --target "$K" >/dev/null 2>&1
  [ "$(cat "$K/CLAUDE.md" "$K/HANDOFF.md" | shasum)" = "$sum_before" ] \
    && ok "$level existing repo: both files byte for byte" || bad "$level existing repo: files changed"
  # the run must have gone past the templates step, or the byte check proves nothing
  [ -f "$K/.dev-standards.manifest" ] && ok "$level interactive run wrote the manifest" || bad "$level interactive run stopped early"
  if [ "$level" = standard ]; then
    [ -f "$K/AGENTS.md" ] && ok "standard interactive run reached the templates step" || bad "standard interactive run never reached templates"
  fi
  rm -rf "$K"
done

echo "S6 a dangling symlink named CLAUDE.md is left alone"
L="$(mk_repo)"
ln -s missing-target.md "$L/CLAUDE.md"
bash "$APPLY" --yes --level slim --lang python --target "$L" </dev/null >/dev/null 2>&1
[ -L "$L/CLAUDE.md" ] && [ ! -e "$L/missing-target.md" ] && ok "symlink kept, target not created" || bad "symlink followed or replaced"
[ -s "$L/HANDOFF.md" ] && ok "the run went on and made HANDOFF.md" || bad "the run stopped at the symlink"
rm -rf "$L"

echo "S7 a manifest from an older sos that tracks CLAUDE.md and HANDOFF.md is cleaned on the next apply"
O="$(mk_repo)"
bash "$APPLY" --only templates --pick claude-md,handoff --yes --level standard --lang python --target "$O" </dev/null >/dev/null 2>&1
grep -qE '^CLAUDE\.md' "$O/.dev-standards.manifest" && grep -qE '^HANDOFF\.md' "$O/.dev-standards.manifest" \
  && ok "setup: old-style manifest rows present" || bad "setup: could not make old-style rows"
rm "$O/HANDOFF.md"
bash "$APPLY" --check --target "$O" </dev/null >/dev/null 2>&1
expect "old manifest: --check fails before the apply (MISSING HANDOFF.md)" 1 "$?"
sum_claude="$(shasum <"$O/CLAUDE.md")"
bash "$APPLY" --dry-run --yes --level standard --lang python --target "$O" </dev/null >/dev/null 2>&1
grep -qE '^HANDOFF\.md' "$O/.dev-standards.manifest" && ok "dry-run leaves the manifest alone" || bad "dry-run changed the manifest"
bash "$APPLY" --yes --level standard --lang python --target "$O" </dev/null >/dev/null 2>&1
grep -qE '^(CLAUDE|HANDOFF)\.md' "$O/.dev-standards.manifest" && bad "old rows still in the manifest" || ok "old rows removed from the manifest"
[ "$(shasum <"$O/CLAUDE.md")" = "$sum_claude" ] && ok "CLAUDE.md kept byte for byte" || bad "CLAUDE.md changed"
out="$(bash "$APPLY" --check --target "$O" </dev/null 2>&1)"
expect "old manifest: --check exit 0 after the apply" 0 "$?"
rm -rf "$O"

echo "S8 --only templates without --pick still makes the start files, untracked"
T="$(mk_repo)"
bash "$APPLY" --only templates --yes --level standard --lang python --target "$T" </dev/null >/dev/null 2>&1
[ -s "$T/CLAUDE.md" ] && [ -s "$T/HANDOFF.md" ] && ok "--only templates made both files" || bad "--only templates made no start files"
grep -qE '^(CLAUDE|HANDOFF)\.md' "$T/.dev-standards.manifest" && bad "--only templates tracked the start files" \
  || ok "--only templates left them out of the manifest"
rm -rf "$T"
summary
