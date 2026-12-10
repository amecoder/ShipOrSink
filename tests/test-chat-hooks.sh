#!/usr/bin/env bash
# C: the three chat hooks of sos 0.7.0 PR 2 (plan docs/plans/2026-12-08_sos-0.7.0-계획.md, D4·D5·D6).
#   confusion_watch.py  UserPromptSubmit: a prompt that says the last answer is hard to follow gets a re-explain note
#   cycle_suggest.py    UserPromptSubmit: a build request with a scale signal gets one /sos:cycle suggestion per session
#   merge_docs.py       PostToolUse(Bash): after `gh pr merge`, a repo with HANDOFF.md or CHANGELOG.md gets a reminder
# Each speaks only on its signal, never blocks (exit 0), and is silent when its option is false.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
H="$PLUGIN/hooks"
for f in confusion_watch.py cycle_suggest.py merge_docs.py; do
  [ -f "$H/$f" ] || { echo "  FAIL hook missing: $H/$f"; echo "PASS=0 FAIL=1"; exit 1; }
done
W="$(mktemp -d "${TMPDIR:-/tmp}/sos-chat.XXXXXX")" || exit 99
trap 'rm -rf "$W"' EXIT
export CLAUDE_PLUGIN_DATA="$W/data"
EMPTY="$W/empty"
mkdir -p "$EMPTY"

# prompt_in <session> <cwd> <text>: a UserPromptSubmit payload on stdin of the next command
prompt_in() {
  jq -nc --arg s "$1" --arg c "$2" --arg p "$3" \
    '{hook_event_name:"UserPromptSubmit", session_id:$s, cwd:$c, prompt:$p}'
}
# hook <file> [env...]: runs the hook on $W/in, sets OUT and RC
hook() {
  local f="$1"
  shift
  OUT="$(env "$@" python3 "$H/$f" <"$W/in" 2>"$W/err")"
  RC=$?
}
context() { printf '%s' "$OUT" | jq -r '.hookSpecificOutput.additionalContext // empty' 2>/dev/null; }

echo "C0 hooks.json registers the three hooks; plugin.json declares the switches, on by default"
ups="$(jq -r '.hooks.UserPromptSubmit[]?.hooks[]?.command' "$PLUGIN/hooks/hooks.json")"
post="$(jq -r '.hooks.PostToolUse[] | select(.matcher == "Bash") | .hooks[].command' "$PLUGIN/hooks/hooks.json")"
case "$ups" in *'hooks/confusion_watch.py'*) ok "confusion_watch on UserPromptSubmit" ;; *) bad "confusion_watch not registered" ;; esac
case "$ups" in *'hooks/cycle_suggest.py'*) ok "cycle_suggest on UserPromptSubmit" ;; *) bad "cycle_suggest not registered" ;; esac
case "$post" in *'hooks/merge_docs.py'*) ok "merge_docs on PostToolUse(Bash)" ;; *) bad "merge_docs not registered: '$post'" ;; esac
for k in confusion_watch cycle_suggest merge_docs_reminder; do
  d="$(jq -r ".userConfig.$k | \"\(.type) \(.default)\"" "$PLUGIN/.claude-plugin/plugin.json")"
  [ "$d" = "boolean true" ] && ok "userConfig.$k boolean, default true" || bad "userConfig.$k: '$d'"
done
d="$(jq -r '.userConfig.confusion_words | "\(.type) \(.default)"' "$PLUGIN/.claude-plugin/plugin.json")"
[ "$d" = "string " ] && ok "userConfig.confusion_words string, default empty" || bad "userConfig.confusion_words: '$d'"

echo "C1 confusion_watch: a prompt that says the answer is hard gets the note (10+ inputs)"
i=0
while IFS= read -r p; do
  i=$((i + 1))
  prompt_in "c1-$i" "$EMPTY" "$p" >"$W/in"
  hook confusion_watch.py
  c="$(context)"
  if [ "$RC" = 0 ] && printf '%s' "$c" | grep -q '다시 설명'; then ok "note: $p"; else bad "no note: $p (rc=$RC out=$OUT)"; fi
