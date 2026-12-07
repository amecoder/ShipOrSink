#!/usr/bin/env bash
# C: the context guard (plugins/sos/hooks/context-guard.sh) tells Claude when the main thread's context
# usage reaches the context_guard_pct option — on every UserPromptSubmit, and once per session on
# PostToolUse (re-armed when usage drops below). Off (no Python, no output) unless the option is 1..95.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
HOOK="$PLUGIN/hooks/context-guard.sh"
[ -f "$HOOK" ] || { echo "  FAIL hook missing: $HOOK"; echo "PASS=0 FAIL=1"; exit 1; }
W="$(mktemp -d "${TMPDIR:-/tmp}/sos-ctxguard.XXXXXX")" || exit 99
trap 'rm -rf "$W"' EXIT
FAKE_HOME="$W/home"; PROJ="$W/proj"; DATA="$W/data"; TMPD="$W/tmp"
mkdir -p "$FAKE_HOME/.claude" "$PROJ/.claude" "$DATA" "$TMPD"

# mk_transcript <file> <main tokens> [sidechain tokens]: an older main reply, then the last main reply
# split into input / cache_creation / cache_read, then optionally a later sidechain reply.
mk_transcript() {
  python3 - "$@" <<'EOF'
import json, sys
path, tokens = sys.argv[1], int(sys.argv[2])
side = int(sys.argv[3]) if len(sys.argv) > 3 else None
def asst(mid, total, sidechain=False):
    usage = {"input_tokens": 2, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": total - 1002,
             "output_tokens": 50}
    return {"type": "assistant", "isSidechain": sidechain,
            "message": {"id": mid, "model": "claude-test", "usage": usage,
                        "content": [{"type": "text", "text": "답"}]}}
rows = [{"type": "user", "isSidechain": False, "message": {"role": "user", "content": "질문"}},
        asst("m1", 5000), {"type": "user", "isSidechain": False, "message": {"role": "user", "content": "다음"}},
        asst("m2", tokens)]
if side is not None:
    rows.append(asst("s1", side, sidechain=True))
with open(path, "w", encoding="utf-8") as fh:
    for row in rows:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
EOF
}
# run <event> <transcript> <pct> [window] [extra json]: sets out and RC; isolated HOME and project
run() {
  printf '{"hook_event_name":"%s","session_id":"sess-1","cwd":"%s","transcript_path":"%s"%s}' \
    "$1" "$PROJ" "$2" "${5-}" >"$W/in"
  env -u ANTHROPIC_MODEL -u CLAUDE_CONFIG_DIR HOME="$FAKE_HOME" CLAUDE_PROJECT_DIR="$PROJ" CLAUDE_PLUGIN_DATA="$DATA" \
    TMPDIR="$TMPD" CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT="$3" CLAUDE_PLUGIN_OPTION_CONTEXT_WINDOW="${4-auto}" \
    ${MODEL_ENV:+ANTHROPIC_MODEL="$MODEL_ENV"} ${NO_DATA:+CLAUDE_PLUGIN_DATA=} \
    ${CONFIG_ENV:+CLAUDE_CONFIG_DIR="$CONFIG_ENV"} \
    bash "$HOOK" <"$W/in" >"$W/out" 2>/dev/null
  RC=$?
  out=$(cat "$W/out")
}
has() { printf '%s' "$out" | grep -q -- "$1"; }
silent() { [ "$RC" = 0 ] && [ -z "$out" ]; }
ctx() { printf '%s' "$out" | jq -r '.hookSpecificOutput.additionalContext' 2>/dev/null; }
event_is() { [ "$(printf '%s' "$out" | jq -r '.hookSpecificOutput.hookEventName' 2>/dev/null)" = "$1" ]; }
reset_settings() { rm -f "$FAKE_HOME/.claude/settings.json" "$FAKE_HOME/.claude.json" "$PROJ/.claude/"*.json; }

echo "C0 hooks.json registers the guard on UserPromptSubmit and PostToolUse; plugin.json declares both options"
HJ="$PLUGIN/hooks/hooks.json"; PJ="$PLUGIN/.claude-plugin/plugin.json"
for ev in UserPromptSubmit PostToolUse; do
  jq -e --arg ev "$ev" '[.hooks[$ev][]?.hooks[]?.command | select(contains("${CLAUDE_PLUGIN_ROOT}/hooks/context-guard.sh"))] | length == 1' "$HJ" >/dev/null 2>&1 \
    && ok "registered on $ev" || bad "not registered on $ev"
