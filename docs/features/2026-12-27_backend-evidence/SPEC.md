---
type: spec
project: ShipOrSink
date: 2026-12-27
status: approved
approved_by: 사용자 (2026-12-27 대화 승인, D1 추천대로)
---

# ship 의 백엔드 증거 — 기능 명세

기능 폴더 `docs/features/2026-12-27_backend-evidence/`. 범위의 정본은 [계획 문서](../../plans/2026-12-19_사람-PR-검토-줄이기-계획.md)의 「빈칸 3-2 / PR 5」다. 괄호 안의 ①~⑦ 은 그 문서 「가설과 검증 (빈칸 3-2, PR 5)」의 판정 번호다. 결정과 이유는 [DECISIONS.md](DECISIONS.md) 에 있다.

## 낱말

- **백엔드 파일**: 확장자가 `.py`, `.ts`, `.mts`, `.cts`, `.js`, `.mjs`, `.cjs`, `.kt`, `.kts`, `.java`, `.go`, `.rs`, `.rb`, `.php`, `.cs`, `.scala`, `.ex`, `.exs`, `.sql` 인 파일. 브라우저 화면 파일과 네이티브 화면 파일(화면 증거 SPEC 의 정의)은 빼고, 테스트 파일도 뺀다
- **테스트 파일**: 이름에 `.test.`·`.spec.`·`_test.` 이 있거나, 이름이 `test_` 로 시작하는 `.py` 이거나 `conftest.py` 이거나, 경로의 폴더 하나가 `test`·`tests`·`__tests__`·`e2e` 인 파일
- **효과 기록 스크립트**: 프로젝트가 저장소 루트에 두는 `effects.sh`(설정 `effects.script` 로 바꿀 수 있다). `--list` 로 시나리오 이름을 한 줄에 하나씩 내고, `<시나리오>` 로 그 시나리오의 효과를 JSON 하나로 낸다
- **효과 JSON**: 열쇠 네 개 `response`, `db_rows`, `events`, `outbound_http` 를 가진 JSON 객체
- **효과 결과**: `sos_results` 자리(`<공용 git 폴더>/sos/results/<HEAD>/effects@<기준>.json`)의 기록. 상태는 `PASS`·`FAIL`·`SKIP`·`ERROR`·`N/A`
- **백엔드 증거 절**: PR 본문 증거 영역(`<!-- sos:evidence:start -->` ~ `<!-- sos:evidence:end -->`) 안의 `## 백엔드 증거` 부터 영역 끝까지

## 기능 요구사항

- FR-01: 바뀐 파일을 보고 백엔드 증거 대상인지 가른다
- FR-02: 변경 전(merge-base)과 후(HEAD) 커밋에서 AC 시나리오마다 효과를 기록하고, 고정 글자로 바꾸고, 가리고, 차이를 낸다
- FR-03: 모듈 import 관계를 전후로 비교해 새 의존을 강조한 그림을 만든다
- FR-04: OpenTelemetry 스팬을 시퀀스 그림으로 바꾼다
- FR-05: Python, TypeScript, Kotlin 예시 템플릿을 둔다
- FR-06: PR 본문 증거 영역, 스텔스 머지 관문, ship·cycle 스킬 문서에 잇는다

## 비기능 요구사항

- NFR-01: 백엔드 증거 단계는 작업 트리의 추적 파일을 바꾸지 않는다. 효과는 작업 트리 밖에 뽑아낸 두 커밋의 사본에서 돌린다
- NFR-02: 새 파이썬·셸 파일은 800줄, 함수는 50줄을 넘지 않는다. 파이썬 파일 첫 줄 규칙과 기존 스크립트(`sos_evidence*.py`)의 꼴을 따른다
- NFR-03: 테스트는 `tests/` 에 두고 네트워크와 컨테이너 없이 돈다(가짜 `effects.sh`). 공개 저장소라 개인 경로·비공개 이름을 넣지 않는다
- NFR-04: 화면 증거의 기존 동작은 바뀌지 않는다. 기존 시험 `tests/test-ship-evidence*.sh` 가 그대로 통과한다

