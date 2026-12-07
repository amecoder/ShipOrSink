#!/usr/bin/env bash
# D: the decision-block shape check (plugins/sos/hooks/decision-shape.sh) reports a reply that asks the
# user to decide without the output style's block, stays silent otherwise, and does nothing while off.
# Cases ported from the personal setup's hook tests (2026-12-01).
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
HOOK="$PLUGIN/hooks/decision-shape.sh"
[ -f "$HOOK" ] || { echo "  FAIL hook missing: $HOOK"; echo "PASS=0 FAIL=1"; exit 1; }
W="$(mktemp -d "${TMPDIR:-/tmp}/sos-dshape.XXXXXX")" || exit 99
trap 'rm -rf "$W"' EXIT

# mk_transcript <file> <text of the last reply>: an older reply first, so only the last one is checked
mk_transcript() {
  python3 - "$1" "$2" <<'EOF'
import json, sys
rows = [
  {"type": "user", "message": {"role": "user", "content": "첫 질문"}},
  {"type": "assistant", "message": {"id": "m1", "content": [{"type": "text", "text": "예전 답이야. 어느 쪽으로 할지 정해 줘."}]}},
  {"type": "user", "message": {"role": "user", "content": "둘째 질문"}},
  {"type": "assistant", "message": {"id": "m2", "content": [{"type": "text", "text": sys.argv[2]}]}},
  {"type": "assistant", "message": {"id": "m2", "content": [{"type": "tool_use", "name": "Bash", "input": {}}]}},
]
with open(sys.argv[1], "w", encoding="utf-8") as fh:
    for row in rows:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
EOF
}
# run <transcript> [switch value]: sets out and RC
run() {
  printf '{"hook_event_name":"UserPromptSubmit","prompt":"다음","transcript_path":"%s"}' "$1" >"$W/in"
  CLAUDE_PLUGIN_OPTION_DECISION_SHAPE="${2-true}" bash "$HOOK" <"$W/in" >"$W/out" 2>/dev/null
  RC=$?
  out=$(cat "$W/out")
}
has() { printf '%s' "$out" | grep -q "$1"; }

BLOCK_HEAD='원리상으로는 앱에서도 접기가 될 수 있어야 해. 그래서 원인을 더 파 볼지 정해야 해.

고를 수 있는 건 아래와 같아.
- 지금은 두기
- 더 파 보기

내 추천은 "지금은 두기"야.
- 앱 쪽 동작이라 고칠 수 있는지부터 확실하지 않아.'
BLOCK_TAIL='

다른 걸 고르면 이래.
- 더 파 보기: 장점은 앱에서도 접게 될 수 있다는 거야. 단점은 시간이 꽤 든다는 거야.'

echo "D0 hooks.json registers the check on UserPromptSubmit; plugin.json declares the switch on by default"
reg="$(jq -r '.hooks.UserPromptSubmit[]?.hooks[]?.command' "$PLUGIN/hooks/hooks.json" 2>/dev/null)"
case "$reg" in *'${CLAUDE_PLUGIN_ROOT}/hooks/decision-shape.sh'*) ok "registered" ;; *) bad "not registered: '$reg'" ;; esac
def="$(jq -r '.userConfig.decision_shape | "\(.type) \(.default)"' "$PLUGIN/.claude-plugin/plugin.json" 2>/dev/null)"
[ "$def" = "boolean true" ] && ok "userConfig.decision_shape is boolean, default true" || bad "userConfig.decision_shape: '$def'"

mk_transcript "$W/d1.jsonl" "앱이 모드 그림을 쓰지 않고 있어. 원인을 더 파 볼지 정해 줘. 추천은 지금은 두기야."

echo "D1 switch off only when set to false, 0, no or off: no output, exit 0"
for v in false 0 off no FALSE; do
  run "$W/d1.jsonl" "$v"
  [ "$RC" = 0 ] && [ -z "$out" ] && ok "off with '$v'" || bad "off with '$v': rc=$RC out=$out"
done
echo "D1b empty or unset means the default (on)"
run "$W/d1.jsonl" ""
[ "$RC" = 0 ] && [ -n "$out" ] && ok "on with ''" || bad "empty should be on: rc=$RC out=$out"
printf '{"hook_event_name":"UserPromptSubmit","prompt":"다음","transcript_path":"%s"}' "$W/d1.jsonl" >"$W/in"
env -u CLAUDE_PLUGIN_OPTION_DECISION_SHAPE bash "$HOOK" <"$W/in" >"$W/out" 2>/dev/null
[ -s "$W/out" ] && ok "on when unset" || bad "unset should be on: $(cat "$W/out")"