done
[ "$(jq -r '.userConfig.context_guard_pct | "\(.type) \(.default)"' "$PJ")" = "number 40" ] \
  && ok "userConfig.context_guard_pct is number, default 40" || bad "userConfig.context_guard_pct"
[ "$(jq -r '.userConfig.context_window | "\(.type) \(.default)"' "$PJ")" = "string auto" ] \
  && ok "userConfig.context_window is string, default auto" || bad "userConfig.context_window"
jq -r '.userConfig.context_window.description' "$PJ" | grep -q '1m' \
  && ok "context_window description tells to set 1m" || bad "context_window description lacks 1m"

mk_transcript "$W/high.jsonl" 150000   # 75% of 200K, 15% of 1M
mk_transcript "$W/at.jsonl" 40000      # exactly 20% of 200K
mk_transcript "$W/low.jsonl" 30000     # 15% of 200K

echo "C1 option 0, out of range or not an integer: no output, exit 0"
for v in 0 96 100 -5 abc 40.5; do
  run UserPromptSubmit "$W/high.jsonl" "$v"
  silent && ok "off with '$v'" || bad "off with '$v': rc=$RC out=$out"
done
# The shell wrapper must not start Python when off: a broken python3 on PATH must not matter
mkdir -p "$W/bin"; printf '#!/bin/sh\necho PYTHON-STARTED\n' >"$W/bin/python3"; chmod +x "$W/bin/python3"
printf '{"hook_event_name":"UserPromptSubmit"}' | PATH="$W/bin:$PATH" CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT=0 bash "$HOOK" >"$W/out" 2>&1
[ ! -s "$W/out" ] && ok "option 0 does not start python" || bad "option 0 started python: $(cat "$W/out")"

echo "C1b option empty or unset means the default 40%"
run UserPromptSubmit "$W/high.jsonl" ""; ctx | grep -q '컨텍스트 75%(기준 40%)' && ok "empty → 40% (75% notifies)" || bad "empty default: out=$out"
run UserPromptSubmit "$W/low.jsonl" "";  silent && ok "empty → 40% (15% silent)" || bad "empty low: out=$out"
printf '{"hook_event_name":"UserPromptSubmit","session_id":"u1","cwd":"%s","transcript_path":"%s"}' "$PROJ" "$W/high.jsonl" >"$W/in"
env -u ANTHROPIC_MODEL -u CLAUDE_CONFIG_DIR -u CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT HOME="$FAKE_HOME" CLAUDE_PROJECT_DIR="$PROJ" \
  CLAUDE_PLUGIN_DATA="$DATA" TMPDIR="$TMPD" CLAUDE_PLUGIN_OPTION_CONTEXT_WINDOW=200k bash "$HOOK" <"$W/in" >"$W/out" 2>/dev/null
grep -q '기준 40%' "$W/out" && ok "unset → 40%" || bad "unset default: $(cat "$W/out")"

echo "C2 threshold boundaries on UserPromptSubmit (200K window)"
run UserPromptSubmit "$W/low.jsonl" 20;  silent && ok "15% < 20%: silent" || bad "below: rc=$RC out=$out"
run UserPromptSubmit "$W/at.jsonl" 20
[ "$RC" = 0 ] && ctx | grep -q '컨텍스트 20%(기준 20%)' && event_is UserPromptSubmit && ok "20% = 20%: notified" || bad "at: rc=$RC out=$out"
run UserPromptSubmit "$W/high.jsonl" 20
ctx | grep -q '컨텍스트 75%(기준 20%)' && ok "75% > 20%: notified" || bad "above: out=$out"
run UserPromptSubmit "$W/high.jsonl" 20
ctx | grep -q '컨텍스트 75%' && ok "UserPromptSubmit notifies every prompt" || bad "second prompt: out=$out"
run UserPromptSubmit "$W/high.jsonl" 20 200k
ctx | grep -q '컨텍스트 75%' && ok "context_window=200k: 75%" || bad "200k: out=$out"
run UserPromptSubmit "$W/high.jsonl" 20 1m
silent && ok "context_window=1m: 15% < 20%, silent" || bad "1m: out=$out"

