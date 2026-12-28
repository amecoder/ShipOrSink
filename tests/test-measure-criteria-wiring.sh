#!/usr/bin/env bash
# Completion criteria, the wiring: the stealth start and merge gates run measure-check.py criteria, the answer
# check hook asks for the criteria table in a feature's completion report, the reference, skills and output
# style describe the section, the old suites still pass, and this feature's own MEASURE.md passes.
# Cases: TC-008 … TC-012 of docs/features/2026-12-27_completion-criteria.
# Usage: test-measure-criteria-wiring.sh [TC-prefix]   e.g. TC-009 runs only the AC-09 cases.
# A prefix that matches no case exits 1, so an empty run never reads as a pass.
# shellcheck source=SCRIPTDIR/_measure_lib.sh
. "$(dirname "$0")/_measure_lib.sh"
CLI="$PLUGIN/scripts/sos_stealth.py"
HOOK="$PLUGIN/hooks/measure-check.sh"
REF="$PLUGIN/references/measure.md"
SPEC="$PLUGIN/skills/spec/SKILL.md"
SHIP="$PLUGIN/skills/ship/SKILL.md"
CYCLE="$PLUGIN/skills/cycle/SKILL.md"
QUICK="$PLUGIN/references/quick-mode.md"
STYLE="$PLUGIN/output-styles/beginner-friendly.md"
OWN="$ROOT/docs/features/2026-12-27_completion-criteria/MEASURE.md"
F=docs/features/2026-12-08_demo
# every temp dir (repos, transcripts) goes under one folder: helpers run in $( ) subshells, so a list kept
# in the parent would miss them
TMPS=("$(mktemp -d "${TMPDIR:-/tmp}/sos-cwall.XXXXXX")") || exit 99
export TMPDIR="${TMPS[0]}"
trap 'rm -rf "${TMPS[@]}"' EXIT
tmpd() { local d; d="$(mktemp -d "${TMPDIR:-/tmp}/sos-cw.XXXXXX")"; TMPS+=("$d"); echo "$d"; }
stub() { printf '#!/bin/sh\n%s\n' "$3" >"$1/$2"; chmod +x "$1/$2"; }
HEAD_ROW='| # | 기준요건 | 확인 명령 | 통과 기준 |'
SEP='|---|---|---|---|'
OK_ROW='| K1 (AC-01) | 저장소를 읽을 수 있다 | `git status --short` | exit 0 |'

# srepo <criteria body|none>: an approved repo on feat/demo with that MEASURE.md (design filled), not started
srepo() {
  local r; r="$(mk_repo)"; TMPS+=("$r")
  mkdir -p "$r/$F" "$r/docs"
  for d in SPEC TC DESIGN; do printf -- '---\nstatus: approved\nuntil: merge\n---\n' >"$r/$F/$d.md"; done
  measure_doc design "$1" >"$r/$F/MEASURE.md"
  printf '#!/bin/sh\ncheck() { echo "PASS $1"; }\ncheck AC-01\necho "DONE 1/1"\nexit 0\n' >"$r/$F/done.sh"
  chmod +x "$r/$F/done.sh"; cp "$r/$F/done.sh" "$r/$F/done.sh.approved"
  git -C "$r" add -A && git -C "$r" commit -qm init && git -C "$r" checkout -qb feat/demo
  echo "$r"
}
sstart() { MOUT="$(cd "$1" && python3 "$CLI" start --feature-dir "$F" --task T1:one:AC-01 2>&1)"; MRC=$?; }
# smerge <repo>: merge-ok --pr 7 with every other gate passing (fake gh, a [필수] 0건 review of HEAD)
smerge() {
  local g; g="$(tmpd)"
  stub "$g" gh 'case "$*" in *"pr checks"*) exit 0;; *statusCheckRollup*) echo 1;; *"pr view"*) git rev-parse HEAD;; esac'
  printf '[필수] 0건\n' >"$(python3 "$CLI" --cwd "$1" review-path --pr 7)"
  MOUT="$(cd "$1" && PATH="$g:$PATH" python3 "$CLI" merge-ok --pr 7 2>&1)"; MRC=$?
}
# measured <repo> <criteria body>: fill the result section with that criteria body and commit
measured() { measure_doc result "$2" >"$1/$F/MEASURE.md"; git -C "$1" commit -qam "result measured"; }

