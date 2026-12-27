---
type: design
project: ShipOrSink
date: 2026-12-26
status: approved
approved_by: 사용자 (2026-12-26 대화 승인)
---

# 완료 측정 설계 — TDD 설계

`SPEC.md` AC-01~AC-18 을 어떻게 만들지 적는다. 테스트 표는 `TC.md`, 완료 판정은 `done.sh` 다.

## 아키텍처

판정은 스크립트 하나가 하고, 절차 문서와 관문은 그 스크립트를 부르기만 한다. 그래서 세 관문의 판정이 어긋나지 않는다.

| 층 | 파일 | 하는 일 |
|---|---|---|
| 규칙 | `references/measure.md` (새) | MEASURE.md 틀, 칸 쓰는 법, 작은 일 세 줄 |
| 판정 | `scripts/measure-check.py` (새) | `design`·`result`·`table` 세 명령. 읽기만, 판정 불가면 exit 1 |
| 관문 | `scripts/sos_stealth.py` | `start` 에 design, `merge-ok` 에 result 를 더한다 |
| 절차 | `skills/spec`·`tc`·`ship`·`cycle`, `references/brainstorm-design.md`·`quick-mode.md` | 언제 무엇을 돌리는지 |
| 답 | `output-styles/beginner-friendly.md` | 세 줄·결과 줄·새 열쇠말 |
| 알림 | `hooks/measure-check.sh` + `hooks/measure_check.py` (새) | UserPromptSubmit, 직전 답 검사, fail-open |
| 화면 | `sos-board/hooks/keys.ts`·`detail.tsx`·`types` | 새 열쇠말 다섯과 상세 화면 칸 |

## 인터페이스 정의

```
measure-check.py design <MEASURE.md>   # exit 0 | 1, stderr: "빠진 절: 기준선(명령 없음)" 처럼 한 줄씩
measure-check.py result <MEASURE.md>   # design + 결과 절(재측정 값, 판정: 채택|기각)
measure-check.py table  <MEASURE.md>   # stdout: | 항목 | 내용 | 표 다섯 행, exit 1 if design fails
```

MEASURE.md 절 판정: 절 머리 `## 가설` 등 다섯. 절 본문에서 빈 줄·주석(`<!-- -->`)·자리 글(`<…>` 로만 된 줄)을 빼고 글이 남아야 「채워짐」. 기준선은 인라인 코드 하나 이상과 숫자 하나 이상. 측정 방법은 `AC-\d\d` 하나 이상. 결과는 숫자 하나 이상과 `판정:\s*(채택|기각)`.

훅 `measure_check.py` 는 `decision_shape.py` 의 기록 읽기(마지막 답 찾기, 한국어 판정, 코드 블록·열린 작업 목록 빼기)를 같은 방식으로 쓴다. 승인 표식 `이해한|이해했어|진행할까` 가 있고 `^\s*추천:` 이 없는 답 → 세 줄(`^\s*(?:[-*]\s*)?\**(가설|측정|기준)\**:`) 검사. `반영 후 결과` 또는 `직접 확인:` 이 있는 답 → `채택|기각` 검사. 알림 머리 `[sos 측정 검사]`.

패널: `keys.ts` 의 `KEYWORDS` 에 `가설: hypo`, `기준선: base`, `판정: rule`, `결과: result`, `측정 문서: doc` 을 더하고 `Task` 형에 다섯 필드를 더한다. `detail.tsx` 의 `fields` 목록 뒤에 같은 순서로 붙인다. `측정` 한 낱말 열쇠말은 만들지 않는다(답의 `측정:` 줄과 섞이지 않게).

## 테스트 계획

### Unit Tests

- `tests/test-measure-check.sh`: 틀 그대로(자리 글만)·절 빠짐·기준선 명령 없음·AC 없음·완전함·결과 채택·결과 기각·결과 없음·파일 없음·table 출력
- `tests/test-measure-hook.sh`: 가짜 기록 파일로 승인 답 세 줄 빠짐·다 있음·질문 답·캐묻기 라운드·코드 블록 안 세 줄·완료 보고 판정 없음·있음·설정 끔·영어 답·깨진 기록
- `plugins/sos-board/hooks/keys.test.ts`·`detail.test.tsx`: 새 열쇠말 읽기, 순서, 빈 칸 숨김, 기존 열쇠말 그대로

### Integration Tests

- `tests/test-stealth-run.sh` 에 MEASURE.md 없음·설계 빠짐 → start exit 1, 결과 빠짐 → merge-ok 거절 케이스를 더한다
- 문서 문장 검사: `tests/test-output-style.sh`·`test-skill-frontmatter.sh` 방식으로 각 스킬과 스타일에 필요한 문장이 있는지

## 태스크 분해

### Task 1: sos 본체 (PR 1)

AC-01~AC-11, AC-14, AC-17. `measure.md`, `measure-check.py`, 관문, 절차 문서, 출력 스타일, 훅과 설정.

### Task 2: 패널 mod (PR 2)

AC-12, AC-13. `keys.ts`·`detail.tsx`·`types`.

### Task 3: 릴리스 (PR 3, 저장소 「릴리스」 절차)

AC-15, AC-16. 머지 전 전체 검사, 버전, CHANGELOG. 태그·GitHub 릴리스는 사람 승인 뒤.

AC-18 은 사람이 본다.

## 구현 순서

Task 1 → Task 2 → Task 3. Task 2 는 Task 1 의 출력 스타일 열쇠말 이름에 기대므로 뒤에 둔다.
