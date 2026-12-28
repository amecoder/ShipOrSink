#!/usr/bin/env bash
# PR 4c: stealth run — debate (codex + agy, Claude fallback), merge gate
# (done.sh + CI + review [필수] 0 -> gh pr merge only with the recorded head),
# and the cycle/done-loop procedure text.
# Usage: test-stealth-run.sh [TC-prefix]. With TC-006 it runs only the measure gate cases (AC-06 of
# docs/features/2026-12-26_measure-design); without a prefix it runs everything.
# shellcheck source=SCRIPTDIR/_measure_lib.sh
. "$(dirname "$0")/_measure_lib.sh"
CLI="$PLUGIN/scripts/sos_stealth.py"
DEBATE="$PLUGIN/scripts/sos-debate.py"
GUARD="$PLUGIN/hooks/stealth_guard.py"
PY="$(python3 -c 'import sys; print(sys.executable)')"
for f in "$CLI" "$DEBATE" "$GUARD"; do
  [ -f "$f" ] || { echo "  FAIL missing: $f"; echo "PASS=0 FAIL=1"; exit 1; }
done

TMPS=()
trap 'rm -rf "${TMPS[@]}"' EXIT
F=docs/features/2026-12-08_demo

tmpd() { local d; d="$(mktemp -d "${TMPDIR:-/tmp}/sos-run.XXXXXX")"; TMPS+=("$d"); echo "$d"; }

# stub <dir> <name> <body>: an executable script on a fake PATH
stub() { printf '#!/bin/sh\n%s\n' "$3" > "$1/$2"; chmod +x "$1/$2"; }

approved_repo() {
  local r; r="$(mk_repo)"; TMPS+=("$r")
  mkdir -p "$r/$F" "$r/docs"
  for d in SPEC TC DESIGN; do printf -- '---\nstatus: approved\nuntil: merge\n---\n' > "$r/$F/$d.md"; done
  measure_doc > "$r/$F/MEASURE.md"
  printf '#!/bin/sh\ncheck() { echo "PASS $1"; }\ncheck AC-01\necho "DONE 1/1"\nexit "${DONE_RC:-0}"\n' > "$r/$F/done.sh"; chmod +x "$r/$F/done.sh"; cp "$r/$F/done.sh" "$r/$F/done.sh.approved"
  git -C "$r" add -A && git -C "$r" commit -qm init && git -C "$r" checkout -qb feat/demo
  (cd "$r" && python3 "$CLI" start --feature-dir "$F" --task T1:one:AC-01 >/dev/null)
  echo "$r"
}

