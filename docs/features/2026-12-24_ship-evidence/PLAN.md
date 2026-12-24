---
type: plan
project: ShipOrSink
date: 2026-12-24
status: approved
approved_by: 사용자 (2026-12-24 대화 승인, 초안 Fable 5.2)
---

# ship 의 증거 단계 — 구현 계획

## 배경

[사람 PR 검토 줄이기 계획](../../plans/2026-12-19_사람-PR-검토-줄이기-계획.md)의 PR 4 다. PR 1·2·3(결과 기록 공통 모듈, 주석 검사, 린트 규칙)은 머지됐다. `sos_results.py` 가 검사 결과를 `<공용 git 폴더>/sos/results/<HEAD>/<검사>@<기준>.json` 에 남기고, 스텔스 관문은 그 결과가 `PASS` 나 `N/A` 일 때만 통과시킨다. 증거 단계는 이 방식을 그대로 쓴다.

## 목표

브라우저 화면 파일을 바꾼 PR 을 ship 하면 AC 마다 지금 HEAD 에서 찍은 증거가 PR 본문에 붙고, 붙일 수 없으면 표에 이유가 남는다.

## 범위

### 포함

- `plugins/sos/scripts/sos_evidence.py`: 바뀐 파일로 대상인지 가르기, 도구 확인, AC 별 E2E 실행, 결과 기록, 가림, PR 본문 증거 영역 만들기·바꾸기·대조
- 증거 전용 Playwright 설정 템플릿과 가림 픽스처 템플릿
- ship 스킬의 증거 단계, 스텔스 cycle 2번 문구, 스텔스 관문의 `evidence` 검사
- `sos:doctor` 의 `gh` 버전 안내
- 별도 PR 판정 도구 연결 안내 절
- 쓰지 않는 `autopilot-flow.excalidraw`·`.svg` 삭제

### 제외 (BRIEF 합의 기준)

- 네이티브 화면 증거, 백엔드 증거, 자동 머지, 픽셀 비교, `apply.sh` 배포, 릴리스

## 기술 접근

1. **스크립트 하나에 하위 명령 다섯**: `run`(찍기), `body`(새 PR 본문 만들기), `update`(다시 찍은 뒤 본문 바꾸기), `verify`(대조), `gate`(스텔스 관문). 결과는 `sos_results` 의 `evidence` 검사로 남긴다. 기존 검사 스크립트(`comment-check.py`, `lint-rules-check.py`)와 같은 꼴이다
2. **증거 설정은 실행할 때 만든다**: 템플릿을 작업 트리 밖 임시 폴더에 복사하고 환경 변수로 프로젝트 경로를 넘긴다. 프로젝트에 Playwright 설정이 있으면 그것을 읽어 `webServer`·`baseURL` 을 물려받고, 스크린샷·영상·출력 폴더·리포터만 덮는다. 기존 `playwright.config.ts` 템플릿은 어느 bootstrap 도 깔지 않아서, 사용자 저장소에 파일을 쓰는 방식은 맞지 않는다
3. **AC 는 E2E 제목의 ID 로 잇는다**: 제목에 `AC-01` 이 든 테스트가 그 AC 의 시나리오다. 스텔스에서는 `required_acs(state)` 에 든 ID 만 돌린다
4. **올리기는 `gh` 의 참조 바꿔 쓰기를 쓴다**: 본문 파일의 증거 영역에 `![AC-01 1](./AC-01-1.png)` 처럼 로컬 참조를 쓰고 `--body-file` 과 `--attach` 를 한 명령에 준다. `gh` 가 참조를 올린 주소로 바꾼다. 처음은 `gh pr create`, 다시 찍으면 본문을 읽어 영역만 새로 써서 `gh pr edit --body-file --attach` 한 번이다. 본문 끝에 덧붙는 일이 없다
5. **가림은 확인되지 않으면 붙이지 않는다**: 가림 목록이 있으면 픽스처가 스크린샷을 `mask` 로 찍고, 영상에는 가림 스타일을 넣고, 테스트마다 「가림 적용」 표식을 남긴다. 표식이 없으면 그 AC 의 파일을 붙이지 않고, 스타일 넣기가 실패했으면 영상만 뺀다
6. **관문은 다시 찍지 않고 대조한다**: 스텔스 관문은 대상 여부를 스스로 다시 계산하고, `PASS` 면 파일 해시와 PR 본문을 대조한다. E2E 를 다시 돌리지 않는다(관문의 시간 예산 570초 안에 들지 않고, 테스트 통과는 `done.sh` 가 이미 본다)

### 검토한 대안 (기각)

- 증거 설정을 사용자 저장소에 깔기(`apply.sh`): 계획이 「기존 설정은 바꾸지 않는다」고 했고, 깔지 않은 프로젝트가 대부분이라 실행 때 만드는 쪽이 모든 프로젝트에서 돈다
- 올린 뒤 주소를 받아 본문을 따로 고치기(계획 원문): `gh` 가 참조를 바꿔 주므로 한 명령으로 된다. 두 번 고치면 그 사이 본문이 반쯤 바뀐 상태가 생긴다
- SPEC.md 의 AC 목록으로 시나리오 고르기: quick 모드에는 SPEC 이 없다. 제목의 ID 만 쓰면 모든 모드에서 같다
- 관문이 E2E 를 다시 돌리기: 시간 예산을 넘고 `done.sh` 와 겹친다
- 설정만으로 가림(테스트 파일을 안 고치기): Playwright 의 자동 스크린샷은 `mask` 를 받지 않는다(공식 문서의 `screenshot` 옵션은 `mode`·`fullPage`·`omitBackground` 뿐). 그래서 픽스처가 필요하다

## 가설·벤치마크