## Acceptance Criteria

### T1 효과 기록

- [ ] AC-01: 백엔드 파일을 바꾸지 않은 브랜치에서 `sos_effects.py run <기준>` 을 돌리면 exit 0 이고, 마지막 줄이 `EFFECTS N/A` 로 시작하고, 효과 결과의 상태가 `N/A` 이고, `effects.sh` 는 한 번도 실행되지 않는다. 화면 파일만 바꾼 브랜치와 아무 파일도 안 바꾼 브랜치가 여기에 든다. (③)
- [ ] AC-02: 백엔드 파일의 경계가 낱말 정의대로다. `src/api.py`·`server/app.ts`·`db/001_init.sql` 하나만 바꿔도 대상이다. `tests/test_api.py`·`src/api.test.ts`·`pkg/api_test.go`·`conftest.py`·`README.md`·`src/Button.tsx` 만 바꾸면 `N/A` 다. 백엔드 파일을 지우기만 해도 대상이다.
- [ ] AC-03: 백엔드 파일을 바꿨는데 기록할 수 없으면 `run` 은 exit 0 이고 상태 `SKIP` 과 이유를 남긴다. 효과 기록 스크립트가 HEAD 에 없으면 「건너뜀: effects.sh 없음」, `--list` 에 AC ID 가 든 시나리오가 없으면 「건너뜀: AC 시나리오 없음」이다. (②)
- [ ] AC-04: 백엔드 파일을 바꿨고 `--list` 에 AC ID 가 든 시나리오가 둘이면, `run` 은 두 시나리오를 변경 전과 후 커밋에서 한 번씩 돌린다. 두 커밋 모두 작업 트리 밖 사본에서 돌고, 실행 뒤 `git status --porcelain` 은 비어 있다. exit 0·`EFFECTS PASS` 이고, 효과 결과에 AC 마다 시나리오 이름과 네 칸(`response`, `db_rows`, `events`, `outbound_http`)별 차이 줄이 있다. 바뀐 칸은 자리·바꾸기 전 값·바꾼 뒤 값을 갖고, 안 바뀐 칸은 「차이 없음」 한 줄이다. 커밋하지 않은 변경이 있으면 돌리지 않고 exit 2 다. (①)
- [ ] AC-05: 시각(ISO 8601 날짜·시각 글, 이름이 `_at`·`At`·`timestamp`·`time`·`date` 로 끝나는 열쇠의 값)은 `<시각>` 으로, UUID 와 이름이 `id`·`_id`·`Id`·`ID` 로 끝나는 열쇠의 값은 처음 나온 순서대로 `<ID-1>`, `<ID-2>` … 로 바뀐다. 같은 값은 같은 글자가 된다. 그래서 시각과 ID 만 매번 다른 시나리오를 같은 커밋에서 두 번 기록하면 두 기록이 바이트 단위로 같고, 전후 비교의 네 칸이 모두 「차이 없음」이다. `db_rows` 의 표마다 줄 순서는 기록에 따라 달라지지 않는다. (①)
- [ ] AC-06: 바꾼 뒤 커밋에서 시나리오가 0 이 아닌 코드로 끝나거나, 출력이 JSON 객체가 아니거나, 네 열쇠 가운데 하나라도 없거나, 시간 한도(`SOS_EFFECTS_TIMEOUT`, 기본 900초)를 넘기면 `run` 은 exit 1·`EFFECTS FAIL` 이고, 출력이 `sos:done` 으로 돌아가라고 말하고, 효과 결과의 상태는 `FAIL` 이다. 변경 전 커밋에 효과 기록 스크립트나 그 시나리오가 없으면 그 AC 의 바꾸기 전 값은 「변경 전 없음」이고, 변경 전 실행이 실패하면 「변경 전 실패」이며, 둘 다 FAIL 이 아니다. (②)
- [ ] AC-07: 설정 `.sos-evidence.json` 의 `effects.mask` 에 적은 열쇠 이름과 기본 목록(`authorization`, `cookie`, `set-cookie`, `password`, `token`, `secret`, `api_key`, 대소문자 무시)의 값은 효과 결과와 결과 폴더의 어느 파일에도 남지 않고 `<가림>` 으로 나온다. 가린 값이 바뀌었으면 차이 줄은 「가린 값이 바뀌었어」로만 나온다. 설정이 깨졌으면(모르는 열쇠, 틀린 타입) exit 2 다. (⑦)
- [ ] AC-08: 스텔스가 돌고 있으면 `run` 은 이미 머지한 작업과 지금 작업의 AC 시나리오만 돌린다. 아직 하지 않은 작업과 초안으로 넘긴 작업의 AC 는 `effects.sh` 호출에도 효과 결과에도 없다. 스텔스가 아니면 AC ID 가 든 시나리오를 모두 돌린다. (⑥)

