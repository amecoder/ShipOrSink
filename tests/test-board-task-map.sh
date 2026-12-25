#!/usr/bin/env bash
# The work board's task map and keyword lines (docs/features/2026-12-24_board-task-map).
#   bash tests/test-board-task-map.sh          # every section
#   bash tests/test-board-task-map.sh AC-04    # one AC: exit 0 only when that AC's checks pass, 2 for an unknown AC
# A mod AC passes when the mod's tests print at least the listed number of `(pass) TC-0NN-` lines and no
# `(fail) TC-0NN-` line: the count keeps a test from passing an AC by being deleted.
# Needs the `claude` CLI (claude plugin test).
# shellcheck source=tests/_lib.sh
. "$(dirname "$0")/_lib.sh"
BOARD="$ROOT/plugins/sos-board"
# claude plugin test reads the real config; the mod's tests stub every engine call, so the developer's own is fine.
unset CLAUDE_CONFIG_DIR

# AC -> how many TC lines of that AC the mod's tests must pass (DESIGN.md 「tests/test-board-task-map.sh」).
declare -A NEED=(
  [AC-01]=4 [AC-02]=5 [AC-04]=2 [AC-05]=8 [AC-06]=5 [AC-07]=3 [AC-08]=1
  [AC-10]=2 [AC-11]=8 [AC-12]=1 [AC-13]=4 [AC-14]=2 [AC-15]=2 [AC-16]=5 [AC-17]=5
  [AC-18]=4 [AC-19]=6 [AC-20]=3 [AC-21]=6 [AC-22]=3 [AC-23]=2 [AC-24]=3
  [AC-25]=6 [AC-26]=6 [AC-27]=8 [AC-28]=7 [AC-29]=6 [AC-30]=4
)
# ACs checked by a shell section below; the others of the feature land with their task.
SHELL_ACS=(AC-03)

MOD_OUT=""
MOD_RC=0
mod_tests() {  # run the mod's tests once per call of this script
  if [ -z "$MOD_OUT" ]; then
    if ! command -v claude >/dev/null 2>&1; then MOD_OUT="(no claude CLI)"; MOD_RC=127; return; fi
    MOD_OUT="$(cd "$ROOT" && claude plugin test plugins/sos-board 2>&1)"
    MOD_RC=$?
  fi
}

mod_ac() {  # mod_ac AC-NN
  local ac=$1 tc passed failed
  tc="TC-0${ac#AC-}-"
  mod_tests
  # A TC number is counted once, however many tests carry it.
  passed="$(grep -o "^(pass) TC-[0-9]*-[0-9]*" <<<"$MOD_OUT" | grep "$tc" | sort -u | grep -c .)"
  failed="$(grep -c "^(fail) $tc" <<<"$MOD_OUT")"
  # Another AC's failing test also makes the run exit 1: only a run without its pass/fail summary is broken.
  if [ "$MOD_RC" -ne 0 ] && ! grep -Eq '^ *[0-9]+ fail$' <<<"$MOD_OUT"; then
    bad "$ac: the mod's tests did not run (exit $MOD_RC)"
  elif [ "$failed" -eq 0 ] && [ "$passed" -ge "${NEED[$ac]}" ]; then
    ok "$ac: $passed of ${NEED[$ac]} TC lines pass, none fail"
  else
    bad "$ac: $passed of ${NEED[$ac]} TC lines pass, $failed fail"
  fi
}

ac_03() {
  echo "== AC-03 file sizes"
  local f n over=0 seen=0
  # awk counts a last line without a newline too; find reaches files in subfolders.
  while IFS= read -r -d '' f; do
    seen=$((seen + 1))
    n="$(awk 'END { print NR }' "$f")"
    if [ "$n" -gt 800 ]; then bad "AC-03: ${f#"$ROOT"/} has $n lines (over 800)"; over=1; fi
  done < <(find "$BOARD/hooks" "$ROOT/plugins/sos-marks/hooks" -type f \( -name '*.ts' -o -name '*.tsx' \) -print0)
  # No file read means the folders were not found, not that every file is small.
  if [ "$seen" -eq 0 ]; then bad "AC-03: no hooks file was found to count"
  elif [ "$over" -eq 0 ]; then ok "AC-03: every hooks file ($seen) is within 800 lines"; fi
  n="$(awk 'END { print NR }' "$BOARD/hooks/view.tsx")"
  if [ "$n" -le 478 ]; then ok "AC-03: view.tsx has $n lines (no more than 478)"; else bad "AC-03: view.tsx grew to $n lines (over 478)"; fi
}

run_ac() {  # run_ac AC-NN; returns 2 for an AC this script does not know
  local ac=$1 s
  for s in "${SHELL_ACS[@]}"; do
    if [ "$s" = "$ac" ]; then "ac_${ac#AC-}"; return 0; fi
  done
  if [ -n "${NEED[$ac]:-}" ]; then echo "== $ac"; mod_ac "$ac"; return 0; fi
  return 2
}

if [ $# -gt 0 ]; then
  run_ac "$1" || { echo "unknown AC: $1" >&2; exit 2; }
  summary
  exit $?
fi
for ac in "${SHELL_ACS[@]}" $(printf '%s\n' "${!NEED[@]}" | sort -V); do run_ac "$ac"; done
summary
