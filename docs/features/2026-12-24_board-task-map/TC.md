---
type: test-cases
project: ShipOrSink
date: 2026-12-24
status: approved
approved_by: 사용자 (2026-12-24 대화 승인, 초안 Fable 5.2)
---

# 작업 현황 패널 확장 — 테스트 케이스

`SPEC.md` 의 AC 마다 무엇을 넣어 무엇을 기대하는지 적는다. 테스트 코드는 `sos:build` 가 이 표를 보고 쓴다.

- 종류: N 정상, B 경계, E 오류, R 회귀.
- 테스트 위치의 `H/` 는 `plugins/sos-board/hooks/`, `T/` 는 `tests/` 다. `::` 뒤가 테스트 이름이고 TC 번호로 시작한다. mod 의 테스트는 이 저장소의 관례대로 mod 폴더 안에 두고, `T/test-board-task-map.sh` 가 TC 번호로 그 결과를 AC 별로 판정한다.
- 셸 테스트의 이름은 `T/test-board-task-map.sh` 가 찍는 `ok`/`FAIL` 줄의 글자다.
- 견본 목록 「열쇠말 견본」은 `SPEC.md` AC-04 의 목록(일 3개, 3번에 열쇠말 줄 셋)이다. 「지도 견본」은 AC-29 의 조건(이 대화 4개, 세션 `57bc559d` 열린 일 2개와 끝난 일 3개, 세션 `9a1c02ef` 열린 일 1개와 끝난 일 기록 없음)이다.

## T0 — 확인만 하는 것 (AC-01 ~ AC-03)

| TC ID | AC | 종류 | 입력/조건 | 기대 결과 | 테스트 위치 | 상태 |
|---|---|---|---|---|---|---|
| TC-001-1 | AC-01 | R | 데스크톱. 쉬는 중 → 정할 것 묶음이 있는 답 → 턴 시작, 세 때에 패널을 띄운다 | 쉬는 중: `Client` 0개, `●` 글자 색 `#8b949e`. 묻는 중: `pulse` 조각 2개, props `{ color: '#e8710a', mark: '?' }`. 도는 중: 조각 1개, `{ color: '#3b82f6', mark: '●' }` | `H/first.test.tsx::TC-001-1 the three states differ in color and shape` | todo |
| TC-001-2 | AC-01 | R | 턴이 도는 중에 `mobile`, `vscode` 로 띄운다 | `Client` 조각이 없고 `●` 글자만 있다 | `H/first.test.tsx::TC-001-2 surfaces without a client module draw a still mark` | todo |
| TC-001-3 | AC-01 | R | `Pulse` 를 가짜 화면(`isWindowFocused: false`)으로 부르고 타이머 콜백을 3번 돌린다 | `setState` 가 처음 0 한 번만 불린다 | `H/pulse.test.tsx::TC-001-3 the pulse holds its frame without window focus` | todo |
| TC-001-4 | AC-01 | R | `isMotionReduced: true`, `state: 8`(가장 옅은 프레임)로 부른다 | 색이 `#3b82f6ff`(가장 진함)이고 콜백을 돌려도 프레임이 안 바뀐다 | `H/pulse.test.tsx::TC-001-4 reduced motion draws full strength and holds the frame` | todo |
| TC-002-1 | AC-02 | R | 선택지 둘과 「내 추천은」 이 있는 답이 끝난다 | `정해 줘` 카드, 버튼 `answer:0`(primary)·`answer:1` | `H/first.test.tsx::TC-002-1 a decision block asks with a button per option` | todo |
| TC-002-2 | AC-02 | R | 되짚는 문장과 「이대로 진행할까?」 로 끝나는 답 | `정해 줘` 카드, 버튼 하나 | `H/first.test.tsx::TC-002-2 a plan that asks to go on has one button` | todo |
| TC-002-3 | AC-02 | R | 마지막 줄이 `어느 쪽이 좋아?`, 그 아래 상태 줄과 열린 작업 목록 | `정해 줘` 카드가 있고 `answer:0` 버튼이 없다 | `H/first.test.tsx::TC-002-3 a reply closing on a question asks with no buttons` | todo |
| TC-002-4 | AC-02 | R | 물음표가 열린 작업 줄과 코드 블록 안에만 있는 답 | `정해 줘` 카드가 없다 | `H/first.test.tsx::TC-002-4 a question mark in a task line or a fence asks nothing` | todo |
| TC-002-5 | AC-02 | R | TC-002-1 뒤에 턴을 시작한다 | `정해 줘` 카드가 없다 | `H/first.test.tsx::TC-002-5 nothing is asked while a turn runs` | todo |
| TC-003-1 | AC-03 | R | `plugins/sos-board/hooks`, `plugins/sos-marks/hooks` 의 `.ts`·`.tsx` 줄 수를 센다 | 모두 800 이하, `view.tsx` 는 478 이하 | `T/test-board-task-map.sh::AC-03 every hooks file is within 800 lines and view.tsx did not grow` | todo |

## T1 — 열쇠말 줄 (AC-04 ~ AC-09)

