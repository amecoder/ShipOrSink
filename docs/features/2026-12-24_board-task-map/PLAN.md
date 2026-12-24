---
type: plan
project: ShipOrSink
date: 2026-12-24
status: approved
approved_by: 사용자 (2026-12-24 대화 승인, 초안 Fable 5.2)
---

# 작업 현황 패널 확장 — 작업 지도·열린 작업 열쇠말 (구현 계획)

## 배경

작업 현황 패널(`sos-board`)의 첫 화면은 이 대화의 일과 지난 대화가 `HANDOFF.md` 에 남긴 일을 한 줄에 섞어 보인다. 그래서 「지금 내가 할 일」이 무엇인지 한눈에 갈리지 않는다. 열린 작업 한 줄에는 무엇을 정해야 하는지, 추천이 무엇인지, 왜 생긴 일인지가 들어갈 자리가 없어 상세 화면이 비어 보인다. 상세 화면에는 버튼이 없어 일을 시키려면 대화창에 직접 써야 한다. 여러 대화에 흩어진 일이 서로 어떻게 이어지는지도 볼 곳이 없다.

## 목표

패널이 첫 화면에서는 이 대화의 일만 보이고, 열린 작업의 열쇠말 줄을 읽어 상세 화면에서 정할 것·추천·까닭을 보이고 버튼으로 일을 시키며, 지난 대화의 일과 연결은 「작업 지도」 화면에서 보이게 한다. 브리프의 8가지를 모두 넣는다.

## 범위

### 포함

- 열린 작업 열쇠말 줄(`정할 것`·`추천`·`왜`·`뒤`·`같은 일`) 읽기와 sos 출력 스타일의 형식 설명
- `HANDOFF.md` 세션 절의 세션 id 와 「끝난 일 (이 세션) N」 블록 읽기, 형식 계약 문서
- 첫 화면 재구성(제목, 순서, 작업 지도 링크), 「작업 지도」 화면
- 네 제목의 설명(데스크톱 툴팁, 그 밖 ⓘ)
- 상세 화면의 칸과 버튼
- 작업 지도 그림(데스크톱 SVG, 그 밖 나무 글), 실선·점선 연결, 완료 수
- `view.tsx` 를 화면별 파일로 나누기(동작 보존)
- 두 mod 와 sos 의 버전 올리기, CHANGELOG

### 제외

- 「끝난 일」 블록을 쓰는 저장 훅(이 저장소 밖에 있다)
- 되짚기 장치의 승인 표식 규칙 변경
- 릴리스 태그와 GitHub 릴리스(사람 승인 뒤)
- SPEC 「범위 밖」의 나머지

## 기술 접근

**순수 함수로 읽고 그린 뒤, 화면 파일은 얇게 둔다.** 지금 mod 의 구조(읽기는 `board.ts`·`handoff.ts`·`log.ts` 의 순수 함수, 그리기는 `view.tsx`)를 그대로 잇는다.

1. **읽기**: 열쇠말 줄은 새 파일 `hooks/keys.ts` 가 필드로 가른다. `board.ts` 의 `parseTasks` 는 번호 없는 들여쓴 줄을 열쇠말 줄과 이어 쓰는 줄로 나눠, 열쇠말 줄만 `keys.ts` 에 넘긴다. 새 필드는 모두 선택 필드라서 옛 형식에서 읽힌 값은 글자 하나 바뀌지 않는다. 저장된 상태의 모양 이름(`board-2`, `saved-1`)도 그대로 둔다.
2. **지도 계산**: 새 파일 `hooks/graph.ts` 가 이 대화의 일과 지난 대화의 절에서 마디와 연결(적힌 것, 짐작한 것)을 만들고 나무 글을 만든다. `hooks/mapsvg.ts` 는 같은 마디와 연결로 SVG 문자열을 만든다. 둘 다 엔진을 부르지 않는 순수 함수라 단위 테스트로 글자 그대로 비교한다.
3. **그리기**: `view.tsx` 는 값 읽기와 화면 고르기만 남기고, 화면마다 파일을 둔다(`list.tsx`·`detail.tsx`·`map.tsx`·`settings.tsx`, 공통 조각 `kit.tsx`). 화면 함수는 `view.tsx` 가 읽어 넘긴 값만 쓴다. 값(atom)은 선언한 파일에서만 읽는다는 엔진 규칙 때문이다.
4. **설명**: 데스크톱은 `Box` 의 hover(`display: none` → `flex`, `position: absolute`)로 훅 없이 띄운다. 그 밖은 `ⓘ` 버튼이 `screen.opened` 에 표시를 넣고 뺀다.
5. **버튼**: 이미 있는 `submitted()`(`$.prompt.submit({ text, asUser: true, consent })`)를 쓴다. 턴 중 여부는 `runningAtom` 이다. 버튼을 누르면 곧바로 `runningAtom` 을 켜서 두 번째 누름을 막는다.
6. **검사**: mod 의 테스트는 지금처럼 `plugins/sos-board/hooks/*.test.tsx` 에 두고 테스트 이름 앞에 TC 번호를 붙인다. `tests/test-board-task-map.sh` 가 AC 번호를 받아 그 AC 의 테스트만 판정한다. done.sh 는 AC 마다 이 스크립트를 한 번 부른다.

