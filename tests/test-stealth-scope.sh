#!/usr/bin/env bash
# Stealth with several tasks: each task owns its ACs, and the finish line of a
# task is "the ACs of merged tasks + this task's ACs all PASS". done.sh stays
# one file for the whole feature; later tasks' FAIL does not block a merge.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
CLI="$PLUGIN/scripts/sos_stealth.py"
[ -f "$CLI" ] || { echo "  FAIL missing: $CLI"; echo "PASS=0 FAIL=1"; exit 1; }

TMPS=()
trap 'rm -rf "${TMPS[@]}"' EXIT
F=docs/features/2026-12-08_demo

tmpd() { local d; d="$(mktemp -d "${TMPDIR:-/tmp}/sos-scope.XXXXXX")"; TMPS+=("$d"); echo "$d"; }
stub() { printf '#!/bin/sh\n%s\n' "$3" > "$1/$2"; chmod +x "$1/$2"; }

# done.sh with two ACs. AC01/AC02=1 makes that AC fail; MODE breaks the contract.
write_done() {
  cat > "$1" <<'EOF'
#!/usr/bin/env bash
pass=0; fail=0
check() { local id=$1; shift; if "$@"; then echo "PASS $id"; pass=$((pass + 1)); else echo "FAIL $id"; fail=$((fail + 1)); fi; }
case "${MODE:-}" in
  error) echo "PASS AC-01"; echo "ERROR AC-02 (rc=127)"; echo "DONE 1/2"; exit 2 ;;
  nodone) echo "PASS AC-01"; echo "FAIL AC-02"; exit 1 ;;
  liar) echo "PASS AC-01"; echo "PASS AC-02"; echo "DONE 2/2"; exit 1 ;;
  missing) echo "FAIL AC-02"; echo "DONE 0/2"; exit 1 ;;
  dup) echo "FAIL AC-01"; echo "PASS AC-01"; echo "PASS AC-02"; echo "DONE 1/2"; exit 1 ;;
  stray) echo "PASS AC-01"; echo "PASS AC-02"; echo "FAIL AC-99"; echo "DONE 2/2"; exit 1 ;;
esac
check AC-01 test "${AC01:-0}" = 0
check AC-02 test "${AC02:-0}" = 0
echo "MANUAL AC-03"
echo "DONE $pass/2"
[ "$fail" -eq 0 ]
EOF
  chmod +x "$1"
}

# repo on feat/demo with approved docs and the two-AC done.sh
approved_repo() {
  local r; r="$(mk_repo)"; TMPS+=("$r")
  mkdir -p "$r/$F" "$r/docs"
  for d in SPEC TC DESIGN; do printf -- '---\nstatus: approved\nuntil: merge\n---\n' > "$r/$F/$d.md"; done
  measure_doc > "$r/$F/MEASURE.md"
  write_done "$r/$F/done.sh"; cp "$r/$F/done.sh" "$r/$F/done.sh.approved"
  git -C "$r" add -A && git -C "$r" commit -qm init && git -C "$r" checkout -qb feat/demo
  echo "$r"
}
start() { local r="$1"; shift; OUT="$(cd "$r" && python3 "$CLI" start --feature-dir "$F" "$@" 2>&1)"; RC=$?; }
field() { python3 "$CLI" --cwd "$1" status | python3 -c "import json,sys; d=json.load(sys.stdin); print(eval(sys.argv[1], {}, {'d': d}))" "$2"; }
dcheck() { OUT="$(cd "$R" && env "$@" python3 "$CLI" done-check 2>&1)"; RC=$?; }

