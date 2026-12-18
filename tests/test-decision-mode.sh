#!/usr/bin/env bash
# M: the decision-mode notice (plugins/sos/hooks/decision-mode.sh) tells the model on every prompt
# whether to ask one decision per reply (one, the default) or all at once (batch), and the
# decision-shape check reports two decision blocks in one reply while the mode is one.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
HOOK="$PLUGIN/hooks/decision-mode.sh"
SHAPE="$PLUGIN/hooks/decision-shape.sh"
[ -f "$HOOK" ] || { echo "  FAIL hook missing: $HOOK"; echo "PASS=0 FAIL=1"; exit 1; }
W="$(mktemp -d "${TMPDIR:-/tmp}/sos-dmode.XXXXXX")" || exit 99
trap 'rm -rf "$W"' EXIT
IN='{"hook_event_name":"UserPromptSubmit","prompt":"다음"}'

# notice <value or "-unset"> [entrypoint]: sets out, ctx (the additionalContext) and RC
notice() {
  local entry="${2:-cli}"
  if [ "$1" = "-unset" ]; then
    out=$(env -u CLAUDE_PLUGIN_OPTION_DECISION_MODE CLAUDE_CODE_ENTRYPOINT="$entry" bash "$HOOK" <<<"$IN" 2>/dev/null)
  else
    out=$(CLAUDE_PLUGIN_OPTION_DECISION_MODE="$1" CLAUDE_CODE_ENTRYPOINT="$entry" bash "$HOOK" <<<"$IN" 2>/dev/null)
  fi
  RC=$?
  ctx=$(printf '%s' "$out" | jq -r '.hookSpecificOutput | select(.hookEventName == "UserPromptSubmit") | .additionalContext' 2>/dev/null)
}
is_one()   { case "$ctx" in *"decision_mode=one"*"묶음을 하나만"*"(결정 대기)"*) return 0 ;; esac; return 1; }
is_batch() { case "$ctx" in *"decision_mode=batch"*"번호를 붙여"*) return 0 ;; esac; return 1; }

echo "M0 hooks.json registers the notice on UserPromptSubmit once; plugin.json declares decision_mode, default one"
HJ="$PLUGIN/hooks/hooks.json"
jq -e '[.hooks.UserPromptSubmit[]?.hooks[]?.command | select(contains("${CLAUDE_PLUGIN_ROOT}/hooks/decision-mode.sh"))] | length == 1' "$HJ" >/dev/null 2>&1 \
  && ok "registered once" || bad "decision-mode.sh not registered once on UserPromptSubmit"
def="$(jq -r '.userConfig.decision_mode | "\(.type) \(.default)"' "$PLUGIN/.claude-plugin/plugin.json" 2>/dev/null)"
[ "$def" = "string one" ] && ok "userConfig.decision_mode is string, default one" || bad "userConfig.decision_mode: '$def'"
desc="$(jq -r '.userConfig.decision_mode.description' "$PLUGIN/.claude-plugin/plugin.json" 2>/dev/null)"
case "$desc" in *one*batch*) ok "description names both values" ;; *) bad "description: '$desc'" ;; esac

echo "M1 one, batch, case and spaces"
notice one;      [ "$RC" = 0 ] && is_one   && ok "one"            || bad "one: rc=$RC out=$out"
notice batch;    [ "$RC" = 0 ] && is_batch && ok "batch"          || bad "batch: rc=$RC out=$out"
notice " Batch "; is_batch && ok "' Batch ' is batch" || bad "' Batch ': $out"
notice ONE;      is_one && ok "ONE is one" || bad "ONE: $out"

echo "M2 empty, unset, an unsubstituted placeholder or any other value means the default one"
notice "";       is_one && ok "empty"   || bad "empty: $out"
notice -unset;   is_one && ok "unset"   || bad "unset: $out"
notice '${user_config.decision_mode}'; is_one && ok "placeholder" || bad "placeholder: $out"
notice split;    is_one && ok "split (removed value)" || bad "split: $out"
notice doc;      is_one && ok "doc (a grill_mode value)" || bad "doc: $out"
notice "ba tch"; is_one && ok "'ba tch' (space inside) is one" || bad "ba tch: $out"
notice $'batch\u00a0'; is_one && ok "batch with a trailing no-break space is one" || bad "nbsp: $out"

echo "M3 nobody can answer in claude -p or the SDK: batch whatever the option says"
notice one sdk-cli; is_batch && ok "sdk-cli with one" || bad "sdk-cli: $out"
notice "" sdk-ts;   is_batch && ok "sdk-ts with empty" || bad "sdk-ts: $out"

echo "M4 the notice is one JSON object, names grill_mode as the rule during sos:grill, and never blocks"
notice one
[ "$(printf '%s' "$out" | jq -s 'length' 2>/dev/null)" = 1 ] && ok "one JSON object" || bad "not one JSON object: $out"
case "$ctx" in *grill_mode*) ok "grill_mode wins during grilling" ;; *) bad "grill_mode not named: $ctx" ;; esac
out=$(printf 'not json' | CLAUDE_PLUGIN_OPTION_DECISION_MODE=one bash "$HOOK" 2>/dev/null); RC=$?
[ "$RC" = 0 ] && ok "exit 0 on broken input" || bad "broken input: rc=$RC"

