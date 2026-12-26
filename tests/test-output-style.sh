#!/usr/bin/env bash
# O: the bundled output style is a valid, on-by-default, public style (plugins/sos/output-styles/).
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
STYLE="$PLUGIN/output-styles/beginner-friendly.md"
[ -f "$STYLE" ] || { echo "  FAIL style missing: $STYLE"; echo "PASS=0 FAIL=1"; exit 1; }
FRONT="$(awk 'NR==1 && $0=="---"{f=1; next} f && $0=="---"{exit} f' "$STYLE")"

echo "O1 frontmatter: name matches the file, keeps the default coding instructions, has a description"
printf '%s\n' "$FRONT" | grep -qx 'name: beginner-friendly' && ok "name" || bad "name is not beginner-friendly"
printf '%s\n' "$FRONT" | grep -qx 'keep-coding-instructions: true' && ok "keep-coding-instructions" || bad "keep-coding-instructions missing"
printf '%s\n' "$FRONT" | grep -q '^description: .\+' && ok "description" || bad "description missing"

echo "O2 on by default: the style applies whenever sos is enabled (0.5.0)"
printf '%s\n' "$FRONT" | grep -qx 'force-for-plugin: true' && ok "force-for-plugin: true" || bad "force-for-plugin: true missing"

echo "O3 public: no personal names, private document paths or dated personal decisions"
hits="$(grep -n -E '자기야|f1rsthuman|docs/research/|사용자 결정|mark-color|hanlint|clear-resume' "$STYLE")"
[ -z "$hits" ] && ok "no personal traces" || bad "personal traces: $hits"

echo "O4 the decision-block lead lines the shape check reads are present"
for lead in '고를 수 있는 건' '내 추천은' '다른 걸 고르면'; do
  grep -q "$lead" "$STYLE" && ok "has '$lead'" || bad "missing '$lead'"
done

echo "O5 replies that ask for approval carry a marker the restate gate reads"
grep -q '이해한 대로' "$STYLE" && grep -q '진행할까' "$STYLE" && ok "restatement and '진행할까'" || bad "approval marker guidance missing"

echo "O6 work to resume after /clear is marked (진행 중) and 「/clear 뒤에 시작」 on the same line"
grep -E '\(진행 중\)' "$STYLE" | grep -q '/clear` 뒤에 시작」' && ok "resume line names both marks" || bad "resume rule missing"

echo "O7 open tasks are sorted by date: each item starts with when, the title and status parens stay as hooks read them"
grep -q '^- \*\*정렬 — 날짜순\*\*' "$STYLE" && ok "date-order rule" || bad "date-order rule missing"
grep -q '같은 상태끼리 묶고' "$STYLE" && bad "old status-group rule still present" || ok "old status-group rule gone"
items="$(awk '/^열린 작업 \(이 세션\)$/{f=1; next} f && /^```/{exit} f' "$STYLE")"
[ -n "$items" ] && ok "example list under the unchanged title" || bad "example list title changed"
shape='^  [0-9]+\. [^ ].* — .* \((결정 대기|사용자|진행 중|미확인|예정|보류)\)( — .+)?$'
printf '%s\n' "$items" | grep -qvE "$shape" && bad "example item without 'when — task (status)'" || ok "example items are 'when — task (status)'"
# rank: 지금 0 · date 1 · condition 2 · 날짜 없음 3 — must not decrease down the list
printf '%s\n' "$items" | sed -E 's/^  [0-9]+\. //' \
  | awk '{r=2} /^지금 — /{r=0} /^([0-9][0-9][0-9][0-9]-)?[0-9][0-9]-[0-9][0-9]/{r=1} /^날짜 없음 — /{r=3} {print r}' \
  | sort -c -n 2>/dev/null && ok "example ordered 지금 → date → condition → 날짜 없음" || bad "example out of date order"
printf '%s\n' "$items" | grep -q '(진행 중) — `/clear` 뒤에 시작' && ok "example has a resume line after the status paren" || bad "example resume line missing"

echo "O8 keyword lines: the five keywords and their rules are in the open tasks section"
section="$(awk '/^## 맥락 줄과 열린 작업$/{f=1; next} f && /^## /{exit} f' "$STYLE")"
for word in '`정할 것`' '`추천`' '`왜`' '`뒤`' '`같은 일`' '꼭 쓴다' '있을 때만' '번호 줄에 쓰지 않는다' '번호 줄의 모양은 그대로다'; do
  printf '%s\n' "$section" | grep -qF -- "$word" && ok "open tasks section has $word" || bad "open tasks section lacks $word"
done

echo "O9 a scheduled item carries a 24-hour time, not a vague word"
printf '%s\n' "$section" | grep -qF '12-20 이후' && bad "the vague example 12-20 이후 is still there" || ok "no vague dated example"
for word in '24시간제' '제안한 시각' '`무렵`·`이후`·`전`' '마감보다 앞선 시각'; do
  printf '%s\n' "$section" | grep -qF -- "$word" && ok "open tasks section has $word" || bad "open tasks section lacks $word"
done
# Every dated item of the example list says the hour too: MM-DD HH:MM or YYYY-MM-DD HH:MM.
dated="$(printf '%s\n' "$items" | sed -E 's/^  [0-9]+\. //' | grep -E '^([0-9]{4}-)?[0-9]{2}-[0-9]{2}')"
[ -n "$dated" ] && ok "example has a dated item" || bad "example has no dated item"
printf '%s\n' "$dated" | grep -qvE '^([0-9]{4}-)?[0-9]{2}-[0-9]{2} [0-2][0-9]:[0-5][0-9] — ' && bad "a dated example item has no HH:MM" || ok "dated example items say HH:MM"

echo "O10 work for another machine goes to the hand-off's own section, not the open tasks list"
for word in '다른 기기에서 할 일' '`open-tasks` 표식 사이에는 적지 않는다' '절에서 지운다' '다른 저장소의 일은 그 저장소의 목록'; do
  printf '%s\n' "$section" | grep -qF -- "$word" && ok "open tasks section has $word" || bad "open tasks section lacks $word"
done

summary
