#!/usr/bin/env bash
# P: before changing what people look at (screens, flows, wording, CLI output, report layout), sos shows
# an as-is capture and a to-be mockup and waits for approval; in stealth it picks one and attaches both to the PR.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
REF="$PLUGIN/references/design-preview.md"
[ -f "$REF" ] || { echo "  FAIL reference missing: $REF"; echo "PASS=0 FAIL=1"; exit 1; }

echo "P1 the reference names what it covers and what it leaves out"
for target in '화면' '문구' 'CLI 출력' '보고서'; do
  grep -q "$target" "$REF" && ok "covers $target" || bad "does not mention $target"
done
grep -q '테스트로 판정' "$REF" && ok "states what is out of scope" || bad "no out-of-scope rule"

echo "P2 as-is and to-be, side by side with a list of differences, saved under the feature folder"
for word in 'as-is' 'to-be' '차이 목록' 'docs/features/<기능>/preview/'; do
  grep -qF "$word" "$REF" && ok "has $word" || bad "missing $word"
done
grep -q 'playwright screenshot' "$REF" && ok "screenshot command" || bad "no screenshot command"

echo "P3 no implementation before approval; stealth decides and attaches to the PR"
grep -q '컨펌받기 전에는 구현 코드를 고치지 않는다' "$REF" && ok "waits for approval" || bad "no wait-for-approval rule"
grep -q '스텔스' "$REF" && grep -q 'PR 본문' "$REF" && ok "stealth attaches to the PR body" || bad "no stealth rule"

echo "P4 works without playwright"
grep -q 'playwright 가 없으면' "$REF" && grep -q 'sos:doctor' "$REF" && ok "fallback and doctor pointer" || bad "no fallback without playwright"

echo "P5 sos:spec and sos:build send the agent here"
for s in spec build; do
  grep -q 'design-preview.md' "$PLUGIN/skills/$s/SKILL.md" && ok "$s links the reference" || bad "$s does not link design-preview.md"
done

echo "P6 the approval question uses the decision-block shape the hooks read"
for lead in '고를 수 있는 건' '내 추천은' '다른 걸 고르면'; do
  grep -q "$lead" "$REF" && ok "has '$lead'" || bad "missing '$lead'"
done

summary