echo "D2 asks to decide without the block: the three missing parts are named"
for v in true 1; do
  run "$W/d1.jsonl" "$v"
  if [ "$RC" = 0 ] && has decisionShape && has '선택지 목록' && has '추천과 사유' && has '다른 선택지의 장단점' && has additionalContext; then
    ok "reported with switch '$v'"; else bad "switch '$v': rc=$RC out=$out"; fi
done

echo "D3 full block: silent"
mk_transcript "$W/d2.jsonl" "$BLOCK_HEAD$BLOCK_TAIL"
run "$W/d2.jsonl"
[ "$RC" = 0 ] && [ -z "$out" ] && ok "silent" || bad "full block: rc=$RC out=$out"

echo "D4 only the other-options part is missing: only that part is named"
mk_transcript "$W/d3.jsonl" "$BLOCK_HEAD"
run "$W/d3.jsonl"
if [ "$RC" = 0 ] && has '다른 선택지의 장단점' && ! has '선택지 목록' && ! has '추천과 사유'; then ok "partial"; else bad "partial: rc=$RC out=$out"; fi

echo "D5 the ask appears only in the open-tasks list: silent"
mk_transcript "$W/d4.jsonl" "작업을 끝냈고 테스트도 통과했어. 결과는 위에 적은 그대로야.

열린 작업 (이 세션)
  1. 범위를 어디까지 할지 정해 줘야 하는 일 (결정 대기)"
run "$W/d4.jsonl"
[ "$RC" = 0 ] && [ -z "$out" ] && ok "silent" || bad "open tasks: rc=$RC out=$out"

echo "D6 numbered questions each with a recommended answer: silent"
mk_transcript "$W/d5.jsonl" "아래 두 질문에 답해 주면 방법이 정해져. 사용자가 정해 줘야 해.

1. 이 로그를 다시 볼 일이 있어?
   추천: 가끔 있을 수 있어.
2. 보관 기간 규정이 있어?
   추천: 모르겠어."
run "$W/d5.jsonl"
[ "$RC" = 0 ] && [ -z "$out" ] && ok "silent" || bad "grilling: rc=$RC out=$out"

echo "D7 a bold sub-heading after the block is reported"
mk_transcript "$W/d6.jsonl" "$BLOCK_HEAD$BLOCK_TAIL

**기록에서 찾은 것**

직전 세션에서는 그런 말을 찾지 못했어."
run "$W/d6.jsonl"
if [ "$RC" = 0 ] && has decisionTail && ! has decisionShape; then ok "tail reported"; else bad "tail: rc=$RC out=$out"; fi

echo "D8 progress and plan before the block, status line and open tasks after it: silent"
mk_transcript "$W/d7.jsonl" "접기 원인을 조사하는 중이야. 터미널에서는 잘 접히고 앱에서만 안 접혀.

**계획**

- 범위: 앱 코드에서 접기 조건을 찾는다.

$BLOCK_HEAD$BLOCK_TAIL

상태: 커밋 ✗ (컨펌 전)

---

열린 작업 (이 세션)
  1. 원인을 더 파 볼지 정하기 (결정 대기)"
run "$W/d7.jsonl"
[ "$RC" = 0 ] && [ -z "$out" ] && ok "silent" || bad "new shape: rc=$RC out=$out"

echo "D9 a reply that asks nothing: silent"
mk_transcript "$W/d8.jsonl" "작업을 끝냈어. 테스트 열두 개가 모두 통과했고 바뀐 파일은 둘이야."
run "$W/d8.jsonl"
[ "$RC" = 0 ] && [ -z "$out" ] && ok "silent" || bad "no ask: rc=$RC out=$out"

echo "D10 broken input fails open: exit 0, no output"
printf 'not json' >"$W/in"
CLAUDE_PLUGIN_OPTION_DECISION_SHAPE=true bash "$HOOK" <"$W/in" >"$W/out" 2>/dev/null
RC=$?
[ "$RC" = 0 ] && [ ! -s "$W/out" ] && ok "fail-open" || bad "broken input: rc=$RC"
printf '{"hook_event_name":"UserPromptSubmit","transcript_path":"%s/none.jsonl"}' "$W" >"$W/in"
CLAUDE_PLUGIN_OPTION_DECISION_SHAPE=true bash "$HOOK" <"$W/in" >"$W/out" 2>/dev/null
RC=$?
[ "$RC" = 0 ] && [ ! -s "$W/out" ] && ok "missing transcript" || bad "missing transcript: rc=$RC"

summary