echo "C3 auto window detection"
reset_settings
printf '{"model":"opus[1m]"}' >"$FAKE_HOME/.claude/settings.json"
run UserPromptSubmit "$W/high.jsonl" 20;  silent && ok "user settings [1m] → 1M window" || bad "user [1m]: out=$out"
printf '{"model":"sonnet"}' >"$PROJ/.claude/settings.json"
run UserPromptSubmit "$W/high.jsonl" 20;  ctx | grep -q '컨텍스트 75%' && ok "project settings without [1m] beats user [1m]" || bad "project: out=$out"
printf '{"model":"claude-opus-5-5[1m]"}' >"$PROJ/.claude/settings.local.json"
run UserPromptSubmit "$W/high.jsonl" 20;  silent && ok "project settings.local [1m] beats project settings" || bad "local: out=$out"
MODEL_ENV=sonnet run UserPromptSubmit "$W/high.jsonl" 20
ctx | grep -q '컨텍스트 75%' && ok "ANTHROPIC_MODEL beats settings files" || bad "env model: out=$out"
reset_settings
MODEL_ENV='opus[1m]' run UserPromptSubmit "$W/high.jsonl" 20
silent && ok "ANTHROPIC_MODEL [1m] → 1M window" || bad "env [1m]: out=$out"
mk_transcript "$W/big.jsonl" 300000
run UserPromptSubmit "$W/big.jsonl" 20
ctx | grep -q '컨텍스트 30%(기준 20%)' && ok "tokens > 200K without [1m] → 1M window (30%)" || bad "big: out=$out"

