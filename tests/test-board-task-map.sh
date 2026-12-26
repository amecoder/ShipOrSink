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
SHELL_ACS=(AC-03 AC-08 AC-09 AC-12 AC-31 AC-32 AC-35)
STYLE="$ROOT/plugins/sos/output-styles/beginner-friendly.md"
W="$(mktemp -d "${TMPDIR:-/tmp}/sos-board-map.XXXXXX")" || exit 99
trap 'rm -rf "$W"' EXIT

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
  passed="$(grep -oE '^\(pass\) TC-[0-9]+-[0-9]+' <<<"$MOD_OUT" | grep "$tc" | sort -u | grep -c .)"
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
  local f n dir over=0 seen
  # Each folder is counted on its own: one missing folder must not hide behind the other's files.
  for dir in "$BOARD/hooks" "$ROOT/plugins/sos-marks/hooks"; do
    seen=0
    if [ ! -d "$dir" ]; then bad "AC-03: ${dir#"$ROOT"/} is missing"; over=1; continue; fi
    # awk counts a last line without a newline too; find reaches files in subfolders.
    while IFS= read -r -d '' f; do
      seen=$((seen + 1))
      n="$(awk 'END { print NR }' "$f")"
      if [ "$n" -gt 800 ]; then bad "AC-03: ${f#"$ROOT"/} has $n lines (over 800)"; over=1; fi
    done < <(find "$dir" -type f \( -name '*.ts' -o -name '*.tsx' \) -print0)
    if [ "$seen" -eq 0 ]; then bad "AC-03: no hooks file was found in ${dir#"$ROOT"/}"; over=1
    else ok "AC-03: ${dir#"$ROOT"/} has $seen hooks files"; fi
  done
  [ "$over" -eq 0 ] && ok "AC-03: every hooks file is within 800 lines"
  n="$(awk 'END { print NR }' "$BOARD/hooks/view.tsx")"
  if [ "$n" -le 478 ]; then ok "AC-03: view.tsx has $n lines (no more than 478)"; else bad "AC-03: view.tsx grew to $n lines (over 478)"; fi
}

# One assistant reply as a transcript the sos hooks read.
mk_transcript() {  # mk_transcript <file> <reply text>
  python3 - "$1" "$2" <<'PYEOF'
import json, sys
rows = [
    {"type": "user", "message": {"role": "user", "content": "앞 질문"}},
    {"type": "assistant", "message": {"id": "msg_1", "content": [{"type": "text", "text": sys.argv[2]}]}},
]
open(sys.argv[1], "w", encoding="utf-8").write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
PYEOF
}
# The hooks read options from settings.json: these checks must not meet the developer's own.
HOOK_ENV=(env CLAUDE_CONFIG_DIR=/nonexistent/sos-test-config CLAUDE_CODE_ENTRYPOINT=cli
          "CLAUDE_PLUGIN_ROOT=$ROOT/plugins/sos" "CLAUDE_PLUGIN_DATA=$W/data")