done <<'EOF'
이 설명 너무 어려워
무슨 말인지 모르겠어, 이해가 안 돼
방금 답 이해가 잘 안 가
뭔 소리야 그게
더 쉽게 말해 줘
쉽게 다시 설명해 줘
다시 설명해 줘
헷갈려 이거
그 단어가 어려워
답변이 너무 어렵다
알아듣기 어려워
This is hard to understand
your answer is confusing
what do you mean by that
방금 설명 이해 못 했어
이해 못했어
이해가 안 됨
이해 안됨
그 설명이 좀 헷갈려
헷갈립니다
EOF

echo "C2 confusion_watch: other prompts stay silent (20+ inputs)"
i=0
while IFS= read -r p; do
  i=$((i + 1))
  prompt_in "c2-$i" "$EMPTY" "$p" >"$W/in"
  hook confusion_watch.py
  [ "$RC" = 0 ] && [ -z "$OUT" ] && ok "silent: $p" || bad "spoke: $p (rc=$RC out=$OUT)"
done <<'EOF'
응
진행해
이 버그 왜 나는지 모르겠어
어려운 문제지만 해 보자
수학이 어려워서 계산기를 만들려고
로그인 기능 만들어 줘
테스트 돌려 줘
README 고쳐 줘
CI 가 왜 실패했어?
커밋해 줘
다음 단계 뭐야
PR 만들어 줘
이 함수 이름 바꿔 줘
좋아 그대로 가자
배포는 언제 해?
설정 파일 어디 있어?
please run the tests
add a logout button
the weather is confusing today? no, just check the build
나중에 하자
오늘은 여기까지
이어서 진행해
변수명이 헷갈리니까 바꿔 줘
사용자가 헷갈리지 않게 안내 문구 넣어 줘
사용자가 더 쉽게 쓸 수 있게 버튼 위치 바꿔 줘
테스트를 더 쉽게 돌릴 스크립트 만들어 줘
설명을 넣기 어려워서 주석만 달았어
표현하기 어려운 케이스가 있어
this is confusing for users, let's rename the button
<task-notification><summary>이 설명 너무 어려워</summary></task-notification>
헷갈리지 않게 변수명 바꿔 줘
헷갈리는 테스트 이름 정리해 줘
아래 리뷰 코멘트 반영해 줘 / 헷갈리는 변수명 정리 필요
EOF
for p in $'아래 리뷰 코멘트 반영해 줘\n헷갈리는 변수명 정리 필요' $'Fix the copy for this PR comment:\nThis is confusing.'; do
  prompt_in c2m "$EMPTY" "$p" >"$W/in"
  hook confusion_watch.py
  [ -z "$OUT" ] && ok "pasted second line silent: ${p##*$'\n'}" || bad "spoke on a pasted line: ${p##*$'\n'} ($OUT)"
done

echo "C3 confusion_words adds phrases; the log lands in the plugin data folder; switch off is silent"
prompt_in c3 "$EMPTY" "그 답 너무 꼬였어" >"$W/in"
hook confusion_watch.py
[ -z "$OUT" ] && ok "unknown phrase silent by default" || bad "spoke without the word: $OUT"
hook confusion_watch.py CLAUDE_PLUGIN_OPTION_CONFUSION_WORDS="꼬였어, 길어"
context | grep -q '꼬였어' && ok "confusion_words phrase gets the note" || bad "confusion_words ignored: $OUT"
[ -s "$W/data/confusion-watch.jsonl" ] && ok "event logged in CLAUDE_PLUGIN_DATA" || bad "no log in $W/data"
prompt_in c3p "$EMPTY" "이 설명 너무 어려워 SECRET-TOKEN-456" >"$W/in"
hook confusion_watch.py
grep -q 'SECRET-TOKEN-456' "$W/data/confusion-watch.jsonl" && bad "prompt text logged" || ok "prompt text not logged"
r="$(CLAUDE_PLUGIN_OPTION_CONFUSION_WATCH=false python3 "$H/confusion_watch.py" --report)"
printf '%s' "$r" | grep -q '합계' && ok "--report works while the hook is off" || bad "--report empty when off: $r"
prompt_in c3b "$EMPTY" "이 설명 너무 어려워" >"$W/in"
for v in false 0 off no; do
  hook confusion_watch.py CLAUDE_PLUGIN_OPTION_CONFUSION_WATCH="$v"
  [ "$RC" = 0 ] && [ -z "$OUT" ] && ok "off ($v) silent" || bad "off ($v) spoke: $OUT"
