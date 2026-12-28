#!/usr/bin/env bash
# 0.6.0 PR 5: stealth auto-compaction — PreCompact instructions and snapshot,
# SessionStart(compact) re-injection, the context guard staying silent while
# stealth drives, and the sos-stealth.sh launcher.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
CLI="$PLUGIN/scripts/sos_stealth.py"
LOOP="$PLUGIN/hooks/stealth_loop.py"
HOOK="$PLUGIN/hooks/stealth_compact.py"
GUARD="$PLUGIN/hooks/context_guard.py"
LAUNCH="$PLUGIN/scripts/sos-stealth.sh"
for f in "$CLI" "$LOOP" "$HOOK" "$GUARD" "$LAUNCH"; do
  [ -f "$f" ] || { echo "  FAIL missing: $f"; echo "PASS=0 FAIL=1"; exit 1; }
done

TMPS=()
trap 'rm -rf "${TMPS[@]}"' EXIT
F=docs/features/2026-12-08_demo

approved_repo() {
  local r
  r="$(mk_repo)"; TMPS+=("$r")
  mkdir -p "$r/$F" "$r/docs"
  for d in SPEC TC DESIGN; do printf -- '---\nstatus: approved\nuntil: merge\n---\n# %s\n' "$d" > "$r/$F/$d.md"; done
  measure_doc > "$r/$F/MEASURE.md"
  printf '#!/bin/sh\ncheck() { echo "PASS $1"; }\ncheck AC-01\ncheck AC-02\necho "DONE 2/2"\nexit 0\n' > "$r/$F/done.sh"; cp "$r/$F/done.sh" "$r/$F/done.sh.approved"
  printf '# ledger\n' > "$r/docs/TEST-LEDGER.md"
  printf '# STATE\nmode: tdd\nstage: build\nMARK-STATE-MD\n' > "$r/$F/STATE.md"
  printf '# 결정\n\n## D1 옛 결정\nOLD-DECISION\n\n## D2 새 결정\nNEW-DECISION\n\n### 반대 의견\nSUB-DISSENT\n' > "$r/$F/DECISIONS.md"
  git -C "$r" add -A && git -C "$r" commit -qm init && git -C "$r" checkout -qb feat/demo
  (cd "$r" && python3 "$CLI" start --feature-dir "$F" --task T1:first:AC-01 --task T2:second:AC-02 >/dev/null 2>&1) || { echo "start failed" >&2; exit 99; }
  echo "$r"
}
field() { python3 "$CLI" --cwd "$1" status | python3 -c "import json,sys; d=json.load(sys.stdin); print(eval(sys.argv[1], {}, {'d': d}))" "$2"; }
hook_in() { # event session cwd [source]
  python3 -c 'import json,sys; print(json.dumps({"hook_event_name":sys.argv[1],"session_id":sys.argv[2],"cwd":sys.argv[3],"trigger":"auto","custom_instructions":None,"source":sys.argv[4]}))' "$1" "$2" "$3" "${4:-}"
}
pre()  { hook_in PreCompact "$2" "$1" | python3 "$HOOK" pre; }
post() { hook_in SessionStart "$2" "$1" "${3:-compact}" | python3 "$HOOK" post; }
has()  { printf '%s' "$1" | grep -qF -- "$2"; }