| TC ID | AC | 종류 | 입력/조건 | 기대 결과 | 테스트 위치 | 상태 |
|---|---|---|---|---|---|---|
| TC-004-1 | AC-04 | N | 열쇠말 견본을 `parseTasks` 에 넣는다 | 3번이 `{ when: '지금', text: '메인 모델을 Opus 5.6으로 올릴지 정하기', state: '결정 대기', note: '', ask: '5.6으로 올릴지', pick: '올린다 — 같은 값에 성능이 높아', why: '다른 세션이 새 모델 출시를 알렸어', after: [{ session: '', number: 2 }], same: [{ session: '57bc559d', number: 1 }] }` 와 같다 | `H/keys.test.ts::TC-004-1 keyword lines under an item become its fields` | todo |
| TC-004-2 | AC-04 | N | 같은 입력 | 길이 3. 1번·2번 이름에 `정할 것`·`왜` 글자가 없다 | `H/keys.test.ts::TC-004-2 keyword lines are no tasks and leave the names alone` | todo |
| TC-005-1 | AC-05 | N | 열쇠말을 한 줄에 하나씩, `왜` → `추천` → `정할 것` 순서로 쓴다 | 세 필드가 TC-004-1 과 같은 값 | `H/keys.test.ts::TC-005-1 one keyword a line in any order reads the same` | todo |
| TC-005-2 | AC-05 | B | `정할 것: A안 / B안 가운데 하나 / 추천: A안 · 빠르다` | `ask` = `A안 / B안 가운데 하나`, `pick` = `A안 · 빠르다` | `H/keys.test.ts::TC-005-2 a separator inside a value splits only before a keyword` | todo |
| TC-005-3 | AC-05 | N | `왜:` 줄 둘, `뒤: 1번` 줄과 `뒤: 2번` 줄 | `why` 는 빈칸 하나로 이은 글, `after` 는 2개 | `H/keys.test.ts::TC-005-3 a keyword written twice is joined` | todo |
| TC-005-4 | AC-05 | N | `왜: 첫 줄` 다음에 열쇠말 없는 들여쓴 줄 `둘째 줄` | `why` = `첫 줄 둘째 줄`, 이름은 그대로 | `H/keys.test.ts::TC-005-4 a wrapped line goes on from the keyword before it` | todo |
| TC-005-5 | AC-05 | N | `뒤: 1번, 세션 57bc559d 2번 3번` | `after` = `[{'',1},{'57bc559d',2},{'',3}]` | `H/keys.test.ts::TC-005-5 refs name an item of this list or of another session` | todo |
| TC-005-6 | AC-05 | E | `뒤: 머지 뒤에`, `같은 일: 세션 zz 1번`, `정할 것:` (빈 값) | `after`·`same`·`ask` 키가 없다. 예외가 없다 | `H/keys.test.ts::TC-005-6 a ref that reads as none and an empty value leave no field` | todo |
| TC-005-7 | AC-05 | N | ``추천: **올린다** — `5.6` 으로`` | `pick` = `올린다 — 5.6 으로` | `H/keys.test.ts::TC-005-7 marks in a value are taken off` | todo |
| TC-005-8 | AC-05 | B | 번호 줄 `1. 지금 — 새 결함을 넣을지. 추천: 미루기 (결정 대기)` | `text` = `새 결함을 넣을지. 추천: 미루기`, `pick` 키가 없다 | `H/keys.test.ts::TC-005-8 a keyword on the numbered line is part of the name` | todo |
| TC-006-1 | AC-06 | R | 출력 스타일 첫 예시(한 줄 형식 6개)를 넣는다 | 일마다 `Object.keys` 가 `['when','text','state','note']` 뿐이다 | `H/keys.test.ts::TC-006-1 an item without keyword lines has the four fields alone` | todo |
| TC-006-2 | AC-06 | R | `1. 지금 — 긴 이름` 다음에 다섯 칸 들여쓴 줄 `이어지는 이름 (사용자)` | `text` = `긴 이름 이어지는 이름`, `state` = `사용자` | `H/keys.test.ts::TC-006-2 a line with no keyword goes on from the name as before` | todo |
| TC-006-3 | AC-06 | R | `열린 작업: 없음` / 제목만 있고 번호 줄이 없는 목록 | `[]` / `null` | `H/keys.test.ts::TC-006-3 none and no numbered item read as before` | todo |
| TC-006-4 | AC-06 | R | 세션 표식 없는 옛 한 덩어리 절, 열쇠말 없는 세션 절 | `[{ label: '', tasks: [{ when: '', text: '예전 모양', state: '결정 대기', note: '' }] }]` 와 `toEqual`. 세션 절의 `label`·`tasks` 는 지금 테스트와 같은 값 | `H/handoff.test.tsx::TC-006-4 older saved blocks read to the same values` | todo |
| TC-006-5 | AC-06 | R | 저장소에 `board-2` 모양의 옛 패널 상태(새 필드 없는 일 2개)를 넣고 세션을 연다 | 첫 화면에 두 일의 이름이 보인다 | `H/reply.test.tsx::TC-006-5 a board stored before keyword lines is drawn` | todo |
| TC-007-1 | AC-07 | N | 데스크톱에서 열쇠말 견본이 든 답을 그린다 | `▸ 열린 작업 3개 · 패널에서 보기` | `H/reply.test.tsx::TC-007-1 the folded line counts tasks on the desktop` | todo |
| TC-007-2 | AC-07 | N | 패널을 띄울 수 없는 터미널에서 같은 답 | `▸ 열린 작업 3개 접힘 · /fold 로 보기` | `H/reply.test.tsx::TC-007-2 the folded line counts tasks where no pane is placed` | todo |
| TC-007-3 | AC-07 | N | 같은 조건에서 `/fold` 로 펼친다 | `정할 것: 5.6으로 올릴지 / 추천: 올린다 — 같은 값에 성능이 높아` 줄이 쓴 그대로 보인다 | `H/reply.test.tsx::TC-007-3 the unfolded list shows keyword lines as written` | todo |
| TC-008-1 | AC-08 | N | 출력 스타일의 「맥락 줄과 열린 작업」 절을 읽는다 | 다섯 열쇠말, `꼭 쓴다`, `있을 때만`, `번호 줄에 쓰지 않는다` 가 그 절 안에 있다 | `T/test-output-style.sh::O8 keyword lines: the five keywords and their rules are in the open tasks section` | todo |
| TC-008-2 | AC-08 | N | 테스트 상수 `STYLE_EXAMPLE`(출력 스타일의 열쇠말 예시 블록)을 `parseTasks` 에 넣는다 | 일 1개, `ask`·`pick`·`why`·`after`·`same` 이 TC-004-1 과 같다 | `H/keys.test.ts::TC-008-2 the output style's example reads to the fields it teaches` | todo |
| TC-008-3 | AC-08 | N | 출력 스타일에서 `정할 것:` 이 든 코드 블록을 꺼낸다 | 블록의 줄마다 `H/keys.test.ts` 안에 같은 줄이 있다 | `T/test-board-task-map.sh::AC-08 the style's example block is the one the mod test reads` | todo |
| TC-008-4 | AC-08 | R | `bash tests/test-output-style.sh` | 종료 코드 0 (O1~O8) | `T/test-board-task-map.sh::AC-08 the output style checks pass` | todo |
| TC-009-1 | AC-09 | R | 본문은 보고뿐이고 열린 작업에 `정할 것: … / 추천: …` 줄이 있는 답으로 `decision-shape.sh` 를 돌린다 | 출력 없음, 종료 코드 0 | `T/test-board-task-map.sh::AC-09 keyword lines alone raise no shape notice` | todo |
| TC-009-2 | AC-09 | R | 본문에 `어느 쪽으로 할지 정해 줘.` 가 있고 묶음이 없으며, 열린 작업에 줄 첫머리 `추천:` 열쇠말 줄이 둘 있는 답 | 알림에 `선택지 목록` 이 있다 | `T/test-board-task-map.sh::AC-09 a missing block is still reported beside keyword lines` | todo |
| TC-009-3 | AC-09 | R | 본문에 표식이 없고, `결정 대기` 번호 줄 아래 들여쓴 `추천: 올린다` 줄만 있는 답 다음에 `응` 을 넣어 `restate-gate.sh` 를 돌린다 | 상태 `locked` | `T/test-board-task-map.sh::AC-09 a marker only in a keyword line does not unlock` | retired → TC-035-1 |
| TC-035-1 | AC-35 | N | 본문에 표식이 없고, `결정 대기` 번호 줄 아래 들여쓴 `추천: 올린다` 줄이 있는 답 다음에 `응` 을 넣어 `restate-gate.sh` 를 돌린다 | 상태 `unlocked` | `T/test-board-task-map.sh::AC-35 a marker in a keyword line under a waiting line unlocks` | todo |
| TC-035-2 | AC-35 | E | 본문에 표식이 없고, `(진행 중)` 번호 줄 아래 들여쓴 `추천: 올린다` 줄만 있는 답 다음에 `응` | 상태 `locked` | `T/test-board-task-map.sh::AC-35 a keyword line under a non-waiting line does not unlock` | todo |
| TC-035-3 | AC-35 | B | 본문(열린 작업 목록 밖) 21줄째 이후 가운데에 두 칸 들여쓴 `추천: 올린다` 가 있고 다른 표식이 없는 답 다음에 `응` | 상태 `locked` | `T/test-board-task-map.sh::AC-35 an indented marker outside the list does not unlock` | todo |
| TC-035-4 | AC-35 | N | 잠긴 턴의 알림 문장 | `그 아래 열쇠말 줄` 이 들어 있다 | `T/test-board-task-map.sh::AC-35 the locked notice names keyword lines` | todo |
| TC-009-4 | AC-09 | R | `4. 넣을지. 추천: 미루기 (결정 대기)` 처럼 번호 줄에 `추천:` 이 있는 답 다음에 `응` | 상태 `unlocked` | `T/test-board-task-map.sh::AC-09 a marker on the waiting line unlocks as before` | todo |

