---
type: spec
project: ShipOrSink
date: 2026-12-24
status: approved
approved_by: 사용자 (2026-12-24 대화 승인, 초안 Fable 5.2)
---

# ship 의 증거 단계 — 테스트 케이스

[SPEC.md](SPEC.md) 의 AC 마다 뽑았다. 종류는 N 정상, B 경계, E 오류, R 회귀다. 테스트 위치는 `파일::함수` 이고 함수 이름에 TC 번호가 들어 있다. 파일 이름의 줄임: `ev` = `tests/test-ship-evidence.sh`, `mask` = `tests/test-ship-evidence-mask.sh`, `pr` = `tests/test-ship-evidence-pr.sh`, `wiring` = `tests/test-ship-evidence-wiring.sh`. 「가짜」는 `tests/_evidence_lib.sh` 가 만드는 가짜 `gh`·`npx` 다.

| TC ID | AC | 종류 | 입력/조건 | 기대 결과 | 테스트 위치 | 상태 |
|---|---|---|---|---|---|---|
| TC-001-1 | AC-01 | N | `src/api.py` 와 `README.md` 만 바꾼 브랜치에서 `run main` | exit 0, 끝 줄 `EVIDENCE N/A`, 결과 파일 `status` 가 `N/A`, 가짜 `npx` 로그가 비어 있다 | `ev::tc_001_1` | todo |
| TC-001-2 | AC-01 | B | `src/Button.test.tsx` 와 `e2e/login.spec.ts` 만 바꿈(테스트 파일) | `N/A` | `ev::tc_001_2` | todo |
| TC-001-3 | AC-01 | B | `src/app.css` 한 줄만 바꿈 | `N/A` 가 아니다(대상으로 본다) | `ev::tc_001_3` | todo |
| TC-001-4 | AC-01 | B | `src/Old.vue` 를 지우기만 함 | `N/A` 가 아니다 | `ev::tc_001_4` | todo |
| TC-002-1 | AC-02 | N | `import SwiftUI` 가 든 `App/ContentView.swift` 를 바꿈 | exit 0, 끝 줄과 결과 `details` 에 「지원 안 함: 네이티브 화면」, `status` 는 `SKIP`, 가짜 `npx` 로그가 비어 있다 | `ev::tc_002_1` | todo |
| TC-002-2 | AC-02 | N | `@Composable` 이 든 `ui/Home.kt` 를 바꿈 | TC-002-1 과 같다 | `ev::tc_002_2` | todo |
| TC-002-3 | AC-02 | N | `package:flutter/material.dart` 를 불러오는 `lib/home.dart` 를 바꿈 | TC-002-1 과 같다 | `ev::tc_002_3` | todo |
| TC-002-4 | AC-02 | B | `import Foundation` 뿐인 `.swift`, `@Composable` 없는 `.kt` 를 바꿈 | `N/A` | `ev::tc_002_4` | todo |
| TC-002-5 | AC-02 | B | `.tsx` 와 SwiftUI `.swift` 를 함께 바꿈, AC-01 시나리오 통과 | AC-01 의 파일이 결과에 있고, `details` 에 「지원 안 함: 네이티브 화면」, `status` 는 `SKIP` | `ev::tc_002_5` | todo |
| TC-003-1 | AC-03 | N | `.tsx` 를 바꿈, E2E 제목 `AC-01 …`, `AC-02 …` 둘 다 통과(가짜) | exit 0, `EVIDENCE PASS`, 결과 `acs` 에 두 ID, 각각 `result` 와 스크린샷 1개 이상, `head` 가 `git rev-parse HEAD` 와 같다, 파일이 결과 폴더에 실제로 있다 | `ev::tc_003_1` | todo |
| TC-003-2 | AC-03 | N | TC-003-1 과 같은 실행 | 가짜 `npx` 로그의 `--config` 경로가 작업 트리 밖이고 `--no-install` 이 있다. 실행 뒤 `git status --porcelain` 이 비어 있다 | `ev::tc_003_2` | todo |
| TC-003-3 | AC-03 | N | 제목에 `@video` 가 든 `AC-02` 시나리오 | AC-02 의 `files` 에 `video` 가 있고 AC-01 에는 없다 | `ev::tc_003_3` | todo |
| TC-003-4 | AC-03 | B | 제목이 `AC-10 …` 인 시나리오 하나뿐 | `acs` 에 `AC-10` 만 있고 `AC-1` 은 없다 | `ev::tc_003_4` | todo |
| TC-003-5 | AC-03 | B | 제목 하나에 `AC-01 AC-02` | 같은 파일이 두 AC 모두에 있다 | `ev::tc_003_5` | todo |
| TC-003-6 | AC-03 | E | 추적 파일에 커밋하지 않은 변경이 있다 | exit 2, `EVIDENCE ERROR`, 가짜 `npx` 가 테스트를 돌리지 않았다 | `ev::tc_003_6` | todo |
| TC-004-1 | AC-04 | N | 가짜 Playwright 가 AC-02 실패를 보고(exit 1) | exit 1, `EVIDENCE FAIL`, 출력에 `sos:done`, 결과 `status` 가 `FAIL` | `ev::tc_004_1` | todo |
| TC-004-2 | AC-04 | E | 가짜 Playwright 가 웹 서버 시작 오류로 리포트 없이 exit 1 | exit 1, `EVIDENCE FAIL`, 출력에 오류 끝줄 | `ev::tc_004_2` | todo |
| TC-004-3 | AC-04 | E | `SOS_EVIDENCE_TIMEOUT=1`, 가짜 Playwright 가 30초 잠 | 5초 안에 exit 1, `EVIDENCE FAIL`, 자식 프로세스가 남지 않는다 | `ev::tc_004_3` | todo |
| TC-005-1 | AC-05 | N | 가짜 `gh --version` 이 `gh version 2.45.0`, `.tsx` 를 바꿈 | exit 0, 끝 줄에 「건너뜀: gh 2.45.0」, `status` 가 `SKIP`, Playwright 테스트를 돌리지 않았다 | `ev::tc_005_1` | todo |
| TC-005-2 | AC-05 | B | `gh version 2.98.9` | 「건너뜀: gh 2.98.9」 | `ev::tc_005_2` | todo |
| TC-005-3 | AC-05 | B | `gh version 2.99.0` | 건너뛰지 않고 `PASS` | `ev::tc_005_3` | todo |
| TC-005-4 | AC-05 | E | `gh` 가 `PATH` 에 없다 | 「건너뜀: gh 없음」, `SKIP`, exit 0 | `ev::tc_005_4` | todo |
| TC-005-5 | AC-05 | E | `npx --no-install playwright --version` 이 실패 | 「건너뜀: playwright 없음」, `SKIP`, exit 0 | `ev::tc_005_5` | todo |
| TC-005-6 | AC-05 | E | E2E 제목 어디에도 AC ID 가 없다 | 「건너뜀: AC 시나리오 없음」, `SKIP` | `ev::tc_005_6` | todo |
| TC-005-7 | AC-05 | E | 가짜 Playwright 가 `Executable doesn't exist` 를 찍고 실패 | 「건너뜀: 브라우저 없음」, `SKIP`, exit 0 | `ev::tc_005_7` | todo |
| TC-006-1 | AC-06 | N | 스텔스 상태: T1(AC-01) 진행 중, T2(AC-02) 아직. 시나리오는 AC-01·AC-02 둘 다 있다 | 가짜 `npx` 로그의 고르기 인자에 AC-01 만 있고, 결과 `acs` 와 `scope` 에 AC-02 가 없다 | `ev::tc_006_1` | todo |
| TC-006-2 | AC-06 | N | T1 머지됨, T2 진행 중 | AC-01 과 AC-02 둘 다 실행 | `ev::tc_006_2` | todo |
| TC-006-3 | AC-06 | B | T1 초안으로 넘김, T2 진행 중 | AC-02 만 실행 | `ev::tc_006_3` | todo |
| TC-006-4 | AC-06 | B | 스텔스 상태 없음 | 둘 다 실행, `scope` 는 `null` | `ev::tc_006_4` | todo |
| TC-007-1 | AC-07 | N | AC 2개 `PASS` 결과가 있는 HEAD 에서 `body main --summary-file S` | 본문 파일이 S 의 글로 시작하고, 시작·끝 표식이 각각 한 번, `### AC-01`·`### AC-02` 제목과 HEAD 앞 12자가 있다 | `pr::tc_007_1` | todo |
| TC-007-2 | AC-07 | N | `body` 가 낸 인자로 가짜 `gh pr create --body-file … --attach …` | 가짜 로그의 `--attach` 수가 결과의 파일 수와 같고, 저장된 본문 영역에 `https://` 주소만 있고 `./` 참조가 없다 | `pr::tc_007_2` | todo |
| TC-007-3 | AC-07 | B | 결과가 `N/A`, 그리고 `SKIP` | 본문 파일이 S 와 같고 표식이 없다, `--attach` 줄이 없다, exit 0 | `pr::tc_007_3` | todo |
| TC-007-4 | AC-07 | B | S 에 이미 증거 영역이 있다 | 본문 파일의 영역은 하나다 | `pr::tc_007_4` | todo |
| TC-007-5 | AC-07 | E | 결과가 `FAIL` | exit 1, 본문 파일이 생기지 않는다 | `pr::tc_007_5` | todo |
| TC-007-6 | AC-07 | E | 이 HEAD 의 결과가 없다(앞 커밋에만 있다) | exit 1, 「이 커밋의 증거가 없어」 | `pr::tc_007_6` | todo |
| TC-008-1 | AC-08 | N | 커밋 A 의 증거로 PR 을 만든 뒤 커밋 B 를 더하고, 다시 찍지 않은 채 `update main --pr 7` | exit 1, 가짜 `gh` 로그에 `pr edit` 이 없다 | `pr::tc_008_1` | todo |
| TC-008-2 | AC-08 | N | B 에서 `run` 한 뒤 `update main --pr 7` | 가짜 로그에 `pr edit 7 --body-file`, 저장된 본문 영역에 B 의 12자와 새 주소가 있고 A 때의 주소가 하나도 없다, exit 0 | `pr::tc_008_2` | todo |
| TC-008-3 | AC-08 | N | TC-008-2 와 같은 실행, 본문에 영역 위 요약과 영역 아래 글이 있다 | 영역 앞·뒤 글이 `update` 전후로 `cmp` 같다 | `pr::tc_008_3` | todo |
| TC-008-4 | AC-08 | B | PR 본문에 영역이 없다(건너뜀으로 열림) | 본문 끝에 영역이 생기고 앞 글은 그대로다 | `pr::tc_008_4` | todo |
| TC-008-5 | AC-08 | B | B 의 결과가 `SKIP`(playwright 없음) | 영역이 「이 커밋의 증거 없음」과 이유, B 의 12자로 바뀌고 A 때의 주소가 없다 | `pr::tc_008_5` | todo |
| TC-008-6 | AC-08 | E | 본문에 시작 표식만 있고 끝 표식이 없다 | exit 1, `pr edit` 이 없다 | `pr::tc_008_6` | todo |
| TC-009-1 | AC-09 | N | 영역이 결과와 맞고 가짜 `headRefOid` 가 HEAD | `verify main --pr 7` exit 0 | `pr::tc_009_1` | todo |
| TC-009-2 | AC-09 | E | 본문에서 AC-02 의 주소 한 줄을 지움 | exit 1, 출력에 `AC-02` | `pr::tc_009_2` | todo |
| TC-009-3 | AC-09 | E | 가짜 `headRefOid` 가 다른 SHA | exit 1, 출력에 PR 머리가 다르다는 말 | `pr::tc_009_3` | todo |
| TC-009-4 | AC-09 | E | 영역에 `./AC-01-1.png` 참조가 남았다 | exit 1, 출력에 그 파일 | `pr::tc_009_4` | todo |
| TC-009-5 | AC-09 | E | AC-01 아래에 주소가 하나 더 있다(옛 것이 남음) | exit 1, 출력에 `AC-01` | `pr::tc_009_5` | todo |
| TC-009-6 | AC-09 | E | 영역에 결과에 없는 `### AC-03` 이 있다 | exit 1, 출력에 `AC-03` | `pr::tc_009_6` | todo |
| TC-009-7 | AC-09 | E | 가짜 `gh pr view` 가 실패 | exit 2 | `pr::tc_009_7` | todo |
| TC-010-1 | AC-10 | N | `preview/as-is.png`(너비 1024)가 있고 `run --preview-dir` | 가짜 `npx` 환경 로그의 `SOS_EVIDENCE_VIEWPORT_WIDTH` 가 1024, `body` 의 영역에 「바꾸기 전 (as-is)」과 as-is 참조, `--attach` 에 as-is 파일 | `pr::tc_010_1` | todo |
| TC-010-2 | AC-10 | N | as-is 스크린샷이 없다 | 영역의 「바꾸기 전」 아래가 「새 화면」이고 as-is `--attach` 가 없다 | `pr::tc_010_2` | todo |
| TC-010-3 | AC-10 | B | `preview/as-is.AC-02.png` | 그 그림이 `### AC-02` 아래에 붙는다 | `pr::tc_010_3` | todo |
| TC-011-1 | AC-11 | N | 실제 Playwright. `.sos-evidence.json` 의 `mask` 가 `[".private"]`, 화면의 `.private` 안에 `SECRET7Q4X` | 스크린샷과 영상의 모든 프레임에서 글자 인식 결과에 `SECRET7Q4X` 가 없다. 결과에 영상이 있다 | `mask::tc_011_1` | todo |
| TC-011-2 | AC-11 | N | 같은 시나리오, `mask` 없음(대조) | 스크린샷과 프레임 하나 이상에서 `SECRET7Q4X` 가 읽힌다 | `mask::tc_011_2` | todo |
| TC-011-3 | AC-11 | B | 시나리오가 두 번째 문서로 이동하고 거기에도 `.private` 가 있다 | 이동 뒤 구간의 프레임에서도 읽히지 않는다 | `mask::tc_011_3` | todo |
| TC-012-1 | AC-12 | E | `mask` 있음, 가짜 리포트의 AC-01 테스트에 `sos-mask` 첨부가 없다 | AC-01 의 `files` 가 비어 있고 `notes` 에 「가림 적용 안 됨」, `status` 가 `SKIP` | `mask::tc_012_1` | todo |
| TC-012-2 | AC-12 | E | `sos-mask` 가 `{"screenshot": true, "video": false}`, 영상 첨부도 있다 | `files` 에 `sos-evidence` 스크린샷만 있고 영상이 없다, `notes` 에 「영상 뺌: 가림 실패」, `status` 는 `PASS` | `mask::tc_012_2` | todo |
| TC-012-3 | AC-12 | N | `sos-mask` 가 둘 다 `true` | 스크린샷과 영상이 모두 있다. Playwright 자동 스크린샷(`test-finished-1.png`)은 없다 | `mask::tc_012_3` | todo |
| TC-012-4 | AC-12 | B | `.sos-evidence.json` 이 없거나 `mask` 가 빈 목록 | 표식 없이 자동 스크린샷과 영상이 `files` 에 있다 | `mask::tc_012_4` | todo |
| TC-012-5 | AC-12 | E | `.sos-evidence.json` 이 JSON 이 아니다 / `mask` 가 문자열이다 | exit 2, `EVIDENCE ERROR` | `mask::tc_012_5` | todo |
| TC-013-1 | AC-13 | N | 템플릿 파일을 읽는다 | 파일이 있고 `mode: "on"` 스크린샷, `@video` 로 가르는 영상 설정, 「시험용 계정」·「고정 데이터」 주석이 있고 `@playwright/test` 를 불러오지 않는다 | `ev::tc_013_1` | todo |
| TC-013-2 | AC-13 | R | 같은 폴더의 `playwright.config.ts` | sha256 이 테스트에 적어 둔 지금 값과 같다 | `ev::tc_013_2` | todo |
| TC-014-1 | AC-14 | N | `skills/ship/SKILL.md` 의 줄 순서 | 「독립 리뷰」 < 「증거」 < 「겹침 검사」 순으로 단계가 있다 | `wiring::tc_014_1` | todo |
| TC-014-2 | AC-14 | N | 겹침 검사 단계의 글 | 다시 돌릴 범위가 증거 단계 번호까지다(「1~7단계」와 「증거」) | `wiring::tc_014_2` | todo |
| TC-014-3 | AC-14 | N | PR 표와 끝나는 조건 | 표에 `\| 증거 \|` 줄, 끝나는 조건에 증거 결과 문장 | `wiring::tc_014_3` | todo |
| TC-014-4 | AC-14 | N | 증거 단계의 글 | `sos_evidence.py` 의 `run`·`body`·`update`·`verify` 와 `sos:done` 이 모두 나온다 | `wiring::tc_014_4` | todo |
| TC-015-1 | AC-15 | N | `skills/cycle/SKILL.md` 스텔스 2번 | 「증거 단계」가 있고 「만들어 PR 본문에 붙인다」 문장이 없다 | `wiring::tc_015_1` | todo |
| TC-015-2 | AC-15 | N | 스텔스 5번·6번 | 5번에 증거 `SKIP`·「지원 안 함」이면 재시도 없이 초안, 6번 확인 목록에 「증거」 | `wiring::tc_015_2` | todo |
| TC-016-1 | AC-16 | N | `sos_stealth_merge.GATE_CHECKS` 와 `sos_results.CHECK_NAMES` | 둘 다 `evidence` 가 있다 | `wiring::tc_016_1` | todo |
| TC-016-2 | AC-16 | N | 화면을 안 바꾼 HEAD, 미리 만든 결과 없음, `gate` | exit 0, 결과 파일이 `N/A` 로 생긴다 | `wiring::tc_016_2` | todo |
| TC-016-3 | AC-16 | N | `.tsx` 를 바꾼 HEAD, `PASS` 결과, 파일 온전, 가짜 PR 본문이 맞다 | exit 0 | `wiring::tc_016_3` | todo |
| TC-016-4 | AC-16 | E | `.tsx` 를 바꾼 HEAD, 결과 없음 | exit 1, 이유에 `evidence` | `wiring::tc_016_4` | todo |
| TC-016-5 | AC-16 | E | 결과가 `SKIP`, 그리고 `FAIL` | 둘 다 exit 1 | `wiring::tc_016_5` | todo |
| TC-016-6 | AC-16 | E | `.tsx` 를 바꿨는데 손으로 쓴 `N/A` 결과 | exit 1 | `wiring::tc_016_6` | todo |
| TC-016-7 | AC-16 | E | `PASS` 결과인데 기록된 파일 하나가 없다 / 내용이 바뀌었다 | 둘 다 exit 1 | `wiring::tc_016_7` | todo |
| TC-016-8 | AC-16 | E | `PASS` 결과인데 PR 본문에 영역이 없다 | exit 1 | `wiring::tc_016_8` | todo |
| TC-016-9 | AC-16 | N | `check_problems` 를 화면 없는 저장소에서 부른다 | `evidence` 로 생긴 문제가 없다(기존 스텔스 머지가 그대로 된다) | `wiring::tc_016_9` | todo |
| TC-017-1 | AC-17 | N | 가짜 `gh version 2.45.0` 으로 `sos-doctor.py` | 출력에 `2.45.0`, `2.99.0`, 올리는 명령이 있고 exit 0 | `wiring::tc_017_1` | todo |
| TC-017-2 | AC-17 | B | `gh version 2.98.9` / `2.99.0` | 앞은 올리는 명령이 있고 뒤는 없다 | `wiring::tc_017_2` | todo |
| TC-017-3 | AC-17 | E | `gh --version` 출력에 버전이 없다 | 오류 없이 exit 0, 올리는 명령 없음 | `wiring::tc_017_3` | todo |
| TC-017-4 | AC-17 | N | doctor 스킬 문서의 도구 표와 두 스크립트의 최소 버전 | `gh`·`playwright` 줄에 「증거」가 있고, `sos_evidence.py` 와 `sos-doctor.py` 의 최소 버전이 같다 | `wiring::tc_017_4` | todo |
| TC-018-1 | AC-18 | N | `references/verify-compound.md` | 「PR 뒤 판정 도구와 잇기」 제목, `sos:evidence:start`, 결과 파일 자리(`sos/results/`), `done.sh`, 「sos 혼자서도」가 있다 | `wiring::tc_018_1` | todo |
| TC-018-2 | AC-18 | N | `skills/ship/SKILL.md` | 그 절로 가는 링크가 있다 | `wiring::tc_018_2` | todo |
| TC-019-1 | AC-19 | N | `standards/docs/guides/assets/` | `autopilot-flow.excalidraw`·`.svg` 가 없다 | `wiring::tc_019_1` | todo |
| TC-019-2 | AC-19 | R | `grep -r autopilot-flow plugins/` | 걸리는 줄이 없다 | `wiring::tc_019_2` | todo |
| TC-020-1 | AC-20 | N | 수동. 저장소 `sos-evidence-trial-20261224` 의 AC 2개 화면 변경 PR | `verify` exit 0, 영역 SHA 가 PR 머리와 같다, 그림과 영상이 GitHub 에서 보인다 | 수동 확인(`done.sh` 의 `MANUAL AC-20`), 기록은 PR 4 본문 | todo |

## 세어 보기

AC 20개, TC 85개. AC 마다 N 이 1개 이상 있다. 오류 추측으로 더한 것(TC-004-3, TC-005-7, TC-009-6, TC-016-6)은 결정자가 골랐다(DECISIONS D-17).