# measure_repo <result|design|none>: an approved repo on feat/demo with that MEASURE.md, not started
measure_repo() {
  local r; r="$(mk_repo)"; TMPS+=("$r")
  mkdir -p "$r/$F" "$r/docs"
  for d in SPEC TC DESIGN; do printf -- '---\nstatus: approved\nuntil: merge\n---\n' > "$r/$F/$d.md"; done
  [ "$1" = none ] || measure_doc "$1" > "$r/$F/MEASURE.md"
  printf '#!/bin/sh\ncheck() { echo "PASS $1"; }\ncheck AC-01\necho "DONE 1/1"\nexit 0\n' > "$r/$F/done.sh"; chmod +x "$r/$F/done.sh"; cp "$r/$F/done.sh" "$r/$F/done.sh.approved"
  git -C "$r" add -A && git -C "$r" commit -qm init && git -C "$r" checkout -qb feat/demo
  echo "$r"
}
mstart() { MOUT="$(cd "$1" && python3 "$CLI" start --feature-dir "$F" --task T1:one:AC-01 2>&1)"; MRC=$?; }
# mmerge <repo>: merge-ok --pr 7 with every other gate passing (fake gh, a [필수] 0건 review of HEAD)
mmerge() {
  local g; g="$(tmpd)"
  stub "$g" gh 'case "$*" in *"pr checks"*) exit 0;; *statusCheckRollup*) echo 1;; *"pr view"*) git rev-parse HEAD;; esac'
  printf '[필수] 0건\n' > "$(python3 "$CLI" --cwd "$1" review-path --pr 7)"
  MOUT="$(cd "$1" && PATH="$g:$PATH" python3 "$CLI" merge-ok --pr 7 2>&1)"; MRC=$?
}
tc_006_1() {
  local r; r="$(measure_repo none)"; mstart "$r"
  is "no MEASURE.md: start exit 1" 1 "$MRC"
  chk "names MEASURE.md" contains "$MOUT" "MEASURE.md"
}
tc_006_2() {
  local r; r="$(measure_repo design)"
  python3 - "$r/$F/MEASURE.md" <<'EOF'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read().replace("- `bash tests/x.sh` → FAIL=3", "- 지금 FAIL=3 이다")
open(p, "w", encoding="utf-8").write(s)
EOF
  git -C "$r" commit -qam "baseline without a command"; mstart "$r"
  is "baseline without a command: start exit 1" 1 "$MRC"
  chk "names 기준선" contains "$MOUT" "기준선"
}
tc_006_3() {
  local r; r="$(measure_repo design)"; mstart "$r"
  is "design complete, result empty: start exit 0" 0 "$MRC"
}
tc_006_4() {
  local r; r="$(measure_repo design)"; mstart "$r"
  mmerge "$r"
  is "result empty: merge-ok exit 1" 1 "$MRC"
  chk "names 결과" contains "$MOUT" "결과"
  chk "no merge command" lacks "$MOUT" "gh pr merge"
}
tc_006_5() {
  local r; r="$(measure_repo design)"; mstart "$r"
  measure_doc result > "$r/$F/MEASURE.md"; git -C "$r" commit -qam "result measured"
  mmerge "$r"
  is "result filled: merge-ok exit 0" 0 "$MRC"
  chk "prints the merge command" contains "$MOUT" "--match-head-commit $(git -C "$r" rev-parse HEAD)"
}
if [ -n "${1:-}" ]; then run_cases 'tc_006_' "$1"; exit $?; fi

echo "R1 debate asks codex and agy, falls back to Claude sub-agents"
Q="$(tmpd)/q.md"; echo "Retry T1 with approach A or B?" > "$Q"
P="$(tmpd)"
stub "$P" codex 'out=""; while [ $# -gt 0 ]; do [ "$1" = -o ] && out="$2"; shift; done; echo "codex says A" > "$out"'
stub "$P" agy 'echo "{\"status\":\"SUCCESS\",\"response\":\"agy says B\"}"'
OUT="$(PATH="$P:/usr/bin:/bin" "$PY" "$DEBATE" "$Q")"; RC=$?
expect "both answer: exit 0" 0 "$RC"
printf '%s' "$OUT" | grep -q 'codex says A' && ok "codex answer kept" || bad "codex answer: $OUT"
printf '%s' "$OUT" | grep -q 'agy says B' && ok "agy answer kept" || bad "agy answer: $OUT"
printf '%s' "$OUT" | grep -q '"fallback": false' && ok "no fallback" || bad "fallback set: $OUT"
P2="$(tmpd)"; stub "$P2" agy 'echo "{\"status\":\"SUCCESS\",\"response\":\"only agy\"}"'
OUT="$(PATH="$P2:/usr/bin:/bin" "$PY" "$DEBATE" "$Q")"
printf '%s' "$OUT" | grep -q '"fallback": false' && ok "one tool is enough" || bad "fell back with agy: $OUT"
printf '%s' "$OUT" | grep -q 'codex' && ok "missing codex is reported" || bad "codex not reported: $OUT"
P3="$(tmpd)"; stub "$P3" codex 'exit 3'; stub "$P3" agy 'echo "{\"status\":\"ERROR\",\"response\":\"\"}"'
OUT="$(PATH="$P3:/usr/bin:/bin" "$PY" "$DEBATE" "$Q")"; RC=$?
expect "both fail: still exit 0" 0 "$RC"
printf '%s' "$OUT" | grep -q '"fallback": true' && ok "both fail: fallback" || bad "no fallback: $OUT"
printf '%s' "$OUT" | grep -q '하위 에이전트' && ok "fallback says to use Claude sub-agents" || bad "no hint: $OUT"
OUT="$(PATH="/usr/bin:/bin" "$PY" "$DEBATE" "$(tmpd)/missing.md" 2>&1)"; RC=$?
expect "missing question file: exit 1" 1 "$RC"
P4="$(tmpd)"; stub "$P4" agy 'echo "[1,2]"'
stub "$P4" codex 'out=""; while [ $# -gt 0 ]; do [ "$1" = -o ] && out="$2"; shift; done; printf "codex \377\376 bytes" > "$out"'
OUT="$(PATH="$P4:/usr/bin:/bin" "$PY" "$DEBATE" "$Q" 2>&1)"; RC=$?
expect "non-object agy JSON and non-UTF-8 codex: still exit 0" 0 "$RC"
printf '%s' "$OUT" | grep -q '"fallback": false' && ok "non-UTF-8 codex answer still counts" || bad "codex bytes: $OUT"
printf '%s' "$OUT" | grep -q 'JSON 아님' && ok "non-object agy JSON is a failed answer" || bad "agy list: $OUT"
P5="$(tmpd)"; PIDF="$(tmpd)/grandchild.pid"
stub "$P5" agy "sh -c 'echo \$\$ > $PIDF; exec sleep 60' & sleep 60"
START=$SECONDS
OUT="$(SOS_DEBATE_TIMEOUT=30 PATH="$P5:/usr/bin:/bin" "$PY" "$DEBATE" "$Q" 2>&1)"; RC=$?
expect "a hanging CLI: still exit 0" 0 "$RC"
[ $((SECONDS - START)) -lt 50 ] && ok "returns at the timeout, not when the pipe closes" || bad "took $((SECONDS - START))s"
printf '%s' "$OUT" | grep -q '"fallback": true' && ok "hanging agy alone: fallback" || bad "hang: $OUT"
sleep 1; kill -0 "$(cat "$PIDF" 2>/dev/null || echo 999999)" 2>/dev/null && bad "grandchild still running" || ok "grandchild killed with the group"
grep -q '"240"' "$DEBATE" && ok "default timeout 240 s (inside the 600 s Bash cap)" || bad "default timeout not 240"

