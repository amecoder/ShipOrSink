#!/usr/bin/env bash
# PR 4a: stealth ralph — start check, Stop-hook loop, pause on a human prompt
# and restate-gate bypass while running. The guard is tests/test-stealth-guard.sh.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
CLI="$PLUGIN/scripts/sos_stealth.py"
LOOP="$PLUGIN/hooks/stealth_loop.py"
GATE="$PLUGIN/hooks/restate_gate.py"
for f in "$CLI" "$LOOP"; do
  [ -f "$f" ] || { echo "  FAIL missing: $f"; echo "PASS=0 FAIL=1"; exit 1; }
done

TMPS=()
trap 'rm -rf "${TMPS[@]}"' EXIT
F=docs/features/2026-12-08_demo

# approved_repo: a repo on branch feat/demo with approved SPEC/TC/DESIGN
approved_repo() {
  local r
  r="$(mk_repo)"; TMPS+=("$r")
  mkdir -p "$r/$F" "$r/docs"
  for d in SPEC TC DESIGN; do printf -- '---\nstatus: approved\nuntil: merge\n---\n# %s\n' "$d" > "$r/$F/$d.md"; done
  measure_doc > "$r/$F/MEASURE.md"
  printf '#!/bin/sh\ncheck() { echo "PASS $1"; }\ncheck AC-01\ncheck AC-02\necho "DONE 2/2"\nexit 0\n' > "$r/$F/done.sh"; cp "$r/$F/done.sh" "$r/$F/done.sh.approved"
  printf '# ledger\n' > "$r/docs/TEST-LEDGER.md"
  git -C "$r" add -A && git -C "$r" commit -qm init && git -C "$r" checkout -qb feat/demo
  echo "$r"
}

start() { # repo [extra args] — sets OUT RC
  local r="$1"; shift
  OUT="$(cd "$r" && python3 "$CLI" start --feature-dir "$F" --task T1:first:AC-01 --task T2:second:AC-02 "$@" 2>&1)"; RC=$?
}
state_of() { python3 "$CLI" --cwd "$1" status; }
field() { state_of "$1" | python3 -c "import json,sys; d=json.load(sys.stdin); print(eval(sys.argv[1], {}, {'d': d}))" "$2"; }

stop_hook() { # repo session [stop_hook_active]
  python3 -c 'import json,sys; print(json.dumps({"hook_event_name":"Stop","session_id":sys.argv[1],"cwd":sys.argv[2],"stop_hook_active":sys.argv[3]=="true"}))' "$2" "$1" "${3:-false}" | python3 "$LOOP" stop
}
prompt_hook() { # repo session prompt
  python3 -c 'import json,sys; print(json.dumps({"hook_event_name":"UserPromptSubmit","session_id":sys.argv[1],"cwd":sys.argv[2],"prompt":sys.argv[3]}))' "$2" "$1" "$3" | python3 "$LOOP" prompt
}