shape() {  # shape <reply>: the decision-shape notice for that reply, in SHAPE_OUT
  mk_transcript "$W/shape.jsonl" "$1"
  SHAPE_OUT="$(printf '{"hook_event_name":"UserPromptSubmit","prompt":"다음","transcript_path":"%s"}' "$W/shape.jsonl" \
    | "${HOOK_ENV[@]}" CLAUDE_PLUGIN_OPTION_DECISION_SHAPE=true bash "$ROOT/plugins/sos/hooks/decision-shape.sh" 2>/dev/null)"
  SHAPE_RC=$?
  # The hook writes JSON with \uXXXX escapes: read the words back out.
  SHAPE_OUT="$(jq -r '.. | strings' <<<"$SHAPE_OUT" 2>/dev/null || printf '%s' "$SHAPE_OUT")"
}
GATE_N=0
gate() {  # gate <reply> [prompt]: the restate gate's state after <prompt> (default 응) answers <reply>
  GATE_N=$((GATE_N + 1))
  local s="map$GATE_N" in
  mk_transcript "$W/gate$GATE_N.jsonl" "$1"
  in="$(jq -nc --arg s "$s" --arg p "${2:-응}" --arg t "$W/gate$GATE_N.jsonl" \
    '{hook_event_name:"UserPromptSubmit",session_id:$s,prompt:$p,transcript_path:$t}')"
  GATE_OUT="$("${HOOK_ENV[@]}" CLAUDE_PLUGIN_OPTION_RESTATE_GATE=true CLAUDE_PLUGIN_OPTION_APPROVAL_WORDS= \
    bash "$ROOT/plugins/sos/hooks/restate-gate.sh" prompt <<<"$in" 2>/dev/null)"
  GATE_OUT="$(jq -r '.. | strings' <<<"$GATE_OUT" 2>/dev/null || printf '%s' "$GATE_OUT")"
  GATE_STATE="$(jq -r '.state // "?"' "$W/data/restate-gate/$s.json" 2>/dev/null || echo none)"
}
# Over 40 characters: the shape check reads no shorter body, so a shorter one would pass by itself.
REPORT='작업 현황 패널의 열쇠말 줄 읽기를 끝냈어. 테스트 12개가 모두 통과했고, 바뀐 파일은 세 개야.'
list_with() {  # list_with <state> <indented line>: a report whose one open task carries that line
  printf '%s\n\n---\n\n열린 작업 (이 세션)\n  1. 지금 — 모델을 올릴지 정하기 (%s)\n     %s' "$REPORT" "$1" "$2"
}

ac_08() {
  echo "== AC-08 the output style teaches keyword lines"
  mod_ac AC-08
  local block example
  # The style's code block that holds 「정할 것:」, as the mod test must hold it line for line.
  block="$(awk '/^```/ { if (f) { if (b ~ /정할 것:/) { printf "%s", b; exit } f = 0; b = ""; next } f = 1; next } f { b = b $0 "\n" }' "$STYLE")"
  # STYLE_EXAMPLE alone, from its opening backtick to the closing one: other constants may hold the same lines.
  example="$(awk '/^const STYLE_EXAMPLE = `/ { f = 1; sub(/^const STYLE_EXAMPLE = `/, "") } f { if (sub(/`$/, "")) { print; exit } print }' "$BOARD/hooks/keys.test.ts")"
  if [ -z "$block" ]; then bad "AC-08: the style has no code block with 정할 것:"
  elif [ "$example" = "$block" ]; then ok "AC-08 the style's example block is the one the mod test reads"
  else bad "AC-08: STYLE_EXAMPLE in keys.test.ts differs from the style's block"; fi
  if bash "$ROOT/tests/test-output-style.sh" >"$W/style.log" 2>&1; then ok "AC-08 the output style checks pass"
  else bad "AC-08 the output style checks fail: $(grep FAIL "$W/style.log" | head -3)"; fi
}

ac_09() {
  echo "== AC-09 keyword lines leave the two hooks as they were"
  shape "$(list_with '결정 대기' '정할 것: 5.6으로 올릴지 / 추천: 올린다 — 같은 값에 성능이 높아')"
  if [ "$SHAPE_RC" -eq 0 ] && [ -z "$SHAPE_OUT" ]; then ok "AC-09 keyword lines alone raise no shape notice"
  else bad "AC-09 keyword lines alone raised a notice (rc=$SHAPE_RC): ${SHAPE_OUT:0:200}"; fi
  # The hook skips a body under 40 characters, so the body is a full report.
  shape "$(printf '새 모델이 나왔어. 값은 같고 성능은 더 높다고 해. 메인 모델을 올릴지 어느 쪽으로 할지 정해 줘.\n\n---\n\n열린 작업 (이 세션)\n  1. 지금 — 모델을 올릴지 정하기 (결정 대기)\n     추천: 올린다\n  2. 지금 — 서버를 옮길지 정하기 (결정 대기)\n     추천: 옮긴다')"
  if grep -q '선택지 목록' <<<"$SHAPE_OUT"; then ok "AC-09 a missing block is still reported beside keyword lines"
  else bad "AC-09 a missing block went unreported (rc=$SHAPE_RC): ${SHAPE_OUT:0:200}"; fi
  gate "$(printf '%s\n\n---\n\n열린 작업 (이 세션)\n  4. 지금 — 넣을지. 추천: 미루기 (결정 대기)' "$REPORT")"
  if [ "$GATE_STATE" = unlocked ]; then ok "AC-09 a marker on the waiting line unlocks as before"
  else bad "AC-09 a marker on the waiting line left the state $GATE_STATE"; fi
}