tc_008_1() {
  local r; r="$(srepo "")"; sstart "$r"
  is "criteria table present: start exit 0" 0 "$MRC"
}
tc_008_2() {
  local r; r="$(srepo none)"; sstart "$r"
  is "no criteria section: start exit 1" 1 "$MRC"
  chk "names the section" contains "$MOUT" "완료 기준요건"
  r="$(srepo "$(printf '%s\n' "$HEAD_ROW" "$SEP" '| K1 | 하나 | `true` | 통과하면 |')")"; sstart "$r"
  is "bad criteria row: start exit 1" 1 "$MRC"
  chk "bad row: names the section" contains "$MOUT" "완료 기준요건"
}
tc_008_3() {
  local r; r="$(srepo "")"; sstart "$r"
  measured "$r" "$(printf '%s\n' "$HEAD_ROW" "$SEP" "$OK_ROW" '| K2 | 실패하는 줄 | `false` | exit 0 |')"
  smerge "$r"
  is "a failing criterion: merge-ok exit 1" 1 "$MRC"
  chk "no merge command" lacks "$MOUT" "gh pr merge"
  chk "names K2" contains "$MOUT" "K2"
  measured "$r" "$(printf '%s\n' "$HEAD_ROW" "$SEP" "$OK_ROW")"
  smerge "$r"
  is "all criteria PASS: merge-ok exit 0" 0 "$MRC"
  chk "prints the merge command" contains "$MOUT" "--match-head-commit $(git -C "$r" rev-parse HEAD)"
}
tc_008_4() {
  local r; r="$(srepo "")"; sstart "$r"
  measured "$r" "$(printf '%s\n' "$HEAD_ROW" "$SEP" "$OK_ROW" '| K2 (AC-02) | 뒤 작업의 줄 | `false` | exit 0 |')"
  smerge "$r"
  is "a later task's criterion is skipped: merge-ok exit 0" 0 "$MRC"
}

# hook <reply> [switch]: run the answer check hook on a transcript whose last reply is <reply>; sets OUT and RC
hook() {
  local t; t="$(tmpd)/t.jsonl"
  python3 - "$t" "$1" <<'EOF'
import json, sys
rows = [
  {"type": "user", "message": {"role": "user", "content": "질문"}},
  {"type": "assistant", "message": {"id": "m2", "content": [{"type": "text", "text": sys.argv[2]}]}},
]
with open(sys.argv[1], "w", encoding="utf-8") as fh:
    for row in rows:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
EOF
  OUT="$(printf '{"hook_event_name":"UserPromptSubmit","prompt":"응","transcript_path":"%s"}' "$t" |
    CLAUDE_PLUGIN_OPTION_MEASURE_CHECK="${2-true}" bash "$HOOK" 2>/dev/null)"; RC=$?
}
REPORT='기준요건 출력을 만들었어.

**반영 후 결과**
채택 — DONE 전 0/12 → 후 12/12
`bash docs/features/x/done.sh` 를 다시 돌렸어.'
TABLE='| # | 기준요건 | 확인 명령 | 통과 기준 | 결과 |
|---|---|---|---|---|
| K1 | 하나 | `true` | exit 0 | PASS — exit 0 |'