## T2 — HANDOFF 읽기 (AC-10 ~ AC-12)

| TC ID | AC | 종류 | 입력/조건 | 기대 결과 | 테스트 위치 | 상태 |
|---|---|---|---|---|---|---|
| TC-010-1 | AC-10 | N | 세션 절 둘(`aaaa1111-1111-2222-3333-444455556666`, `bbbb2222-…`) | `id` 가 전체 id 둘, `label` 은 `세션 aaaa1111 · 12-22 14:54 저장`·`세션 bbbb2222 · 12-20 00:38 저장` | `H/handoff.test.tsx::TC-010-1 each session section keeps its whole id` | todo |
| TC-010-2 | AC-10 | B | 세션 표식 없는 옛 한 덩어리 절 | `'id' in saved[0]` 이 `false` | `H/handoff.test.tsx::TC-010-2 the older single-list block has no id` | todo |
| TC-011-1 | AC-11 | N | 절에 `끝난 일 (이 세션) 3` 과 이름 줄 하나 | `done` = `{ count: 3, names: ['리눅스에서 pull 뒤 import 하기'] }` | `H/handoff.test.tsx::TC-011-1 the done block reads to a count and names` | todo |
| TC-011-2 | AC-11 | B | `끝난 일 (이 세션)` (수 없음)과 이름 줄 둘 | `count` 2 | `H/handoff.test.tsx::TC-011-2 without a number the names are counted` | todo |
| TC-011-3 | AC-11 | B | `끝난 일 (이 세션) 1` 과 이름 줄 둘 | `count` 2 | `H/handoff.test.tsx::TC-011-3 more names than the number counts the names` | todo |
| TC-011-4 | AC-11 | B | `끝난 일 (이 세션) 0` 인 절 / 블록이 없는 절 | `{ count: 0, names: [] }` / `'done' in saved` 가 `false` | `H/handoff.test.tsx::TC-011-4 a record of none is not a missing record` | todo |
| TC-011-5 | AC-11 | N | 열린 일 2개 바로 아래 빈 줄 없이 끝난 일 블록 / 블록이 열린 일 목록 위에 있는 절 | 둘 다 열린 일 2개, 끝난 일 이름이 `tasks` 에 없다 | `H/handoff.test.tsx::TC-011-5 the done block's lines are never open tasks` | todo |
| TC-011-6 | AC-11 | N | `열린 작업: 없음` 과 끝난 일 블록만 있는 절 | 절이 남는다. `tasks` 는 `[]`, `done.count` 3 | `H/handoff.test.tsx::TC-011-6 a section with done tasks alone is kept` | todo |
| TC-011-7 | AC-11 | R | `열린 작업: 없음` 뿐인 절 | `[]` | `H/handoff.test.tsx::TC-011-7 a section with nothing is left out as before` | todo |
| TC-011-8 | AC-11 | E | `끝난 일 (이 세션) 많음` 과 그 아래 `-` 줄 | `done` 키가 없다. 예외가 없다 | `H/handoff.test.tsx::TC-011-8 a heading with no number after it is no done block` | todo |
| TC-012-1 | AC-12 | N | `plugins/sos-board/HANDOFF-FORMAT.md` 를 읽는다 | 파일이 있고 `<!-- open-tasks:start -->`, `open-tasks:session id=`, `끝난 일 (이 세션) 3`, `읽기만` 글자가 있다 | `T/test-board-task-map.sh::AC-12 the format note names the markers, the done block and who writes it` | todo |
| TC-012-2 | AC-12 | N | 테스트 상수 `FORMAT_EXAMPLE`(문서의 예시 블록)을 `parseSaved` 에 넣는다 | 세션 2. 열린 일 2와 1. 첫 세션 `done.count` 3, 둘째는 `done` 없음 | `H/handoff.test.tsx::TC-012-2 the format note's example reads to the values it states` | todo |
| TC-012-3 | AC-12 | N | 문서에서 `open-tasks:start` 가 든 코드 블록을 꺼낸다 | 블록의 줄마다 `H/handoff.test.tsx` 안에 같은 줄이 있다 | `T/test-board-task-map.sh::AC-12 the note's example block is the one the mod test reads` | todo |

## T3 — 첫 화면과 작업 지도 화면 (AC-13 ~ AC-17)

