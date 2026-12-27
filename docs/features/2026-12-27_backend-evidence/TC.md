---
type: spec
project: ShipOrSink
date: 2026-12-27
status: approved
approved_by: 사용자 (2026-12-27 대화 승인, D1 추천대로)
---

# ship 의 백엔드 증거 — 테스트 케이스

[SPEC.md](SPEC.md) 의 AC 마다 뽑았다. 종류는 N 정상, B 경계, E 오류, R 회귀다. 테스트 위치는 `파일::함수` 이고 함수 이름에 TC 번호가 들어 있다. 파일 이름 줄임은 아래와 같다. 「가짜」는 시험 저장소에 커밋한 가짜 `effects.sh` 와, 화면 증거 시험의 가짜 `gh`(`tests/_evidence_lib.sh`)다.

- `fx` = `tests/test-ship-effects.sh`
- `deps` = `tests/test-ship-effects-deps.sh`
- `trace` = `tests/test-ship-effects-trace.sh`
- `tpl` = `tests/test-ship-effects-templates.sh`
- `wire` = `tests/test-ship-effects-wiring.sh`

| TC ID | AC | 종류 | 입력/조건 | 기대 결과 | 테스트 위치 | 상태 |
|---|---|---|---|---|---|---|
| TC-001-1 | AC-01 | N | `README.md` 만 바꾼 브랜치, 가짜 `effects.sh` 있음, `run main` | exit 0, 끝 줄 `EFFECTS N/A`, 결과 `status` 가 `N/A`, 가짜 호출 로그가 비어 있다 | `fx::tc_001_1` | todo |
| TC-001-2 | AC-01 | B | `src/Button.tsx` 만 바꿈 | `N/A`, 호출 로그 비어 있음 | `fx::tc_001_2` | todo |
| TC-001-3 | AC-01 | B | 커밋이 기준과 같다(바뀐 파일 없음) | `N/A` | `fx::tc_001_3` | todo |
| TC-002-1 | AC-02 | N | `src/api.py` 만 바꿈 | `N/A` 가 아니다 | `fx::tc_002_1` | todo |
| TC-002-2 | AC-02 | N | `server/app.ts` 만, `db/001_init.sql` 만 바꾼 두 경우 | 둘 다 `N/A` 가 아니다 | `fx::tc_002_2` | todo |
| TC-002-3 | AC-02 | B | `tests/test_api.py`, `src/api.test.ts`, `pkg/api_test.go`, `conftest.py` 만 바꿈 | `N/A` | `fx::tc_002_3` | todo |
| TC-002-4 | AC-02 | B | `src/old.py` 를 지우기만 함 | `N/A` 가 아니다 | `fx::tc_002_4` | todo |
| TC-003-1 | AC-03 | N | `src/api.py` 를 바꿨고 `effects.sh` 가 없다 | exit 0, 끝 줄과 `details` 에 「건너뜀: effects.sh 없음」, `status` 는 `SKIP` | `fx::tc_003_1` | todo |
| TC-003-2 | AC-03 | N | `--list` 가 `smoke`, `AC-x 오타` 만 낸다 | 「건너뜀: AC 시나리오 없음」, `SKIP` | `fx::tc_003_2` | todo |
| TC-003-3 | AC-03 | B | 설정 `effects.script` 가 `tools/fx.sh` 이고 그 파일이 있다 | 그 스크립트가 불린다(호출 로그) | `fx::tc_003_3` | todo |
| TC-004-1 | AC-04 | N | 시나리오 `AC-01 주문 만들기`, `AC-02 주문 취소`. 변경 전·후 가짜가 `response.status` 200→201, `db_rows.orders[0].state` `new`→`paid` 를 낸다 | exit 0, `EFFECTS PASS`, 결과 `acs` 에 두 ID, AC-01 의 `rows` 에 `response`·`status`·200·201 줄과 `events` 「차이 없음」 줄 | `fx::tc_004_1` | todo |
| TC-004-2 | AC-04 | N | TC-004-1 과 같은 실행 | 호출 로그의 현재 폴더가 작업 트리 밖이고 `SOS_EFFECTS_SIDE` 가 `base` 한 번·`head` 한 번씩이다. 실행 뒤 `git status --porcelain` 이 비어 있다 | `fx::tc_004_2` | todo |
| TC-004-3 | AC-04 | B | 시나리오 이름 하나에 `AC-01 AC-02` | 두 AC 모두에 그 시나리오 결과 | `fx::tc_004_3` | todo |
| TC-004-4 | AC-04 | B | 시나리오 `AC-10 …` 하나뿐 | `acs` 에 `AC-10` 만 | `fx::tc_004_4` | todo |
| TC-004-5 | AC-04 | E | 추적 파일에 커밋하지 않은 변경 | exit 2, `EFFECTS ERROR`, 호출 로그 비어 있음 | `fx::tc_004_5` | todo |
| TC-005-1 | AC-05 | N | 가짜가 매번 새 시각(`created_at`, ISO 글)과 새 UUID 를 낸다. 같은 HEAD 에서 `run` 을 두 번 | 두 결과의 `acs[].effects.head` 가 바이트 단위로 같고, 시각 자리는 `<시각>`, UUID 자리는 `<ID-1>` 처럼 나온다 | `fx::tc_005_1` | todo |
| TC-005-2 | AC-05 | N | 변경 전·후가 시각·UUID·숫자 `id` 만 다르다 | 네 칸 모두 「차이 없음」 | `fx::tc_005_2` | todo |
| TC-005-3 | AC-05 | B | 같은 UUID 가 `orders[0].id` 와 `events[0].order_id` 에 나온다 | 두 자리가 같은 `<ID-n>` | `fx::tc_005_3` | todo |
| TC-005-4 | AC-05 | B | `db_rows.orders` 의 줄 순서가 실행마다 뒤집힌다 | 두 번의 결과가 같다 | `fx::tc_005_4` | todo |
| TC-006-1 | AC-06 | N | HEAD 쪽 시나리오가 exit 3 | exit 1, `EFFECTS FAIL`, 출력에 `sos:done`, `status` 가 `FAIL` | `fx::tc_006_1` | todo |
| TC-006-2 | AC-06 | E | HEAD 쪽 출력이 JSON 이 아니다 / `events` 열쇠가 없다 | 두 경우 모두 `FAIL` | `fx::tc_006_2` | todo |
| TC-006-3 | AC-06 | E | `SOS_EFFECTS_TIMEOUT=2`, 가짜가 10초 잔다 | `FAIL` 과 「시간 한도」 | `fx::tc_006_3` | todo |
| TC-006-4 | AC-06 | B | 변경 전 커밋에 `effects.sh` 가 없다 | `PASS`, 그 AC 의 `base_state` 가 `없음` | `fx::tc_006_4` | todo |
| TC-006-5 | AC-06 | B | 변경 전 쪽 시나리오만 exit 1 | `PASS`, `base_state` 가 `실패` | `fx::tc_006_5` | todo |
| TC-006-6 | AC-06 | B | HEAD 출력의 `outbound_http` 가 `null` | `FAIL` 이 아니다 | `fx::tc_006_6` | todo |
| TC-007-1 | AC-07 | N | 설정 `effects.mask` 에 `email`, 가짜가 `"email": "secret-sample-1@x.test"` 와 `headers.Authorization: "Bearer tok-sample-2"` 를 낸다 | 결과 폴더 전체 `grep -r` 에 두 표본이 없고, 그 자리는 `<가림>` | `fx::tc_007_1` | todo |
| TC-007-2 | AC-07 | N | 가린 값만 변경 전·후가 다르다 | 그 경로의 줄이 `masked: true` 이고 값이 없다 | `fx::tc_007_2` | todo |
| TC-007-3 | AC-07 | E | 설정 `effects` 에 모르는 열쇠 / `mask` 가 문자열 | exit 2, `EFFECTS ERROR` | `fx::tc_007_3` | todo |
| TC-007-4 | AC-07 | R | 설정에 `effects` 가 있어도 화면 증거 `sos_evidence.py run` 이 `ERROR` 를 내지 않는다 | 화면 쪽 `N/A` | `fx::tc_007_4` | todo |
| TC-008-1 | AC-08 | N | 스텔스 상태: T1 머지(AC-01), T2 진행(AC-02), T3 대기(AC-03). 시나리오 AC-01·02·03 | 호출 로그와 결과 `acs` 에 AC-01·AC-02 만, `scope` 가 `["AC-01","AC-02"]` | `fx::tc_008_1` | todo |
| TC-008-2 | AC-08 | B | 스텔스 없음 | 세 AC 모두 | `fx::tc_008_2` | todo |
| TC-009-1 | AC-09 | N | Python: HEAD 에서 `app/orders.py` 에 `from app import payments` 를 더함 | `deps.new` 가 `[["app/orders.py","app/payments.py"]]` 하나, `mermaid` 의 `linkStyle` 이 그 화살표 번호 하나만 강조 | `deps::tc_009_1` | todo |
| TC-009-2 | AC-09 | N | TypeScript: `import { x } from './util'`, `require('../lib/db')` 를 더함 | 두 화살표가 새 의존 | `deps::tc_009_2` | todo |
| TC-009-3 | AC-09 | N | Kotlin: `package app.orders` 파일에 `import app.payments.Gateway` 를 더함 | `["app.orders","app.payments"]` | `deps::tc_009_3` | todo |
| TC-009-4 | AC-09 | B | `import os`, `import express from 'express'` 만 더함 | `deps.new` 비어 있고 「새로 생긴 의존 없음」 | `deps::tc_009_4` | todo |
| TC-009-5 | AC-09 | B | 옛 의존 `app/orders.py → app/db.py` 가 그대로 있다 | 그림에 그 화살표는 있지만 강조 번호에 없다 | `deps::tc_009_5` | todo |
| TC-009-6 | AC-09 | B | `effects.sh` 없음(SKIP) | 결과에 `deps` 가 있다 | `deps::tc_009_6` | todo |
| TC-010-1 | AC-10 | N | 가짜가 OTLP JSON 스팬을 쓴다: `api` 루트, 자식 `payments` `charge`, 자식 `ledger` `write`(시작 순서대로) | AC 의 `trace.mermaid` 에 `participant api`, `api->>payments: charge`, `payments->>ledger: write` 가 이 순서로 있다 | `trace::tc_010_1` | todo |
| TC-010-2 | AC-10 | N | 단순 목록 꼴 스팬 | TC-010-1 과 같은 화살표 | `trace::tc_010_2` | todo |
| TC-010-3 | AC-10 | B | 스팬 파일을 쓰지 않음 | `trace.state` 가 `없음`, 절에 「N/A: OpenTelemetry 없음」 | `trace::tc_010_3` | todo |
| TC-010-4 | AC-10 | E | 스팬 파일이 깨진 JSON | `trace.state` 가 `깨짐`, 결과 `status` 는 `PASS` 그대로 | `trace::tc_010_4` | todo |
| TC-010-5 | AC-10 | B | 같은 서비스 안의 자식 스팬, 이름에 `;` | 같은 서비스 화살표는 없고, `;` 는 그림 문법을 깨지 않는 글자로 바뀐다 | `trace::tc_010_5` | todo |
| TC-010-6 | AC-10 | E | 꼴이나 타입이 틀린 스팬(숫자 목록, 문자열, 모르는 객체, 이름이 숫자, 시작이 글, OTLP 속 타입, `NaN`) 7개와 맞는 스팬 1개 | 틀린 7개만 `깨짐`, 맞는 것은 그림, `run` 은 멈추지 않고 `PASS` | `trace::tc_010_6` | todo |
| TC-010-7 | AC-10 | E | 20만 겹 중첩 JSON, 9 MiB 스팬 파일 | 둘 다 `깨짐`, `run` 은 `PASS` | `trace::tc_010_7` | todo |
| TC-010-8 | AC-10 | E | 서비스·스팬 이름에 줄바꿈·`;`·`#`·`%%`·`"`·`-->`·`<>`, 예약어 서비스 `end`·`participant`, 빈 이름 | 그림이 참여자 줄과 `->>` 줄만으로 읽히고, 이름은 그대로 보이며(엔티티 코드), 빈 이름은 「(이름 없음)」 | `trace::tc_010_8` | todo |
| TC-010-9 | AC-10 | E | 이름에 `token=…`·시각·UUID, 속성에 `password` | 그림에 `token=<가림>`·`<시각>`·`<ID>`, 결과 폴더와 출력에 비밀 값 없음 | `trace::tc_010_9` | todo |
| TC-010-10 | AC-10 | B | 부모 고리, 없는 부모, 같은 시작 시각(파일 순서), base64 ID, 줄마다 OTLP(JSONL), 중복 span_id | 고리는 화살표 둘로 끝나고, 없는 부모는 화살표 없음, 같은 시각은 파일 순서, base64·JSONL 은 화살표, 중복은 `깨짐` | `trace::tc_010_10` | todo |
| TC-011-1 | AC-11 | N | 템플릿 폴더 | `python/`, `typescript/`, `kotlin/` 에 `effects.sh` 와 하네스, 폴더의 `README.md` 가 있다 | `tpl::tc_011_1` | todo |
| TC-011-2 | AC-11 | N | 세 `effects.sh` | `bash -n` 통과, 본문에 `--list` 처리가 있다. 버전은 `# renovate:` 주석을 단 `*_VERSION` 줄에만 있고 `tests/pins.bats`·Renovate 가 그 파일을 읽는다. Python·TypeScript 는 컨테이너 없이 `--list` 가 AC ID 든 이름 둘 이상을 내고, 없는 시나리오·인자 없음은 stdout 없이 exit≠0 | `tpl::tc_011_2` | todo |
| TC-011-3 | AC-11 | N | Python 하네스 | `python3 -m py_compile` 통과, `testcontainers`·`__admin/requests`·시험용 데이터 주석이 있다. 순수 함수를 미리 만든 자료로 돌리면: WireMock 기록이 오래된 것부터 `outbound_http` 가 되고 인증 헤더 값이 없다, 깨진 기록에도 예외가 없다, 효과 JSON 이 `check_shape`·`prepare` 를 통과한다, DB 값이 JSON 이 되고 이상한 표 이름은 거절한다, 스팬이 `sos_effects_trace` 가 읽는 꼴(`api->>payments`)로 쓰인다 | `tpl::tc_011_3` | todo |
| TC-011-4 | AC-11 | N | TypeScript·Kotlin 하네스 | `testcontainers`·`__admin/requests`·시험용 데이터 주석·`KafkaContainer`·Postgres·`SOS_EFFECTS_SPANS` 가 있다. TypeScript 순수 함수(`outboundFromJournal`·`buildEffects`)를 node 로 돌린 효과 JSON 이 `check_shape` 를 통과하고 인증 헤더 값이 없다 | `tpl::tc_011_4` | todo |
| TC-011-5 | AC-11 | N | `README.md` | `--list`, `SOS_EFFECTS_SIDE`, `SOS_EFFECTS_SPANS`, `SOS_EFFECTS_REPO`, 네 열쇠, 종료 코드를 적었다 | `tpl::tc_011_5` | todo |
| TC-012-1 | AC-12 | N | 효과 `PASS`, 화면 `N/A`. `body` | 본문 파일의 영역에 `## 백엔드 증거` 정확히 하나, `## 화면 증거` 없음, AC 표와 `mermaid` 블록 | `wire::tc_012_1` | todo |
| TC-012-2 | AC-12 | N | 효과 `PASS`, 화면 `PASS` | 영역 안 화면 절 뒤에 백엔드 절, 화면 `--attach` 인자는 그대로 | `wire::tc_012_2` | todo |
| TC-012-3 | AC-12 | N | 효과 `SKIP`(effects.sh 없음) | 백엔드 절에 이유 줄과 의존 그래프 | `wire::tc_012_3` | todo |
| TC-012-4 | AC-12 | B | 효과 `N/A` 또는 결과 없음, 화면 `N/A` | 영역이 없다(요약만) | `wire::tc_012_4` | todo |
| TC-012-5 | AC-12 | N | `body` 로 만든 본문을 가짜 PR 로 두고 `verify` | exit 0 | `wire::tc_012_5` | todo |
| TC-012-6 | AC-12 | E | 가짜 PR 본문 표의 한 칸을 고침 | `verify` exit 1, 「백엔드 증거 절이 효과 결과와 달라」 | `wire::tc_012_6` | todo |
| TC-012-7 | AC-12 | N | 커밋을 더하고 두 증거를 다시 기록한 뒤 `update` | 새 SHA 의 백엔드 절, 영역 밖 글 바이트 단위 그대로, `verify` exit 0 | `wire::tc_012_7` | todo |
| TC-012-8 | AC-12 | E | 효과 `FAIL` | `body` exit 1, 본문 파일 없음 | `wire::tc_012_8` | todo |
| TC-012-9 | AC-12 | E | 효과 값과 스팬 이름에 `\|`, 줄바꿈, ```` ``` ````, `~~~`, 끝 표식, `## 백엔드 증거`, HTML 태그 | 표식·제목이 하나씩, 펜스가 짝지어 있고 HTML 태그는 글로 나온다, `verify` exit 0 | `wire::tc_012_9` | todo |
| TC-012-10 | AC-12 | E | 가림 열쇠 `password` 의 표본 값 / 손으로 깨뜨린 결과(`acs` 가 목록 아닌 것) | 본문에 표본 없음·`<가림>` 표시 / `body` exit 1, Traceback 없음 | `wire::tc_012_10` | todo |
| TC-013-1 | AC-13 | N | 백엔드 변경, 효과 `PASS`, 본문 절 일치 | `gate` exit 0 | `wire::tc_013_1` | todo |
| TC-013-2 | AC-13 | E | 결과 없음 / `FAIL` / 「AC 시나리오 없음」 `SKIP` / 손으로 쓴 `N/A` / 절 불일치 | 다섯 경우 모두 `gate` exit 1 과 이유 | `wire::tc_013_2` | todo |
| TC-013-3 | AC-13 | N | 백엔드 변경 없음, 결과 없음 | `gate` exit 0, `N/A` 결과가 생긴다 | `wire::tc_013_3` | todo |
| TC-013-4 | AC-13 | N | HEAD 에 `effects.sh` 없음, 「effects.sh 없음」 `SKIP` | `gate` exit 0 | `wire::tc_013_4` | todo |
| TC-013-5 | AC-13 | E | HEAD 에 `effects.sh` 가 있는데 「effects.sh 없음」 `SKIP` 을 손으로 씀 | `gate` exit 1 | `wire::tc_013_5` | todo |
| TC-013-6 | AC-13 | N | `sos_stealth_merge.check_problems` 가 `effects` 를 부른다(효과 FAIL 결과) | 문제 목록에 `effects:` 줄 | `wire::tc_013_6` | todo |
| TC-014-1 | AC-14 | N | `CHECK_NAMES`, `GATE_CHECKS` | 둘 다 `effects` 를 갖는다 | `wire::tc_014_1` | todo |
| TC-014-2 | AC-14 | N | ship `SKILL.md` | `sos_effects.py run`, 표의 「백엔드 증거」 줄, 끝나는 조건의 효과 결과, `backend-evidence.md` 링크 | `wire::tc_014_2` | todo |
| TC-014-3 | AC-14 | N | cycle `SKILL.md` 스텔스 절 | 관문 확인 목록에 백엔드 증거 | `wire::tc_014_3` | todo |
| TC-014-4 | AC-14 | N | `references/backend-evidence.md` | 스크립트 약속(`--list`·환경 변수 셋·네 열쇠), 설정 열쇠(`script`·`mask`·`volatile`), 상태 다섯 가지 | `wire::tc_014_4` | todo |
| TC-015-1 | AC-15 | N | 일회용 비공개 저장소의 실제 PR(사람 확인) | `verify` exit 0, 표에 실제 차이, 재기록 차이 0, Mermaid 가 그려짐 | MANUAL | todo |
| TC-016-1 | AC-16 | R | 화면 증거 시험 넷(가짜 모드) | 모두 exit 0 | `done.sh` AC-16 줄 | todo |
