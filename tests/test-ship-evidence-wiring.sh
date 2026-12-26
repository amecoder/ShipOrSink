#!/usr/bin/env bash
# Ship evidence step, tasks T4 and T5: the ship and cycle skill text, the
# stealth merge gate (sos_evidence.py gate, sos_stealth_merge.check_problems),
# the doctor's gh version hint, the hand-off section, and the removed drawing.
# Usage: test-ship-evidence-wiring.sh [TC-prefix]   e.g. TC-016 runs only the AC-16 cases.
# A prefix that matches no case exits 1, so an empty run never reads as a pass.
# The PR helpers (make_pr, ev_gh, ...) come from test-ship-evidence-pr.sh.
# shellcheck source=SCRIPTDIR/test-ship-evidence-pr.sh
. "$(dirname "$0")/test-ship-evidence-pr.sh"
SHIP="$PLUGIN/skills/ship/SKILL.md"
CYCLE="$PLUGIN/skills/cycle/SKILL.md"

line_of() { grep -n -m1 -F -- "$2" "$1" | cut -d: -f1; }
stealth_part() {  # stealth_part <n>: the text of item n. of the cycle 「스텔스」 section
  awk -v n="$1" '/^## 스텔스/{on=1; next} on && /^## /{exit} on' "$CYCLE" \
    | awk -v n="$1" '$0 ~ "^"n"\\. "{p=1; print; next} p && /^[0-9]+\. /{exit} p && /^- /{exit} p'
}
ship_step() {  # ship_step <n>: the text of step n. of the ship 「순서」 section
  awk '/^## 순서/{on=1; next} on && /^## /{exit} on' "$SHIP" \
    | awk -v n="$1" '$0 ~ "^"n"\\. "{p=1; print; next} p && /^[0-9]+\. /{exit} p'
}
ev_gate() {  # ev_gate: sos_evidence.py gate main --head HEAD --pr 7 in $R
  ev_run gate main --head "$(git -C "$R" rev-parse HEAD)" --pr 7
}
write_result() {  # write_result <STATUS>: a hand-written evidence result for HEAD
  python3 "$PLUGIN/scripts/sos_results.py" --cwd "$R" record evidence "$1" --base main --detail "손으로 씀" >/dev/null
}
check_problems_of() {  # check_problems_of [PR]: the gate's problems for HEAD of $R, one per line, then RAN
  (cd "$R" && env PATH="$FK/bin:$FK/tools" EV_FAKE="$FK" SOS_EVIDENCE_GH="$FK/bin/gh" SOS_EVIDENCE_NPX="$FK/bin/npx" \
    python3 - "$PLUGIN/scripts" "$R" "${1:-}" <<'EOF'
import sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from sos_results import git
from sos_stealth_merge import check_problems
root = Path(sys.argv[2])
pr = int(sys.argv[3]) if sys.argv[3] else None
problems, _ = check_problems(root, git(root, "rev-parse", "HEAD"), git, pr) if pr else check_problems(root, git(root, "rev-parse", "HEAD"), git)
print("\n".join([*problems, "RAN"]))
EOF
  )
}
ran_without_evidence() {  # ran_without_evidence <output>: the call finished and named no evidence problem
  grep -qx RAN <<<"$1" && ! grep -qi "evidence" <<<"$1"
}