| TC ID | AC | 종류 | 입력/조건 | 기대 결과 | 테스트 위치 | 상태 |
|---|---|---|---|---|---|---|
| TC-013-1 | AC-13 | N | `결정 대기` 1개, `사용자` 1개, `예정` 1개인 답 | 글에 `이 대화에서 내가 할 일  2` 가 있다 | `H/first.test.tsx::TC-013-1 what is mine is titled 이 대화에서 내가 할 일 with its count` | todo |
| TC-013-2 | AC-13 | B | `사용자` 일 3개 / 4개 | 3개: `더 보기` 없음. 4개: 넷째가 안 보이고 `1개 더 보기`, 누르면 보인다 | `H/first.test.tsx::TC-013-2 three of mine show and a fourth waits behind a press` | todo |
| TC-013-3 | AC-13 | B | `예정` 일만 있는 답 | `이 대화에서 내가 할 일` 글이 없다 | `H/first.test.tsx::TC-013-3 with nothing of mine there is no such group` | todo |
| TC-013-4 | AC-13 | N | TC-013-1 과 같은 답, `person_words: '팀장'` 과 `(팀장)` 일 하나 | `내 차례` 글이 없다. 개수는 3 | `H/first.test.tsx::TC-013-4 the old title is gone and person_words count as mine` | todo |
| TC-014-1 | AC-14 | N | `HANDOFF.md` 에 세션 둘, 이 대화의 답 하나 | 첫 화면 글에 `저장된 열린 작업`, `sos mod 작업 이어 가기`, `세션 aaaa1111` 이 없다 | `H/first.test.tsx::TC-014-1 the first screen holds this conversation's tasks alone` | todo |
| TC-014-2 | AC-14 | N | 같은 `HANDOFF.md`, 답이 오기 전 | `직전 대화가 남긴 일  2`, `세션 aaaa1111` 과 그 일 둘, `작업 답이 오면` 이 있다. 둘째 세션의 일과 `저장된 열린 작업` 은 없다 | `H/first.test.tsx::TC-014-2 before the first reply the first screen shows what the last conversation left` | todo |
| TC-014-3 | AC-14 | B | 같은 `HANDOFF.md`, 맥락 줄도 목록도 없는 짧은 답 | `직전 대화가 남긴 일` 이 없다 | `H/first.test.tsx::TC-014-3 a reply with no list ends it too` | todo |
| TC-014-4 | AC-14 | B | `HANDOFF.md` 없음 / 이 대화의 절(`s1`)만 있음, 답이 오기 전 | `직전 대화가 남긴 일` 이 없고 `작업 답이 오면` 이 있다 | `H/first.test.tsx::TC-014-4 with no past section the screen is as before` | todo |
| TC-014-5 | AC-14 | B | 답이 있는 대화를 `/clear`. 저장된 절에 넘겨받은 일과 다른 일 하나 | 넘겨받은 일은 한 번만, 묶음에는 다른 일 하나만. 모두 겹치면 묶음이 없다 | `H/first.test.tsx::TC-014-5 a task the clear carried over is drawn once` | todo |
| TC-014-6 | AC-14 | R | 시작할 때 옛 절만 있고 1초 뒤 새 절이 저장된다 | 2초가 지나면 새 절의 일이 나온다 | `H/first.test.tsx::TC-014-6 a list saved after the start still comes up` | todo |
| TC-014-7 | AC-14 | B | 답 없이 60초 / 첫 답 뒤 60초 | 다시 읽기가 15번에서 멈춘다 / 첫 답 뒤에는 읽지 않는다 | `H/first.test.tsx::TC-014-7 the reading again stops` | todo |
| TC-014-8 | AC-14 | N | 시작한 뒤 절이 저장되고 시간이 가기 전에 `/fold` | 저장된 일이 나온다. 누르면 상세 화면에 `HANDOFF 에 저장됨` | `H/first.test.tsx::TC-014-8 /fold reads the list again and a task opens as saved` | todo |
| TC-014-9 | AC-14 | R | `answered` 가 없는 옛 보드가 저장소에 있는 대화를 다시 열고, 글이 나오기 전에 턴을 멈춘다 | `직전 대화가 남긴 일` 이 없다 | `H/first.test.tsx::TC-014-9 a board kept before this field counts as answered` | todo |
| TC-014-10 | AC-14 | E | 옛 목록을 읽는 데 3초가 걸리고, 그사이 새 목록을 읽는다 | 늦게 끝난 읽기가 새 목록을 덮지 않는다 | `H/first.test.tsx::TC-014-10 a slow read never puts an older list back` | todo |
| TC-015-1 | AC-15 | N | 되짚기 꺼짐 설정, 정할 것 묶음이 있는 답, `사용자`·`예정` 일, 완료된 단계 하나, `HANDOFF.md` 세션 하나 | 글의 자리 순서: `컨텍스트` < `되짚기 꺼짐` < `정해 줘` < `이 대화에서 내가 할 일` < `지금` < `예정` < `완료` < `결정 모아 보기` < `설정` < `작업 지도 · 지난 대화 1개` | `H/first.test.tsx::TC-015-1 the first screen runs from what waits for an answer down to the map link` | todo |
| TC-015-2 | AC-15 | B | 답이 오기 전의 빈 패널 | `작업 답이 오면 여기에 지금 하는 일을 보여 줄게` 가 `결정 모아 보기` 보다 앞에 있다 | `H/first.test.tsx::TC-015-2 the empty note stands where 지금 would` | todo |
| TC-015-3 | AC-15 | N | `사용자` 일이 있는 답 뒤 `/clear`, 저장된 절에 다른 일 | `이 대화에서 내가 할 일` < `직전 대화가 남긴 일` < `지금` | `H/first.test.tsx::TC-015-3 what the last conversation left stands above 지금` | todo |
| TC-016-1 | AC-16 | N | `HANDOFF.md` 에 세션 둘 | 화면의 마지막 `Button` 의 key 가 `open:map`, 글이 `작업 지도 · 지난 대화 2개`, 줄에 `›` | `H/first.test.tsx::TC-016-1 the last row links to the map with the count of past conversations` | todo |
| TC-016-2 | AC-16 | B | `HANDOFF.md` 없음 / 읽기 오류 | `작업 지도 · 지난 대화 0개` | `H/first.test.tsx::TC-016-2 without a handoff file the link counts none` | todo |
| TC-016-3 | AC-16 | B | 세션 둘 가운데 하나의 id 가 이 대화의 id(`s1`) / 옛 한 덩어리 절 하나 | `지난 대화 1개` / `지난 대화 1개` | `H/first.test.tsx::TC-016-3 this conversation's own section is not a past one, an older block is one` | todo |
| TC-016-4 | AC-16 | N | `open:map` 을 누르고, `back` 을 누른다 | 누른 뒤 `작업 지도` 제목과 `‹ 목록` 이 있다. 돌아오면 `결정 모아 보기` 가 있다 | `H/first.test.tsx::TC-016-4 a press opens the map and one more leads back` | todo |
| TC-016-5 | AC-16 | N | 답이 오기 전의 빈 패널 | `open:map` 버튼이 있다 | `H/first.test.tsx::TC-016-5 the link is there before any reply` | todo |
| TC-017-1 | AC-17 | N | 세션 둘(둘째가 첫째의 일 하나를 되풀이), 이 대화가 그중 하나를 이미 적음. 작업 지도 화면을 연다 | `저장된 열린 작업  2`, 표시 글자 둘, 겹친 일은 한 번만 | `H/first.test.tsx::TC-017-1 the map screen lists the saved open tasks once each under their session` | todo |
| TC-017-2 | AC-17 | N | 지도 화면에서 `group:saved` 를 누르고, 패널을 다시 띄워 지도 화면을 연다 | 접힌 뒤 일 이름이 없다. 다시 띄워도 접혀 있다. 한 번 더 누르면 보인다 | `H/first.test.tsx::TC-017-2 the saved list folds and stays folded` | todo |
| TC-017-3 | AC-17 | N | 지도 화면에서 `saved:0:sos mod 작업 이어 가기` 를 누른다 | 상세 화면에 `HANDOFF 에 저장됨` 이 있고 `목록에서 빠짐` 이 없다 | `H/first.test.tsx::TC-017-3 a saved task opens on its own screen as saved` | todo |
| TC-017-4 | AC-17 | B | `HANDOFF.md` 없음. 지도 화면을 연다 | `지난 대화가 저장한 일이 없어` 가 있고 `저장된 열린 작업` 이 없다 | `H/first.test.tsx::TC-017-4 with nothing saved the map says so` | todo |
| TC-017-5 | AC-17 | R | 세션 하나로 시작 → `HANDOFF.md` 를 세션 둘로 바꾸고 `/clear` → 새 턴 시작 → 지도 화면 | 새로 저장된 일이 목록에 있다 | `H/first.test.tsx::TC-017-5 the saved list is read again as a turn starts` | todo |

## T4 — 설명 (AC-18, AC-19)

