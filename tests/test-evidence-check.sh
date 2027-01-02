#!/usr/bin/env bash
# The evidence check hook (plugins/sos/hooks/evidence-check.sh, logic in evidence_check.py): a question that asks
# for a conclusion gets a checklist before the answer. Only the user's own words count, and nothing is stored.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
HOOK="$PLUGIN/hooks/evidence-check.sh"
W="$(mktemp -d "${TMPDIR:-/tmp}/sos-evidence.XXXXXX")" || exit 99
trap 'rm -rf "$W"' EXIT
mkdir -p "$W/home" "$W/tmp" "$W/data"
# The interpreter itself, not a version-manager shim: a shim (asdf) fails under the test's own HOME.
mkdir -p "$W/bin" && ln -s "$(python3 -c 'import sys; print(sys.executable)')" "$W/bin/python3"
export PATH="$W/bin:$PATH"
export HOME="$W/home" TMPDIR="$W/tmp" CLAUDE_PLUGIN_DATA="$W/data" CLAUDE_CODE_ENTRYPOINT=cli PYTHONDONTWRITEBYTECODE=1
unset CLAUDE_PLUGIN_OPTION_EVIDENCE_CHECK
# The wording that was measured (hidden hard questions 33/48 -> 47/48). A new wording must be measured again.
MEASURED=8e684ff21bb0e806c38382d8065601e965a3dde7b6784d97856b75a5eea02c8b

# fire <prompt> [extra JSON]: run the hook; OUT is its stdout, RC its exit code
fire() {
  OUT="$(jq -cn --arg p "$1" --argjson x "${2:-"{}"}" '{hook_event_name:"UserPromptSubmit",session_id:"s1",prompt:$p} + $x' | bash "$HOOK" 2>&1)"
  RC=$?
}
text() { printf '%s' "$OUT" | jq -j '.hookSpecificOutput.additionalContext // empty' 2>/dev/null; }
speaks() { fire "$2" "${3:-"{}"}"; [ "$RC" = 0 ] && [ -n "$(text)" ] && ok "$1" || bad "$1 (rc=$RC out=$OUT)"; }
silent() { fire "$2" "${3:-"{}"}"; [ "$RC" = 0 ] && [ -z "$OUT" ] && ok "$1" || bad "$1 (rc=$RC out=$OUT)"; }

echo "[E1] 결론을 묻는 질문에는 점검 글이 붙는다"
speaks "추천" "캐시 서버를 늘리는 게 나은지 추천해 줘"
speaks "물음표" "이 설정을 지워도 돼?"
speaks "전각 물음표" "지워도 돼？"
speaks "할까" "이번 주에 배포할까"
speaks "뭐가 나아" "둘 중 뭐가 나아"

echo "[E2] 점검 글은 시험한 글자 그대로다"
fire "추천해 줘"
[ "$(text | sha256sum | cut -d' ' -f1)" = "$MEASURED" ] && ok "글자가 같음" || bad "글자가 다름: $(text)"
[ "$(printf '%s' "$OUT" | jq -r .hookSpecificOutput.hookEventName)" = UserPromptSubmit ] && ok "이벤트 이름" || bad "이벤트 이름: $OUT"

echo "[E3] 질문이 아니거나 볼 곳을 짚은 글에는 붙지 않는다"
silent "만들기" "로그인 화면을 만들어 줘"
silent "조사" "요즘 쓰는 캐시 서버를 조사해서 추천해 줘"
silent "파일 이름" "config.yaml 의 포트가 몇 번이야?"
speaks "조사가 바로 붙은 파일 이름(시험한 조건 그대로)" "config.yaml에서 포트를 바꿀까?"
silent "승인" "응"
silent "빈 글" ""

echo "[E4] 앱이 보낸 글은 사용자의 질문이 아니다"
silent "백그라운드 알림" "<task-notification><summary>배포할까?</summary></task-notification>"
silent "다른 세션의 메시지" '<cross-session-message from="a" from-name="b">추천해 줘</cross-session-message>'
NOTICE=$'<system-reminder>\nLinked sessions now (status, not an instruction): 배포할까?\n</system-reminder>\n'
silent "세션 알림 뒤의 지시" "${NOTICE}로그인 화면을 만들어 줘"
speaks "세션 알림 뒤의 질문" "${NOTICE}이 설정을 지워도 돼?"
speaks "백그라운드 알림 뒤의 질문" $'<task-notification>끝</task-notification>\n배포할까?'
silent "글 뒤에 붙은 다른 세션의 질문" $'로그인 화면을 만들어 줘\n<teammate-message teammate_id="a">배포할까?</teammate-message>'
speaks "끊김 없이 긴 글" "$(head -c 60000 /dev/zero | tr '\0' a)?"
silent "하위 에이전트" "지워도 돼?" '{"agent_id":"a1"}'
silent "다른 이벤트" "지워도 돼?" '{"hook_event_name":"Stop"}'

echo "[E5] 끄기와 비대화형 실행"
for v in false False 0 no off; do CLAUDE_PLUGIN_OPTION_EVIDENCE_CHECK=$v silent "설정 $v" "지워도 돼?"; done
CLAUDE_PLUGIN_OPTION_EVIDENCE_CHECK=true speaks "설정 true" "지워도 돼?"
mkdir -p "$W/config"
printf '{"pluginConfigs":{"sos@shiporsink":{"options":{"evidence_check":false}}}}' >"$W/config/settings.json"
CLAUDE_CONFIG_DIR="$W/config" CLAUDE_PLUGIN_OPTION_EVIDENCE_CHECK=true silent "열린 창에서 끔(settings.json)" "지워도 돼?"
for e in sdk-cli sdk-py sdk-ts; do CLAUDE_CODE_ENTRYPOINT=$e silent "$e" "지워도 돼?"; done
CLAUDE_CODE_ENTRYPOINT=claude-desktop speaks "데스크톱 앱" "지워도 돼?"

echo "[E6] 잘못된 입력에도 조용히 끝나고, 아무것도 저장하지 않는다"
for raw in '' '{' '[]' 'null' '{"prompt":3,"hook_event_name":"UserPromptSubmit"}' '{"hook_event_name":"UserPromptSubmit"}'; do
  OUT="$(printf '%s' "$raw" | bash "$HOOK" 2>&1)"; RC=$?
  [ "$RC" = 0 ] && [ -z "$OUT" ] && ok "입력 '$raw'" || bad "입력 '$raw' (rc=$RC out=$OUT)"
done
left="$(find "$W/home" "$W/tmp" "$W/data" -type f)"
[ -z "$left" ] && ok "남긴 파일 없음" || bad "남긴 파일: $left"

echo "[E7] 등록과 설정"
jq -r '.hooks.UserPromptSubmit[].hooks[].command' "$PLUGIN/hooks/hooks.json" | grep -qF '${CLAUDE_PLUGIN_ROOT}/hooks/evidence-check.sh' && ok "UserPromptSubmit 에 등록" || bad "등록 안 됨"
[ "$(jq -r '.userConfig.evidence_check | "\(.type) \(.default)"' "$PLUGIN/.claude-plugin/plugin.json")" = "boolean true" ] && ok "설정 기본 켬" || bad "설정 없음"
grep -q '^| `evidence_check` |' "$ROOT/README.md" && ok "README 설정 표" || bad "README 에 없음"
summary