done
printf 'not json' >"$W/in"
hook confusion_watch.py
[ "$RC" = 0 ] && [ -z "$OUT" ] && ok "broken input: exit 0, silent" || bad "broken input rc=$RC out=$OUT"

echo "C4 cycle_suggest: a build request with a scale signal gets the suggestion (10+ inputs)"
i=0
while IFS= read -r p; do
  i=$((i + 1))
  prompt_in "c4-$i" "$EMPTY" "$p" >"$W/in"
  hook cycle_suggest.py
  c="$(context)"
  if [ "$RC" = 0 ] && printf '%s' "$c" | grep -q 'sos:cycle'; then ok "suggested: $p"; else bad "no suggestion: $p (rc=$RC out=$OUT)"; fi
done <<'EOF'
로그인 기능 만들어 줘
결제 API 구현해 줘
알림 시스템 개발해 줘
설정 화면 새로 만들어 줘
인증 모듈 리팩터링 하자
DB 마이그레이션 구현해 줘
주문 페이지 추가해 줘
implement a payment feature
build a new auth module
create an endpoint for orders
/sos:cycle 로그아웃
체계적으로 개발해 줘
implement error handling for the payment API
build the payment API
EOF

echo "C5 cycle_suggest: small or other requests stay silent (20+ inputs)"
i=0
while IFS= read -r p; do
  i=$((i + 1))
  prompt_in "c5-$i" "$EMPTY" "$p" >"$W/in"
  hook cycle_suggest.py
  [ "$RC" = 0 ] && [ -z "$OUT" ] && ok "silent: $p" || bad "spoke: $p (rc=$RC out=$OUT)"
done <<'EOF'
오타 고쳐 줘
README 오타 고쳐 줘
로그인 기능 설명해 줘
이 함수 뭐야
테스트 돌려 줘
커밋해 줘
PR 만들어 줘
결제 기능 왜 안 돼?
이 기능 원인 찾아 줘
변수명만 바꿔 줘
로그인 기능 문서로 정리해 줘
sos:cycle 이 뭐야
sos:cycle 이랑 다른 방법 비교해 줘
응
진행해
만들어 줘
버튼 하나 추가해 줘
what is a feature flag
explain the auth module
리서치해 줘 결제 시스템
화면 보여줘
CI 로그 확인해줘
create a small helper
add a small fix
add an author field to README
add a screenshot to README
add a specific check
the system build failed
the system build broke
the auth build crashed
the app keeps crashing when I create a new payment
our build system is slow
check the build pipeline
the build for all modules is green
<task-notification><summary>build system finished, 로그인 기능 만들어 줘</summary></task-notification>
EOF

echo "C6 cycle_suggest: once per session, never while a stealth run is running, and does not echo the prompt"
prompt_in c6 "$EMPTY" "로그인 기능 만들어 줘 SECRET-TOKEN-123" >"$W/in"
hook cycle_suggest.py
[ -n "$OUT" ] && ok "first build request in session c6 suggests" || bad "no first suggestion"
case "$OUT" in *SECRET-TOKEN-123*) bad "prompt text echoed" ;; *) ok "prompt text not echoed" ;; esac
hook cycle_suggest.py
[ -z "$OUT" ] && ok "second build request in session c6 silent" || bad "suggested twice: $OUT"
prompt_in "." "$EMPTY" "로그인 기능 만들어 줘" >"$W/in"
hook cycle_suggest.py
[ ! -f "$W/data/sos-cycle-suggest" ] && ok "session id '.' does not turn the marker folder into a file" \
  || bad "marker folder became a file"