tc_014_1() {  # review < evidence < overlap
  local review evidence overlap
  review="$(line_of "$SHIP" '**독립 리뷰**')"; evidence="$(line_of "$SHIP" '**증거**')"; overlap="$(line_of "$SHIP" '**겹침 검사**')"
  chk "steps exist" test -n "$review" -a -n "$evidence" -a -n "$overlap"
  chk "review before evidence" test "${review:-0}" -lt "${evidence:-0}"
  chk "evidence before overlap" test "${evidence:-0}" -lt "${overlap:-0}"
}
tc_014_2() {  # the overlap step reruns up to the evidence step
  local step; step="$(ship_step 8)"
  chk "overlap is step 8" grep -qF '**겹침 검사**' <<<"$step"
  chk "reruns steps 1-7" grep -qF '1~7단계' <<<"$step"
  chk "names the evidence step" grep -qF '증거' <<<"$step"
}
tc_014_3() {
  chk "PR table has an evidence row" grep -qE '^ *\| 증거 \|' "$SHIP"
  chk "end condition names the evidence result" bash -c 'awk "/^## 끝나는 조건/{on=1} on" "$1" | grep -qF "증거"' _ "$SHIP"
}
tc_014_4() {
  local step; step="$(ship_step 7)"
  local w
  for w in sos_evidence.py " run " " body " " update " " verify " "sos:done"; do
    chk "evidence step names [$w]" grep -qF -- "$w" <<<"$step"
  done
}
tc_015_1() {
  local two; two="$(stealth_part 2)"
  chk "item 2 points at the evidence step" grep -qF '증거 단계' <<<"$two"
  chk "old sentence gone" bash -c '! grep -qF "만들어 PR 본문에 붙인다" <<<"$1"' _ "$two"
}
tc_015_2() {
  chk "item 5: SKIP goes to a draft without a retry" grep -qE 'SKIP.*(재시도 없이|재시도하지 않고)' <<<"$(stealth_part 5)"
  chk "item 5 names 지원 안 함" grep -qF '지원 안 함' <<<"$(stealth_part 5)"
  chk "item 6 checks the evidence" grep -qF '증거' <<<"$(stealth_part 6)"
}
tc_016_1() {
  chk "GATE_CHECKS has evidence" python3 -c "import sys; sys.path.insert(0, '$PLUGIN/scripts'); from sos_stealth_merge import GATE_CHECKS; assert 'evidence' in GATE_CHECKS"
  chk "CHECK_NAMES has evidence" python3 -c "import sys; sys.path.insert(0, '$PLUGIN/scripts'); from sos_results import CHECK_NAMES; assert 'evidence' in CHECK_NAMES"
}
tc_016_2() {  # no screen changed, no result made beforehand
  two_pass; printf 'def api():\n    return 2\n' > "$R/src/api.py"; ev_commit
  ev_gate
  is "exit 0" 0 "$RC"
  is "N/A written" "N/A" "$(rq 'r["status"]')"
}
tc_016_3() {  # PASS, files intact, PR body verified once
  make_pr; ev_run verify main --pr 7
  ev_gate
  is "exit 0" 0 "$RC"
}
tc_016_4() {
  two_pass; touch_tsx; ev_commit
  ev_gate
  is "exit 1" 1 "$RC"
  chk "reason names evidence" out_has "evidence"
}
tc_016_5() {  # SKIP and FAIL block
  two_pass; touch_tsx; ev_commit; echo "2.45.0" > "$FK/gh-version"; ev_run run main
  ev_gate
  is "SKIP: exit 1" 1 "$RC"
  ev_init "AC-01 로그인 버튼이 보인다${TAB}failed"; touch_tsx; ev_commit; ev_run run main
  ev_gate
  is "FAIL: exit 1" 1 "$RC"
}
tc_016_6() {  # a screen changed, an N/A written by hand
  two_pass; touch_tsx; ev_commit; write_result "N/A"
  ev_gate
  is "exit 1" 1 "$RC"
}
tc_016_7() {  # a recorded file gone, or changed
  make_pr; ev_run verify main --pr 7
  local f; f="$(dirname "$(ev_result_path)")/$(rq 'r["acs"][0]["files"][0]["path"]')"
  printf 'x' >> "$f"
  ev_gate
  is "changed file: exit 1" 1 "$RC"
  rm -f "$f"
  ev_gate
  is "missing file: exit 1" 1 "$RC"
}
tc_016_8() {  # PASS, but the PR body has no region
  pass_run; printf '요약만 있다.\n' > "$(pr_body)"
  ev_gate
  is "exit 1" 1 "$RC"
}
tc_016_9() {  # the stealth gate in a repository without screens: no evidence problem
  two_pass; printf 'def api():\n    return 2\n' > "$R/src/api.py"; ev_commit
  git -C "$R" update-ref refs/remotes/origin/main "$BASE"
  chk "no evidence problem" ran_without_evidence "$(check_problems_of 7)"
}

