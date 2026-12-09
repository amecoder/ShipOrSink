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
for word in 'as-is' 'to-be' '차이 목록' 'PREVIEW.md'; do
  grep -qF "$word" "$REF" && ok "has $word" || bad "missing $word"
done
grep -q 'playwright screenshot' "$REF" && ok "screenshot command" || bad "no screenshot command"

echo "P3 no implementation before approval; stealth decides and attaches to the PR"
grep -q '컨펌받기 전에는 구현 코드를' "$REF" && ok "waits for approval" || bad "no wait-for-approval rule"
grep -q '스텔스' "$REF" && grep -q 'PR 본문' "$REF" && ok "stealth attaches to the PR body" || bad "no stealth rule"

echo "P4 works without playwright"
grep -q 'playwright 가 없으면' "$REF" && grep -q 'sos:doctor' "$REF" && ok "fallback and doctor pointer" || bad "no fallback without playwright"

echo "P5 sos:spec, sos:build and quick mode send the agent here"
for s in spec build; do
  grep -q '](../../references/design-preview.md)' "$PLUGIN/skills/$s/SKILL.md" && ok "$s links the reference" || bad "$s does not link design-preview.md"
done
grep -q '](design-preview.md)' "$PLUGIN/references/quick-mode.md" && ok "quick mode links the reference" || bad "quick mode bypasses the preview"

echo "P6 one committed preview folder and an approval line that build and quick check"
grep -qF 'docs/features/<YYYY-MM-DD>_<기능>/preview/' "$REF" && ok "dated feature folder" || bad "preview folder is not the dated feature folder"
grep -qF '.git/sos/done' "$REF" && bad "preview kept in an uncommitted folder" || ok "preview is always committed"
grep -qF 'docs/features/<YYYY-MM-DD>_<브랜치 끝 이름>/' "$REF" && ok "folder when no feature folder exists" || bad "no rule for a missing feature folder"
grep 'PREVIEW.md' "$PLUGIN/references/quick-mode.md" | grep -q 'Step 1 로 가지 않는다' && ok "quick mode checks the approval line" || bad "quick mode does not check PREVIEW.md"
grep -q '상태: 컨펌' "$REF" && grep -q '상태: 결정' "$REF" && ok "approval line in PREVIEW.md" || bad "no approval line"
grep -q '상태: 컨펌' "$PLUGIN/skills/build/SKILL.md" && grep -q '상태: 결정' "$PLUGIN/skills/build/SKILL.md" && ok "build checks the approval line" || bad "build does not check the approval line"
awk '/\*\*시안\*\*/{p=NR} /\*\*RED\*\*/{r=NR} END{exit !(p && r && p < r)}' "$PLUGIN/skills/build/SKILL.md" && ok "build checks the preview before writing tests" || bad "preview gate comes after RED"

echo "P8 the skills the quick path loads state the preview gate themselves (the model may not open quick-mode.md)"
QROW="$(grep '^| `quick` |' "$PLUGIN/skills/cycle/SKILL.md")"
printf '%s' "$QROW" | grep -q '시안' && printf '%s' "$QROW" | grep -q 'design-preview.md' && ok "cycle's quick row names the preview gate" || bad "cycle quick row skips the preview: $QROW"
DONE_SKILL="$PLUGIN/skills/done/SKILL.md"
grep -q '](../../references/design-preview.md)' "$DONE_SKILL" && ok "sos:done links the reference" || bad "sos:done does not link design-preview.md"
grep -q '상태: 컨펌' "$DONE_SKILL" && grep -q '상태: 결정' "$DONE_SKILL" && ok "sos:done checks the approval line" || bad "sos:done does not check the approval line"
awk '/\*\*시안\*\*/{p=NR} /\*\*quick\*\*/{q=NR} END{exit !(p && q && p < q)}' "$DONE_SKILL" && ok "sos:done puts the preview before writing the quick done.sh" || bad "preview not before the quick done.sh rule"

grep -q '^7\. \*\*시안 먼저\*\*' "$PLUGIN/skills/cycle/SKILL.md" && ok "cycle's common rules carry the preview gate" || bad "no preview gate in cycle's common rules"
grep -q '다른 질문에 대한 승인은 시안 컨펌이 아니다' "$PLUGIN/skills/cycle/SKILL.md" && ok "another question's approval is not the preview approval" || bad "approval of another question may skip the preview"

echo "P7 the approval question uses the decision-block shape the hooks read"
for lead in '고를 수 있는 건' '내 추천은' '다른 걸 고르면'; do
  grep -q "$lead" "$REF" && ok "has '$lead'" || bad "missing '$lead'"
done

summary
