# 백엔드 증거 — 효과 기록 스크립트 약속과 상태

`sos:ship` 7단계가 화면 증거와 함께 돌리는 `sos_effects.py run <기준>` 의 참고 문서다. API 를 바꾼 PR 이 응답·DB 줄·이벤트·바깥 호출을 어떻게 바꾸는지, 변경 전(merge-base)과 후(HEAD) 커밋에서 기록해 PR 본문의 `## 백엔드 증거` 절에 표와 그림으로 붙인다.

## 언제 도는가

바뀐 파일 가운데 백엔드 파일(`.py`, `.ts`, `.mts`, `.cts`, `.js`, `.mjs`, `.cjs`, `.kt`, `.kts`, `.java`, `.go`, `.rs`, `.rb`, `.php`, `.cs`, `.scala`, `.ex`, `.exs`, `.sql`)이 하나라도 있을 때다. 브라우저·네이티브 화면 파일과 테스트 파일(`.test.`·`.spec.`·`_test.` 가 든 이름, `test_*.py`, `conftest.py`, `test`·`tests`·`__tests__`·`e2e` 폴더 아래)은 세지 않는다.

두 커밋은 `git archive` 로 작업 트리 밖 임시 폴더에 뽑아 거기서 돌린다. 작업 트리의 파일은 바뀌지 않고, 커밋하지 않은 변경이 있으면 돌지 않는다.

## 효과 기록 스크립트 약속

저장소 루트의 `effects.sh`(설정 `script` 로 바꾼다)를 사본 폴더를 현재 폴더로 해서 부른다.

| 호출 | 하는 일 | 출력 |
|---|---|---|
| `bash effects.sh --list` | 시나리오 이름을 한 줄에 하나씩 | stdout. 이름 안의 `AC-01` 같은 ID(낱말 경계)가 그 시나리오의 AC 다. AC ID 가 없는 이름은 돌리지 않는다 |
| `bash effects.sh <시나리오>` | 그 시나리오를 돌려 효과를 기록 | stdout 에 효과 JSON 객체 하나. 로그는 stderr 로 |

효과 JSON 은 열쇠 네 개를 꼭 가진다. 값이 없으면 `null` 이나 빈 목록을 둔다.

| 열쇠 | 담는 것 |
|---|---|
| `response` | API 응답(상태 코드, 헤더, 본문) |
| `db_rows` | 표 이름 → 줄 목록. 줄 순서는 따지지 않는다 |
| `events` | 낸 메시지·이벤트 목록 |
| `outbound_http` | 바깥으로 보낸 HTTP 요청 목록(예: WireMock 요청 기록) |

받는 환경 변수:

- `SOS_EFFECTS_SIDE` — `base`(변경 전) 또는 `head`(변경 후)
- `SOS_EFFECTS_SPANS` — OpenTelemetry 스팬(OTLP JSON 이나 `[{service, name, span_id, parent_id, start}]`)을 쓸 파일 경로. 쓰면 그 AC 에 시퀀스 그림이 붙는다
- `SOS_EFFECTS_REPO` — 실제 저장소 루트. 의존 캐시 같은 데에만 쓴다

종료 코드 0 이 성공이다. HEAD 쪽 시나리오가 0 이 아닌 코드로 끝나거나, JSON 객체가 아니거나, 네 열쇠 가운데 하나라도 없거나, 시간 한도(`SOS_EFFECTS_TIMEOUT`, 기본 900초, 모든 호출의 합)를 넘기면 FAIL 이다. 변경 전 쪽은 실패해도 FAIL 이 아니고 표에 「변경 전 실패」(없으면 「변경 전 없음」)로 나온다. 시험용 데이터만 쓴다 — 기록은 PR 본문에 나간다.

예시 템플릿(Python·TypeScript·Kotlin, Testcontainers 와 WireMock): `standards/common/testing-templates/effects/`.

## 설정 `.sos-evidence.json` 의 `effects`