### T2 의존 그래프

- [ ] AC-09: 백엔드 파일을 바꾼 `run` 의 효과 결과에 의존 그래프가 있다. 저장소 안 모듈끼리의 import(Python `import`·`from`, TypeScript·JavaScript 의 상대 경로 `import`·`require`, Kotlin·Java 의 `package` 와 `import`)를 변경 전과 후 커밋에서 뽑는다. 새 import 하나를 더하면 그 화살표 하나만 새 의존으로 표시되고 옛 의존은 표시되지 않는다. 그림(Mermaid `flowchart`)에서 새 화살표만 강조 색이다. 새 의존이 없으면 그림 대신 「새로 생긴 의존 없음」이다. 저장소 밖 패키지(`import os`, `import express`)는 화살표가 되지 않는다. 효과 기록 스크립트가 없어 SKIP 이어도 의존 그래프는 있다. (⑤)

### T3 트레이스 흐름 그림

- [ ] AC-10: 효과 기록 스크립트가 바꾼 뒤 커밋의 시나리오에서 환경 변수 `SOS_EFFECTS_SPANS` 가 가리키는 파일에 스팬 JSON(OTLP JSON 또는 `[{service, name, span_id, parent_id, start}]` 목록)을 쓰면, 효과 결과의 그 AC 에 Mermaid `sequenceDiagram` 이 있다. 참여자는 스팬의 서비스 이름이고, 다른 서비스의 자식 스팬마다 부모 서비스에서 자식 서비스로 가는 화살표가 시작 시각 순서대로 그 스팬 이름을 달고 있다. 스팬 파일이 없거나 비었으면 「N/A: OpenTelemetry 없음」이다. 스팬 파일이 깨졌으면 그 AC 에 「스팬을 읽지 못했어」가 적히고 상태는 바뀌지 않는다. (④)

### T4 예시 템플릿

- [ ] AC-11: `plugins/sos/standards/common/testing-templates/effects/` 아래 `python/`, `typescript/`, `kotlin/` 에 각각 `effects.sh` 와 시나리오를 돌려 효과 JSON 을 내는 하네스가 있다. 하네스는 Testcontainers 로 DB(와 TypeScript·Kotlin 은 Kafka 또는 시험용 구독자)를 띄우고, WireMock 요청 기록(`GET /__admin/requests`)에서 `outbound_http` 를 만들고, 시험용 데이터만 쓰라는 주석이 있다. `effects.sh` 는 `bash -n` 을 통과하고 `--list` 와 시나리오 이름을 받는다. Python 하네스는 `python3 -m py_compile` 을 통과한다. 같은 폴더의 `README.md` 가 효과 기록 스크립트 약속(입력·출력·환경 변수·종료 코드)을 적는다.

### T5 연결

