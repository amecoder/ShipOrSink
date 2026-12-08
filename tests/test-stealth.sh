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
  for d in SPEC TC DESIGN; do printf -- '---\nstatus: approved\n---\n# %s\n' "$d" > "$r/$F/$d.md"; done
  printf '#!/bin/sh\nexit 0\n' > "$r/$F/done.sh"; cp "$r/$F/done.sh" "$r/$F/done.sh.approved"
  printf '# ledger\n' > "$r/docs/TEST-LEDGER.md"
  git -C "$r" add -A && git -C "$r" commit -qm init && git -C "$r" checkout -qb feat/demo
  echo "$r"
}

start() { # repo [extra args] — sets OUT RC
  local r="$1"; shift
  OUT="$(cd "$r" && SOS_STEALTH_SKIP_DOCTOR=1 python3 "$CLI" start --feature-dir "$F" --task T1:first --task T2:second "$@" 2>&1)"; RC=$?
}
state_of() { python3 "$CLI" --cwd "$1" status; }
field() { state_of "$1" | python3 -c "import json,sys; d=json.load(sys.stdin); print(eval(sys.argv[1], {}, {'d': d}))" "$2"; }

stop_hook() { # repo session [stop_hook_active]
  printf '{"hook_event_name":"Stop","session_id":"%s","cwd":"%s","stop_hook_active":%s}' "$2" "$1" "${3:-false}" | python3 "$LOOP" stop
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
R2="$(approved_repo)"; sed -i 's/approved/draft/' "$R2/$F/TC.md"
start "$R2"
expect "unapproved TC refuses" 1 "$RC"
printf '%s' "$OUT" | grep -q 'TC.md' && ok "names TC.md" || bad "no TC.md in: $OUT"
R3="$(approved_repo)"; rm "$R3/$F/done.sh.approved"
start "$R3"
expect "missing done.sh.approved refuses" 1 "$RC"
R4="$(approved_repo)"; git -C "$R4" checkout -q main
start "$R4"
expect "default branch refuses" 1 "$RC"
R5="$(approved_repo)"
OUT="$(cd "$R5" && SOS_DOCTOR_JSON='{"required_missing":["jq"]}' python3 "$CLI" start --feature-dir "$F" --task T1:x 2>&1)"; RC=$?
expect "doctor reporting a missing required tool refuses" 1 "$RC"
printf '%s' "$OUT" | grep -q 'jq' && ok "names jq" || bad "no jq in: $OUT"

echo "S2 Stop hook loop"
R="$(approved_repo)"
[ -z "$(stop_hook "$R" s1)" ] && ok "no state: lets the turn stop" || bad "blocked without state"
start "$R"
O="$(stop_hook "$R" s1)"
printf '%s' "$O" | grep -q '"decision": "block"' && ok "running: blocks the stop" || bad "no block: $O"
printf '%s' "$O" | grep -q 'state.json' && ok "reason points at the state file" || bad "reason: $O"
[ "$(field "$R" "d['session_id']")" = s1 ] && ok "first Stop claims the session" || bad "session not claimed"
[ -z "$(stop_hook "$R" other)" ] && ok "another session is not driven" || bad "drove another session"
O="$(stop_hook "$R" s1 true)"
printf '%s' "$O" | grep -q block && ok "keeps going when stop_hook_active is true" || bad "stopped on stop_hook_active"
python3 "$CLI" --cwd "$R" pause --reason test >/dev/null
[ -z "$(stop_hook "$R" s1)" ] && ok "paused: lets the turn stop" || bad "blocked while paused"
python3 "$CLI" --cwd "$R" resume >/dev/null
# stall: nothing changes between stops -> pause after 3 identical stops
for _ in 1 2 3; do stop_hook "$R" s1 >/dev/null; done
O="$(stop_hook "$R" s1)"
printf '%s' "$O" | grep -q decision && bad "blocked on stall: $O" || ok "stall lets the turn stop"
[ "$(field "$R" "d['paused']")" = True ] && ok "no progress for 3 stops pauses" || bad "did not pause on stall: $(state_of "$R")"
[ "$(field "$R" "d['pause_reason']")" = stalled ] && ok "pause reason is stalled" || bad "reason: $(field "$R" "d['pause_reason']")"
python3 "$CLI" --cwd "$R" resume >/dev/null
python3 "$CLI" --cwd "$R" task T1 --status merged --pr 7 >/dev/null
[ "$(field "$R" "d['current']")" = T2 ] && ok "finishing T1 moves to T2" || bad "current: $(field "$R" "d['current']")"
python3 "$CLI" --cwd "$R" task T2 --status draft --pr 8 --note "AC-2 failed twice" >/dev/null
O="$(stop_hook "$R" s1)"
printf '%s' "$O" | grep -q 'STEALTH-REPORT' && ok "all tasks done: asks for the report" || bad "no report ask: $O"
python3 "$CLI" --cwd "$R" finish >/dev/null
[ -z "$(stop_hook "$R" s1)" ] && ok "finished: lets the turn stop" || bad "blocked after finish"
R="$(approved_repo)"; start "$R" --max-stops 2
stop_hook "$R" s1 >/dev/null; echo x >> "$R/a"; stop_hook "$R" s1 >/dev/null; echo y >> "$R/a"
! stop_hook "$R" s1 | grep -q decision && ok "max stops reached: stops" || bad "ran past max stops"
[ "$(field "$R" "d['pause_reason']")" = max-stops ] && ok "pause reason is max-stops" || bad "reason: $(field "$R" "d['pause_reason']")"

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
prompt_hook "$R" s2 "/sos:cycle --stealth --resume" >/dev/null
[ "$(field "$R" "d['paused']")" = False ] && ok "the resume command resumes" || bad "resume command ignored"

echo "S4 restate gate steps aside while stealth runs"
R="$(approved_repo)"; start "$R"; stop_hook "$R" s1 >/dev/null
D="$(mktemp -d "${TMPDIR:-/tmp}/sos-gate.XXXXXX")"; TMPS+=("$D")
mkdir -p "$D/restate-gate"; echo '{"state":"locked"}' > "$D/restate-gate/s1.json"
gate() { printf '{"session_id":"s1","cwd":"%s","tool_name":"Write","tool_input":{"file_path":"%s/src.py","content":"x"}}' "$R" "$R" | CLAUDE_PLUGIN_DATA="$D" python3 "$GATE" tool; }
[ -z "$(gate)" ] && ok "running stealth: write passes the locked gate" || bad "gate denied: $(gate)"
python3 "$CLI" --cwd "$R" pause --reason human >/dev/null
gate | grep -q deny && ok "paused stealth: the gate locks again" || bad "gate open while paused"

summary
