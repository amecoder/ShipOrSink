#!/usr/bin/env bash
# Regression cases from the first independent review of auto-continue (docs/features/2026-12-27_auto-continue,
# codex, 8 [필수] + 3 [제안]). Each r1_N is review item N. The mod's half of items 3, 4, 5 and 10 lives in
# plugins/sos-continue/hooks/review.test.ts (test names start with R1-N); r1_mod reads those results.
# Usage: test-auto-continue-review.sh [R1-prefix]; a prefix that matches no case exits 1.
# shellcheck source=SCRIPTDIR/_resume_lib.sh
. "$(dirname "$0")/_resume_lib.sh"
SCRIPT="$(cd "$PLUGIN/scripts" && pwd -P)/sos_continue.py"
GUARD="$PLUGIN/hooks/context-guard.sh"
GATE="$PLUGIN/hooks/restate-gate.sh"
GST="$DATA/restate-gate"

gate_env() { env CLAUDE_CODE_ENTRYPOINT=cli CLAUDE_PLUGIN_OPTION_RESTATE_GATE=true CLAUDE_PLUGIN_OPTION_APPROVAL_WORDS= \
  CLAUDE_CONFIG_DIR=/nonexistent/sos-test-config CLAUDE_PLUGIN_DATA="$DATA" CLAUDE_PLUGIN_ROOT="$PLUGIN" "$@"; }
reply_transcript() {  # reply_transcript <file> <reply text>
  "$PY" - "$1" "$2" <<'PY'
import json, sys
rows = [{"type": "user", "message": {"role": "user", "content": "앞 질문"}},
        {"type": "assistant", "message": {"id": "msg_1", "content": [{"type": "text", "text": sys.argv[2]}]}}]
open(sys.argv[1], "w", encoding="utf-8").write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
PY
}
gprompt() {
  local in; in=$(jq -nc --arg s "$1" --arg p "$2" --arg t "$3" '{hook_event_name:"UserPromptSubmit",session_id:$s,prompt:$p,transcript_path:$t}')
  OUT=$(gate_env bash "$GATE" prompt <<<"$in" 2>/dev/null); RC=$?
}
gbash() {
  local in; in=$(jq -nc --arg s "$1" --arg c "$2" --arg d "$P" '{hook_event_name:"PreToolUse",session_id:$s,tool_name:"Bash",tool_input:{command:$c},cwd:$d}')
  OUT=$(gate_env bash "$GATE" tool <<<"$in" 2>/dev/null); RC=$?
}
gstate() { jq -r '.state // "?"' "$GST/$1.json" 2>/dev/null || echo none; }
gdenied() { [ "$RC" -eq 0 ] && jq -e '.hookSpecificOutput.permissionDecision == "deny"' <<<"$OUT" >/dev/null 2>&1; }
gpassed() { [ "$RC" -eq 0 ] && [ -z "$OUT" ]; }