echo "C4 PostToolUse: once per session, re-armed after dropping below"
rm -rf "${DATA:?}"/* "${TMPD:?}"/*
run PostToolUse "$W/high.jsonl" 20
ctx | grep -q '컨텍스트 75%' && event_is PostToolUse && ok "first PostToolUse at/above: notified" || bad "first: out=$out"
[ -n "$(find "$DATA" -type f 2>/dev/null)" ] && ok "marker under CLAUDE_PLUGIN_DATA" || bad "no marker in CLAUDE_PLUGIN_DATA"
run PostToolUse "$W/high.jsonl" 20;  silent && ok "second PostToolUse: silent" || bad "second: out=$out"
run UserPromptSubmit "$W/high.jsonl" 20; ctx | grep -q '컨텍스트 75%' && ok "UserPromptSubmit still notifies after the marker" || bad "ups after marker: out=$out"
run PostToolUse "$W/low.jsonl" 20;   silent && ok "below: silent" || bad "below: out=$out"
[ -z "$(find "$DATA" -type f 2>/dev/null)" ] && ok "marker removed below threshold" || bad "marker kept"
run PostToolUse "$W/high.jsonl" 20;  ctx | grep -q '컨텍스트 75%' && ok "re-armed: notified again" || bad "re-arm: out=$out"
rm -rf "${DATA:?}"/* "${TMPD:?}"/*
NO_DATA=1 run PostToolUse "$W/high.jsonl" 20
ctx | grep -q '컨텍스트 75%' && [ -n "$(find "$TMPD" -type f 2>/dev/null)" ] && ok "no CLAUDE_PLUGIN_DATA: marker under TMPDIR" || bad "tmpdir marker: out=$out"
NO_DATA=1 run PostToolUse "$W/high.jsonl" 20; silent && ok "TMPDIR marker also limits to once" || bad "tmpdir second: out=$out"
rm -rf "${DATA:?}"/* "${TMPD:?}"/*
run PostToolUse "$W/high.jsonl" 20 auto ',"session_id":"../../evil"'
[ "$RC" = 0 ] && [ -z "$(find "$W" -maxdepth 1 -name 'evil*')" ] && ok "session_id cannot escape the marker folder" || bad "session id escape"

echo "C5 broken input: exit 0, silent"
printf 'not json\n{"type":"assistant"' >"$W/broken.jsonl"
run UserPromptSubmit "$W/broken.jsonl" 20; silent && ok "broken transcript" || bad "broken: rc=$RC out=$out"
run UserPromptSubmit "$W/missing.jsonl" 20; silent && ok "missing transcript" || bad "missing: rc=$RC out=$out"
if printf 'garbage' | CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT=20 bash "$HOOK" >"$W/out" 2>/dev/null && [ ! -s "$W/out" ]; then
  ok "non-JSON stdin"; else bad "non-JSON stdin"; fi
printf '{"type":"assistant","message":{"usage":{"input_tokens":"x"}}}\n' >"$W/badusage.jsonl"
run UserPromptSubmit "$W/badusage.jsonl" 20; silent && ok "non-numeric usage" || bad "bad usage: out=$out"

echo "C6 subagent calls and sidechain messages are skipped"
run PostToolUse "$W/high.jsonl" 20 auto ',"agent_id":"a1","agent_type":"Explore"'
silent && ok "agent_id present: silent" || bad "subagent: out=$out"
mk_transcript "$W/side.jsonl" 30000 190000
run UserPromptSubmit "$W/side.jsonl" 20; silent && ok "later sidechain reply ignored (main 15%)" || bad "sidechain: out=$out"

echo "C7 autoCompactEnabled picks the message"
reset_settings
run UserPromptSubmit "$W/high.jsonl" 20
ctx | grep -q '자동 compact 가 켜져 있다' && ! ctx | grep -q '/clear' && ok "absent → on message" || bad "absent: out=$out"
printf '{"autoCompactEnabled":false}' >"$FAKE_HOME/.claude/settings.json"
run UserPromptSubmit "$W/high.jsonl" 20
ctx | grep -q '사용자에게 /clear 를 요청한다' && ok "user settings false → off message" || bad "user false: out=$out"
printf '{"autoCompactEnabled":true}' >"$PROJ/.claude/settings.json"
run UserPromptSubmit "$W/high.jsonl" 20
ctx | grep -q '자동 compact 가 켜져 있다' && ok "project true beats user false" || bad "project true: out=$out"
reset_settings
printf '{"autoCompactEnabled":false}' >"$FAKE_HOME/.claude.json"
run UserPromptSubmit "$W/high.jsonl" 20
ctx | grep -q '/clear 는 직접 실행할 수 없다' && ok "HOME/.claude.json false → off message" || bad "claude.json false: out=$out"
reset_settings

echo "C8 CLAUDE_CONFIG_DIR replaces ~/.claude for user settings and .claude.json (0.5.0 real session)"
CFG="$W/cfg"; mkdir -p "$CFG"
reset_settings
printf '{"autoCompactEnabled":false,"model":"opus[1m]"}' >"$FAKE_HOME/.claude/settings.json"
CONFIG_ENV="$CFG" run UserPromptSubmit "$W/high.jsonl" 20
ctx | grep -q '자동 compact 가 켜져 있다' && ctx | grep -q '컨텍스트 75%' \
  && ok "config dir set: ~/.claude/settings.json ignored (on message, 200K window)" || bad "config dir ignore: out=$out"
printf '{"autoCompactEnabled":false}' >"$CFG/settings.json"
CONFIG_ENV="$CFG" run UserPromptSubmit "$W/high.jsonl" 20
ctx | grep -q '사용자에게 /clear 를 요청한다' && ok "config dir settings.json false → off message" || bad "config dir settings: out=$out"
rm -f "$FAKE_HOME/.claude/settings.json"; printf '{"model":"opus[1m]"}' >"$CFG/settings.json"
CONFIG_ENV="$CFG" run UserPromptSubmit "$W/high.jsonl" 20
silent && ok "config dir settings.json [1m] → 1M window" || bad "config dir model: out=$out"
rm -f "$CFG/settings.json"; printf '{"autoCompactEnabled":false}' >"$CFG/.claude.json"
CONFIG_ENV="$CFG" run UserPromptSubmit "$W/high.jsonl" 20
ctx | grep -q '/clear 는 직접 실행할 수 없다' && ok "config dir .claude.json false → off message" || bad "config dir claude.json: out=$out"
rm -f "$CFG/.claude.json"; reset_settings

echo "compaction: usage before a compact boundary is stale (review 2026-12-06)"
cp "$W/high.jsonl" "$W/compact.jsonl"
printf '{"type":"system","subtype":"compact_boundary"}\n{"type":"user","isCompactSummary":true,"message":{"role":"user","content":"요약"}}\n' >>"$W/compact.jsonl"
run UserPromptSubmit "$W/compact.jsonl" 20
silent && ok "high usage before a compact boundary → no notice" || bad "compact: rc=$RC out=$out"
mk_transcript "$W/after.jsonl" 150000
cat "$W/compact.jsonl" "$W/after.jsonl" >"$W/compact2.jsonl"
run UserPromptSubmit "$W/compact2.jsonl" 20
has '컨텍스트 75%' && ok "a reply after the boundary counts again" || bad "after compact: out=$out"

summary