| TC ID | AC | 종류 | 입력/조건 | 기대 결과 | 테스트 위치 | 상태 |
|---|---|---|---|---|---|---|
| TC-018-1 | AC-18 | N | 데스크톱, 정할 것을 묻는 답과 `사용자` 일, 세션 하나 | key 가 `tip:ask`·`tip:mine`·`tip:now`·`tip:map` 인 `Box` 안에 AC-18 표의 네 문장이 글자 그대로 있다 | `H/explain.test.tsx::TC-018-1 the desktop holds the four sentences under their titles` | todo |
| TC-018-2 | AC-18 | N | 같은 화면 | 문장을 품은 상자의 props 가 `display: 'none'`, `hover.display: 'flex'`, `position: 'absolute'` | `H/explain.test.tsx::TC-018-2 a sentence is hidden until the pointer is on its title and moves no row` | todo |
| TC-018-3 | AC-18 | N | 같은 화면 | key 가 `info:` 로 시작하는 `Button` 이 없다 | `H/explain.test.tsx::TC-018-3 the desktop has no ⓘ button` | todo |
| TC-018-4 | AC-18 | N | 데스크톱에서 작업 지도 화면을 연다 | 제목 `작업 지도` 를 감싼 `tip:map` 상자에 넷째 문장이 있다 | `H/explain.test.tsx::TC-018-4 the map screen's title carries the map's sentence` | todo |
| TC-019-1 | AC-19 | N | 터미널, TC-018-1 과 같은 상태 | `info:ask`·`info:mine`·`info:now`·`info:map` 버튼이 있고 글자는 `ⓘ`. 네 문장은 보이지 않는다 | `H/explain.test.tsx::TC-019-1 other surfaces have an ⓘ beside each title, folded at first` | todo |
| TC-019-2 | AC-19 | N | `info:mine` 을 누르고, 다시 누른다 | 누르면 둘째 문장이 `이 대화에서 내가 할 일` 과 첫 일 이름 사이에 있다. 다시 누르면 없다 | `H/explain.test.tsx::TC-019-2 a press unfolds the sentence under its title and one more folds it` | todo |
| TC-019-3 | AC-19 | N | 터미널에서 네 `ⓘ` 를 모두 눌러 읽은 문장과, 데스크톱의 숨은 상자에서 읽은 문장 | 네 문장이 서로 같다 | `H/explain.test.tsx::TC-019-3 the sentences are the same on every surface` | todo |
| TC-019-4 | AC-19 | N | `info:mine` 을 누른다 | 묶음의 일 이름이 그대로 보이고(접히지 않음) `결정 모아 보기` 가 있다(화면 그대로) | `H/explain.test.tsx::TC-019-4 the ⓘ folds no group and opens no screen` | todo |
| TC-019-5 | AC-19 | N | `info:now` 로 펼친 뒤 `open:decisions` → `back` | 셋째 문장이 없다 | `H/explain.test.tsx::TC-019-5 leaving the screen folds the sentence` | todo |
| TC-019-6 | AC-19 | N | `mobile`, `vscode` 로 띄운다 | 둘 다 `info:mine` 버튼이 있고 `tip:mine` 상자가 없다 | `H/explain.test.tsx::TC-019-6 mobile and the editor take the ⓘ` | todo |

## T5 — 상세 화면 (AC-20 ~ AC-24)

| TC ID | AC | 종류 | 입력/조건 | 기대 결과 | 테스트 위치 | 상태 |
|---|---|---|---|---|---|---|
| TC-020-1 | AC-20 | N | 열쇠말 견본의 3번 일을 연다 | 글의 자리 순서: 이름 < `정할 것` < `5.6으로 올릴지` < `내 추천` < `올린다 — 같은 값에 성능이 높아` < `왜` < `다른 세션이 새 모델 출시를 알렸어` < `결정` | `H/detail.test.tsx::TC-020-1 the task screen shows 정할 것, 내 추천 and 왜 in that order` | todo |
| TC-020-2 | AC-20 | B | `추천` 만 있는 일 / 열쇠말 줄이 없는 일 | 앞: `내 추천` 은 있고 `정할 것`·`왜` 제목은 없다. 뒤: 셋 다 없다 | `H/detail.test.tsx::TC-020-2 a field that was not written draws no heading` | todo |
| TC-020-3 | AC-20 | N | `왜: 계획은 docs/plans/login-fix.md 에 있어` 인 일을 열고 `part:docs` 를 누른다 | `관련 문서` 에 `docs/plans/login-fix.md` 가 있다 | `H/detail.test.tsx::TC-020-3 a document named in 왜 is listed with the task's documents` | todo |
| TC-021-1 | AC-21 | N | `사용자` 일 `맥에서 pull 하고 설정 다시 읽기` 를 열고 `act:go` 를 누른다 | 보낸 글이 `「맥에서 pull 하고 설정 다시 읽기」 지금 진행해` | `H/detail.test.tsx::TC-021-1 진행 on an open task asks to go on with it now` | todo |
| TC-021-2 | AC-21 | N | `결정 대기` 일을 열고 `act:go` 를 누른다 | `「메인 모델을 Opus 5.6으로 올릴지 정하기」 정할 것을 지금 물어봐` | `H/detail.test.tsx::TC-021-2 진행 on a waiting decision asks for the question now` | todo |
| TC-021-3 | AC-21 | N | 같은 일에서 `act:done` 을 누른다 | `「메인 모델을 Opus 5.6으로 올릴지 정하기」 완료로 처리해` | `H/detail.test.tsx::TC-021-3 완료 asks to close the task` | todo |
| TC-021-4 | AC-21 | N | TC-021-1 | `prompt.submit` 이 1번 불리고 `origin` 이 `{ kind: 'plugin', asUser: true }` 를 품는다. 버튼 글자는 `진행`·`완료` | `H/detail.test.tsx::TC-021-4 the words go once, as the person` | todo |
| TC-021-5 | AC-21 | B | 목록에서 빠진 일의 화면 / 열린 작업에 없는 「지금 하는 일」의 화면 | 둘 다 `act:go`·`act:done` 버튼이 없다 | `H/detail.test.tsx::TC-021-5 a task that is in no list has no buttons` | todo |
| TC-021-6 | AC-21 | B | 이름이 `「초안」 고치기` 인 일에서 `act:go` | `「「초안」 고치기」 지금 진행해` | `H/detail.test.tsx::TC-021-6 the name goes as written inside the quotes` | todo |
| TC-022-1 | AC-22 | N | 턴을 시작한 뒤 열린 일의 화면을 띄운다 | `act:go`·`act:done` 이 없고 `답하는 중이야. 끝나면 버튼을 누를 수 있어` 가 있다. 보낸 글 0건 | `H/detail.test.tsx::TC-022-1 while a turn runs the buttons give way to a note` | todo |
| TC-022-2 | AC-22 | N | TC-022-1 뒤에 턴이 끝난다 | 두 버튼이 다시 있고 그 글이 없다 | `H/detail.test.tsx::TC-022-2 the buttons are back when the turn ends` | todo |
| TC-022-3 | AC-22 | B | `act:go` 를 누르고, 턴 시작 이벤트 없이 곧바로 `act:go`(없으면 `act:done`)를 다시 누른다 | 보낸 글 1건. 둘째 누름 때 버튼이 없다 | `H/detail.test.tsx::TC-022-3 a second press right after the first sends nothing` | todo |
| TC-023-1 | AC-23 | N | 엔진이 `{ drop: 'no' }` 로 거절하게 하고 `act:go` | 토스트 `보내지 못했어: no`, 두 버튼이 남아 있다 | `H/detail.test.tsx::TC-023-1 a refused prompt is told and the buttons stay` | todo |
| TC-023-2 | AC-23 | E | `prompt.submit` 이 던지게 하고 `act:done` | 토스트가 `보내지 못했어:` 로 시작하고 두 버튼이 남아 있다. 패널이 그대로 그려진다 | `H/detail.test.tsx::TC-023-2 a thrown submit is told the same way` | todo |
| TC-024-1 | AC-24 | N | `HANDOFF.md` 세션 절의 일에 열쇠말 줄. 지도 화면 목록에서 그 일을 연다 | `정할 것`·`내 추천`·`왜` 칸과 값이 있다 | `H/detail.test.tsx::TC-024-1 a past conversation's task shows the same fields` | todo |
| TC-024-2 | AC-24 | N | 지난 대화의 `진행 중` 일에서 `act:go`, `결정 대기` 일에서 `act:go`·`act:done` | `「…」 지금 진행해`, `「…」 정할 것을 지금 물어봐`, `「…」 완료로 처리해` 가 이 대화의 `prompt.submit` 으로 간다 | `H/detail.test.tsx::TC-024-2 its buttons send the same words to this conversation` | todo |
| TC-024-3 | AC-24 | N | TC-024-1 의 화면 | 상태 줄에 `HANDOFF 에 저장됨` | `H/detail.test.tsx::TC-024-3 it is marked as saved in the handoff file` | todo |