R="$(mk_repo)"
mkdir -p "$R/.git/sos/stealth/main"
printf '{"status":"running"}' >"$R/.git/sos/stealth/main/state.json"
prompt_in c6s "$R" "로그인 기능 만들어 줘" >"$W/in"
hook cycle_suggest.py
[ "$RC" = 0 ] && [ -z "$OUT" ] && ok "running stealth: silent" || bad "spoke during stealth: $OUT"
printf '{"status":"done"}' >"$R/.git/sos/stealth/main/state.json"
prompt_in c6d "$R" "로그인 기능 만들어 줘" >"$W/in"
hook cycle_suggest.py
[ -n "$OUT" ] && ok "finished stealth: suggests again" || bad "silent after stealth finished"
rm -rf "$R"
prompt_in c6o "$EMPTY" "로그인 기능 만들어 줘" >"$W/in"
for v in false 0 off no; do
  hook cycle_suggest.py CLAUDE_PLUGIN_OPTION_CYCLE_SUGGEST="$v"
  [ "$RC" = 0 ] && [ -z "$OUT" ] && ok "off ($v) silent" || bad "off ($v) spoke: $OUT"
done

# post_in <cwd> <command> [interrupted]: a PostToolUse(Bash) payload
post_in() {
  jq -nc --arg c "$1" --arg cmd "$2" --argjson i "${3:-false}" \
    '{hook_event_name:"PostToolUse", session_id:"m", cwd:$c, tool_name:"Bash",
      tool_input:{command:$cmd}, tool_response:{stdout:"", stderr:"", interrupted:$i}}'
}

echo "C7 merge_docs: after gh pr merge in a repo with HANDOFF.md or CHANGELOG.md, remind (10+ inputs)"
R="$(mk_repo)"
touch "$R/HANDOFF.md" "$R/CHANGELOG.md"
mkdir -p "$R/sub/dir"
i=0
while IFS= read -r cmd; do
  i=$((i + 1))
  post_in "$R" "$cmd" >"$W/in"
  hook merge_docs.py
  c="$(context)"
  if [ "$RC" = 0 ] && printf '%s' "$c" | grep -q 'HANDOFF.md' && printf '%s' "$c" | grep -q 'CHANGELOG.md'; then
    ok "reminded: $cmd"
  else bad "no reminder: $cmd (rc=$RC out=$OUT)"; fi
done <<'EOF'
gh pr merge 12 --squash
gh pr merge 12 --squash --delete-branch
gh pr merge --squash
gh pr merge https://github.com/o/r/pull/12 --squash
GH_PROMPT_DISABLED=1 gh pr merge 12 --squash
git push && gh pr merge 12 --squash
gh pr merge 12 --merge
gh pr merge 12 --rebase --auto
command gh pr merge 12 --squash
cd sub && gh pr merge 12 --squash
gh pr merge 7 -s
env GH_PROMPT_DISABLED=1 gh pr merge 12 --squash
/usr/bin/gh pr merge 12 --squash
if true; then gh pr merge 12 --squash; fi
EOF
post_in "$R" "gh pr merge 34 --squash" >"$W/in"
hook merge_docs.py
context | grep -q '34' && ok "names the PR number" || bad "PR number missing: $OUT"
post_in "$R" "gh pr merge --squash --body 12345" >"$W/in"
hook merge_docs.py
c="$(context)"
[ -n "$c" ] && ! printf '%s' "$c" | grep -q '12345' && ok "an option value is not taken as the PR number" || bad "wrong PR number: $c"
# multi-line commands the line reader cannot see as data: heredoc body, apostrophe in a comment, '\'' escape
for cmd in $'cat <<\'EOF\' > notes.md\n머지 방법:\ngh pr merge 12 --squash\nEOF' \
           $'# don\'t run this\necho \'\ngh pr merge 12 --squash\n\'' \
           $'echo \'don\'\\\'\'t\'; echo \'\ngh pr merge 12 --squash\''; do
  post_in "$R" "$cmd" >"$W/in"
  hook merge_docs.py
  [ -z "$OUT" ] && ok "text, not a run: ${cmd%%$'\n'*}" || bad "spoke for text: ${cmd%%$'\n'*} ($OUT)"