ac_12() {
  echo "== AC-12 the HANDOFF format note"
  mod_ac AC-12
  local note="$BOARD/HANDOFF-FORMAT.md" word missing=0 block example
  if [ ! -f "$note" ]; then bad "AC-12: ${note#"$ROOT"/} is missing"; return; fi
  for word in '<!-- open-tasks:start -->' 'open-tasks:session id=' '끝난 일 (이 세션) 3' '읽기만'; do
    grep -qF -- "$word" "$note" || { bad "AC-12: the note lacks $word"; missing=1; }
  done
  [ "$missing" -eq 0 ] && ok "AC-12 the format note names the markers, the done block and who writes it"
  # The note's code block that holds open-tasks:start, against FORMAT_EXAMPLE alone, line for line.
  block="$(awk '/^```/ { if (f) { if (b ~ /open-tasks:start/) { printf "%s", b; exit } f = 0; b = ""; next } f = 1; next } f { b = b $0 "\n" }' "$note")"
  example="$(awk '/^const FORMAT_EXAMPLE = `/ { f = 1; sub(/^const FORMAT_EXAMPLE = `/, "") } f { if (sub(/`$/, "")) { print; exit } print }' "$BOARD/hooks/handoff.test.tsx")"
  if [ -z "$block" ]; then bad "AC-12: the note has no code block with open-tasks:start"
  elif [ "$example" = "$block" ]; then ok "AC-12 the note's example block is the one the mod test reads"
  else bad "AC-12: FORMAT_EXAMPLE in handoff.test.tsx differs from the note's block"; fi
}

ac_31() {
  echo "== AC-31 versions and the release record"
  local board marks code sos section first
  board="$(jq -r .version "$BOARD/.claude-plugin/plugin.json")"
  marks="$(jq -r .version "$ROOT/plugins/sos-marks/.claude-plugin/plugin.json")"
  code="$(sed -nE "s/^export const VERSION = '([^']+)'.*/\\1/p" "$ROOT/plugins/sos-marks/hooks/marks.ts")"
  # A is newer than B when A is a plain X.Y.Z release, B sorts first and the two differ: sort -V alone puts
  # 0.12.1-rc.1 and garbage after 0.12.1.
  newer() {
    [[ "$1" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] && [ "$1" != "$2" ] \
      && [ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | head -1)" = "$2" ]
  }
  if [ "$board" = "$marks" ] && [ "$marks" = "$code" ] && newer "$board" 0.12.1; then
    ok "AC-31 both mods and marks.ts say $board, newer than 0.12.1"
  else bad "AC-31: sos-board $board, sos-marks $marks, marks.ts VERSION $code (all the same and newer than 0.12.1)"; fi
  sos="$(jq -r .version "$ROOT/plugins/sos/.claude-plugin/plugin.json")"
  if newer "$sos" 0.13.0; then ok "AC-31 sos says $sos, newer than 0.13.0"
  else bad "AC-31: sos says $sos, not newer than 0.13.0"; fi
  # The release that shipped this feature: a version section newer than 0.13.0 that names both words. A later
  # release (0.14.1, a fix) need not name the feature again; release.bats checks the current version's section.
  first=""
  while read -r v; do
    newer "$v" 0.13.0 || continue
    section="$(awk -v h="## $v (" 'index($0, h) == 1 { f = 1; next } f && /^## / { exit } f' "$ROOT/CHANGELOG.md")"
    if grep -qF '작업 지도' <<<"$section" && grep -qF '열쇠말' <<<"$section"; then first=$v; break; fi
  done < <(sed -nE 's/^## ([0-9]+\.[0-9]+\.[0-9]+) \(.*/\1/p' "$ROOT/CHANGELOG.md")
  if [ -n "$first" ]; then ok "AC-31 the $first section names 작업 지도 and 열쇠말"
  else bad "AC-31: no CHANGELOG version section newer than 0.13.0 names both 작업 지도 and 열쇠말"; fi
  if (cd "$ROOT" && bats tests/release.bats >"$W/release.out" 2>&1); then ok "AC-31 tests/release.bats passes"
  else bad "AC-31: tests/release.bats fails: $(tail -5 "$W/release.out")"; fi
}