echo "M1 start: every task names its ACs, and they cover done.sh"
R="$(approved_repo)"
start "$R" --task 'T1:add two:numbers:AC-01' --task T2:second:AC-02,AC-03
expect "tasks with ACs start" 0 "$RC"
[ "$(field "$R" "[t['acs'] for t in d['tasks']]")" = "[['AC-01'], ['AC-02', 'AC-03']]" ] && ok "ACs kept per task" || bad "acs: $(field "$R" "d['tasks']")"
[ "$(field "$R" "d['tasks'][0]['title']")" = "add two:numbers" ] && ok "a colon in the title stays in the title" || bad "title: $(field "$R" "d['tasks'][0]")"
R="$(approved_repo)"; start "$R" --task T1:first --task T2:second:AC-02
expect "a task without ACs refuses" 1 "$RC"
printf '%s' "$OUT" | grep -q 'T1' && ok "names the task without ACs" || bad "no T1 in: $OUT"
R="$(approved_repo)"; start "$R" --task T1:first:AC-01,AC-09 --task T2:second:AC-02
expect "an AC done.sh does not know refuses" 1 "$RC"
printf '%s' "$OUT" | grep -q 'AC-09' && ok "names the unknown AC" || bad "no AC-09 in: $OUT"
R="$(approved_repo)"; start "$R" --task T1:first:AC-01
expect "a done.sh AC no task owns refuses" 1 "$RC"
printf '%s' "$OUT" | grep -q 'AC-02' && ok "names the uncovered AC" || bad "no AC-02 in: $OUT"
R="$(approved_repo)"; start "$R" --task T1:first:AC-01 --task T2:second:AC-02 --task T3:copy:AC-03
expect "a task owning only MANUAL ACs refuses (nothing to check unattended)" 1 "$RC"
printf '%s' "$OUT" | grep -q 'MANUAL' && ok "says MANUAL" || bad "no MANUAL in: $OUT"
R="$(approved_repo)"; start "$R" --task 'T1:first: AC-01' --task 'T2:second:AC-02, AC-03'
expect "spaces around the AC list are fine" 0 "$RC"
R="$(approved_repo)"; start "$R" --task T1:first:AC01 --task T2:second:AC-02,AC-03
expect "a malformed AC list refuses" 1 "$RC"
printf '%s' "$OUT" | grep -q 'AC01' && ok "names the malformed list" || bad "no AC01 in: $OUT"
printf '%s' "$OUT" | grep -q 'jq\|doctor\|형식' && ok "reports it among the start checks" || bad "message: $OUT"
R="$(approved_repo)"; start "$R" --task 'T1:first:AC-01, AC02' --task T2:second:AC-02,AC-03
expect "a malformed AC after a comma and a space refuses" 1 "$RC"
printf '%s' "$OUT" | grep -q '형식' && ok "says the list is malformed" || bad "message: $OUT"
R="$(approved_repo)"; start "$R" --task T1:first:AC-01,AC-02 --task T2:other:AC-07
printf '%s' "$OUT" | grep -q 'MANUAL' && bad "an unknown-only task is called MANUAL: $OUT" || ok "an unknown AC is not called MANUAL"

echo "M2 done-check judges the current task's ACs only"
R="$(approved_repo)"; start "$R" --task T1:first:AC-01 --task T2:second:AC-02
dcheck AC02=1
expect "T1: a later task's FAIL passes" 0 "$RC"
printf '%s' "$OUT" | grep -q 'FAIL AC-02' && ok "prints done.sh output" || bad "no done.sh output: $OUT"
printf '%s' "$OUT" | grep -q 'AC-02' && printf '%s' "$OUT" | grep -q '나중' && ok "names the later FAIL" || bad "later fail not named: $OUT"
dcheck AC01=1
expect "T1: its own FAIL fails (1)" 1 "$RC"
dcheck MODE=error
expect "ERROR on any AC is broken (2)" 2 "$RC"
dcheck MODE=nodone
expect "no DONE line is broken (2)" 2 "$RC"
dcheck MODE=liar
expect "exit 1 without a FAIL line is broken (2)" 2 "$RC"
dcheck MODE=missing
expect "an own AC missing from the output is broken (2)" 2 "$RC"
dcheck MODE=dup
expect "a FAIL followed by PASS of the same AC still fails" 1 "$RC"
dcheck MODE=stray
expect "a FAIL of an AC done.sh does not check does not explain exit 1 (2)" 2 "$RC"
dcheck
expect "all PASS passes" 0 "$RC"
echo '# edited' >> "$R/$F/done.sh"; dcheck
expect "done.sh differing from the approved copy is broken (2)" 2 "$RC"

echo "M3 later tasks keep earlier tasks' ACs (merged) and drop drafted ones"
R="$(approved_repo)"; start "$R" --task T1:first:AC-01 --task T2:second:AC-02
python3 "$CLI" --cwd "$R" task T1 --status merged --pr 7
[ "$(field "$R" "d['current']")" = T2 ] && ok "T2 is current" || bad "current: $(field "$R" "d['current']")"
dcheck AC01=1
expect "T2: a merged task regressing fails" 1 "$RC"
dcheck AC02=1
expect "T2: its own FAIL fails" 1 "$RC"
dcheck
expect "T2: all PASS passes" 0 "$RC"
R="$(approved_repo)"; start "$R" --task T1:first:AC-01 --task T2:second:AC-02
python3 "$CLI" --cwd "$R" task T1 --status draft --pr 7 --note broken
dcheck AC01=1
expect "T2: a drafted task's FAIL does not count" 0 "$RC"