done
# a merge that failed: the tool response says so
for resp in '{"is_error":true}' '{"exit_code":1}' '{"exitCode":1}' '{"returncode":1}'; do
  jq -nc --arg c "$R" --argjson r "$resp" '{hook_event_name:"PostToolUse", cwd:$c, tool_name:"Bash",
    tool_input:{command:"gh pr merge 12 --squash"}, tool_response:$r}' >"$W/in"
  hook merge_docs.py
  [ -z "$OUT" ] && ok "failed merge $resp: silent" || bad "spoke after failed merge $resp: $OUT"
done
post_in "$R/sub/dir" "gh pr merge 34 --squash" >"$W/in"
hook merge_docs.py
[ -n "$OUT" ] && ok "works from a subfolder of the repo" || bad "silent in subfolder"
rm "$R/HANDOFF.md"
post_in "$R" "gh pr merge 34 --squash" >"$W/in"
hook merge_docs.py
c="$(context)"
printf '%s' "$c" | grep -q 'CHANGELOG.md' && ! printf '%s' "$c" | grep -q 'HANDOFF.md' \
  && ok "only the file that exists is named" || bad "wrong files: $c"

echo "C8 merge_docs: other commands, failed or interrupted runs, and repos without the files stay silent (20+ inputs)"
i=0
while IFS= read -r cmd; do
  i=$((i + 1))
  post_in "$R" "$cmd" >"$W/in"
  hook merge_docs.py
  [ "$RC" = 0 ] && [ -z "$OUT" ] && ok "silent: $cmd" || bad "spoke: $cmd (rc=$RC out=$OUT)"
done <<'EOF'
gh pr view 12
gh pr list
gh pr create --fill
gh pr checks 12
gh pr diff 12
git merge main
git merge --ff-only origin/main
echo "gh pr merge 12"
echo 'run gh pr merge later'
git commit -m "gh pr merge 12"
grep -rn "gh pr merge" docs
rg 'gh pr merge' .
gh pr merge --help
gh pr merge 12 --disable-auto
gh issue close 3
gh pr review 12 --approve
gh api repos/o/r/pulls/12
cat notes.md
git log --oneline -3
ls
gh run list
EOF
post_in "$R" "gh pr merge 12 --squash" true >"$W/in"
hook merge_docs.py
[ -z "$OUT" ] && ok "interrupted merge: silent" || bad "spoke after interrupted run: $OUT"
jq -nc --arg c "$R" '{hook_event_name:"PostToolUse", cwd:$c, tool_name:"Edit", tool_input:{file_path:"x"}}' >"$W/in"
hook merge_docs.py
[ -z "$OUT" ] && ok "other tool: silent" || bad "spoke for Edit: $OUT"
rm -f "$R/CHANGELOG.md"
post_in "$R" "gh pr merge 12 --squash" >"$W/in"
hook merge_docs.py
[ -z "$OUT" ] && ok "repo without HANDOFF.md and CHANGELOG.md: silent" || bad "spoke without files: $OUT"
post_in "$EMPTY" "gh pr merge 12 --squash" >"$W/in"
hook merge_docs.py
[ "$RC" = 0 ] && [ -z "$OUT" ] && ok "outside git: silent" || bad "outside git rc=$RC out=$OUT"
touch "$R/HANDOFF.md"
post_in "$R" "gh pr merge 12 --squash" >"$W/in"
for v in false 0 off no; do
  hook merge_docs.py CLAUDE_PLUGIN_OPTION_MERGE_DOCS_REMINDER="$v"
  [ "$RC" = 0 ] && [ -z "$OUT" ] && ok "off ($v) silent" || bad "off ($v) spoke: $OUT"
done
rm -rf "$R"

summary