- [ ] AC-12: 효과 결과가 `PASS` 나 `SKIP` 인 HEAD 에서 `sos_evidence.py body <기준> --summary-file <파일>` 을 돌리면 증거 영역 안에 `## 백엔드 증거` 절이 정확히 하나 있다. 절에는 효과 기록 표(AC 마다), 의존 그래프, 트레이스 그림이 있고, `SKIP` 이면 표 자리에 이유가 있다. 화면 결과가 `N/A` 여도 영역이 생기고 그 안에 백엔드 증거 절만 있다. 효과 결과가 `N/A` 거나 없으면 백엔드 증거 절은 없다. `verify` 는 본문의 백엔드 증거 절이 효과 결과로 다시 만든 절과 글자 단위로 같을 때만(줄바꿈 `\r\n` 은 `\n` 으로 보고) exit 0 이고, 표 한 칸을 고치면 exit 1 이고 「백엔드 증거 절이 효과 결과와 달라」를 말한다. `update` 는 화면 절과 백엔드 증거 절을 함께 바꾸고 영역 밖의 글은 그대로 둔다. 효과 결과가 `FAIL` 이면 `body` 는 exit 1 이고 본문 파일을 만들지 않는다.
- [ ] AC-13: 스텔스 머지 관문(`merge-ok`)은 백엔드 파일을 바꾼 HEAD 에서 효과 결과가 `PASS` 이고 PR 본문의 백엔드 증거 절이 맞을 때만 `effects` 를 통과시킨다. 결과가 없거나, `FAIL`·`ERROR` 거나, 「건너뜀: AC 시나리오 없음」 `SKIP` 이거나, 손으로 쓴 `N/A` 거나, 절이 다르면 막고 이유를 낸다. 백엔드 파일을 바꾸지 않은 HEAD 는 미리 만든 결과가 없어도 통과한다. HEAD 에 효과 기록 스크립트가 정말 없을 때의 「건너뜀: effects.sh 없음」 `SKIP` 은 통과한다 — 효과 기록 스크립트가 있는데 이 이유를 쓴 결과는 막는다. (⑥)
- [ ] AC-14: `sos_results.CHECK_NAMES` 와 `sos_stealth_merge.GATE_CHECKS` 에 `effects` 가 있다. `sos:ship` 스킬 문서의 증거 단계가 `sos_effects.py run` 을 화면 증거와 함께 부르고, PR 표에 「백엔드 증거」 줄이 있고, 끝나는 조건이 효과 결과를 말한다. `sos:cycle` 스텔스 절의 관문 확인 목록에 백엔드 증거가 있다. `plugins/sos/references/backend-evidence.md` 가 효과 기록 스크립트 약속, 설정 열쇠, 상태별 뜻을 적고 ship 스킬 문서가 그 문서로 링크한다.
- [ ] AC-15: 일회용 비공개 저장소에서 Python 예시 템플릿(FastAPI, Testcontainers Postgres, WireMock)으로 시나리오 2개짜리 API 변경 PR 을 ship 하면, `verify` 가 exit 0 이고, 백엔드 증거 절의 표에 `db_rows`·`outbound_http`·`response` 의 실제 차이가 보이고, 같은 커밋을 다시 기록하면 차이가 없고, Mermaid 그림이 GitHub 화면에서 그려진다. (① 의 실제 확인) — **사용자 승인 필요: 수동 확인.** 실제 GitHub 와 컨테이너가 필요하고 눈으로 봐야 한다. 저장소를 만드는 일은 실행할 때 따로 승인받고, 지우는 일은 사용자가 한다.
- [ ] AC-16: 화면 증거의 기존 시험 `tests/test-ship-evidence.sh`, `tests/test-ship-evidence-pr.sh`, `tests/test-ship-evidence-wiring.sh`, `tests/test-ship-evidence-mask.sh`(가짜 모드)가 모두 통과한다.

## Invariants (불변 조건)

- INV-01: 효과 결과의 HEAD 는 그 효과를 기록한 커밋이다. 다른 커밋의 결과가 본문 만들기·바꾸기·대조·관문에 쓰이지 않는다
- INV-02: `FAIL`·`ERROR` 는 어디에서도 통과로 읽히지 않는다. `SKIP` 은 「건너뜀: effects.sh 없음」(그리고 효과 기록 스크립트가 정말 없을 때)만 관문을 통과한다
- INV-03: 가림 목록의 열쇠 값은 결과 폴더의 어느 파일에도, PR 본문에도 쓰이지 않는다
- INV-04: 백엔드 증거 단계는 작업 트리의 추적 파일을 바꾸지 않는다
- INV-05: 화면 증거의 결과(`evidence`)와 판정은 효과 결과 때문에 바뀌지 않는다