### 검토한 대안 (기각)

- **`view.tsx` 에 그대로 더하기**: 478줄에 화면 하나와 버튼, 설명을 더하면 800줄을 넘는다. 기각.
- **지도를 `Box` 와 `Text` 로만 그리기**: 연결선을 그릴 수 없다. 브리프 8번이 데스크톱 SVG 를 정했다. 기각.
- **SVG 는 선만 그리고 이름은 옆에 `Text` 로 두기**: 이름이 줄바꿈되면 선과 줄이 어긋난다. SVG 한 장에 이름까지 넣는다. 기각.
- **지도의 일을 SVG 안에서 직접 누르기(`isInteractive`)**: 그 틀 안에서는 스크립트와 누름 이벤트가 막혀 있다. 누르는 것은 아래 목록에서 한다. 기각.
- **`Task` 에 번호 필드 더하기**: 옛 형식에서 읽힌 값이 바뀌어 기존 테스트 수십 개가 깨진다. 출력 스타일이 번호를 1부터 잇게 정했으니 목록 순서를 번호로 쓴다. 기각.
- **mod 가 `HANDOFF.md` 에 「끝난 일」 을 직접 쓰기**: 브리프가 다른 저장 훅이 쓴다고 정했다. 패널은 읽기만 한다. 기각.
- **PR 하나로 모두 내기**: 리뷰할 양이 많고, 리팩터와 기능이 섞인다(`AGENTS.md` 는 섞지 말라고 한다). 여덟 PR 로 나눈다. 기각.

## 영향 범위

### 수정 파일

- `plugins/sos-board/hooks/view.tsx` — 값 읽기와 화면 고르기만 남긴다
- `plugins/sos-board/hooks/board.ts` — `parseTasks` 가 열쇠말 줄을 가른다
- `plugins/sos-board/hooks/handoff.ts` — 세션 id, 끝난 일 블록
- `plugins/sos-board/hooks/register.tsx` — 접힌 한 줄의 개수
- `plugins/sos-board/hooks/first.ts` — 화면 이름에 `map`
- `plugins/sos-board/types/index.d.ts` — `Task`·`Saved`·`Screen` 의 새 필드
- `plugins/sos-board/hooks/board.test.tsx`, `handoff.test.tsx` — 기존 테스트 6개 고쳐 쓰기(사람 승인 뒤)
- `plugins/sos/output-styles/beginner-friendly.md` — 열쇠말 줄 규칙과 예
- `tests/test-output-style.sh` — O8 더하기
- `plugins/sos-board/.claude-plugin/plugin.json`, `plugins/sos-marks/.claude-plugin/plugin.json`, `plugins/sos-marks/hooks/marks.ts` — 버전
- `plugins/sos/.claude-plugin/plugin.json`, `CHANGELOG.md`, `HANDOFF.md` — 릴리스 기록
- `scripts/test_changed.py` — 새 테스트 스크립트가 mod 변경에 걸리는지 확인하고 필요하면 한 줄 더하기

### 신규 파일