SCOPE='내가 이해한 범위는 이래. 바꿀 것은 배포 설정이고, 완료 조건은 설정 파일이 맞는 것이야.'
choice_reply() {  # choice_reply <options...>: a scoped reply with a decision block
  local text="$SCOPE"$'\n\n''고를 수 있는 건 아래와 같아.' o
  for o in "$@"; do text="$text"$'\n'"- $o"; done
  text="$text"$'\n\n'"내 추천은 \"$1\"야."$'\n''- 이유.'
  reply_transcript "$RT/choice.jsonl" "$text"
}
pick() { gprompt r1 "$1" "$RT/choice.jsonl"; is "$3" "$2" "$(gstate r1)"; }
r1_1() {
  choice_reply '배포하기' '배포하지 않기'; pick '배포하지 않기' locked "「배포하지 않기」 stays locked"; pick '배포하기' unlocked "「배포하기」 still unlocks"
  local o
  for o in '중단' '중단하기' '멈추기' '취소' '그만하기' '안 함' '건드리지 않기' '그대로 두기' '말기'; do
    choice_reply "$o" '진행하기'; pick "$o" locked "「$o」 stays locked"
  done
}
r1_2() {
  reply_transcript "$RT/rep.jsonl" '작업 보고야.'; gprompt r2 '다음 거 해 줘' "$RT/rep.jsonl"
  is "turn locked" locked "$(gstate r2)"
  mkdir -p "$RT/fake/scripts"; printf 'open("/tmp/x","w")\n' >"$RT/fake/scripts/sos_continue.py"
  ln -sf "$SCRIPT" "$RT/link.py"
  local plugin_real; plugin_real=$(cd "$PLUGIN" && pwd -P)
  local c
  for c in "cd $RT/fake && python3 scripts/sos_continue.py request" "cd $RT/fake; python3 scripts/sos_continue.py request" \
    "cd $plugin_real && python3 scripts/sos_continue.py request" "python3 $RT/link.py request" \
    "SOS_X=1 python3 $SCRIPT request" "python3 $SCRIPT request && true" "python3 $SCRIPT request | cat" \
    "python3 $plugin_real/scripts/../scripts/sos_continue.py request"; do
    gbash r2 "$c"; chk "denied: $c" gdenied
  done
  gbash r2 "python3 $SCRIPT request"; chk "the exact absolute command passes" gpassed
}
r1_5() {
  reset_handoff
  local t="$RT/blank.jsonl"; : >"$t"; add_assistant "$t" $'보고.\n\n열린 작업 (이 세션)\n\n  1. 빈줄-뒤 일 (진행 중)\n  2. 둘째 일 (예정)'
  run_save clear "$t" b1b1b1b1-1111
  chk "items after a blank line are saved" in_block '빈줄-뒤 일'
  is "both items" 2 "$(items)"
  reset_handoff
  t="$RT/bold.jsonl"; : >"$t"; add_assistant "$t" $'**열린 작업** (이 세션)\n  1. 굵은-제목 일 (진행 중)'
  run_save clear "$t" b2b2b2b2-1111
  chk "an emphasised heading is read" in_block '굵은-제목 일'
  # the same answers, read by the save hook's parser and counted: the mod test R1-5 counts them the same way
  local n
  n=$("$PY" - "$PLUGIN/hooks" <<'PY'
import sys; sys.path.insert(0, sys.argv[1])
from resume_transcript import block_in
cases = ["열린 작업 (이 세션)\n\n  1. a (진행 중)", "열린 작업 (이 세션)\n  1. a (진행 중)\n\n  2. b (예정)",
         "열린 작업 (이 세션)\n\n다음 문단", "## 열린 작업\n1. a (진행 중)\n2. b (예정)"]
print(" ".join(str(sum(1 for l in (block_in(c) or ())[1:] if l.strip()[:1].isdigit())) for c in cases))
PY
)
  is "parser counts (shared with the mod test)" "1 1 0 2" "$n"
}
r1_6() {
  printf '# HANDOFF\n\n<!-- open-tasks:start -->\n열린 작업 (이 세션)\n  1. 맨-목록 일 (예정)\n<!-- open-tasks:end -->\n\n## Current State\n> 상태\n' >"$P/HANDOFF.md"
  local t="$RT/a.jsonl"; : >"$t"; add_assistant "$t" $'열린 작업 (이 세션)\n  1. 새-세션 일 (진행 중)'
  run_save other "$t" c1c1c1c1-1111
  chk "bare list kept after one save" in_block '맨-목록 일'
  chk "new list saved" in_block '새-세션 일'
  run_save other "$t" c2c2c2c2-2222
  chk "bare list kept after a second save" in_block '맨-목록 일'
  run_wake clear c3c3c3c3-3333
  run_save clear "$t" c3c3c3c3-3333
  chk "bare list kept even after being shown" in_block '맨-목록 일'
}
r1_7() {
  handoff_with "$(section d1d1d1d1-1111 2026-12-26T19:30:04+09:00 '닫힘: other' $'열린 작업 (이 세션)\n  1. 같은-id-다른-기기 일 (진행 중)' otherbox)"
  local t="$RT/a.jsonl"; : >"$t"; add_assistant "$t" $'열린 작업 (이 세션)\n  1. 이쪽 일 (진행 중)'
  run_save other "$t" d1d1d1d1-1111
  chk "same id, other device: kept" in_block '같은-id-다른-기기 일'
  python3 - "$P/HANDOFF.md" <<'PY'
import sys
p = sys.argv[1]
block = ("<!-- open-tasks:start -->\n### 직전 세션 열린 작업 — /clear 시점 자동 저장 (2026-11-28 00:33 · 세션 e1e1e1e1)\n\n"
         "열린 작업 (이 세션)\n  1. 앞-8자-같은 옛 일 (결정 대기)\n<!-- open-tasks:end -->\n\n")
open(p, "w", encoding="utf-8").write("# HANDOFF\n\n" + block + "## Current State\n")
PY
  run_save other "$t" e1e1e1e1-9999
  chk "legacy section with the same first 8 chars: kept without a shown record" in_block '앞-8자-같은 옛 일'
}
r1_8() {
  rm -f "$SHOWN"; mkdir -p "$DATA/resume"
  handoff_with "$(section f1f1f1f1-1111 2026-12-26T19:30:00+09:00 '닫힘: other' $'열린 작업 (이 세션)\n  1. 안-보인 닫힌 일 (진행 중)' "$DEVICE")" \
    "$(section f2f2f2f2-2222 2026-12-26T19:20:00+09:00 '닫힘: other' $'열린 작업 (이 세션)\n  1. 이미-보인 닫힌 일 (진행 중)' "$DEVICE")" \
    "$(section f3f3f3f3-3333 2026-12-26T19:10:00+09:00 '/clear' $'열린 작업 (이 세션)\n  1. 클리어-저장 일 (진행 중)' "$DEVICE")"
  printf 'old-session\t%s\tf2f2f2f2-2222\t2026-12-26T19:20:00+09:00\t%s\n' "$(cd "$P" && pwd -P)/HANDOFF.md" "$DEVICE" >"$SHOWN"
  run_first "$RT/없는-기록.jsonl" f9f9f9f9-9999
  chk "the unshown closed list is attached" contains "$CTX" '안-보인 닫힌 일'
  chk "an already shown list is not" lacks "$CTX" '이미-보인 닫힌 일'
  chk "a /clear-saved list is not" lacks "$CTX" '클리어-저장 일'
  is "only the attached list recorded" "f1f1f1f1-1111" "$(awk -F'\t' '$1=="f9f9f9f9-9999"{print $3}' "$SHOWN" | tr '\n' ' ' | sed 's/ $//')"
}
r1_9() {
  "$PY" - "$RT/g.jsonl" <<'PY'
import json, sys
usage = {"input_tokens": 2, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 148998, "output_tokens": 5}
rows = [{"type": "user", "message": {"role": "user", "content": "q"}},
        {"type": "assistant", "message": {"id": "m1", "model": "claude-test", "usage": usage, "content": [{"type": "text", "text": "a"}]}}]
open(sys.argv[1], "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
  rm -f "$CONF/settings.json"   # no autoCompactEnabled: auto compact is on by default
  local in m; in=$(jq -nc --arg t "$RT/g.jsonl" --arg c "$P" '{hook_event_name:"UserPromptSubmit",session_id:"g9",cwd:$c,transcript_path:$t}')
  m=$(env -u ANTHROPIC_MODEL CLAUDE_CONFIG_DIR="$CONF" CLAUDE_PROJECT_DIR="$P" CLAUDE_PLUGIN_DATA="$DATA" TMPDIR="$RT" \
    CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT=40 CLAUDE_PLUGIN_OPTION_CONTEXT_WINDOW=200k CLAUDE_PLUGIN_OPTION_AUTO_CONTINUE=true \
    CLAUDE_PLUGIN_OPTION_RESUME_HOOKS=true bash "$GUARD" <<<"$in" 2>/dev/null | jq -r '.hookSpecificOutput.additionalContext // empty')
  chk "auto compact on: the request command is still offered" contains "$m" "python3 $SCRIPT request"
  chk "and the auto compact interaction is said" contains "$m" 'compact'
}
r1_11() {
  mkdir -p "$RT/nofcntl"; printf 'raise ImportError("no fcntl on this system")\n' >"$RT/nofcntl/fcntl.py"
  one() { handoff_with "$(section g1g1g1g1-1111 2026-12-26T19:30:00+09:00 '/clear' $'열린 작업 (이 세션)\n  1. 윈도우-흉내 일 (진행 중)' "$DEVICE")"; }
  one
  local h
  for h in "$SAVE" "$WAKE" "$FIRST" "$RECOVER"; do
    RC=0; printf '{"source":"clear","cwd":"%s","session_id":"w1","transcript_path":"%s/x.jsonl"}' "$P" "$RT" \
      | PYTHONPATH="$RT/nofcntl" RESUME_OPT=false hook_env "$h" >"$RT/out" 2>"$RT/err" || RC=$?
    is "off without fcntl: $(basename "$h") exit 0" 0 "$RC"
    is "off without fcntl: $(basename "$h") silent" "" "$(cat "$RT/out" "$RT/err")"
  done
  RC=0; printf '{"source":"clear","cwd":"%s","session_id":"w2"}' "$P" | PYTHONPATH="$RT/nofcntl" hook_env "$WAKE" >"$RT/out" 2>"$RT/err" || RC=$?
  is "on without fcntl: the wake still wakes" 2 "$RC"
  chk "on without fcntl: no traceback" lacks "$(cat "$RT/err")" 'Traceback'
  local t="$RT/s.jsonl"; : >"$t"; add_assistant "$t" $'열린 작업 (이 세션)\n  1. 잠금-없이 저장 (진행 중)'
  RC=0; jq -nc --arg t "$t" --arg c "$P" '{reason:"clear",transcript_path:$t,cwd:$c,session_id:"w3"}' | PYTHONPATH="$RT/nofcntl" hook_env "$SAVE" >/dev/null 2>"$RT/err" || RC=$?
  chk "on without fcntl: the save still saves" in_block '잠금-없이 저장'
}
r1_mod() {  # items 3, 4, 5, 10: the mod's own tests
  command -v claude >/dev/null 2>&1 || { bad "$CUR claude CLI not found"; return; }
  local out n; out=$(env -u CLAUDE_CONFIG_DIR claude plugin test "$ROOT/plugins/sos-continue" 2>&1)
  for n in 3 4 5 10; do
    chk "mod R1-$n passes" grep -q "^(pass) R1-$n " <<<"$out"
    chk "mod R1-$n none fail" lacks "$out" "(fail) R1-$n "
  done
}

# Second review (codex, 8bab745..37127aa, the last one): r2_N is item N. Items 1 and 2 are the mod's (R2-1, R2-2).
r2_3() {
  choice_reply '무중단 배포하기' '그대로 두기'; pick '무중단 배포하기' unlocked "「무중단 배포하기」 unlocks"
  choice_reply '중단하기' '계속하기'; pick '중단하기' locked "「중단하기」 still locked"
  choice_reply '배포 중단' '계속하기'; pick '배포 중단' locked "「배포 중단」 still locked"
  choice_reply '취소하기' '계속하기'; pick '취소하기' locked "「취소하기」 still locked"
}
r2_4() {
  reset_handoff
  local t="$RT/md.jsonl"; : >"$t"
  add_assistant "$t" $'열린 작업: fix_user_id 및 *.ts 확인은 끝났다, `a_b` 도'
  run_save other "$t" h1h1h1h1-1111
  chk "inline text kept verbatim" in_block '열린 작업: fix_user_id 및 *.ts 확인은 끝났다, `a_b` 도'
  reset_handoff
  t="$RT/md2.jsonl"; : >"$t"
  add_assistant "$t" $'**열린 작업** (이 세션)\n  1. fix_user_id 의 *.ts 고치기 (진행 중)'
  run_save other "$t" h2h2h2h2-1111
  chk "a bold heading is still read" in_block 'fix_user_id 의 *.ts 고치기'
  reset_handoff
  t="$RT/md3.jsonl"; : >"$t"
  add_assistant "$t" $'**열린 작업 (이 세션)**\n  1. 감싼-제목 일 (진행 중)'
  run_save other "$t" h3h3h3h3-1111
  chk "a heading wrapped whole in bold is read" in_block '감싼-제목 일'
}
r2_mod() {
  command -v claude >/dev/null 2>&1 || { bad "$CUR claude CLI not found"; return; }
  local out n; out=$(env -u CLAUDE_CONFIG_DIR claude plugin test "$ROOT/plugins/sos-continue" 2>&1)
  for n in 1 2; do
    chk "mod R2-$n passes" grep -q "^(pass) R2-$n " <<<"$out"
    chk "mod R2-$n none fail" lacks "$out" "(fail) R2-$n "
  done
}

run_cases 'r[12]_' "$@"
