#!/usr/bin/env bash
# shellcheck disable=SC2034  # SHOWN, LOG and CTX (run_first) are read by the test scripts that source this file
# Shared helpers for the open-task save and resume hook tests (test-resume-save.sh, test-resume-start.sh).
# Every run gets a fresh temp root: a project with HANDOFF.md, the plugin data folder, a config folder (the
# user's settings.json, empty unless a case writes one) and a HOME. CLAUDE_PROJECT_DIR is unset so the hooks
# take the project from the hook input's cwd. The device is fixed (SOS_DEVICE) so marker lines are known.
# shellcheck source=SCRIPTDIR/_measure_lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/_measure_lib.sh"
SAVE="$PLUGIN/hooks/resume_save.py"
WAKE="$PLUGIN/hooks/resume_wake.py"
FIRST="$PLUGIN/hooks/resume_first.py"
LATE="$PLUGIN/hooks/resume_late.py"
RECOVER="$PLUGIN/hooks/resume_recover.py"
RT="$(mktemp -d "${TMPDIR:-/tmp}/sos-resume.XXXXXX")" || exit 99
[ -n "$RT" ] && [ -d "$RT" ] || exit 99
trap 'rm -rf "$RT"' EXIT
P="$RT/proj"; DATA="$RT/data"; CONF="$RT/config"; H="$RT/home"
mkdir -p "$P" "$DATA" "$CONF" "$H"
DEVICE=testbox
SHOWN="$DATA/resume/shown.tsv"
LOG="$DATA/resume/resume.log"
# The interpreter itself, not a version-manager shim: a shim (asdf) fails with exit 126 under the test's own HOME.
PY="$(python3 -c 'import sys; print(sys.executable)')"

# hook_env <python hook> [args...]: run a hook with the isolated environment; stdin is the hook input
hook_env() {
  env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_OPTION_RESUME_HOOKS HOME="$H" CLAUDE_CONFIG_DIR="$CONF" \
    CLAUDE_PLUGIN_DATA="$DATA" SOS_DEVICE="${DEV:-$DEVICE}" CLAUDE_CODE_ENTRYPOINT="${ENTRY:-claude-desktop}" \
    ${RESUME_OPT:+CLAUDE_PLUGIN_OPTION_RESUME_HOOKS="$RESUME_OPT"} "$PY" "$@"
}