| 항목 | 내용 |
|---|---|
| 가설 | 브라우저 화면 파일을 바꾼 PR 을 ship 하면 AC 마다 지금 HEAD 에서 찍은 증거가 PR 본문에 붙고, 붙일 수 없으면 표에 이유가 남는다 |
| 기준선 (2026-12-24, 기준 커밋 `83d9801` 뒤 origin/main) | `plugins/sos/scripts/sos_evidence.py` 없음. ship 표 7줄, 증거 줄 0. `GATE_CHECKS` 3개(`comment-check`, `lint-rules`, `stale-branch`). `sos_results.CHECK_NAMES` 에 `evidence` 없음. `sos-doctor.py` 는 `gh` 버전을 견주지 않는다. `standards/docs/guides/assets/` 에 `autopilot-flow.*` 2개. Playwright 템플릿은 `screenshot: "only-on-failure"` |
| 판정 기준 | 계획 문서 판정 ①~⑦. SPEC 의 AC-01~AC-20 이 모두 PASS(AC-20 은 수동). 하나라도 어긋나면 기각 |
| 측정 방법 | `bash docs/features/2026-12-24_ship-evidence/done.sh`(네트워크 없음). ① 은 실제 PR 에서 `sos_evidence.py verify` 출력과 본문을 눈으로 확인 |

계획 문서의 「③ gh 2.45.0」은 그때 이 머신의 버전이었다. 지금은 2.107.0 이라 ③ 은 `gh version 2.45.0` 을 찍는 가짜 `gh` 로 잰다.

## 영향 범위

### 수정 파일

- `plugins/sos/scripts/sos_results.py` — `CHECK_NAMES` 에 `evidence`, `write_result` 에 덧붙일 칸(`extra`)
- `plugins/sos/scripts/sos_stealth_merge.py` — `GATE_CHECKS` 에 `evidence`, 관문이 `sos_evidence.py gate` 를 부른다
- `plugins/sos/scripts/sos-doctor.py` — `gh` 최소 버전과 올리는 명령
- `plugins/sos/skills/ship/SKILL.md` — 증거 단계, 다시 돌릴 범위, 표, 끝나는 조건
- `plugins/sos/skills/cycle/SKILL.md` — 스텔스 2번·5번·6번 문구
- `plugins/sos/skills/doctor/SKILL.md` — 도구 표의 `gh`·`playwright` 줄
- `plugins/sos/references/verify-compound.md` — 「PR 뒤 판정 도구와 잇기」 절
- `scripts/test_changed.py` — 새 테스트 파일 대응(필요하면)
- `scripts/install-dev-tools.sh` — 실제 Playwright 시험 준비물(핀)

### 신규 파일

- `plugins/sos/scripts/sos_evidence.py` — 하위 명령과 찍기
- `plugins/sos/scripts/sos_evidence_pr.py` — 증거 영역 만들기·바꾸기·대조
- `plugins/sos/standards/common/testing-templates/playwright.evidence.config.ts` — 증거 전용 설정
- `plugins/sos/standards/common/testing-templates/evidence-fixture.ts` — 가림 픽스처
- `tests/test-ship-evidence.sh`, `tests/test-ship-evidence-mask.sh`, `tests/test-ship-evidence-pr.sh`, `tests/test-ship-evidence-wiring.sh`, `tests/_evidence_lib.sh`
- `tests/fixtures/evidence-app/` — 실제 Playwright 시험용 작은 정적 화면

### 삭제 파일

- `plugins/sos/standards/docs/guides/assets/autopilot-flow.excalidraw`, `autopilot-flow.svg`

## 리스크

- **ship 단계 번호가 하나씩 밀린다**(겹침 7 → 8, PR 8 → 9). 번호를 가리키는 문서·테스트(`tests/test-stale-branch.sh`, `test-design-preview.sh`, cycle 「스텔스」)를 함께 고친다
- **`gh --attach` 의 영상 참조 모양**을 도움말만으로는 알 수 없다(「영상은 재생기로 보인다」뿐). 가짜 `gh` 는 「참조를 주소로 바꾼다」만 흉내 낸다. 실제 모양은 판정 ① 에서 확인하고, 다르면 `sos_evidence_pr.py` 의 영역 문법과 `verify` 를 맞춘다
- **임시 폴더의 설정 파일이 프로젝트 모듈을 못 찾을 수 있다**. 그래서 템플릿은 `@playwright/test` 를 불러오지 않고 객체만 내보내며, 프로젝트 설정의 상대 경로(`testDir`, `webServer.cwd`)는 프로젝트 폴더 기준 절대 경로로 바꾼다. T1 에서 실제 Playwright 로 한 번 확인한다
- **글자 인식이 거짓 통과할 수 있다**. 가림 없는 대조 실행에서 표본 문자열이 읽히는지를 같은 시험에서 먼저 확인한다
- **Playwright 버전과 깔린 브라우저가 안 맞을 수 있다**. 시험용 `@playwright/test` 는 핀하고 `install-dev-tools.sh` 가 그 판의 chromium 을 깐다
- **스크립트 크기**: 파일 800줄·함수 50줄 한도. 찍기와 PR 영역을 두 파일로 나눈다

## 가정 사항

- 화면 AC 의 E2E 제목에 AC ID 가 있다. 없으면 「건너뜀: AC 시나리오 없음」이고, ID 를 넣는 일은 그 프로젝트의 `sos:tc`·`sos:build` 몫이다
- 가림을 쓰는 프로젝트는 `evidence-fixture.ts` 를 E2E 폴더에 복사해 `test` 를 거기서 불러온다. 가림을 안 쓰면 아무것도 복사하지 않아도 된다
- 버전 올리기와 CHANGELOG 는 머지·릴리스 절차(`CLAUDE.md` 「릴리스」)가 맡는다