tc_009_1() {
  hook "$REPORT"
  is "exit 0" 0 "$RC"; chk "criteriaTable notice" contains "$OUT" "criteriaTable"
}
tc_009_2() {
  hook "$REPORT

$TABLE"
  chk "with the table: no criteriaTable" lacks "$OUT" "criteriaTable"
  hook "$REPORT
CRITERIA 12/12 (수동 1)"
  chk "with a CRITERIA line: no criteriaTable" lacks "$OUT" "criteriaTable"
}
tc_009_3() {
  hook 'README 오타를 고쳤어.

**반영 후 결과**
채택 — FAIL 전 2 → 후 0'
  is "small report: no output" "" "$OUT"
}
tc_009_4() {
  hook "$REPORT

\`\`\`
$TABLE
\`\`\`"
  chk "a fenced table does not count" contains "$OUT" "criteriaTable"
}
tc_009_5() {
  hook "$REPORT" false
  is "switch off: exit 0" 0 "$RC"; is "switch off: no output" "" "$OUT"
}

# part <file> <heading regex>: the text from that `## ` heading to the next `## ` heading
part() { awk -v h="$2" '$0 ~ h {on=1; next} on && /^## /{exit} on' "$1" 2>/dev/null; }
# block_after <file> <heading line>: the first fenced block after that exact line (the block's own lines kept)
block_after() {
  awk -v h="$2" '!on && $0 == h {on=1; next} on && !b && /^```/ {b=1; next} b && /^```$/ {exit} b' "$1" 2>/dev/null
}
ship_step() {  # ship_step <n>: the text of step n. of the ship 「순서」 section
  part "$SHIP" '^## 순서' | awk -v n="$1" '$0 ~ "^"n"\\. "{p=1; print; next} p && /^[0-9]+\. /{exit} p'
}
line_with() { grep -F -- "$2" <<<"$1" | grep -F -- "$3"; }

tc_010_1() {
  local d s; d="$(tmpd)"
  chk "reference has the section" grep -qxF '## 완료 기준요건' "$REF"
  block_after "$REF" '## 완료 기준요건' >"$d/MEASURE.md"
  chk "the template block is not empty" test -s "$d/MEASURE.md"
  block_after "$REF" '### 예시' >"$d/EXAMPLE.md"
  chk "the example passes criteria" bash -c 'python3 "$1" criteria "$2" >/dev/null 2>&1' _ "$MEASURE_CHECK" "$d/EXAMPLE.md"
  s="$(part "$REF" '^## 완료 기준요건')"
  for w in '셸' 'bash -c' '비밀' '저장소' 'exit N' '출력에 「' '수동'; do chk "reference names $w" contains "$s" "$w"; done
}
tc_010_2() {
  local s q s3 s4 hit
  chk "spec names the section" grep -qF '완료 기준요건' "$SPEC"
  chk "spec runs criteria before approval" test -n "$(line_with "$(grep -F 'measure-check.py' "$SPEC")" 'criteria' '승인')"
  chk "spec shows the table in the approval bundle" grep -qF '승인 묶음' "$SPEC"
  s="$(ship_step 2)"
  chk "ship step 2 runs criteria --run" contains "$s" "criteria"
  chk "ship step 2: no PR when it fails" test -n "$(line_with "$s" 'criteria' 'PR 을 만들지 않는다')"
  chk "ship step 2: the table goes under 가설·검증" test -n "$(line_with "$s" '--run' '가설·검증')"
  chk "ship PR table has a 기준요건 row" grep -qE '^ *\| 기준요건 \|' "$SHIP"
  chk "cycle stealth names criteria" contains "$(part "$CYCLE" '^## 스텔스')" "criteria"
  q="$(cat "$QUICK")"
  chk "quick names the section" contains "$q" "완료 기준요건"
  s3="$(grep -n -m1 '^## Step 3: Test/QA' "$QUICK" | cut -d: -f1)"
  s4="$(grep -n -m1 '^## Step 4' "$QUICK" | cut -d: -f1)"
  hit="$(grep -n 'criteria --run' "$QUICK" | cut -d: -f1 | head -1)"
  chk "quick runs criteria --run between Step 3 and Step 4" test "${s3:-0}" -lt "${hit:-0}" -a "${hit:-0}" -lt "${s4:-0}"
}
tc_010_3() {
  local a b
  a="$(part "$STYLE" '^## 작업을 시작할 때')"; b="$(part "$STYLE" '^## 작업 완료 보고')"
  chk "approval reply shows the criteria table" contains "$a" "완료 기준요건"
  chk "completion report shows the criteria table" contains "$b" "완료 기준요건"
  chk "completion report names criteria --run" contains "$b" "criteria --run"
}
tc_011_1() {
  local t
  for t in test-measure-check.sh test-measure-hook.sh test-measure-docs.sh test-stealth.sh test-stealth-run.sh \
           test-stealth-scope.sh test-stealth-guard.sh test-stealth-compact.sh test-output-style.sh \
           test-decision-mode.sh test-board-task-map.sh test-skill-frontmatter.sh test-ship-evidence-wiring.sh; do
    chk "$t passes" bash -c 'cd "$1" && bash "tests/$2" >/dev/null 2>&1' _ "$ROOT" "$t"
  done
  chk "bats templates.bats passes" bash -c 'cd "$1" && bats tests/templates.bats >/dev/null 2>&1' _ "$ROOT"
}
tc_012_1() {
  mc result "$OWN"; is "own MEASURE.md passes result" 0 "$RC"; [ "$RC" = 0 ] || echo "$ERR"
  mc criteria "$OWN"; is "own MEASURE.md passes criteria" 0 "$RC"; [ "$RC" = 0 ] || echo "$ERR"
}

run_cases 'tc_01[012]_|tc_009_|tc_008_' "$@"