ac_32() {
  echo "== AC-32 the related suites"
  local t
  for t in test-mods.sh test-output-style.sh test-sos-mods.sh test-decision-shape.sh; do
    if (cd "$ROOT" && bash "tests/$t" >"$W/$t.out" 2>&1); then ok "AC-32 tests/$t passes"
    # The failing lines, or the last lines where the suite broke without one.
    else bad "AC-32: tests/$t fails: $( { grep -E 'FAIL|not ok' "$W/$t.out" || tail -5 "$W/$t.out"; } | head -5)"; fi
  done
}

ac_35() {
  echo "== AC-35 a keyword line's 추천 under a waiting line is a marker"
  gate "$(list_with '결정 대기' '추천: 올린다')"
  if [ "$GATE_STATE" = unlocked ]; then ok "AC-35 a marker in a keyword line under a waiting line unlocks"
  else bad "AC-35 a keyword line under a waiting line left the state $GATE_STATE"; fi
  gate "$(list_with '진행 중' '추천: 올린다')"
  if [ "$GATE_STATE" = locked ]; then ok "AC-35 a keyword line under a non-waiting line does not unlock"
  else bad "AC-35 a keyword line under a non-waiting line left the state $GATE_STATE"; fi
  local body i
  # 50 lines: the gate reads the first 10 and the last 20, so line 25 sits in the middle it skips.
  body="$(for i in $(seq 1 50); do if [ "$i" -eq 25 ]; then echo '  추천: 올린다'; else echo "보고 줄 $i."; fi; done)"
  gate "$body"
  if [ "$GATE_STATE" = locked ]; then ok "AC-35 an indented marker outside the list does not unlock"
  else bad "AC-35 an indented marker outside the list left the state $GATE_STATE"; fi
  # Review of PR #106: the state paren decides, only 추천 is a marker, and the list ends at a blank line.
  gate "$(printf '%s\n\n---\n\n열린 작업 (이 세션)\n  1. 결정 대기 건수 집계 (진행 중)\n     추천: 올린다' "$REPORT")"
  if [ "$GATE_STATE" = locked ]; then ok "AC-35 결정 대기 in a name is no waiting state"
  else bad "AC-35 결정 대기 in a name left the state $GATE_STATE"; fi
  gate "$(list_with '결정 대기' '왜: 이해한 내용 정리')"
  if [ "$GATE_STATE" = locked ]; then ok "AC-35 a keyword line without 추천 is no marker"
  else bad "AC-35 a keyword line without 추천 left the state $GATE_STATE"; fi
  gate "$(printf '%s\n\n---\n\n열린 작업 (이 세션)\n  1. 지금 — 모델 선택 (결정 대기)\n\n  추천: 올린다' "$REPORT")"
  if [ "$GATE_STATE" = locked ]; then ok "AC-35 the waiting state ends with the list at a blank line"
  else bad "AC-35 a line after the list's blank line left the state $GATE_STATE"; fi
  gate "$(printf '%s\n\n---\n\n열린 작업 (이 세션)\n  1. 지금 — 모델 선택 (결정 대기)\n열린 작업: 없음\n  추천: 올린다' "$REPORT")"
  if [ "$GATE_STATE" = locked ]; then ok "AC-35 the waiting state ends at a new list head"
  else bad "AC-35 a line under a new list head left the state $GATE_STATE"; fi
  gate "$REPORT" "HANDOFF 고쳐 줘"
  if grep -qF '그 아래 열쇠말 줄' <<<"$GATE_OUT"; then ok "AC-35 the locked notice names keyword lines"
  else bad "AC-35 the locked notice does not name keyword lines: ${GATE_OUT:0:200}"; fi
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
for ac in $(printf '%s\n' "${SHELL_ACS[@]}" "${!NEED[@]}" | sort -uV); do run_ac "$ac"; done
summary