```json
{ "effects": { "script": "effects.sh", "mask": ["email", "phone"], "volatile": ["request_id"] } }
```

| 열쇠 | 뜻 | 기본 |
|---|---|---|
| `script` | 효과 기록 스크립트의 저장소 안 상대 경로 | `effects.sh` |
| `mask` | 값을 `<가림>` 으로 바꿀 열쇠 이름(대소문자 무시). 기본 목록에 더해진다 | `authorization`, `cookie`, `set-cookie`, `password`, `token`, `secret`, `api_key` |
| `volatile` | 실행마다 달라져 `<값>` 으로 바꿀 열쇠 이름 | 없음 |

시각(ISO 8601, `_at`·`At`·`time`·`date`·`timestamp` 로 끝나는 열쇠)은 `<시각>`, UUID 와 `id`·`_id`·`Id`·`ID` 로 끝나는 열쇠는 `<ID-1>`, `<ID-2>` … 로 저절로 바뀐다. 가린 값은 결과 파일에도 PR 본문에도 남지 않는다. 모르는 열쇠나 틀린 타입이면 `ERROR` 다.

## 상태

`run` 의 마지막 줄은 `EFFECTS <상태> <설명>` 이고, 결과는 `<공용 git 폴더>/sos/results/<HEAD>/effects@<기준>.json` 에 남는다. `run` 은 결과에 기록 표시(`recorder`: 결과의 sha256)를 남긴다. 그래서 `sos_results.py record` 로 손으로 쓰거나 기록 뒤에 고친 `PASS`·`SKIP` 은 본문에도 관문에도 쓰이지 않고, AC 가 없는 `PASS` 도 막힌다.

| 상태 | 뜻 | exit | PR 본문 | 스텔스 머지 관문 |
|---|---|---|---|---|
| `PASS` | 고른 시나리오가 HEAD 에서 모두 돌고 효과 JSON 을 냈다 | 0 | AC 마다 차이 표(30줄까지, 나머지는 「… 차이 n줄 더」), 의존 그래프, 트레이스 그림 | 본문의 절이 결과와 같으면 통과 |
| `SKIP` | 기록할 수 없다: 「건너뜀: effects.sh 없음」 또는 「건너뜀: AC 시나리오 없음」 | 0 | 표 자리에 이유, 의존 그래프 | 「effects.sh 없음」은 HEAD 에 스크립트가 정말 없을 때만 통과, 「AC 시나리오 없음」은 막힘 |
| `FAIL` | HEAD 시나리오 실패, JSON 아님, 열쇠 빠짐, 시간 초과 | 1 | `body` 가 본문을 만들지 않는다. `sos:done` 으로 돌아간다 | 막힘 |
| `ERROR` | 저장소 아님, 기준 없음, 커밋 안 한 변경, 설정 깨짐, 사본 뽑기 실패, 도중에 HEAD 가 바뀜 | 2 | `body` 가 본문을 만들지 않는다. 출력대로 고친다 | 막힘 |
| `N/A` | 백엔드 파일을 바꾸지 않았다 | 0 | 백엔드 증거 절이 없다 | 관문이 다시 갈라 통과. 백엔드를 바꿨는데 손으로 쓴 `N/A` 는 막힘 |

## PR 본문

`sos_evidence.py body` 가 증거 영역(`<!-- sos:evidence:start -->` ~ `end`) 안에 화면 증거 절 뒤로 `## 백엔드 증거` 절을 붙인다. 화면 결과가 `N/A` 여도 영역이 생기고 백엔드 절만 든다. 절은 글(표와 ` ```mermaid ` 블록)이라 첨부가 없다. `verify` 는 본문의 절이 결과로 다시 그린 절과 글자 단위로 같은지 보고, `update` 는 새 커밋에서 다시 기록한 뒤 두 절을 함께 바꾼다. 값은 글로만 나오게 바꿔 넣는다(`|`, 줄바꿈, HTML 태그, `@` 이름 부르기, 펜스).