echo "S1 start check"
R="$(approved_repo)"
start "$R"
expect "approved feature on a feature branch starts" 0 "$RC"
[ "$(field "$R" "d['status']")" = running ] && ok "state is running" || bad "state not running: $(state_of "$R")"
[ "$(field "$R" "[t['id'] for t in d['tasks']]")" = "['T1', 'T2']" ] && ok "task list kept" || bad "tasks: $(state_of "$R")"
[ "$(field "$R" "d['current']")" = T1 ] && ok "first task is current" || bad "current wrong"
start "$R"
expect "a second start while running is refused" 1 "$RC"
R2="$(approved_repo)"; sed -i.bak 's/approved/draft/' "$R2/$F/TC.md" && rm -f "$R2/$F/TC.md.bak"
start "$R2"
expect "unapproved TC refuses" 1 "$RC"
printf '%s' "$OUT" | grep -q 'TC.md' && ok "names TC.md" || bad "no TC.md in: $OUT"
R3="$(approved_repo)"; rm "$R3/$F/done.sh.approved"
start "$R3"
expect "missing done.sh.approved refuses" 1 "$RC"
R4="$(approved_repo)"; git -C "$R4" checkout -q main
start "$R4"
expect "default branch refuses" 1 "$RC"
R5="$(approved_repo)"; NOJQ="$(mktemp -d "${TMPDIR:-/tmp}/sos-nojq.XXXXXX")"; TMPS+=("$NOJQ")
PYBIN="$(python3 -c 'import sys; print(sys.executable)')"
ln -s "$(command -v git)" "$NOJQ/git"; ln -s "$(command -v bash)" "$NOJQ/bash"; ln -s "$PYBIN" "$NOJQ/python3"
OUT="$(cd "$R5" && PATH="$NOJQ" "$PYBIN" "$CLI" start --feature-dir "$F" --task T1:x 2>&1)"; RC=$?
expect "doctor finding no jq refuses" 1 "$RC"
printf '%s' "$OUT" | grep -q 'jq' && ok "names jq" || bad "no jq in: $OUT"
R6="$(approved_repo)"; mkdir -p "$R6-out/$F"; TMPS+=("$R6-out"); cp "$R6/$F"/* "$R6-out/$F/"
OUT="$(cd "$R6" && python3 "$CLI" start --feature-dir "../$(basename "$R6")-out/$F" --task T1:x 2>&1)"; RC=$?
expect "a feature folder outside the repo refuses" 1 "$RC"
start "$R6" --task T1:again
expect "duplicate task ids refuse" 1 "$RC"
start "$R6" --max-stops 0
expect "max-stops 0 refuses" 1 "$RC"
OUT="$(cd "$R6" && python3 "$CLI" resume 2>&1)"; RC=$?
expect "there is no resume command (only a person resumes)" 2 "$RC"

echo "S2 Stop hook loop"
R="$(approved_repo)"
[ -z "$(stop_hook "$R" s1)" ] && ok "no state: lets the turn stop" || bad "blocked without state"
start "$R"
W0="$R-wt0"; TMPS+=("$W0"); git -C "$R" worktree add -q "$W0" -b side 2>/dev/null
[ -z "$(stop_hook "$W0" sx)" ] && ok "unbound run: a session on another branch does not take it" || bad "another branch took the run"
prompt_hook "$W0" sx "다른 작업 폴더의 글" >/dev/null
[ "$(field "$R" "d['paused']")" = False ] && ok "unbound run: words on another branch do not pause it" || bad "paused from another branch"
[ -z "$(stop_hook "$R" "")" ] && ok "an empty session id does not bind" || bad "bound an empty session"
O="$(stop_hook "$R" s1)"
printf '%s' "$O" | grep -q '"decision": "block"' && ok "running: blocks the stop" || bad "no block: $O"
printf '%s' "$O" | grep -q 'state.json' && ok "reason points at the state file" || bad "reason: $O"
[ "$(field "$R" "d['session_id']")" = s1 ] && ok "first Stop claims the session" || bad "session not claimed"
[ -z "$(stop_hook "$R" other)" ] && ok "another session is not driven" || bad "drove another session"
O="$(stop_hook "$R" s1 true)"
printf '%s' "$O" | grep -q block && ok "keeps going when stop_hook_active is true" || bad "stopped on stop_hook_active"
python3 "$CLI" --cwd "$R" pause --reason test >/dev/null
[ -z "$(stop_hook "$R" s1)" ] && ok "paused: lets the turn stop" || bad "blocked while paused"
prompt_hook "$R" s1 "이어서 진행" >/dev/null
# stall: nothing changes over 3 continuations in a row -> the next stop pauses
for _ in 1 2 3; do stop_hook "$R" s1 >/dev/null; done
O="$(stop_hook "$R" s1)"
printf '%s' "$O" | grep -q decision && bad "blocked on stall: $O" || ok "stall lets the turn stop"
[ "$(field "$R" "d['paused']")" = True ] && ok "no progress for 3 stops pauses" || bad "did not pause on stall: $(state_of "$R")"
[ "$(field "$R" "d['pause_reason']")" = stalled ] && ok "pause reason is stalled" || bad "reason: $(field "$R" "d['pause_reason']")"
prompt_hook "$R" s1 "이어서 진행" >/dev/null
# editing an already modified file is progress (the diff changes, the status line does not)
echo a > "$R/b"; git -C "$R" add b; git -C "$R" commit -qm b; echo 1 >> "$R/b"
for i in 2 3 4 5 6; do stop_hook "$R" s1 >/dev/null; echo "$i" >> "$R/b"; done
[ "$(field "$R" "d['paused']")" = False ] && ok "content edits count as progress" || bad "paused while editing: $(field "$R" "d['pause_reason']")"
python3 "$CLI" --cwd "$R" task T1 --status merged --pr 7 >/dev/null
[ "$(field "$R" "d['current']")" = T2 ] && ok "finishing T1 moves to T2" || bad "current: $(field "$R" "d['current']")"
python3 "$CLI" --cwd "$R" task T2 --status draft --pr 8 --note "AC-2 failed twice" >/dev/null
O="$(stop_hook "$R" s1)"
printf '%s' "$O" | grep -q 'STEALTH-REPORT' && ok "all tasks done: asks for the report" || bad "no report ask: $O"
grep -q "$CLI" <<<"$O" && ok "the report ask names the real CLI path" || bad "no real path: $O"
python3 "$CLI" --cwd "$R" finish >/dev/null
[ -z "$(stop_hook "$R" s1)" ] && ok "finished: lets the turn stop" || bad "blocked after finish"
python3 "$CLI" --cwd "$R" pause >/dev/null 2>&1; expect "a finished run takes no more changes" 1 "$?"
R="$(approved_repo)"; start "$R" --max-stops 2
stop_hook "$R" s1 >/dev/null; echo x >> "$R/a"; stop_hook "$R" s1 >/dev/null; echo y >> "$R/a"
! stop_hook "$R" s1 | grep -q decision && ok "max stops reached: stops" || bad "ran past max stops"
[ "$(field "$R" "d['pause_reason']")" = max-stops ] && ok "pause reason is max-stops" || bad "reason: $(field "$R" "d['pause_reason']")"
prompt_hook "$R" s1 "이어서 진행" >/dev/null
stop_hook "$R" s1 | grep -q decision && ok "resume after max-stops starts a new count" || bad "stopped right after resume"

R="$(approved_repo)"; start "$R"; stop_hook "$R" s1 >/dev/null
printf 'caf\xe9\n' > "$R/latin1.txt"; git -C "$R" add latin1.txt; git -C "$R" commit -qm l; printf 'na\xefve\n' >> "$R/latin1.txt"
stop_hook "$R" s1 | grep -q decision && ok "a changed non-UTF-8 file does not break the loop" || bad "loop broke on non-UTF-8 diff"

echo "S3 human prompt pauses, 「이어서 진행」 resumes"
R="$(approved_repo)"; start "$R"; stop_hook "$R" s1 >/dev/null
prompt_hook "$R" s1 "잠깐, 지금 어디까지 했어?" >/dev/null
[ "$(field "$R" "d['paused']")" = True ] && ok "human words pause" || bad "not paused"
[ "$(field "$R" "d['pause_reason']")" = human ] && ok "pause reason is human" || bad "reason wrong"
prompt_hook "$R" s1 "<task-notification>done</task-notification>" >/dev/null
[ "$(field "$R" "d['pause_reason']")" = human ] && ok "a notification changes nothing" || bad "notification touched state"
O="$(prompt_hook "$R" s2 "이어서 진행")"
[ "$(field "$R" "d['paused']")" = False ] && ok "「이어서 진행」 resumes" || bad "not resumed"
[ "$(field "$R" "d['session_id']")" = s2 ] && ok "resume claims the new session" || bad "session not moved"
printf '%s' "$O" | grep -q 'state.json' && ok "resume tells where the state is" || bad "no context: $O"
prompt_hook "$R" s9 "다른 세션의 글" >/dev/null
[ "$(field "$R" "d['paused']")" = False ] && ok "another session's words do not pause" || bad "paused by another session"
prompt_hook "$R" s2 "pause" >/dev/null
prompt_hook "$R" s2 "/sos:cycle --stealth 중단" >/dev/null
[ "$(field "$R" "d['paused']")" = True ] && ok "「/sos:cycle --stealth 중단」 is not a resume" || bad "resumed on extra words"
prompt_hook "$R" s2 "/sos:cycle --stealth --resume" >/dev/null
[ "$(field "$R" "d['paused']")" = False ] && ok "the resume command resumes" || bad "resume command ignored"
W="$R-wt"; TMPS+=("$W"); git -C "$R" worktree add -q "$W" -b other 2>/dev/null
prompt_hook "$W" s7 "이어서 진행" >/dev/null
[ "$(field "$R" "d['session_id']")" = s2 ] && ok "「이어서 진행」 from another branch does not take the run" || bad "run taken: $(field "$R" "d['session_id']")"
R="$(approved_repo)"; start "$R"; stop_hook "$R" s1 >/dev/null
python3 "$CLI" --cwd "$R" task T1 --status merged >/dev/null; python3 "$CLI" --cwd "$R" task T2 --status merged >/dev/null
python3 "$CLI" --cwd "$R" finish >/dev/null
git -C "$R" checkout -qb feat/two; start "$R"; git -C "$R" checkout -q feat/demo
[ "$(field "$R" "d['branch']")" = feat/two ] && ok "a finished branch does not hide the running run" || bad "saw: $(field "$R" "d['branch']")"

echo "S3b a run left bound to a closed session: a person chooses to take it over"
R="$(approved_repo)"; start "$R"; stop_hook "$R" s1 >/dev/null
O="$(prompt_hook "$R" s2 "안녕, 상태 좀 봐 줘")"
printf '%s' "$O" | grep -q '끝나지 않은 스텔스가 있다' && ok "new session: offers the choice" || bad "no offer: $O"
printf '%s' "$O" | grep -q '「이어서 진행」' && ok "offer names the resume words" || bad "offer lacks the words: $O"
printf '%s' "$O" | grep -q '현재 작업 T1' && ok "offer names the task" || bad "offer lacks the task: $O"
[ "$(field "$R" "d['session_id']")" = s1 ] && ok "offer does not take the run" || bad "run moved on an offer"
[ "$(field "$R" "d['paused']")" = False ] && ok "offer does not pause the run" || bad "offer paused the run"
[ -z "$(prompt_hook "$R" s2 "두 번째 글")" ] && ok "offer once per session" || bad "offered twice"
O="$(prompt_hook "$R" s2 "이어서 진행")"
[ "$(field "$R" "d['session_id']")" = s2 ] && ok "「이어서 진행」 takes over a run bound to another session" || bad "not taken: $(field "$R" "d['session_id']")"
printf '%s' "$O" | grep -q '이어서 진행한다' && ok "takeover tells the model to go on" || bad "no go-on note: $O"
[ -z "$(stop_hook "$R" s1)" ] && ok "the old session's Stop hook lets go" || bad "old session still driven"
stop_hook "$R" s2 | grep -q decision && ok "the new session is driven" || bad "new session not driven"
R="$(approved_repo)"; start "$R"; stop_hook "$R" s1 >/dev/null
prompt_hook "$R" s3 "/sos:cycle --stealth --resume" >/dev/null
[ "$(field "$R" "d['session_id']")" = s3 ] && ok "the launcher's first prompt takes over too" || bad "launcher prompt did not take over"
R="$(approved_repo)"; start "$R"; stop_hook "$R" s1 >/dev/null
W="$R-wt"; TMPS+=("$W"); git -C "$R" worktree add -q "$W" -b elsewhere 2>/dev/null
[ -z "$(prompt_hook "$W" s4 "안녕")" ] && ok "another branch: no offer" || bad "offered on another branch"
prompt_hook "$W" s4 "이어서 진행" >/dev/null
[ "$(field "$R" "d['session_id']")" = s1 ] && ok "another branch: no takeover" || bad "taken from another branch"
R="$(approved_repo)"; start "$R"; stop_hook "$R" s1 >/dev/null; prompt_hook "$R" s1 "멈춰" >/dev/null
O="$(prompt_hook "$R" s5 "뭐 하고 있었지")"
printf '%s' "$O" | grep -q '멈춤(human)' && ok "paused run: the offer says paused" || bad "paused offer: $O"
[ "$(field "$R" "d['paused']")" = True ] && ok "paused run stays paused after the offer" || bad "offer resumed the run"

echo "S3c takeover edges"
R="$(approved_repo)"; start "$R"; stop_hook "$R" s1 >/dev/null
[ -z "$(prompt_hook "$R" s2 "<task-notification>x</task-notification>")" ] && ok "a notification gets no offer" || bad "offered on a notification"
printf '%s' "$(prompt_hook "$R" s2 "안녕")" | grep -q '끝나지 않은 스텔스' && ok "the next real prompt still gets the offer" || bad "offer lost after a notification"
printf '%s' "$(prompt_hook "$R" s3 "안녕")" | grep -q '끝나지 않은 스텔스' && ok "each new session gets its own offer" || bad "s3 not offered"
prompt_hook "$R" s2 "/sos:cycle --stealth" >/dev/null
[ "$(field "$R" "d['session_id']")" = s2 ] && ok "/sos:cycle --stealth alone takes over" || bad "bare command did not take over"
[ "$(field "$R" "'s2' in d.get('offered', [])")" = False ] && ok "the taker leaves the offered list" || bad "taker still offered"
prompt_hook "$R" s3 "이어서 진행" >/dev/null
printf '%s' "$(prompt_hook "$R" s2 "어디까지 했지")" | grep -q '끝나지 않은 스텔스' && ok "a session the run was taken from is offered again" || bad "s2 not offered after losing the run"
D="$(mktemp -d "${TMPDIR:-/tmp}/sos-gate.XXXXXX")"; TMPS+=("$D"); mkdir -p "$D/restate-gate"
for x in s2 s3; do echo '{"state":"locked"}' > "$D/restate-gate/$x.json"; done
gate_as() { printf '{"session_id":"%s","cwd":"%s","tool_name":"Write","tool_input":{"file_path":"%s/src.py","content":"x"}}' "$1" "$R" "$R" | CLAUDE_PLUGIN_DATA="$D" python3 "$GATE" tool; }
[ -z "$(gate_as s3)" ] && ok "after takeover the new session passes the locked gate" || bad "taker denied: $(gate_as s3)"
[ -n "$(gate_as s2)" ] && ok "the session it was taken from is locked again" || bad "old session still passes"
python3 - "$(python3 "$CLI" --cwd "$R" path)" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d["offered"] = None; json.dump(d, open(p, "w"))
PY
printf '%s' "$(prompt_hook "$R" s8 "안녕")" | grep -q '끝나지 않은 스텔스' && ok "a broken offered value still offers" || bad "offered: null broke the offer"

R="$(approved_repo)"; start "$R"; stop_hook "$R" s1 >/dev/null
git -C "$R" checkout -qb feat/demo-T2
printf '%s' "$(prompt_hook "$R" s6 "안녕")" | grep -q '끝나지 않은 스텔스' && ok "a later task's branch in the run's worktree gets the offer" || bad "no offer on the task branch"
prompt_hook "$R" s6 "이어서 진행" >/dev/null
[ "$(field "$R" "d['session_id']")" = s6 ] && ok "and can take the run over" || bad "no takeover on the task branch"

R="$(approved_repo)"; start "$R"; stop_hook "$R" s1 >/dev/null
python3 "$CLI" --cwd "$R" task T1 --status merged >/dev/null; python3 "$CLI" --cwd "$R" task T2 --status merged >/dev/null; python3 "$CLI" --cwd "$R" finish >/dev/null
[ -z "$(prompt_hook "$R" s2 "안녕")" ] && ok "finished run: no offer" || bad "offered a finished run"
prompt_hook "$R" s2 "이어서 진행" >/dev/null
[ "$(field "$R" "d['status']")" = finished ] && ok "finished run: no takeover" || bad "finished run revived"

R="$(approved_repo)"; start "$R"
prompt_hook "$R" s2 "안녕" >/dev/null
[ "$(field "$R" "d['pause_reason']")" = human ] && ok "never-bound run: a new session's words pause it (a person decides)" || bad "unbound run: $(state_of "$R")"
stop_hook "$R" s2 | grep -q decision && bad "paused unbound run driven without resume words" || ok "never-bound run does not go on without resume words"

echo "S4 restate gate steps aside while stealth runs"
R="$(approved_repo)"; start "$R"; stop_hook "$R" s1 >/dev/null
D="$(mktemp -d "${TMPDIR:-/tmp}/sos-gate.XXXXXX")"; TMPS+=("$D")
mkdir -p "$D/restate-gate"; echo '{"state":"locked"}' > "$D/restate-gate/s1.json"
gate() { printf '{"session_id":"s1","cwd":"%s","tool_name":"Write","tool_input":{"file_path":"%s/src.py","content":"x"}}' "$R" "$R" | CLAUDE_PLUGIN_DATA="$D" python3 "$GATE" tool; }
[ -z "$(gate)" ] && ok "running stealth: write passes the locked gate" || bad "gate denied: $(gate)"
python3 "$CLI" --cwd "$R" pause --reason human >/dev/null
gate | grep -q deny && ok "paused stealth: the gate locks again" || bad "gate open while paused"
R="$(approved_repo)"; start "$R"
gate | grep -q deny && ok "before the first Stop binds a session the gate stays locked" || bad "unbound run opened the gate"
printf '{"session_id":"","cwd":"%s","tool_name":"Write","tool_input":{"file_path":"%s/a","content":"x"}}' "$R" "$R" > "$D/in.json"
echo '{"state":"locked"}' > "$D/restate-gate/unknown.json"
CLAUDE_PLUGIN_DATA="$D" python3 "$GATE" tool < "$D/in.json" | grep -q deny && ok "an empty session id never passes as the run" || bad "empty session passed the gate"

summary