echo "R2 merge gate records the head only when every check passes"
R="$(approved_repo)"; G="$(tmpd)"; SHA="$(git -C "$R" rev-parse HEAD)"
stub "$G" gh "case \"\$*\" in *'pr checks'*) echo \"\$*\" >> \"\${CHECKS_LOG:-/dev/null}\"; [ -n \"\${HEAD_AFTER:-}\" ] && echo \"\$HEAD_AFTER\" > \"\$CHECKS_LOG.head\"; [ -n \"\${CHECKS_SLEEP:-}\" ] && sleep \"\$CHECKS_SLEEP\"; exit \"\${CHECKS_RC:-0}\";; *statusCheckRollup*) [ \"\${ROLLUP:-1}\" = fail ] && exit 1; echo \"\${ROLLUP:-1}\";; *actions/workflows*) [ \"\${ACTIVE_WF:-0}\" = fail ] && exit 1; echo \"\${ACTIVE_WF:-0}\";; *'pr view'*) cat \"\${CHECKS_LOG:-/dev/null}.head\" 2>/dev/null || echo \"\${PR_HEAD:-\$(git rev-parse HEAD)}\";; esac"
gate() { (cd "$R" && PATH="$G:$PATH" python3 "$CLI" merge-ok --pr 7 2>&1); }
RV="$(python3 "$CLI" --cwd "$R" review-path --pr 7)"; RV9="$(python3 "$CLI" --cwd "$R" review-path --pr 9)"
# macOS: the temp dir is under /var, a link to /private/var, and the script prints the real path
case "$RV" in "$(cd "$R" && pwd -P)"/.git/*) ok "review path is inside .git, outside the worktree";; *) bad "review path: $RV";; esac
case "$RV" in *"pr-7-${SHA:0:12}.md") ok "review path names the reviewed HEAD";; *) bad "review path: $RV";; esac
[ -d "$(dirname "$RV")" ] && ok "review-path makes its folder" || bad "no review folder"
printf '[필수] 0건\n' > "$RV"
OUT="$(env DONE_RC=1 bash -c "cd '$R' && PATH='$G:$PATH' python3 '$CLI' merge-ok --pr 7" 2>&1)"; RC=$?
expect "done.sh failing refuses" 1 "$RC"
printf '%s' "$OUT" | grep -q 'done.sh' && ok "names done.sh" || bad "message: $OUT"
OUT="$(env CHECKS_RC=8 bash -c "cd '$R' && PATH='$G:$PATH' python3 '$CLI' merge-ok --pr 7" 2>&1)"; RC=$?
expect "CI not passing refuses" 1 "$RC"
printf -- '- [필수] fix the race\n[필수] 0건\n' > "$RV"
OUT="$(gate)"; RC=$?
expect "a [필수] finding refuses even with a 0 count" 1 "$RC"
printf -- '- [필수] 2건의 레이스\n[필수] 1건\n' > "$RV"
OUT="$(gate)"; RC=$?
expect "a finding that looks like a count still refuses" 1 "$RC"
: > "$RV"
OUT="$(gate)"; RC=$?
expect "an empty review refuses" 1 "$RC"
printf '[제안] rename\n' > "$RV"
OUT="$(gate)"; RC=$?
expect "a review without the count line refuses" 1 "$RC"
rm "$RV"
OUT="$(gate)"; RC=$?
expect "no review file refuses" 1 "$RC"
echo junk > "$R/untracked.txt"; printf '[필수] 0건\n' > "$RV"
OUT="$(gate)"; RC=$?
expect "an uncommitted change refuses" 1 "$RC"
printf '%s' "$OUT" | grep -q '커밋하지 않은' && ok "names the dirty worktree" || bad "message: $OUT"
rm "$R/untracked.txt"
MARK="$(tmpd)/ran"
printf '#!/bin/sh\ntouch %s\nexit 0\n' "$MARK" > "$R/$F/done.sh"; git -C "$R" commit -qam "edit done.sh"
printf '[필수] 0건\n' > "$(python3 "$CLI" --cwd "$R" review-path --pr 7)"
OUT="$(gate)"; RC=$?
expect "done.sh differing from the approved copy refuses" 1 "$RC"
[ ! -e "$MARK" ] && ok "a changed done.sh is not run" || bad "changed done.sh ran"
git -C "$R" reset -q --hard HEAD~1; SHA="$(git -C "$R" rev-parse HEAD)"
git -C "$R" commit -q --allow-empty -m "new push after the review"
OUT="$(gate)"; RC=$?
expect "a review of an older HEAD does not count" 1 "$RC"
printf '%s' "$OUT" | grep -q '독립 리뷰' && ok "the refusal is the missing review of the new HEAD" || bad "message: $OUT"
git -C "$R" reset -q --hard HEAD~1
printf -- '~~~\n```\n~~~\n- [필수] after a fence that stays closed\n[필수] 0건\n' > "$RV"
OUT="$(gate)"; RC=$?
expect "a fence closes only with its own char: the finding counts" 1 "$RC"
printf -- '```inline``` code at a line start\n[필수] 0건\n' > "$RV"
OUT="$(gate)"; RC=$?
expect "inline code at a line start is no fence: the count line still counts" 0 "$RC"
printf -- '**1. [필수]** bold numbered finding\n[필수] 0건\n' > "$RV"
OUT="$(gate)"; RC=$?
expect "a bold numbered finding counts" 1 "$RC"
printf -- '- [제안] rename\n```\n[필수] inside a code block\n```\n**[필수] 0건**\n' > "$RV"
OUT="$(gate)"; RC=$?
expect "the summary line 「[필수] 0건」 is not a finding" 0 "$RC"
python3 "$CLI" --cwd "$R" status | grep -q "$SHA" && ok "head sha recorded for PR 7" || bad "not recorded"
printf '%s' "$OUT" | grep -q -- "--match-head-commit $SHA" && ok "prints the merge command to run" || bad "no command: $OUT"
printf '[필수] 0건\n' > "$RV9"
OUT="$(env PR_HEAD=ffff bash -c "cd '$R' && PATH='$G:$PATH' python3 '$CLI' merge-ok --pr 9" 2>&1)"; RC=$?
expect "PR head differing from the checked HEAD refuses" 1 "$RC"
printf '%s' "$OUT" | grep -q '머리' && ok "the refusal names the head mismatch" || bad "message: $OUT"

echo "R2b no checks, --wait, and the hook's stealth_wait_ci"
RV11="$(python3 "$CLI" --cwd "$R" review-path --pr 11)"; printf '[필수] 0건\n' > "$RV11"
CLOG="$(tmpd)/checks.log"; : > "$CLOG"
wgate() { env "$@" bash -c "cd '$R' && PATH='$G:$PATH' CHECKS_LOG='$CLOG' python3 '$CLI' merge-ok --pr 11 \${WAIT:+--wait}" 2>&1; }
mguard() { python3 -c 'import json,sys; print(json.dumps({"session_id":"s1","cwd":sys.argv[1],"tool_name":"Bash","tool_input":{"command":sys.argv[2]}}))' "$R" "gh pr merge 11 --squash --match-head-commit $SHA" | env "$@" python3 "$GUARD" >/dev/null 2>&1; GRC=$?; }
OUT="$(wgate ROLLUP=0 ACTIVE_WF=0 CHECKS_RC=1)"; RC=$?
expect "no checks and no active workflow: the gate records a pass" 0 "$RC"
printf '%s' "$OUT" | grep -q 'stealth_wait_ci' && ok "says the merge needs stealth_wait_ci" || bad "message: $OUT"
[ ! -s "$CLOG" ] && ok "no checks: gh pr checks is not called" || bad "called: $(cat "$CLOG")"
python3 "$CLI" --cwd "$R" status | grep -q '"merge_no_ci": {"11"' && ok "recorded as merge_no_ci" || bad "not recorded as no-CI"
mguard
expect "hook: option unset blocks a merge without checks" 2 "$GRC"
mguard CLAUDE_PLUGIN_OPTION_STEALTH_WAIT_CI=false
expect "hook: option false blocks it" 2 "$GRC"
mguard CLAUDE_PLUGIN_OPTION_STEALTH_WAIT_CI=" True "
expect "hook: option true allows it" 0 "$GRC"
OUT="$(wgate CLAUDE_PLUGIN_OPTION_STEALTH_WAIT_CI=true ROLLUP=0 ACTIVE_WF=0 DONE_RC=1)"; RC=$?
expect "no checks: done.sh failing still refuses" 1 "$RC"
OUT="$(wgate ROLLUP=0 ACTIVE_WF=2)"; RC=$?
expect "no checks yet but active workflows: refuses (checks not attached yet)" 1 "$RC"
printf '%s' "$OUT" | grep -q '워크플로가 2개' && ok "names the active workflows" || bad "message: $OUT"
OUT="$(wgate ROLLUP=0 ACTIVE_WF=fail)"; RC=$?
expect "unreadable workflow list refuses" 1 "$RC"
OUT="$(wgate ROLLUP=fail)"; RC=$?
expect "unreadable check list refuses" 1 "$RC"
OUT="$(wgate ROLLUP=junk)"; RC=$?
expect "a non-number check count refuses" 1 "$RC"
J="$(cd "$PLUGIN/scripts" && python3 -c 'import sos_stealth_merge as m; print(m.ROLLUP_JQ)')"
echo '{"statusCheckRollup":null}' | jq -e "$J" >/dev/null 2>&1 && bad "null rollup reads as a count" || ok "null rollup fails the jq query"
echo '{}' | jq -e "$J" >/dev/null 2>&1 && bad "missing rollup reads as a count" || ok "missing rollup fails the jq query"
[ "$(echo '{"statusCheckRollup":[1,2]}' | jq "$J")" = 2 ] && ok "a check list reads as its length" || bad "jq length"
W="$(cd "$PLUGIN/scripts" && python3 -c 'import sos_stealth_merge as m; print(m.ACTIVE_WF_JQ)')"
[ "$(echo '{"workflows":[{"state":"active"},{"state":"disabled_manually"},{"state":"active"}]}' | jq "$W")" = 2 ] && ok "only active workflows count" || bad "active workflow count"
[ "$(echo '{"workflows":[]}' | jq "$W")" = 0 ] && ok "no workflow reads as 0" || bad "empty workflow list"
echo '{"workflows":null}' | jq -e "$W" >/dev/null 2>&1 && bad "null workflow list reads as a count" || ok "null workflow list fails the jq query"
: > "$CLOG"
OUT="$(wgate WAIT=1 ROLLUP=3 CHECKS_RC=0)"; RC=$?
expect "--wait: checks that pass after waiting pass" 0 "$RC"
grep -q -- '--watch' "$CLOG" && ok "--wait uses gh pr checks --watch" || bad "no --watch: $(cat "$CLOG")"
python3 "$CLI" --cwd "$R" status | grep -q '"merge_no_ci": {}' && ok "a pass with checks clears merge_no_ci" || bad "merge_no_ci kept"
mguard
expect "hook: a PR whose checks passed merges with the option off" 0 "$GRC"
: > "$CLOG"
OUT="$(wgate ROLLUP=3 CHECKS_RC=0)"; RC=$?
expect "without --wait: checks pass" 0 "$RC"
grep -q -- '--watch' "$CLOG" && bad "waited without --wait" || ok "without --wait it does not wait"
OUT="$(wgate WAIT=1 ROLLUP=3 CHECKS_RC=1)"; RC=$?
expect "--wait: a failing check still refuses" 1 "$RC"
OUT="$(wgate WAIT=1 ROLLUP=3 CHECKS_RC=0 HEAD_AFTER=ffff)"; RC=$?; rm -f "$CLOG.head"
expect "--wait: a PR head that moved while waiting refuses" 1 "$RC"
printf '%s' "$OUT" | grep -q '머리(ffff)' && ok "names the moved head" || bad "message: $OUT"
: > "$CLOG"
OUT="$(wgate WAIT=1 ROLLUP=3 CHECKS_RC=0 DONE_RC=1)"; RC=$?
expect "--wait: another gate failing refuses" 1 "$RC"
[ ! -s "$CLOG" ] && ok "--wait does not wait when another gate already failed" || bad "waited anyway"
START=$SECONDS
OUT="$(wgate WAIT=1 SOS_STEALTH_CI_TIMEOUT=5 ROLLUP=3 CHECKS_SLEEP=60 CHECKS_RC=0)"; RC=$?
expect "--wait: checks still running at the limit refuse" 1 "$RC"
[ $((SECONDS - START)) -lt 55 ] && ok "stops waiting at SOS_STEALTH_CI_TIMEOUT (at least 30 s)" || bad "took $((SECONDS - START))s"
printf '%s' "$OUT" | grep -q '30초 안에 끝나지 않았어. 같은 턴에서 다시 돌려' && ok "the timeout tells the run to go again" || bad "message: $OUT"
T="$(cd "$PLUGIN/scripts" && env -u SOS_STEALTH_CI_TIMEOUT python3 -c 'import sos_stealth_merge as m; print(m.ci_timeout(0), m.ci_timeout(400), m.ci_timeout(560))')"
[ "$T" = "420 170 30" ] && ok "CI wait fits the Bash budget left after done.sh" || bad "ci_timeout: $T"
T="$(cd "$PLUGIN/scripts" && SOS_STEALTH_CI_TIMEOUT=900 python3 -c 'import sos_stealth_merge as m; print(m.ci_timeout(400))')"
[ "$T" = 900 ] && ok "an explicit SOS_STEALTH_CI_TIMEOUT wins" || bad "explicit timeout: $T"
for v in '' ' ' bad; do
  T="$(cd "$PLUGIN/scripts" && SOS_STEALTH_CI_TIMEOUT="$v" python3 -c 'import sos_stealth_merge as m; print(m.ci_timeout(400))')"
  [ "$T" = 170 ] && ok "SOS_STEALTH_CI_TIMEOUT='$v' falls back to the budget" || bad "fallback for '$v': $T"
done
T="$(cd "$PLUGIN/scripts" && SOS_STEALTH_CI_TIMEOUT=5 python3 -c 'import sos_stealth_merge as m; print(m.ci_timeout(0))')"
[ "$T" = 30 ] && ok "an explicit value below 30 s becomes 30" || bad "floor: $T"
python3 - "$PLUGIN/.claude-plugin/plugin.json" <<'PYEOF' && ok "plugin.json offers stealth_wait_ci, default false" || bad "plugin.json lacks stealth_wait_ci"
import json, sys
o = json.load(open(sys.argv[1]))["userConfig"]["stealth_wait_ci"]
sys.exit(0 if o["type"] == "boolean" and o["default"] is False else 1)
PYEOF

echo "R2c the gate runs the comment and overlap checks itself on the HEAD"
R_R2="$R"; G_R2="$G"  # R3 goes on with the repo of R2
R="$(approved_repo)"; G="$(tmpd)"
stub "$G" gh 'case "$*" in *"pr checks"*) exit 0;; *statusCheckRollup*) echo 1;; *"pr view"*) git rev-parse HEAD;; esac'
cgate() { (cd "$R" && PATH="$G:$PATH" python3 "$CLI" merge-ok --pr 7 2>&1); }
# app.sh, not a backend file: a backend change would also need the effects check (sos_effects.py gate)
printf 'x = 1  # HACK\n' > "$R/app.sh"; git -C "$R" add app.sh; git -C "$R" commit -qm "stopgap note"
printf '[필수] 0건\n' > "$(python3 "$CLI" --cwd "$R" review-path --pr 7)"
OUT="$(cgate)"; RC=$?
expect "a stopgap comment refuses the merge" 1 "$RC"
printf '%s' "$OUT" | grep -q 'comment-check' && ok "names the comment check" || bad "message: $OUT"
RF="$(python3 "$PLUGIN/scripts/sos_results.py" --cwd "$R" record comment-check PASS --base main)"
OUT="$(cgate)"; RC=$?
expect "a PASS written by hand does not count: the gate checks again" 1 "$RC"
grep -q '"status": "FAIL"' "$RF" && ok "the gate overwrote the hand-written result" || bad "result: $(cat "$RF")"
printf 'x = 1  # read by the plugin loader\n' > "$R/app.sh"; git -C "$R" commit -qam "say why"
printf '[필수] 0건\n' > "$(python3 "$CLI" --cwd "$R" review-path --pr 7)"
OUT="$(cgate)"; RC=$?
expect "a plain comment passes the gate" 0 "$RC"
mkdir "$R/docs/COMMENT-LEDGER.md"  # an empty folder: git status stays clean, the check cannot read its ledger
OUT="$(cgate)"; RC=$?
expect "a rerun that breaks does not reuse the earlier PASS" 1 "$RC"
printf '%s' "$OUT" | grep -q 'comment-check' && ok "names the broken comment check" || bad "message: $OUT"
rmdir "$R/docs/COMMENT-LEDGER.md"
echo "R2d the gate runs the lint rules on the HEAD: a match refuses the merge, no rule file is N/A"
mkdir -p "$R/lint-rules/rules"
cp "$PLUGIN/standards/common/lint-rules/sgconfig.yml" "$R/"
cp "$PLUGIN/standards/common/lint-rules/rules/no-bare-except-pass.yml" "$R/lint-rules/rules/"
printf 'try:\n    x = 1\nexcept ValueError:\n    pass\n' > "$R/swallow.py"
git -C "$R" add -A; git -C "$R" commit -qm "lint rule and a match"
printf '[필수] 0건\n' > "$(python3 "$CLI" --cwd "$R" review-path --pr 7)"
OUT="$(cgate)"; RC=$?
expect "a lint-rule match (or no ast-grep) refuses the merge" 1 "$RC"
printf '%s' "$OUT" | grep -q 'lint-rules' && ok "names the lint-rules check" || bad "message: $OUT"
git -C "$R" rm -qr lint-rules sgconfig.yml swallow.py; git -C "$R" commit -qm "no lint rules"
printf '[필수] 0건\n' > "$(python3 "$CLI" --cwd "$R" review-path --pr 7)"
OUT="$(cgate)"; RC=$?
expect "no rule file: lint-rules is N/A and the gate passes" 0 "$RC"
OUT="$(PYTHONPATH="$PLUGIN/scripts" python3 -c 'from sos_stealth_merge import done_limit as d; print(d(0), d(100), d(560))' 2>&1)"
[ "$OUT" = "540 470 30" ] && ok "done.sh gets what is left of the 570 s budget after the checks" || bad "done_limit: $OUT"
git -C "$R" checkout -q main; printf 'y = 2\n' > "$R/app.sh"; git -C "$R" add app.sh; git -C "$R" commit -qm "main: app"
git -C "$R" checkout -q feat/demo
printf '[필수] 0건\n' > "$(python3 "$CLI" --cwd "$R" review-path --pr 7)"
OUT="$(cgate)"; RC=$?
expect "a file the base also changed refuses the merge" 1 "$RC"
printf '%s' "$OUT" | grep -q 'stale-branch' && ok "names the overlap check" || bad "message: $OUT"
R="$R_R2"; G="$G_R2"

echo "R3 gh pr merge only with the recorded head"
bguard() { python3 -c 'import json,sys; print(json.dumps({"session_id":"s1","cwd":sys.argv[1],"tool_name":"Bash","tool_input":{"command":sys.argv[2]}}))' "$1" "$2" | python3 "$GUARD" 2>/dev/null; GRC=$?; }
bguard "$R" "gh pr merge 7 --squash --match-head-commit $SHA"
expect "recorded PR with its head merges" 0 "$GRC"
bguard "$R" "gh pr merge 7 --squash"
expect "without --match-head-commit blocked" 2 "$GRC"
bguard "$R" "gh pr merge 7 --squash --match-head-commit ffff"
expect "another head blocked" 2 "$GRC"
bguard "$R" "gh pr merge 8 --squash --match-head-commit $SHA"
expect "a PR without a gate pass blocked" 2 "$GRC"
bguard "$R" "gh pr merge --squash"
expect "merge without a PR number blocked" 2 "$GRC"
python3 "$CLI" --cwd "$R" pause --reason human >/dev/null
bguard "$R" "gh pr merge 8 --squash"
expect "paused: a person decides" 0 "$GRC"

echo "R4 procedure text"
CY="$PLUGIN/skills/cycle/SKILL.md"; DL="$PLUGIN/references/done-loop.md"
for w in -- '--stealth' 'sos_stealth.py" start' 'sos_stealth.py" freeze' 'merge-ok' 'sos-debate.py' 'DECISIONS.md' \
         'STEALTH-REPORT.md' '이어서 진행' '--draft' '--match-head-commit' '재시도' \
         'review-path' '[필수] N건' 'git pull' 'stealth_wait_ci' 'TEST-LEDGER 기록 단계는 건너뛴다' '커밋하지 않고'; do
  [ "$w" = -- ] && continue
  grep -qF -- "$w" "$CY" && ok "cycle mentions $w" || bad "cycle lacks $w"
done
grep -q 'ralph-loop' "$DL" && bad "done-loop still points at the ralph-loop plugin" || ok "done-loop no longer uses ralph-loop"
grep -q 'Base directory' "$CY" && ok "cycle finds <sos> from the skill's Base directory" || bad "cycle lacks Base directory"
grep -q 'plugins/cache' "$CY" && bad "cycle still looks up the plugin cache" || ok "cycle does not look up the plugin cache"
grep -q 'python3 <sos>/\|`sos_stealth\.py ' "$CY" && bad "cycle has an unquoted or bare <sos> script" || ok "cycle quotes every <sos> script"
# A cache path fixed to the home folder ignores CLAUDE_CONFIG_DIR (the README form uses it as the default).
HOMECACHE="$(printf '%s' '(~|\$HOME|\$\{HOME\})/\.claude/plugins/cache')"
grep -rnE "$HOMECACHE" "$PLUGIN" | grep -v 'CLAUDE_CONFIG_DIR' && bad "a plugin file hard-codes the home plugin cache" || ok "no home plugin cache path without CLAUDE_CONFIG_DIR"
grep -q 'stealth\|스텔스' "$DL" && ok "done-loop points at stealth" || bad "done-loop lacks stealth"
[ ! -e "$PLUGIN/references/ralph-prompt.md" ] && ok "ralph-prompt.md removed" || bad "ralph-prompt.md still there"
grep -rq 'ralph-prompt\|무인-장시간-실행--ralph-loop' "$PLUGIN" && bad "a link to the removed section remains" || ok "no dead ralph links"

echo "R5 measure gates: start needs the design, merge-ok needs the result"
for fn in $(declare -F | awk '{print $3}' | grep '^tc_006_' | sort); do CUR="$(printf '%s' "$fn" | tr 'a-z_' 'A-Z-')"; "$fn"; done

summary