# mk_transcript <file> <text of the last reply>
mk_transcript() {
  python3 - "$1" "$2" <<'EOF'
import json, sys
rows = [
  {"type": "user", "message": {"role": "user", "content": "질문"}},
  {"type": "assistant", "message": {"id": "m1", "content": [{"type": "text", "text": sys.argv[2]}]}},
]
with open(sys.argv[1], "w", encoding="utf-8") as fh:
    for row in rows:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
EOF
}
block() { # block <n> <choice>
  printf '%s\n\n고를 수 있는 건 아래와 같아.\n- %s\n- 미루기\n\n내 추천은 "%s"야.\n- 금방 끝나.\n\n다른 걸 고르면 이래.\n- 미루기: 장점은 지금 일이 줄어. 단점은 나중에 잊을 수 있어.\n' \
    "$1. 범위를 정해야 해. 아래에서 골라 줘." "$2" "$2"
}
TWO="$(block 1 '지금 하기')
$(block 2 '바로 릴리스')"
ONE_BLOCK="$(block 1 '지금 하기')"
mk_transcript "$W/two.jsonl" "$TWO"
mk_transcript "$W/one.jsonl" "$ONE_BLOCK"
# shape <transcript> <mode or "-unset"> [entrypoint]
shape() {
  printf '{"hook_event_name":"UserPromptSubmit","prompt":"다음","transcript_path":"%s"}' "$1" >"$W/in"
  if [ "$2" = "-unset" ]; then
    out=$(env -u CLAUDE_PLUGIN_OPTION_DECISION_MODE CLAUDE_CODE_ENTRYPOINT="${3:-cli}" CLAUDE_PLUGIN_OPTION_DECISION_SHAPE=true bash "$SHAPE" <"$W/in" 2>/dev/null)
  else
    out=$(CLAUDE_PLUGIN_OPTION_DECISION_MODE="$2" CLAUDE_CODE_ENTRYPOINT="${3:-cli}" CLAUDE_PLUGIN_OPTION_DECISION_SHAPE=true bash "$SHAPE" <"$W/in" 2>/dev/null)
  fi
  RC=$?
}

echo "M5 one: two decision blocks in one reply are reported; one block is not"
shape "$W/two.jsonl" one;    [ "$RC" = 0 ] && printf '%s' "$out" | grep -q decisionCount && ok "two blocks reported" || bad "two blocks under one: $out"
shape "$W/two.jsonl" -unset; printf '%s' "$out" | grep -q decisionCount && ok "two blocks reported when unset (default one)" || bad "unset: $out"
shape "$W/one.jsonl" one;    [ -z "$out" ] && ok "one block silent" || bad "one block: $out"

echo "M5b the phrase quoted in prose, inside a code block, or one real block plus a quote: not counted"
mk_transcript "$W/quote.jsonl" "문서에서 ‘내 추천은’을 찾아봤어.
예시에도 ‘내 추천은’이 들어 있어서 두 줄이 검색됐어."
mk_transcript "$W/fence.jsonl" "아래는 출력 형식을 설명하는 예시 두 줄이야.
\`\`\`text
내 추천은 A야.
내 추천은 B야.
\`\`\`"
mk_transcript "$W/mixed.jsonl" "$ONE_BLOCK
참고로 묶음은 줄머리 「내 추천은」으로 시작해."
for f in quote fence mixed; do
  shape "$W/$f.jsonl" one; [ -z "$out" ] && ok "$f silent" || bad "$f: $out"
done
for v in "ba tch" $'batch\u00a0'; do
  shape "$W/two.jsonl" "$v"; printf '%s' "$out" | grep -q decisionCount && ok "check agrees with the notice for '$v' (one)" || bad "'$v' read as batch by the check: $out"
done

echo "M6 batch, or a run nobody can answer: two blocks are fine"
shape "$W/two.jsonl" batch;        [ -z "$out" ] && ok "batch silent" || bad "batch: $out"
shape "$W/two.jsonl" one sdk-cli;  [ -z "$out" ] && ok "sdk-cli silent" || bad "sdk-cli: $out"

echo "M7 the shape switch off turns the count check off too"
printf '{"hook_event_name":"UserPromptSubmit","prompt":"다음","transcript_path":"%s"}' "$W/two.jsonl" >"$W/in"
out=$(CLAUDE_PLUGIN_OPTION_DECISION_MODE=one CLAUDE_PLUGIN_OPTION_DECISION_SHAPE=false bash "$SHAPE" <"$W/in" 2>/dev/null)
[ -z "$out" ] && ok "off" || bad "switch off: $out"

echo "M8 the output style explains both values"
STYLE="$PLUGIN/output-styles/beginner-friendly.md"
for w in decision_mode '`one`' '`batch`' '(결정 대기)'; do
  grep -qF -- "$w" "$STYLE" && ok "style names $w" || bad "style misses $w"
done

summary