- `plugins/sos-board/hooks/keys.ts` — 열쇠말 줄 읽기
- `plugins/sos-board/hooks/graph.ts` — 지도의 마디·연결·나무 글
- `plugins/sos-board/hooks/mapsvg.ts` — 지도 SVG
- `plugins/sos-board/hooks/kit.tsx`, `list.tsx`, `detail.tsx`, `map.tsx`, `settings.tsx`, `explain.tsx` — 화면과 공통 조각
- `plugins/sos-board/hooks/keys.test.ts`, `graph.test.ts`, `map.test.tsx`, `detail.test.tsx`, `first.test.tsx`, `pulse.test.tsx` — 새 테스트
- `plugins/sos-board/HANDOFF-FORMAT.md` — 형식 계약
- `tests/test-board-task-map.sh` — AC 별 판정과 셸 검사
- `docs/features/2026-12-24_board-task-map/` 의 PLAN·SPEC·DESIGN·TC·DECISIONS·done.sh·preview

## 진행 순서

`DESIGN.md` 의 태스크 T0~T7 을 순서대로 PR 로 낸다. 각 PR 은 혼자 머지해도 패널이 깨지지 않는다. 마지막 T7 이 버전을 올리는 릴리스 PR 이고, 그 머지와 태그는 사용자에게 다시 묻는다.

## 가설·검증

| 항목 | 내용 |
|---|---|
| 가설 | 이 변경을 넣으면 done.sh 의 32개 검사가 모두 PASS 하고, 옛 형식 목록에서 읽힌 값은 바뀌지 않는다 |
| 기준선 | 2026-12-24 `83d9801` 기준: `claude plugin test plugins/sos-board` 81 pass 0 fail(1.5초), `bash tests/test-mods.sh` PASS=11 FAIL=0, `bash tests/test-output-style.sh` 통과, `bats tests/release.bats` 4개 통과. 새 AC 의 검사는 테스트가 없어 FAIL |
| 판정 기준 | `bash docs/features/2026-12-24_board-task-map/done.sh` 가 `DONE 32/32`, 종료 코드 0 이면 채택. 기존 81개 가운데 고쳐 쓰기로 승인된 6개 말고 하나라도 깨지면 기각 |
| 측정 방법 | 같은 명령을 RED 커밋 직후(기준선)와 구현 뒤에 돌린다. PR 머지 직전에는 저장소 전체 검사도 한 번 돌린다 |

## 리스크

- **SVG 글자의 읽기 쉬움**: SVG 는 그림으로 그려져 앱의 밝은·어두운 화면 색을 따르지 못한다. 두 화면에서 모두 읽히는 중간 회색을 쓰고, AC-33 에서 사람이 확인한다. 읽기 어려우면 색 한 값만 고치면 된다.
- **hover 설명의 잘림**: 패널 가장자리에서 설명 상자가 잘릴 수 있다. 제목 바로 아래, 패널 너비 안에 두고 AC-33 에서 확인한다.
- **테스트 도구의 한계**: 숨은 상자의 속성을 테스트에서 읽지 못하면 AC-18 을 명령으로 판정할 수 없다. 그때는 구현을 멈추고 알린다(억지로 MANUAL 로 바꾸지 않는다).
- **기존 테스트 6개 고쳐 쓰기**: 사람이 `TC.md` 의 표를 승인하기 전에는 그 테스트를 고치지 않는다.
- **저장 훅이 저장소 밖에 있다**: 훅이 「끝난 일」 블록을 쓰기 전까지 지도의 모든 지난 대화는 「끝난 일 기록 없음」 으로 보인다. 이것은 브리프 8번이 정한 옛 절의 표시이고 오류가 아니다.
- **짐작한 연결이 틀릴 수 있다**: 점선과 `(짐작)` 글자로 짐작임을 드러내고, 적힌 연결이 있으면 짐작하지 않는다.

## 가정 사항

- 가정: 태스크마다 PR 하나를 낸다. 브리프의 「PR」 한 건은 마지막 릴리스 PR 로 읽었다.
- 가정: mod 버전은 `0.13.0`, sos 버전은 `0.14.0` 으로 올린다. 그 사이 다른 릴리스가 나가면 그다음 번호를 쓴다.
- 가정: `claude` 명령줄 도구가 깔려 있다(`claude plugin test`·`validate`). 지금 `tests/test-mods.sh` 도 이것이 있어야 돈다.
