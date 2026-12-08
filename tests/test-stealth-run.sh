#!/usr/bin/env bash
# PR 4c: stealth run — debate (codex + agy, Claude fallback), merge gate
# (done.sh + CI + review [필수] 0 -> gh pr merge only with the recorded head),
# and the cycle/done-loop procedure text.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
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
  for d in SPEC TC DESIGN; do printf -- '---\nstatus: approved\n---\n' > "$r/$F/$d.md"; done
  printf '#!/bin/sh\nexit "${DONE_RC:-0}"\n' > "$r/$F/done.sh"; chmod +x "$r/$F/done.sh"; cp "$r/$F/done.sh" "$r/$F/done.sh.approved"
  git -C "$r" add -A && git -C "$r" commit -qm init && git -C "$r" checkout -qb feat/demo
  (cd "$r" && python3 "$CLI" start --feature-dir "$F" --task T1:one >/dev/null)
  echo "$r"
}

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
stub "$G" gh "case \"\$*\" in *'pr checks'*) exit \"\${CHECKS_RC:-0}\";; *'pr view'*) echo \"\${PR_HEAD:-\$(git rev-parse HEAD)}\";; esac"
gate() { (cd "$R" && PATH="$G:$PATH" python3 "$CLI" merge-ok --pr "${1:-7}" 2>&1); }
RV="$(python3 "$CLI" --cwd "$R" review-path --pr 7)"; RV9="$(python3 "$CLI" --cwd "$R" review-path --pr 9)"
case "$RV" in "$R"/.git/*) ok "review path is inside .git, outside the worktree";; *) bad "review path: $RV";; esac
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
for w in -- '--stealth' 'sos_stealth.py start' 'sos_stealth.py freeze' 'merge-ok' 'sos-debate.py' 'DECISIONS.md' \
         'STEALTH-REPORT.md' '이어서 진행' '--draft' '--match-head-commit' '재시도' \
         'review-path' '[필수] N건' 'git pull' 'TEST-LEDGER 기록 단계는 건너뛴다' '커밋하지 않고'; do
  [ "$w" = -- ] && continue
  grep -qF -- "$w" "$CY" && ok "cycle mentions $w" || bad "cycle lacks $w"
done
grep -q 'ralph-loop' "$DL" && bad "done-loop still points at the ralph-loop plugin" || ok "done-loop no longer uses ralph-loop"
grep -q 'stealth\|스텔스' "$DL" && ok "done-loop points at stealth" || bad "done-loop lacks stealth"
[ ! -e "$PLUGIN/references/ralph-prompt.md" ] && ok "ralph-prompt.md removed" || bad "ralph-prompt.md still there"
grep -rq 'ralph-prompt\|무인-장시간-실행--ralph-loop' "$PLUGIN" && bad "a link to the removed section remains" || ok "no dead ralph links"

summary