## T6 — 작업 지도 그림 (AC-25 ~ AC-30)

| TC ID | AC | 종류 | 입력/조건 | 기대 결과 | 테스트 위치 | 상태 |
|---|---|---|---|---|---|---|
| TC-025-1 | AC-25 | N | 지도 견본을 `mapOf` 에 넣는다 | 묶음 3개, 순서는 이 대화 → `57bc559d` → `9a1c02ef`. 첫 제목 `이 대화 · 열린 일 4개` | `H/graph.test.ts::TC-025-1 the map has this conversation first, then the past ones as saved` | todo |
| TC-025-2 | AC-25 | N | 열린 일 2, 끝난 일 3 인 절 | `세션 57bc559d · 12-23 18:20 저장 · 5개 중 3개 완료` | `H/graph.test.ts::TC-025-2 a section with a done record says how many of all are done` | todo |
| TC-025-3 | AC-25 | B | 열린 일 2, `끝난 일 (이 세션) 0` | `… · 2개 중 0개 완료` | `H/graph.test.ts::TC-025-3 a record of none done says 0 of the open ones` | todo |
| TC-025-4 | AC-25 | B | 열린 일 1, 끝난 일 블록 없음 | `세션 9a1c02ef · 12-20 00:21 저장 · 열린 일 1개 · 끝난 일 기록 없음`. `완료` 글자가 없다 | `H/graph.test.ts::TC-025-4 a section without a record says so, not 0 done` | todo |
| TC-025-5 | AC-25 | B | 옛 한 덩어리 절(표시 글자 없음) | 제목이 `지난 대화 · 열린 일 1개 · 끝난 일 기록 없음` | `H/graph.test.ts::TC-025-5 the older block is titled 지난 대화` | todo |
| TC-025-6 | AC-25 | N | 이 대화와 지난 대화에 이름이 같은 일 | 두 묶음에 모두 마디가 있다. 마디 번호는 목록 순서 1, 2, 3 | `H/graph.test.ts::TC-025-6 a group holds every open task of its list, numbered in order` | todo |
| TC-026-1 | AC-26 | N | 3번에 `뒤: 2번` | 연결 `{ from: 'now:1', to: 'now:2', kind: 'after', isGuess: false }` 하나 | `H/graph.test.ts::TC-026-1 뒤 with a number links from that item of the same list` | todo |
| TC-026-2 | AC-26 | N | 이 대화 1번에 `뒤: 세션 57bc559d 2번` | `from` 이 그 세션의 둘째 마디, `to` 가 `now:0` | `H/graph.test.ts::TC-026-2 뒤 with a session links from that session's item` | todo |
| TC-026-3 | AC-26 | N | 3번에 `같은 일: 세션 57bc559d 1번` | `{ from: 'now:2', to: '<세션 id>:0', kind: 'same', isGuess: false }` | `H/graph.test.ts::TC-026-3 같은 일 links the task with the other session's item` | todo |
| TC-026-4 | AC-26 | E | `뒤: 세션 ffff0000 1번`(없는 세션), `뒤: 9번`(목록 밖), 1번에 `뒤: 1번`(자기 자신) | 연결 0개, 예외 없음 | `H/graph.test.ts::TC-026-4 a mark that points nowhere draws nothing` | todo |
| TC-026-5 | AC-26 | B | id 가 `57bc559d-a…` 와 `57bc559d-b…` 인 절 둘, `같은 일: 세션 57bc559d 1번` | 위에 있는 절의 마디를 가리킨다 | `H/graph.test.ts::TC-026-5 an id's first letters that fit two sections take the newer` | todo |
| TC-026-6 | AC-26 | B | 1번 `뒤: 2번`, 2번 `뒤: 1번` | 두 일 사이 연결이 1개 | `H/graph.test.ts::TC-026-6 two tasks that wait for each other share one line` | todo |
| TC-027-1 | AC-27 | N | `로그인 오류 고치는 PR 올리기 (진행 중)` 과 `PR 머지 뒤 — 오류율 다시 재기 (예정)` | `{ from: 첫째, to: 둘째, kind: 'after', isGuess: true, hint: 'PR 머지 뒤' }` | `H/graph.test.ts::TC-027-1 a condition names the task it waits for by its Latin words and numbers` | todo |
| TC-027-2 | AC-27 | N | `설계 문서 승인 받기` 와 `설계 승인 뒤 — 구현 시작하기` | 첫째에서 둘째로 짐작 연결 | `H/graph.test.ts::TC-027-2 a condition of Hangul words alone needs every word` | todo |
| TC-027-3 | AC-27 | B | 조건 `PR 머지 뒤` 인 일의 위에 `PR` 을 가진 일 둘 / 위에는 없고 아래에 하나 | 앞: 바로 위쪽 것. 뒤: 아래 것 | `H/graph.test.ts::TC-027-3 of several the nearest above is taken, then the nearest below` | todo |
| TC-027-4 | AC-27 | N | 이 대화 1번 `note` 와 세션 `57bc559d` 2번 `note` 에 `docs/plans/login-fix.md` | `{ kind: 'doc', isGuess: true, hint: 'docs/plans/login-fix.md' }` 하나 | `H/graph.test.ts::TC-027-4 two tasks that name one document are linked across groups` | todo |
| TC-027-5 | AC-27 | B | 같은 경로를 가진 일 셋(지도 순서 A, B, C) | 연결은 A–B, B–C 둘. A–C 는 없다 | `H/graph.test.ts::TC-027-5 three tasks on one document link as neighbours` | todo |
| TC-027-6 | AC-27 | N | 한 세션에 서로 관계없는 `지금` 일 셋 | 연결 0개 | `H/graph.test.ts::TC-027-6 the same session alone draws no line` | todo |
| TC-027-7 | AC-27 | N | 조건 `PR 머지 뒤` 인 일에 `뒤: 2번` 이 적혀 있다 / `뒤` 로 이어진 두 일이 같은 문서 경로도 가진다 | 앞: 짐작 연결 없음, 적힌 연결 하나. 뒤: 두 일 사이 연결 1개(적힌 것) | `H/graph.test.ts::TC-027-7 nothing is guessed where a line is written` | todo |
| TC-027-8 | AC-27 | B | `when` 이 `지금`, `12-26`, `2027-01-05`, `12-20 이후`, `날짜 없음`, 빈 글자인 일들과 이름에 `12`·`26` 을 가진 일 | 짐작 연결 0개 | `H/graph.test.ts::TC-027-8 a date, 지금 and 날짜 없음 are no condition` | todo |
| TC-028-1 | AC-28 | N | 지도 견본을 `mapSvg` 에 넣는다 | `<rect` 수가 열린 일 수(7)와 같고 끝난 일은 카드가 없다. 카드 테두리에 `#3b82f6`·`#e8710a`·`#8b949e` 가 있고, `○` 일의 동그라미는 `fill="none" stroke="#8b949e"`. 글자 `?`·`!`·`▸` 가 있다 | `H/graph.test.ts::TC-028-1 every open task is a card in its state's color with a mark of its own` | todo |
| TC-028-2 | AC-28 | N | 같은 SVG | `<path` 4개. `stroke-dasharray` 가 2개(짐작 둘). `marker-end` 는 `뒤` 연결 둘에만 | `H/graph.test.ts::TC-028-2 written lines are solid, guessed ones dashed, 뒤 has an arrowhead` | todo |
| TC-028-3 | AC-28 | N | 같은 SVG | 세 요약 줄의 글자가 `<text` 안에 있고, 카드 꼬리표 `이 대화 · 3`·`57bc559d · 1` 이 있다 | `H/graph.test.ts::TC-028-3 the summary lines and the card tags are written in the drawing` | todo |
| TC-028-4 | AC-28 | B | 이름이 12자인 일 / 13자인 일 | 12자: 그대로. 13자: 앞 12자와 `…` | `H/graph.test.ts::TC-028-4 a name is cut after 12 letters` | todo |
| TC-028-5 | AC-28 | E | 이름이 `a<b & "c">` 인 일 | SVG 에 `a&lt;b &amp; &quot;c&quot;&gt;` 가 있고 `a<b` 가 없다 | `H/graph.test.ts::TC-028-5 marks that would break the drawing are escaped` | todo |
| TC-028-6 | AC-28 | B | 지난 대화 6개, 절마다 일 8개와 끝난 일 3개 | SVG 길이가 131072 이하 | `H/graph.test.ts::TC-028-6 the fullest map fits the drawing's size limit` | todo |
| TC-028-8 | AC-28 | N | 지도 견본을 `layout` 에 넣는다 | 0층 `이 대화:1`·`이 대화:2`, 1층 `이 대화:3`·`이 대화:4`. `57bc559d:2` 는 0층(같은 문서 상대 1번), `57bc559d:1` 은 1층(같은 일 상대 3번). `9a1c02ef:1` 은 `lone` | `H/graph.test.ts::TC-028-8 only 뒤 sets the layer, a same-task or same-doc card sits on its partner's layer` | todo |
| TC-028-9 | AC-28 | N | 같은 배치 | 1층 첫 줄은 `이 대화:4`(x=16) 다음 `이 대화:3`(x=188) — 위층 상대 자리 순서. 셋째 카드 `57bc559d:1` 은 다음 줄 가운데 x=102 | `H/graph.test.ts::TC-028-9 a layer is ordered under its partners, two cards a row, a lone card centred` | todo |
| TC-028-10 | AC-28 | E | 1번 `뒤: 2번`, 2번 `뒤: 1번` 만 있는 목록 | 끝난다(멈추지 않는다). 두 카드가 모두 놓이고 층이 0 과 1 이다 | `H/graph.test.ts::TC-028-10 a ring of 뒤 still lays out` | todo |
| TC-028-11 | AC-28 | N | 같은 SVG | 모든 `<path` 가 첫 `<rect` 보다 앞에 있다. `연결 없는 일` 글자가 있다 | `H/graph.test.ts::TC-028-11 lines go under the cards and unlinked tasks get their own place` | todo |
| TC-028-7 | AC-28 | N | 데스크톱에서 지도 견본으로 지도 화면을 연다 | `Svg` 요소 하나. `alt` 가 `treeText` 를 줄바꿈으로 이은 글과 같다. 범례 글 `? 결정 대기  ! 내가 할 일  ▸ 진행 중  ○ 기다림  ✓ 끝남 · ── 적힌 연결  ┄┄ 짐작` 이 `Text` 로 있다 | `H/map.test.tsx::TC-028-7 the desktop draws one drawing with the tree as its alt and a legend above` | todo |
| TC-029-1 | AC-29 | N | 지도 견본을 `treeText` 에 넣는다 | AC-29 의 나무 글과 줄마다 같다(빈 줄 포함) | `H/graph.test.ts::TC-029-1 the tree reads as the spec's example, line for line` | todo |
| TC-029-2 | AC-29 | N | 3번에 `뒤: 1번, 2번` / 이 대화 1번에 `뒤: 세션 57bc559d 2번` | 앞: 3번이 1번 아래에 들여써지고 그 아래 `── 뒤: 2번`. 뒤: 1번 아래 `── 뒤: 세션 57bc559d 2번` | `H/graph.test.ts::TC-029-2 a second 뒤 and one into another group are written as a line` | todo |
| TC-029-3 | AC-29 | E | 1번 `뒤: 2번`, 2번 `뒤: 3번`, 3번 `뒤: 1번` | 끝난다(멈추지 않는다). 세 일이 모두 한 번씩 나온다 | `H/graph.test.ts::TC-029-3 tasks that wait in a ring are each written once` | todo |
| TC-029-4 | AC-29 | N | 지도 견본 | `같은 일:` 줄 1개, `같은 문서(짐작):` 줄 1개(지도에서 위에 있는 일 아래) | `H/graph.test.ts::TC-029-4 a link across groups is written once` | todo |
| TC-029-5 | AC-29 | N | 터미널에서 지도 견본으로 지도 화면을 연다 | `Svg` 가 없다. 나무의 줄이 `mono` 상자 안 `Text` 로 있다. 범례 글이 있다 | `H/map.test.tsx::TC-029-5 the terminal draws the tree in a fixed-width box` | todo |
| TC-029-6 | AC-29 | N | `mobile`, `vscode` 로 띄운다 | 둘 다 `Svg` 가 없고 나무 첫 줄 `이 대화 · 열린 일 4개` 가 있다 | `H/map.test.tsx::TC-029-6 mobile and the editor take the tree` | todo |
| TC-030-1 | AC-30 | N | 완료 수 5, 이름 4개인 절 | `✓` 이름 줄 3개와 `✓ 외 2개`. 번호가 없다 | `H/graph.test.ts::TC-030-1 three done names show and the rest are counted` | todo |
| TC-030-2 | AC-30 | B | 완료 수 3, 이름 3개 / 완료 수 3, 이름 1개 | 앞: `외` 줄 없음. 뒤: 이름 1줄과 `✓ 외 2개` | `H/graph.test.ts::TC-030-2 the count line appears only when names are missing` | todo |
| TC-030-3 | AC-30 | B | 지난 대화 6개 / 7개. 지도 화면을 연다 | 6개: 줄임 글 없음. 7개: 묶음은 이 대화 + 6, `그 앞의 지난 대화 1개는 줄였어`. 일곱째의 일이 「저장된 열린 작업」 목록에 있다 | `H/map.test.tsx::TC-030-3 six past conversations are drawn and the rest are said to be left out` | todo |
| TC-030-4 | AC-30 | B | 답도 `HANDOFF.md` 도 없이 지도 화면을 연다 | `아직 그릴 일이 없어`. `Svg` 가 없다 | `H/map.test.tsx::TC-030-4 with nothing to draw the map says so` | todo |