echo "M3b no current task or an old state: the whole done.sh counts"
R="$(approved_repo)"; start "$R" --task T1:first:AC-01 --task T2:second:AC-02
SP="$(python3 "$CLI" --cwd "$R" path)"
python3 - "$SP" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
for t in d["tasks"]:
    del t["acs"]
json.dump(d, open(p, "w"))
PY
dcheck AC02=1
expect "old state without task ACs: done.sh must exit 0" 1 "$RC"
dcheck
expect "old state: exit 0 passes" 0 "$RC"
python3 - "$SP" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
for t in d["tasks"]:
    t["acs"] = ["AC-01"] if t["id"] == "T1" else ["AC-02"]
d["current"] = "T9"
json.dump(d, open(p, "w"))
PY
dcheck AC01=1 AC02=1
expect "current not among the tasks: whole done.sh, so FAIL fails" 1 "$RC"
python3 - "$SP" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
d["current"] = "T1"; d["tasks"][0]["acs"] = []
json.dump(d, open(p, "w"))
PY
dcheck AC01=1 AC02=1
expect "a task with an empty AC list: whole done.sh" 1 "$RC"

echo "M4 merge gate uses the same scope"
R="$(approved_repo)"; start "$R" --task T1:first:AC-01 --task T2:second:AC-02
G="$(tmpd)"
stub "$G" gh 'case "$*" in *"pr checks"*) exit 0;; *statusCheckRollup*) echo 1;; *"pr view"*) git rev-parse HEAD;; esac'
printf '[필수] 0건\n' > "$(python3 "$CLI" --cwd "$R" review-path --pr 7)"
OUT="$(cd "$R" && AC02=1 PATH="$G:$PATH" python3 "$CLI" merge-ok --pr 7 2>&1)"; RC=$?
expect "T1 merges while T2's AC fails" 0 "$RC"
printf '%s' "$OUT" | grep -q 'gh pr merge 7 --squash --match-head-commit' && ok "prints the merge command" || bad "no merge command: $OUT"
OUT="$(cd "$R" && AC01=1 PATH="$G:$PATH" python3 "$CLI" merge-ok --pr 7 2>&1)"; RC=$?
expect "T1's own FAIL blocks the merge" 1 "$RC"
printf '%s' "$OUT" | grep -q 'AC-01' && ok "names the failing AC" || bad "no AC-01 in: $OUT"
OUT="$(cd "$R" && MODE=error PATH="$G:$PATH" python3 "$CLI" merge-ok --pr 7 2>&1)"; RC=$?
expect "ERROR blocks the merge" 1 "$RC"

echo "M5 freeze: the next task finds the same frozen copy"
R="$(approved_repo)"; start "$R" --task T1:first:AC-01 --task T2:second:AC-02
python3 "$CLI" --cwd "$R" freeze >/dev/null
python3 "$CLI" --cwd "$R" freeze >/dev/null 2>&1
expect "a frozen copy equal to done.sh passes" 0 "$?"
echo '# other' >> "$R/$F/done.sh.frozen"
python3 "$CLI" --cwd "$R" freeze >/dev/null 2>&1
expect "a different frozen copy refuses" 1 "$?"
R="$(approved_repo)"; start "$R" --task T1:first:AC-01 --task T2:second:AC-02
ln -s "$R/$F/done.sh" "$R/$F/done.sh.frozen"
python3 "$CLI" --cwd "$R" freeze >/dev/null 2>&1
expect "a symlinked frozen copy refuses" 1 "$?"
dcheck
expect "done-check refuses a symlinked frozen copy (2)" 2 "$RC"
rm "$R/$F/done.sh.frozen"; ln -s "$R/nowhere" "$R/$F/done.sh.frozen"
dcheck
expect "done-check refuses a dangling frozen link (2)" 2 "$RC"

echo "M6 procedure text"
CY="$PLUGIN/skills/cycle/SKILL.md"; DL="$PLUGIN/references/done-loop.md"; SH="$PLUGIN/skills/ship/SKILL.md"
grep -qF 'done-check' "$CY" && ok "cycle uses done-check" || bad "cycle lacks done-check"
grep -qF ':AC-01' "$CY" && ok "cycle shows task ACs in start" || bad "cycle start lacks task ACs"
grep -qF 'done-check' "$DL" && ok "done-loop uses done-check" || bad "done-loop lacks done-check"
grep -qF 'done-check' "$SH" && ok "ship uses done-check in stealth" || bad "ship lacks done-check"
grep -q 'merge-ok.*done.sh` exit 0' "$CY" && bad "cycle merge step still says done.sh exit 0" || ok "cycle merge step uses the task scope"

summary