# --- PR review regressions (codex, T4 first review) and AC-20 findings ---
r_t4_1_hand_pass_without_files() {  # a PASS recorded by hand: no AC, no file
  two_pass; touch_tsx; ev_commit; write_result PASS; summary_file
  ev_run body main --summary-file "$FK/summary.md"
  is "body refuses" 1 "$RC"
  # the region such a result would render, put in the PR by hand: verify itself must refuse it
  python3 - "$PLUGIN/scripts" "$(ev_result_path)" "$(pr_body)" <<'EOF'
import json, sys
sys.path.insert(0, sys.argv[1])
from sos_evidence_pr import render_region
r = json.load(open(sys.argv[2], encoding="utf-8"))
open(sys.argv[3], "w", encoding="utf-8").write("요약\n\n" + render_region(r) + "\n")
EOF
  ev_run verify main --pr 7
  is "verify exit 1" 1 "$RC"
  ev_gate
  is "gate exit 1" 1 "$RC"
}
r_t4_2_base_moves_without_overlap() {  # main moves on (another file) after the run
  pass_run
  git -C "$R" checkout -q main; printf 'x\n' > "$R/other.txt"; git -C "$R" add -A; git -C "$R" commit -qm other; git -C "$R" checkout -q feat/x
  summary_file
  ev_run body main --summary-file "$FK/summary.md"
  is "body still finds the result" 0 "$RC"
}
r_t4_3_no_pr_no_screen() {  # [제안]: the three-argument call in a repository without screens
  two_pass; printf 'def api():\n    return 2\n' > "$R/src/api.py"; ev_commit
  git -C "$R" update-ref refs/remotes/origin/main "$BASE"
  chk "no evidence problem without a PR number" ran_without_evidence "$(check_problems_of)"
}
r_t4_4_video_becomes_a_player() {  # AC-20: gh turns a lone ![..](./x.webm) line into the bare URL
  ev_init "AC-01 로그인 버튼이 보인다${TAB}passed" "AC-02 메뉴가 열린다 @video${TAB}passed"
  touch_tsx; ev_commit; ev_run run main; summary_file
  ev_run body main --summary-file "$FK/summary.md"; body_args
  ev_gh pr create --title t --body-file "$BF" "${ATTACH[@]}"
  chk "video is a bare asset line in the region" grep -qxE 'https://github.com/user-attachments/assets/[0-9]+' <<<"$(region "$(pr_body)")"
  ev_run verify main --pr 7
  is "verify exit 0" 0 "$RC"
}