# add_assistant <transcript> <text> [isSidechain]: one assistant record
add_assistant() {
  jq -nc --arg t "$2" --argjson s "${3:-false}" \
    '{type:"assistant",isSidechain:$s,message:{role:"assistant",content:[{type:"text",text:$t}]}}' >>"$1"
}
# add_clear_start <transcript> <hours from now>: the attachment record a session started by /clear carries
add_clear_start() {
  local ts
  ts=$(python3 -c 'import sys; from datetime import datetime, timedelta, timezone; print((datetime.now(timezone.utc) + timedelta(hours=float(sys.argv[1]))).strftime("%Y-%m-%dT%H:%M:%S.000Z"))' "$2")
  jq -nc --arg ts "$ts" '{type:"attachment",timestamp:$ts,attachment:{type:"hook_success",hookName:"SessionStart:clear",hookEvent:"SessionStart"}}' >>"$1"
}
# run_save <reason> <transcript> [session id]: the SessionEnd hook; sets RC and ERR
run_save() {
  jq -nc --arg r "$1" --arg t "$2" --arg c "$P" --arg s "${3:-abcd1234-ffff}" \
    '{hook_event_name:"SessionEnd",reason:$r,transcript_path:$t,cwd:$c,session_id:$s}' \
    | hook_env "$SAVE" >"$RT/out" 2>"$RT/err"
  RC=$?; OUT=$(cat "$RT/out"); ERR=$(cat "$RT/err")
}
# run_wake <source> [session id]: the SessionStart clear hook; sets RC, OUT, ERR
run_wake() {
  jq -nc --arg s "$1" --arg c "$P" --arg i "${2:-eeee5555-ffff}" \
    '{hook_event_name:"SessionStart",source:$s,cwd:$c,session_id:$i}' \
    | hook_env "$WAKE" >"$RT/out" 2>"$RT/err"
  RC=$?; OUT=$(cat "$RT/out"); ERR=$(cat "$RT/err")
}
# run_late <source> [transcript]: the SessionStart startup|resume hook; sets RC, OUT, ERR. It waits at most LATE_WAIT s.
run_late() {
  jq -nc --arg s "$1" --arg c "$P" --arg t "${2-$RT/transcript.jsonl}" \
    '{hook_event_name:"SessionStart",source:$s,cwd:$c,transcript_path:$t,session_id:"eeee5555-ffff"}' \
    | SOS_RESUME_LATE_WAIT="${LATE_WAIT:-1}" hook_env "$LATE" >"$RT/out" 2>"$RT/err"
  RC=$?; OUT=$(cat "$RT/out"); ERR=$(cat "$RT/err")
}
# run_first [transcript] [session id]: the UserPromptSubmit hook; sets RC, OUT, ERR, CTX
run_first() {
  jq -nc --arg c "$P" --arg t "${1-$RT/transcript.jsonl}" --arg i "${2:-eeee5555-ffff}" \
    '{hook_event_name:"UserPromptSubmit",cwd:$c,transcript_path:$t,session_id:$i,prompt:"이어서"}' \
    | hook_env "$FIRST" >"$RT/out" 2>"$RT/err"
  RC=$?; OUT=$(cat "$RT/out"); ERR=$(cat "$RT/err")
  CTX=$(printf '%s' "$OUT" | jq -r '.hookSpecificOutput.additionalContext // empty' 2>/dev/null)
}
# run_recover <source>: the SessionStart compact|clear hook; sets RC, OUT, ERR
run_recover() {
  jq -nc --arg s "$1" --arg c "$P" '{hook_event_name:"SessionStart",source:$s,cwd:$c,session_id:"rrrr0000-1111"}' \
    | hook_env "$RECOVER" >"$RT/out" 2>"$RT/err"
  RC=$?; OUT=$(cat "$RT/out"); ERR=$(cat "$RT/err")
}
quiet() { [ "$RC" -eq 0 ] && [ -z "$OUT" ] && [ -z "$ERR" ]; }
no_trace() { ! grep -q Traceback <<<"$ERR$OUT"; }

reset_handoff() {
  printf '# HANDOFF\n\n> 로테이션 정책\n\n## Current State\n> 상태 본문\n\n## Next Actions\n- 다음\n' >"$P/HANDOFF.md"
}
# section <id> <saved> <how> <body> [device]: one per-session section as the save hook writes it
section() {
  local dev=""
  [ -n "${5:-}" ] && dev=" device=$5"
  printf '<!-- open-tasks:session id=%s saved=%s%s -->\n### 세션 %s · 저장 (%s)\n\n%s\n\n' "$1" "$2" "$dev" "${1:0:8}" "$3" "$4"
}
# handoff_with <sections...>: HANDOFF.md holding those sections between the markers
handoff_with() {
  {
    printf '# HANDOFF\n\n<!-- open-tasks:start -->\n## 직전 세션 열린 작업 — 세션이 끝날 때 자동 저장 (세션별 · 새로 저장한 목록이 위)\n\n'
    printf '%s\n\n' "$@"   # $(section …) loses its trailing blank lines: put them back between sections
    printf '<!-- open-tasks:end -->\n\n## Current State\n> 상태 본문\n'
  } >"$P/HANDOFF.md"
}
# items: numbered items between the markers
items() { awk '/<!-- open-tasks:start -->/{f=1; next} /<!-- open-tasks:end -->/{f=0} f' "$P/HANDOFF.md" | grep -cE '^[[:space:]]+[0-9]+\.[[:space:]]'; }
in_block() { awk '/<!-- open-tasks:start -->/{f=1; next} /<!-- open-tasks:end -->/{f=0} f' "$P/HANDOFF.md" | grep -qF -- "$1"; }