## T7 — 완료 조건 (AC-31 ~ AC-34)

| TC ID | AC | 종류 | 입력/조건 | 기대 결과 | 테스트 위치 | 상태 |
|---|---|---|---|---|---|---|
| TC-031-1 | AC-31 | N | 두 mod 의 `plugin.json` 과 `marks.ts` 의 `VERSION` 을 읽는다 | 셋이 같고 `sort -V` 로 `0.12.1` 보다 뒤다 | `T/test-board-task-map.sh::AC-31 the mods share a version above 0.12.1` | todo |
| TC-031-2 | AC-31 | N | sos `plugin.json` 과 `CHANGELOG.md` 를 읽고 `bats tests/release.bats` 를 돌린다 | 버전이 `0.13.0` 보다 뒤다. 그 버전 절에 `작업 지도` 와 `열쇠말` 이 있다. bats 종료 코드 0 | `T/test-board-task-map.sh::AC-31 sos is released above 0.13.0 with the map and keyword lines in its notes` | todo |
| TC-032-1 | AC-32 | R | `tests/test-mods.sh`, `test-output-style.sh`, `test-sos-mods.sh`, `test-decision-shape.sh` 를 돌리고, `plugins/sos-board/hooks` 에서 `$.fs.write`·`$.fs.append` 를 찾는다 | 넷 다 종료 코드 0. 찾은 줄 0 | `T/test-board-task-map.sh::AC-32 the mods' and the style's suites pass and the board writes no file` | todo |
| TC-033-1 | AC-33 | N | (수동) 데스크톱 앱에서 `/reload-plugins`. 턴을 돌리고, 정할 것을 묻게 하고, 쉬게 둔다. 네 제목에 마우스를 올린다. 열쇠말 줄이 있는 일을 열어 `진행` 을 누른다. 작업 지도를 밝은 화면과 어두운 화면에서 연다 | 세 상태가 `preview/to-be.html` 과 같은 색·모양이다. 툴팁이 뜨고 다른 줄이 안 밀린다. 대화에 글이 들어간다. SVG 의 이름과 선이 두 화면에서 읽힌다 | 수동 — 사용자가 확인하고 PR 에 적는다 | todo |
| TC-034-1 | AC-34 | N | (수동) 터미널에서 `/reload-plugins`, `/fold`. `ⓘ` 를 누른다. 작업 지도를 연다 | 세 상태가 갈린다. 설명이 제목 아래에 펼쳐진다. 나무의 가지 글자가 줄마다 맞는다 | 수동 — 사용자가 확인하고 PR 에 적는다 | todo |