# --- T5: doctor, hand-off section, the removed drawing ---
DOCTOR="$PLUGIN/scripts/sos-doctor.py"
REF="$PLUGIN/references/verify-compound.md"
doctor_with_gh() {  # doctor_with_gh <gh --version line>: run the doctor with a fake gh first on PATH
  local d; d="$(mktemp -d "${TMPDIR:-/tmp}/sos-doc.XXXXXX")"; EV_TMPS+=("$d")
  printf '#!/usr/bin/env bash\nprintf "%%s\\n" "%s"\n' "$1" > "$d/gh"; chmod +x "$d/gh"
  DOC_OUT="$(env PATH="$d:$PATH" SOS_DOCTOR_OS=darwin python3 "$DOCTOR" 2>&1)"; DOC_RC=$?
}
tc_017_1() {
  doctor_with_gh "gh version 2.45.0 (2024-01-01)"
  is "exit 0" 0 "$DOC_RC"
  chk "names 2.45.0" grep -qF "2.45.0" <<<"$DOC_OUT"
  chk "names the minimum 2.99.0" grep -qF "2.99.0" <<<"$DOC_OUT"
  chk "gives the upgrade command" grep -qF "brew upgrade gh" <<<"$DOC_OUT"
}
tc_017_2() {
  doctor_with_gh "gh version 2.98.9 (2026-01-01)"
  chk "2.98.9: upgrade command" grep -qF "brew upgrade gh" <<<"$DOC_OUT"
  doctor_with_gh "gh version 2.99.0 (2026-01-01)"
  chk "2.99.0: no upgrade command" bash -c '! grep -qF "brew upgrade gh" <<<"$1"' _ "$DOC_OUT"
}
tc_017_3() {
  doctor_with_gh "something else"
  is "exit 0" 0 "$DOC_RC"
  chk "no traceback" bash -c '! grep -q Traceback <<<"$1"' _ "$DOC_OUT"
  chk "no upgrade command" bash -c '! grep -qF "brew upgrade gh" <<<"$1"' _ "$DOC_OUT"
}
tc_017_4() {
  local skill="$PLUGIN/skills/doctor/SKILL.md"
  chk "gh row names the evidence" grep -qE '^\| `gh` \|.*증거' "$skill"
  chk "playwright row names the evidence" grep -qE '^\| `playwright` \|.*증거' "$skill"
  chk "same minimum in both scripts" python3 - "$PLUGIN/scripts" <<'EOF'
import importlib.util, sys
sys.path.insert(0, sys.argv[1])
from sos_evidence import GH_MIN_ATTACH
spec = importlib.util.spec_from_file_location("doctor", sys.argv[1] + "/sos-doctor.py")
doc = importlib.util.module_from_spec(spec); sys.modules["doctor"] = doc; spec.loader.exec_module(doc)
gh = next(t for t in doc.TOOLS if t.name == "gh")
assert gh.min_version == GH_MIN_ATTACH, (gh.min_version, GH_MIN_ATTACH)
EOF
}
r_t5_1_wrapper_version_not_read() {  # [제안]: a first line that is not gh's own version
  doctor_with_gh "wrapper 1.2.3"
  is "exit 0" 0 "$DOC_RC"
  chk "no upgrade command" bash -c '! grep -qF "brew upgrade gh" <<<"$1"' _ "$DOC_OUT"
}
r_t5_3_other_tool_named_gh() {  # [제안]: "my-gh version 1.2.3" is another tool's version
  doctor_with_gh "wrapper 3.0.0 (my-gh version 1.2.3)"
  chk "no upgrade command" bash -c '! grep -qF "brew upgrade gh" <<<"$1"' _ "$DOC_OUT"
}
r_t5_2_handoff_names_the_pins() {  # [필수]: the hand-off names every file gate needs
  chk "section names evidence-pins" bash -c 'awk "/^## PR 뒤 판정 도구와 잇기/{on=1; next} on && /^## /{exit} on" "$1" | grep -qF "evidence-pins/"' _ "$REF"
}
tc_018_1() {
  chk "heading" grep -qE '^## PR 뒤 판정 도구와 잇기' "$REF"
  local w
  for w in "sos:evidence:start" "sos/results/" "done.sh" "sos 혼자서도"; do
    chk "section names [$w]" bash -c 'awk "/^## PR 뒤 판정 도구와 잇기/{on=1; next} on && /^## /{exit} on" "$1" | grep -qF -- "$2"' _ "$REF" "$w"
  done
}
tc_018_2() {
  chk "ship links the section" grep -qF 'verify-compound.md#pr-뒤-판정-도구와-잇기' "$SHIP"
}
tc_019_1() {
  chk "no .excalidraw" test ! -e "$PLUGIN/standards/docs/guides/assets/autopilot-flow.excalidraw"
  chk "no .svg" test ! -e "$PLUGIN/standards/docs/guides/assets/autopilot-flow.svg"
}
tc_019_2() {
  is "nothing under plugins/ names it" "" "$(grep -rl 'autopilot-flow' "$PLUGIN/.." 2>/dev/null)"
}

main_wiring() {
  local pat fn n=0
  pat="$(printf '%s' "${1:-}" | tr 'A-Z-' 'a-z_')"
  for fn in $(declare -F | awk '{print $3}' | grep -E '^(tc_01[4-9]|r_t4_|r_t5_)' | sort); do
    case "$fn" in "$pat"*) ;; *) continue ;; esac
    n=$((n + 1))
    CUR="$(printf '%s' "$fn" | tr 'a-z_' 'A-Z-')"
    echo "$CUR"
    "$fn"
  done
  [ "$n" -gt 0 ] || { echo "  FAIL no case matches '${1:-}'"; echo "PASS=$PASS FAIL=1"; exit 1; }
  summary
}
main_wiring "$@"