echo "C1 PreCompact"
R="$(mk_repo)"; TMPS+=("$R"); git -C "$R" commit -qm x --allow-empty
OUT="$(pre "$R" s1)"; RC=$?
expect "no stealth state: exit 0" 0 "$RC"
[ -z "$OUT" ] && ok "no stealth state: no instructions" || bad "printed without state: $OUT"
R="$(approved_repo)"
OUT="$(pre "$R" s1)"; RC=$?
expect "running, unbound, on the run's branch: exit 0" 0 "$RC"
has "$OUT" "[sos 스텔스 압축]" && ok "prints summary instructions" || bad "no instructions: $OUT"
has "$OUT" "현재 작업 T1(first)" && ok "names the current task" || bad "no task in: $OUT"
has "$OUT" "남은 AC: AC-01, AC-02" && ok "lists the remaining ACs" || bad "no ACs in: $OUT"
has "$OUT" "재시도" && ok "asks to keep the retry state" || bad "no retry in: $OUT"
has "$OUT" "DECISIONS.md" && ok "names the decision record" || bad "no DECISIONS.md in: $OUT"
[ "${#OUT}" -lt 10000 ] && ok "instructions under the 10,000-character cap (${#OUT})" || bad "too long: ${#OUT}"
SP="$(python3 "$CLI" --cwd "$R" path)"
SNAP="$(dirname "$SP")/COMPACT.md"
[ -f "$SNAP" ] && has "$(cat "$SNAP")" "남은 AC: AC-01, AC-02" && ok "snapshot COMPACT.md written next to the state" || bad "no snapshot at $SNAP"
[ "$(field "$R" "d.get('compactions')")" = 1 ] && ok "state counts the compaction" || bad "compactions: $(field "$R" "d.get('compactions')")"
[ "$(field "$R" "bool(d.get('compacted_at'))")" = True ] && ok "state records when" || bad "no compacted_at"
[ -z "$(git -C "$R" status --porcelain)" ] && ok "the worktree stays clean (merge gate)" || bad "dirty: $(git -C "$R" status --porcelain)"
python3 "$CLI" --cwd "$R" task T1 --stage "done" --retried >/dev/null
OUT="$(pre "$R" s1)"
has "$OUT" "단계 done, 재시도 1회 썼음" && ok "follows stage and retry changes" || bad "stale stage: $OUT"
[ "$(field "$R" "d.get('compactions')")" = 2 ] && ok "second compaction counted" || bad "compactions not 2"

echo "C2 PreCompact: only the session that drives the run"
R="$(approved_repo)"
printf '{"hook_event_name":"Stop","session_id":"s1","cwd":"%s"}' "$R" | python3 "$LOOP" stop >/dev/null
[ -z "$(pre "$R" s2)" ] && ok "another session: no instructions" || bad "another session got instructions"
[ "$(field "$R" "d.get('compactions', 0)")" = 0 ] && ok "another session: state untouched" || bad "state changed by another session"
[ -n "$(pre "$R" s1)" ] && ok "bound session: instructions" || bad "bound session got nothing"
python3 "$CLI" --cwd "$R" pause --reason human >/dev/null
OUT="$(pre "$R" s1)"
has "$OUT" "멈춤(human)" && ok "paused run: snapshot says it is paused" || bad "paused not shown"
has "$OUT" "「이어서 진행」이라고 쓰기 전에는" && ok "paused run: summary keeps the person's pause" || bad "paused pre lacks the pause rule: $OUT"
has "$OUT" "사람에게 묻지 않고 도는" && bad "paused run still told to go on alone" || ok "paused run: no go-on-alone instruction"
OUT="$(hook_in SessionStart s1 "$R" compact | python3 "$HOOK" post)"
has "$OUT" "스텔스는 멈춰 있다(human)" && ok "paused run (post): says paused" || bad "paused post: $OUT"
has "$OUT" "그대로 이어 간다" && bad "paused run (post): told to go on" || ok "paused run (post): not told to go on"
python3 "$CLI" --cwd "$R" finish >/dev/null
[ -z "$(pre "$R" s1)" ] && ok "finished run: no instructions" || bad "finished run printed"
[ -z "$(post "$R" s1)" ] && ok "finished run (post): nothing" || bad "finished run post printed"

echo "C3 SessionStart(compact)"
R="$(approved_repo)"
pre "$R" s1 >/dev/null
OUT="$(post "$R" s1)"; RC=$?
expect "compact: exit 0" 0 "$RC"
CTX="$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin)["hookSpecificOutput"]; assert d["hookEventName"]=="SessionStart"; print(d["additionalContext"])' 2>/dev/null)"
has "$CTX" "방금 대화가 압축됐다" && ok "tells the model to go on" || bad "no lead line: $OUT"
has "$CTX" "현재 작업 T1(first)" && ok "re-injects task and stage" || bad "no task: $CTX"
has "$CTX" "MARK-STATE-MD" && ok "re-injects STATE.md" || bad "no STATE.md: $CTX"
has "$CTX" "NEW-DECISION" && ok "re-injects the last decision" || bad "no last decision: $CTX"
has "$CTX" "SUB-DISSENT" && ok "keeps the last decision's ### subsection" || bad "subsection lost: $CTX"
has "$CTX" "압축 기록: " && ok "names the COMPACT.md path" || bad "no snapshot path: $CTX"
has "$CTX" "OLD-DECISION" && bad "re-injects an older decision too" || ok "only the last decision"
[ -z "$(post "$R" s1 startup)" ] && ok "startup source: nothing" || bad "startup printed"
[ -z "$(post "$R" s1 resume)" ] && ok "resume source: nothing" || bad "resume printed"
printf '{"hook_event_name":"Stop","session_id":"s1","cwd":"%s"}' "$R" | python3 "$LOOP" stop >/dev/null
[ -z "$(post "$R" s9)" ] && ok "another session: nothing" || bad "another session got context"
python3 -c 'import sys; open(sys.argv[1],"w").write("# STATE\n" + "x" * 20000 + "\nTAIL-MARK\n")' "$R/$F/STATE.md"
CTX="$(post "$R" s1 | python3 -c 'import json,sys; print(json.load(sys.stdin)["hookSpecificOutput"]["additionalContext"])')"
has "$CTX" "TAIL-MARK" && [ "${#CTX}" -lt 12000 ] && ok "long STATE.md is cut to its end (${#CTX})" || bad "long STATE.md not capped: ${#CTX}"