## 고쳐 쓰는 기존 테스트 (사람 승인 필요)

브리프 3번 때문에 옛 동작을 단언하던 테스트 6개가 깨진다. 단언을 줄이지 않고, 같은 것을 새 자리에서 단언하게 고쳐 쓴다. 승인 전에는 고치지 않는다.

| 파일 | 테스트 이름 | 지금 단언 | 고쳐 쓸 단언 | 이유 | 대신하는 TC |
|---|---|---|---|---|---|
| `H/board.test.tsx` | the list shows what is now and mine, and folds the rest | 글에 `내 차례  1` | 글에 `이 대화에서 내가 할 일  1` | AC-13 | TC-013-1 |
| `H/board.test.tsx` | one press leads from the list to what was decided, one more leads back | 돌아온 화면에 `내 차례` | 돌아온 화면에 `이 대화에서 내가 할 일` | AC-13 | TC-013-1 |
| `H/handoff.test.tsx` | a fresh session shows the saved tasks before any reply (an app clear without /clear) | 첫 화면에 `저장된 열린 작업`, 일 이름 둘, 표시 글자 | 첫 화면에 `작업 지도 · 지난 대화 2개`. `open:map` 을 누른 뒤 같은 네 글자 | AC-14, AC-17 | TC-014-2, TC-017-1 |
| `H/handoff.test.tsx` | once a reply lists a saved task, the pane shows it with this session only | 첫 화면에 그 일이 한 번, 다른 저장된 일이 있다 | 첫 화면에 그 일이 한 번이고 다른 저장된 일은 없다. `open:map` 을 누른 화면의 글에 그 일은 없고 다른 저장된 일은 있다 | AC-14, AC-17 | TC-017-1 |
| `H/handoff.test.tsx` | the saved list is read again as a turn starts, so a /clear shows what the ending session saved | 첫 화면에 새로 저장된 일 | `open:map` 을 누른 화면에 새로 저장된 일 | AC-17 | TC-017-5 |
| `H/handoff.test.tsx` | the saved group folds, and a saved task opens on its own screen as saved | 첫 화면에서 `group:saved`, `saved:0:…` 를 누른다 | `open:map` 을 먼저 누르고 같은 것을 누른다. 단언은 그대로 | AC-17 | TC-017-2, TC-017-3 |

### 2026-12-26 에 뒤집은 테스트 (D-28, 사용자 승인)

| 파일 | 테스트 이름 | 전 단언 | 고쳐 쓴 단언 | 이유 |
|---|---|---|---|---|
| `H/first.test.tsx` | TC-014-2 a fresh conversation shows no saved task on the first screen | 첫 답 전 첫 화면에 지난 대화의 일이 없다 | 첫 답 전 첫 화면에 직전 대화의 일이 있고, 더 오래된 대화의 일은 없다. 이름도 바꿨다 | AC-14 를 뒤집은 사용자 결정 |

## 승인

AC 34개 모두에 N(또는 회귀 AC 의 R)이 1개 이상 있고 모든 행에 테스트 위치가 있다. 사람이 이 표와 위 「고쳐 쓰는 기존 테스트」를 승인하면 프론트매터에 승인 표시를 적는다. 이 문서는 아직 승인 전이다.
