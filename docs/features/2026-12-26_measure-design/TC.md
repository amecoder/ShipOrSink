---
type: spec
project: ShipOrSink
date: 2026-12-27
status: approved
approved_by: 사용자 (2026-12-27 「확인 생략」 위임, 초안 Claude)
---

# 완료 측정 설계 — 테스트 케이스

[SPEC.md](SPEC.md) 의 AC 마다 뽑았다. 종류는 N 정상, B 경계, E 오류, R 회귀다. 테스트 위치는 `파일::함수` 이고 함수 이름에 TC 번호가 들어 있다. 파일 이름의 줄임: `check` = `tests/test-measure-check.sh`, `hook` = `tests/test-measure-hook.sh`, `docs` = `tests/test-measure-docs.sh`, `stealth` = `tests/test-stealth-run.sh`, `panel` = `tests/test-measure-panel.sh`(Task 2 가 만든다). 「완전한 문서」는 `tests/_lib.sh` 의 `measure_doc` 이 내는 MEASURE.md 다. 「가짜 기록」은 마지막 답 하나를 넣은 대화 기록 파일이다.

| TC ID | AC | 종류 | 입력/조건 | 기대 결과 | 테스트 위치 | 상태 |
|---|---|---|---|---|---|---|
| TC-001-1 | AC-01 | N | `references/measure.md` 의 「틀」 절 첫 코드 블록 | `## 가설`·`## 기준선`·`## 판정 기준`·`## 측정 방법`·`## 결과` 다섯 절이 이 순서로 있고, 틀 그대로는 `design` 이 exit 1 이다 | `docs::tc_001_1` | todo |
| TC-001-2 | AC-01 | N | `measure.md` 의 「예시」 절 첫 코드 블록 | 칸마다 쓰는 법 절이 있고, 예시를 파일로 꺼내 `result` 를 돌리면 exit 0 | `docs::tc_001_2` | todo |
| TC-001-3 | AC-01 | N | `skills/spec`·`skills/cycle` 의 SKILL.md, `references/quick-mode.md` | 셋 다 `measure.md` 와 `MEASURE.md` 를 가리킨다 | `docs::tc_001_3` | todo |
| TC-002-1 | AC-02 | N | 완전한 문서의 설계 네 절(결과 절 없음) | `design` exit 0 | `check::tc_002_1` | todo |
| TC-002-2 | AC-02 | E | 자리 글(`<…>`)과 주석만 있는 틀 | exit 1, stderr 에 네 절 이름이 모두 있다 | `check::tc_002_2` | todo |
| TC-002-3 | AC-02 | E | `## 판정 기준` 절이 없다 | exit 1, stderr 에 `판정 기준` | `check::tc_002_3` | todo |
| TC-002-4 | AC-02 | E | 기준선에 인라인 코드가 없다(값만) | exit 1, stderr 에 `기준선` 과 `명령` | `check::tc_002_4` | todo |
| TC-002-5 | AC-02 | E | 기준선에 명령만 있고 코드 밖 숫자가 없다 | exit 1, stderr 에 `기준선` 과 `값` | `check::tc_002_5` | todo |
| TC-002-6 | AC-02 | E | 측정 방법에 `AC-NN` 이 없다 | exit 1, stderr 에 `측정 방법` | `check::tc_002_6` | todo |
| TC-002-7 | AC-02 | B | `## 가설` 에 빈 줄과 `<!-- -->` 주석만 있다 | exit 1, stderr 에 `가설` | `check::tc_002_7` | todo |
| TC-002-8 | AC-02 | E | 없는 파일 / 폴더를 넘김 | 둘 다 exit 1, stderr 가 비어 있지 않다 | `check::tc_002_8` | todo |
| TC-002-9 | AC-02 | N | 완전한 문서에 `design`·`result`·`table` 을 돌린 뒤 | 파일 내용(sha256)이 그대로다(읽기만) | `check::tc_002_9` | todo |
| TC-003-1 | AC-03 | N | 완전한 문서, 결과에 재측정 값과 `판정: 채택` | `result` exit 0 | `check::tc_003_1` | todo |
| TC-003-2 | AC-03 | N | 같은 문서, `판정: 기각` | exit 0 | `check::tc_003_2` | todo |
| TC-003-3 | AC-03 | E | 결과 절이 자리 글뿐 / 결과 절이 없다 | 둘 다 exit 1, stderr 에 `결과` | `check::tc_003_3` | todo |
| TC-003-4 | AC-03 | E | 결과에 값은 있고 `판정:` 줄이 없다 | exit 1, stderr 에 `판정` | `check::tc_003_4` | todo |
| TC-003-5 | AC-03 | E | 결과에 `판정: 채택` 만 있고 숫자가 없다 | exit 1, stderr 에 `값` | `check::tc_003_5` | todo |
| TC-003-6 | AC-03 | E | 결과는 온전한데 기준선에 명령이 없다 | exit 1, stderr 에 `기준선` | `check::tc_003_6` | todo |
| TC-003-7 | AC-03 | E | 결과에 `판정: 채택` 과 `판정: 기각` 이 둘 다 있다 | exit 1, stderr 에 `판정` | `check::tc_003_7` | todo |
| TC-004-1 | AC-04 | N | `skills/spec/SKILL.md` | `measure-check.py` 와 `design` 이 든 줄에 「승인을 구하기 전」이 있다 | `docs::tc_004_1` | todo |
| TC-004-2 | AC-04 | N | `skills/tc/SKILL.md` | `measure-check.py` 와 `design` 이 든 줄에 「멈춘다」가 있다 | `docs::tc_004_2` | todo |
| TC-005-1 | AC-05 | N | `skills/ship/SKILL.md` 「순서」 | `measure-check.py` 와 `result` 가 든 줄이 있고 같은 단계에 「PR 을 만들지 않는다」가 있다 | `docs::tc_005_1` | todo |
| TC-005-2 | AC-05 | N | ship 의 PR 표 | `\| 측정 \|` 줄이 있고, `table` 로 「가설·검증」 표를 붙이라는 글이 있다 | `docs::tc_005_2` | todo |
| TC-005-3 | AC-05 | N | `references/quick-mode.md` | `## Step 3: Test/QA` 뒤, `## Step 4` 제목 앞에 `measure-check.py` 와 `result` 가 든 줄이 있다 | `docs::tc_005_3` | todo |
| TC-005-4 | AC-05 | R | ship 「순서」의 단계 번호 | 7단계가 `**증거**`, 8단계가 `**겹침 검사**` 이고 「1~7단계」가 그대로다 | `docs::tc_005_4` | todo |
| TC-006-1 | AC-06 | E | 승인된 기능 폴더에 MEASURE.md 가 없다 | `sos_stealth.py start` exit 1, 출력에 `MEASURE.md` | `stealth::tc_006_1` | todo |
| TC-006-2 | AC-06 | E | MEASURE.md 기준선에 명령이 없다 | start exit 1, 출력에 `기준선` | `stealth::tc_006_2` | todo |
| TC-006-3 | AC-06 | N | 설계 네 절이 온전하고 결과는 비었다 | start exit 0 | `stealth::tc_006_3` | todo |
| TC-006-4 | AC-06 | E | TC-006-3 의 스텔스에서 결과가 빈 채로 `merge-ok`(다른 관문은 통과) | exit 1, 출력에 `결과`, `gh pr merge` 명령이 없다 | `stealth::tc_006_4` | todo |
| TC-006-5 | AC-06 | N | 결과와 `판정: 채택` 을 채워 커밋한 뒤 `merge-ok` | exit 0, `--match-head-commit` 명령이 나온다 | `stealth::tc_006_5` | todo |
| TC-007-1 | AC-07 | N | 완전한 문서에 `table` | exit 0, `\| 항목 \| 내용 \|` 머리 뒤 가설·기준선·판정 기준·측정 방법·결과 다섯 행이 이 순서다 | `check::tc_007_1` | todo |
| TC-007-2 | AC-07 | B | 가설 글에 `\|` 가 든 문서 | 표 줄 수가 7(머리·구분·다섯 행)이고 `\|` 가 `\\\|` 로 바뀌었다 | `check::tc_007_2` | todo |
| TC-007-3 | AC-07 | E | 설계가 빠진 문서에 `table` | exit 1, stdout 에 표가 없다 | `check::tc_007_3` | todo |
| TC-008-1 | AC-08 | N | 출력 스타일 「작업을 시작할 때」 | `` `가설:` ``·`` `측정:` ``·`` `기준:` `` 세 줄을 승인을 구하는 답에 쓰라는 글 | `docs::tc_008_1` | todo |
| TC-008-2 | AC-08 | N | 「작업 완료 보고」의 반영 후 결과 항목 | 첫 줄에 `채택`·`기각` 과 전후 수치를 쓰라는 글 | `docs::tc_008_2` | todo |
| TC-008-3 | AC-08 | N | 「맥락 줄과 열린 작업」 절 | 새 열쇠말 `` `가설` ``·`` `기준선` ``·`` `판정` ``·`` `결과` ``·`` `측정 문서` `` 가 있다 | `docs::tc_008_3` | todo |
| TC-008-4 | AC-08 | R | 같은 절 | 기존 열쇠말 다섯과 `tests/test-output-style.sh` 가 그대로 통과한다 | `docs::tc_008_4` | todo |
| TC-009-1 | AC-09 | N | 가짜 기록: 「이해한 대로라면 … 진행할까?」 답에 `가설:` 만 있다 | 출력에 `[sos 측정 검사]` 와 `측정:·기준:` 이 있고 `가설:·` 은 없다, exit 0 | `hook::tc_009_1` | todo |
| TC-009-2 | AC-09 | N | 같은 답에 세 줄이 다 있다 | 출력 없음 | `hook::tc_009_2` | todo |
| TC-009-3 | AC-09 | B | 승인 표식이 없는 질문 답 | 출력 없음 | `hook::tc_009_3` | todo |
| TC-009-4 | AC-09 | B | 「이해한」이 있고 번호 질문마다 `추천:` 이 붙은 캐묻기 라운드 | 출력 없음 | `hook::tc_009_4` | todo |
| TC-009-5 | AC-09 | E | 세 줄이 코드 블록 안에만 있다 | 세 줄 모두 빠졌다고 알린다 | `hook::tc_009_5` | todo |
| TC-009-6 | AC-09 | B | 세 줄을 `**가설:**`·`- 측정:`·`* 기준:` 처럼 굵게·목록으로 썼다 | 출력 없음 | `hook::tc_009_6` | todo |
| TC-009-7 | AC-09 | B | 세 줄이 열린 작업 목록의 열쇠말 줄로만 있고, 목록에 `추천:` 줄이 있다 | 알린다(목록은 빼고 읽고, 목록의 `추천:` 은 캐묻기로 보지 않는다) | `hook::tc_009_7` | todo |
| TC-010-1 | AC-10 | N | 「반영 후 결과」가 있고 `채택`·`기각` 이 없다 | 출력에 `[sos 측정 검사]` 와 `채택` | `hook::tc_010_1` | todo |
| TC-010-2 | AC-10 | N | 반영 후 결과 첫 줄이 `채택 — 전 3 → 후 0` | 출력 없음 | `hook::tc_010_2` | todo |
| TC-010-3 | AC-10 | N | 첫 줄이 `기각 — …` | 출력 없음 | `hook::tc_010_3` | todo |
| TC-010-4 | AC-10 | B | 제목 없이 `직접 확인:` 줄만 있는 완료 보고, 판정 없음 | 알린다 | `hook::tc_010_4` | todo |
| TC-010-5 | AC-10 | E | `채택` 이 코드 블록 안에만 있다 | 알린다 | `hook::tc_010_5` | todo |
| TC-011-1 | AC-11 | N | `plugin.json`·`hooks.json`·`measure-check.sh` | `userConfig.measure_check` 가 boolean 기본 `true`, UserPromptSubmit 에 `hooks/measure-check.sh` 가 등록, 감싸개가 `sos_option measure_check` 를 쓴다 | `hook::tc_011_1` | todo |
| TC-011-2 | AC-11 | N | TC-009-1 의 기록, 설정 `false`·`0`·`off`·`no`·`FALSE` | 출력 없음, exit 0 | `hook::tc_011_2` | todo |
| TC-011-3 | AC-11 | B | 설정이 비었다 | 알린다(기본 켬) | `hook::tc_011_3` | todo |
| TC-011-4 | AC-11 | E | 세 줄 없는 영어 승인 답(`I understand … Shall I proceed?`) | 출력 없음 | `hook::tc_011_4` | todo |
| TC-011-5 | AC-11 | E | 깨진 기록 / 없는 기록 경로 / JSON 이 아닌 입력 | 모두 출력 없음, exit 0 | `hook::tc_011_5` | todo |
| TC-012-1 | AC-12 | N | 패널: 새 열쇠말 다섯 줄을 읽는다 | Task 2 에서 쓴다 | `panel::tc_012_1` | todo |
| TC-013-1 | AC-13 | N | 패널 상세 화면의 칸 순서와 빈 칸 숨김 | Task 2 에서 쓴다 | `panel::tc_013_1` | todo |
| TC-014-1 | AC-14 | N | `skills/cycle/SKILL.md` 「스텔스」 절 | `기준선` 과 「구현 전」이 든 줄, `결과` 와 「ship 전」이 든 줄, `measure-check.py` 가 있다 | `docs::tc_014_1` | todo |
| TC-014-2 | AC-14 | N | `references/quick-mode.md` | 같은 두 줄이 있다 | `docs::tc_014_2` | todo |
| TC-015-1 | AC-15 | N | Task 1 의 시험 파일과 바뀐 문서를 읽는 기존 시험 | 모두 exit 0 (전체 시험은 Task 3 의 머지 직전 검사가 돈다) | `docs::tc_015_1` | todo |
| TC-016-1 | AC-16 | N | 릴리스 PR | sos 0.17.0, 두 mod 0.15.0, CHANGELOG `## 0.17.0` 절에 #116·#117 | `done.sh` 의 AC-16 줄 | todo |
| TC-017-1 | AC-17 | N | 이 기능 폴더 `MEASURE.md` | `measure-check.py result` exit 0 | `docs::tc_017_1` | todo |
| TC-018-1 | AC-18 | N | 수동. 데스크톱 앱 | 패널 상세 화면에 새 칸이 보이고, 세 줄을 빼면 알림이 뜬다 | 수동 확인(`done.sh` 의 `MANUAL AC-18`) | todo |

## 세어 보기

AC 18개, TC 62개. AC 마다 N 이 1개 이상 있다. 오류 추측으로 더한 것(TC-003-7 판정 둘, TC-009-7 열린 작업 목록의 `추천:`)은 초안을 쓴 Claude 가 골랐다(「확인 생략」 위임).