## 엣지 케이스

- EC-01: 화면 파일과 백엔드 파일을 함께 바꾼 PR — 영역 안에 화면 증거 절 뒤에 백엔드 증거 절이 온다(AC-12)
- EC-02: 시나리오 이름 하나에 AC ID 둘 — 두 AC 모두에 그 시나리오 결과가 붙는다(AC-04)
- EC-03: `AC-1` 과 `AC-10` — ID 는 낱말 경계로 끊어 읽는다(AC-04)
- EC-04: 새 시나리오라 변경 전 커밋에 없다 — 바꾸기 전 값이 「변경 전 없음」인 표(AC-06)
- EC-05: 효과 JSON 의 한 칸이 `null` — 빈 값으로 본다. 열쇠 자체가 없을 때만 FAIL(AC-06)
- EC-06: 차이 줄이 많다 — AC 마다 30줄까지 보이고 나머지는 「… 차이 n줄 더」. 전부는 효과 결과에 있다(AC-12)
- EC-07: 스텔스 상태에 작업별 AC 가 없다 — 범위를 알 수 없으니 모두 돌린다(`required_acs` 가 `None`)

## 에러 시나리오

- ERR-01: git 저장소가 아니거나 기준 커밋을 못 찾음 — exit 2, `EFFECTS ERROR`
- ERR-02: 커밋 사본을 뽑지 못함(`git archive` 실패) — exit 2, `EFFECTS ERROR`
- ERR-03: `gh pr view` 실패 — 관문과 `verify` 는 exit 2 이고 그 출력 끝줄을 보여 준다

## 가정 사항

- 효과 기록 스크립트는 사본 폴더 안에서 혼자 돈다(의존 설치, 컨테이너 띄우기 포함). 실제 저장소 경로는 `SOS_EFFECTS_REPO` 로 받아 캐시에만 쓴다
- GitHub 는 PR 본문의 ` ```mermaid ` 블록을 그림으로 그린다. 실제 모양은 AC-15 에서 확인한다
- 효과 기록 스크립트의 시나리오 이름에 AC ID 를 넣는 것은 각 프로젝트의 규칙이다. 화면 증거의 E2E 제목과 같다

## 변경 델타

T1 PR 의 독립 리뷰(2026-12-27)에서 글자 그대로 읽으면 뜻이 갈리는 곳 둘이 나왔다. 동작을 바꾸지 않고 뜻을 분명히 한다. 그래서 AC 번호는 그대로 둔다. 이유는 [DECISIONS.md](DECISIONS.md) D6·D7 이다.

| 날짜 | AC | 변경 | 이유 |
|---|---|---|---|
| 2026-12-27 | AC-05 | 「`_at`·`At`·`timestamp`·`time`·`date` 로 끝나는 열쇠」와 「`id`·`_id`·`Id`·`ID` 로 끝나는 열쇠」는 낱말 경계로 끝나는 것이다. 열쇠 전체가 `time`·`date`·`timestamp`·`id` 이거나, `_` 나 대문자로 시작하는 끝말(`created_at`, `updatedAt`, `start_time`, `orderId`)이다. `paid`·`update`·`runtime` 은 해당하지 않는다 | 글자 끝만 보면 `paid` 의 값 변화가 ID 로 숨는다(D6) |
| 2026-12-27 | AC-08 | 범위 안 AC 와 범위 밖 AC 를 함께 이름에 가진 시나리오는 범위 안 AC 를 위해 돈다. 결과에는 범위 안 AC 의 항목만 있다. 「효과 기록 스크립트 호출에 없다」는 범위 밖 AC 만 가진 시나리오가 불리지 않는다는 뜻이다 | 그 시나리오가 범위 안 AC 의 유일한 기록이다(D7) |