echo "C4 fail-open"
OUT="$(printf 'not json' | python3 "$HOOK" pre 2>/dev/null)"; RC=$?
expect "broken input (pre): exit 0" 0 "$RC"
[ -z "$OUT" ] && ok "broken input (pre): no stdout" || bad "pre printed: $OUT"
OUT="$(printf 'not json' | python3 "$HOOK" post 2>/dev/null)"; RC=$?
expect "broken input (post): exit 0" 0 "$RC"

echo "C5 context guard is silent while stealth drives"
W="$(mktemp -d "${TMPDIR:-/tmp}/sos-cmpguard.XXXXXX")"; TMPS+=("$W"); mkdir -p "$W/home/.claude"
python3 - "$W/t.jsonl" <<'EOF'
import json, sys
u = {"input_tokens": 2, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 99000, "output_tokens": 5}
row = {"type": "assistant", "isSidechain": False, "message": {"id": "m", "model": "x", "usage": u, "content": []}}
open(sys.argv[1], "w").write(json.dumps(row) + "\n")
EOF
guard() { # cwd session
  printf '{"hook_event_name":"UserPromptSubmit","session_id":"%s","cwd":"%s","transcript_path":"%s"}' "$2" "$1" "$W/t.jsonl" |
    HOME="$W/home" CLAUDE_CONFIG_DIR="" CLAUDE_PROJECT_DIR="$1" CLAUDE_PLUGIN_DATA="$W/data" \
    CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT=40 CLAUDE_PLUGIN_OPTION_CONTEXT_WINDOW=200k python3 "$GUARD"
}
R0="$(mk_repo)"; TMPS+=("$R0"); git -C "$R0" commit -qm x --allow-empty
has "$(guard "$R0" s1)" "컨텍스트 가드" && ok "no stealth: the guard speaks at 50%" || bad "guard silent without stealth"
R="$(approved_repo)"
printf '{"hook_event_name":"Stop","session_id":"s1","cwd":"%s"}' "$R" | python3 "$LOOP" stop >/dev/null
[ -z "$(guard "$R" s1)" ] && ok "stealth drives this session: silent" || bad "guard spoke during stealth"
has "$(guard "$R" s2)" "컨텍스트 가드" && ok "another session: the guard speaks" || bad "other session silenced"
tool_guard() { # cwd session: PostToolUse, the once-per-session path with a marker file
  printf '{"hook_event_name":"PostToolUse","session_id":"%s","cwd":"%s","transcript_path":"%s"}' "$2" "$1" "$W/t.jsonl" |
    HOME="$W/home" CLAUDE_CONFIG_DIR="" CLAUDE_PROJECT_DIR="$1" CLAUDE_PLUGIN_DATA="$W/data" \
    CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT=40 CLAUDE_PLUGIN_OPTION_CONTEXT_WINDOW=200k python3 "$GUARD"
}
[ -z "$(tool_guard "$R" s1)" ] && ok "stealth drives (PostToolUse): silent" || bad "PostToolUse spoke during stealth"
[ ! -e "$W/data/sos-context-guard/s1" ] && ok "stealth drives (PostToolUse): no marker left" || bad "marker made during stealth"
python3 "$CLI" --cwd "$R" pause --reason human >/dev/null
has "$(guard "$R" s1)" "컨텍스트 가드" && ok "paused by a person: the guard speaks" || bad "silent while paused"
has "$(tool_guard "$R" s1)" "컨텍스트 가드" && ok "paused (PostToolUse): the guard speaks once" || bad "PostToolUse silent while paused"

echo "C6 launcher"
CFG="$W/cfg"; mkdir -p "$CFG"
launch() { CLAUDE_CONFIG_DIR="$CFG" bash "$LAUNCH" "$@" 2>&1; }
OUT="$(launch --dry-run)"; RC=$?
expect "dry run: exit 0" 0 "$RC"
has "$OUT" "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE=60 " && ok "default 60" || bad "not 60: $OUT"
has "$OUT" "env -u DISABLE_AUTO_COMPACT" && ok "dry run shows the unset" || bad "dry run hides the unset: $OUT"
has "$OUT" 'autoCompactEnabled' && ok "turns auto-compaction on for the session" || bad "no settings: $OUT"
has "$OUT" '/sos:cycle\ --stealth\ --resume' && ok "first prompt is /sos:cycle --stealth --resume" || bad "no prompt: $OUT"
printf '{"pluginConfigs":{"sos@shiporsink":{"options":{"stealth_compact_pct":25}}}}' > "$CFG/settings.json"
has "$(launch --dry-run)" "PCT_OVERRIDE=25 " && ok "reads stealth_compact_pct from settings" || bad "option not read: $(launch --dry-run)"
has "$(launch --dry-run --pct 10)" "PCT_OVERRIDE=10 " && ok "--pct wins over the option" || bad "--pct ignored"
has "$(launch --dry-run --pct=015)" "PCT_OVERRIDE=15 " && ok "leading zero read as decimal" || bad "015 wrong"
for v in 0 96 abc 1.5 ""; do
  launch --dry-run --pct "$v" >/dev/null; expect "--pct '$v' refused" 2 "$?"
done
printf '{"pluginConfigs":{"sos@x":{"options":{"stealth_compact_pct":200}}}}' > "$CFG/settings.json"
launch --dry-run >/dev/null; expect "out-of-range option refused" 2 "$?"
launch --bogus >/dev/null; expect "unknown argument refused" 2 "$?"
launch --pct >/dev/null; expect "--pct without a value refused" 2 "$?"
launch --dry-run --pct 30 -- >/dev/null; expect "an empty -- passes (set -u with an empty array)" 0 "$?"
printf '{"env":{"DISABLE_AUTO_COMPACT":"1"}}' > "$CFG/settings.json"
has "$(launch --dry-run)" "DISABLE_AUTO_COMPACT" && ok "warns about DISABLE_AUTO_COMPACT in settings env" || bad "no warning"
has "$(launch --dry-run -- --model sonnet)" "--model sonnet" && ok "passes claude args after --" || bad "extra args lost"
rm -f "$CFG/settings.json"
FAKE="$W/bin"; mkdir -p "$FAKE"
printf '#!/bin/sh\necho "PCT=$CLAUDE_AUTOCOMPACT_PCT_OVERRIDE DAC=${DISABLE_AUTO_COMPACT-unset}"\nfor a in "$@"; do echo "ARG=$a"; done\n' > "$FAKE/claude"; chmod +x "$FAKE/claude"
OUT="$(PATH="$FAKE:$PATH" DISABLE_AUTO_COMPACT=1 CLAUDE_CONFIG_DIR="$CFG" bash "$LAUNCH" --pct 30)"
has "$OUT" "PCT=30 DAC=unset" && ok "real start: sets the override and unsets DISABLE_AUTO_COMPACT" || bad "env wrong: $OUT"
has "$OUT" 'ARG={"autoCompactEnabled":true}' && has "$OUT" "ARG=/sos:cycle --stealth --resume" && ok "real start: claude gets settings and the first prompt" || bad "args wrong: $OUT"

echo "C7 hooks.json wires both events"
HJ="$PLUGIN/hooks/hooks.json"
python3 - "$HJ" <<'EOF' && ok "PreCompact pre + SessionStart compact post registered" || bad "hooks.json misses the compaction hooks"
import json, sys
h = json.load(open(sys.argv[1]))["hooks"]
pre = [x["command"] for e in h.get("PreCompact", []) for x in e["hooks"]]
post = [x["command"] for e in h["SessionStart"] if e.get("matcher") == "compact" for x in e["hooks"]]
assert any("stealth_compact.py\" pre" in c for c in pre), pre
assert any("stealth_compact.py\" post" in c for c in post), post
EOF

summary
