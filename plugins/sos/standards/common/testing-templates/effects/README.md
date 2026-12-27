# 효과 기록 스크립트 예시 — sos 백엔드 증거

`sos:ship` 은 API 를 바꾼 PR 에 백엔드 증거를 붙인다(`sos_effects.py run`). 프로젝트가 가진 효과 기록 스크립트 `effects.sh` 를 변경 전(merge-base)과 변경 후(HEAD) 커밋에서 돌리고, 두 결과가 다른 곳을 AC 시나리오마다 표로 PR 본문에 넣는다. 이 폴더에는 그 스크립트 예시가 세 언어로 있다.

| 폴더 | 앱 | DB | 이벤트 | 바깥 호출 | 스팬 |
|---|---|---|---|---|---|
| `python/` | FastAPI (TestClient 로 같은 프로세스에서) | Testcontainers Postgres | 아웃박스 표 `outbox` 의 줄 | WireMock | 단순 목록 (OpenTelemetry SDK 메모리 내보내기) |
| `typescript/` | `start(env)` 를 내보내는 모듈 | Testcontainers Postgres | Testcontainers Kafka 의 시험용 구독자 | WireMock | OTLP JSON (하네스가 OTLP/HTTP JSON 을 받는다) |
| `kotlin/` | `main` 을 같은 JVM 에서 (Spring Boot 식 인자) | Testcontainers Postgres | Testcontainers Kafka 의 시험용 구독자 | WireMock | 단순 목록 (OpenTelemetry SDK 메모리 내보내기) |

**시험용 데이터만 쓴다.** 시나리오에 넣는 값, WireMock 이 돌려주는 값, DB 에 쌓이는 줄, Kafka 메시지는 모두 지어낸 시험용 값이어야 한다. 효과 JSON 은 가림을 거친 뒤 PR 본문에 올라간다. 컨테이너는 실행마다 새로 뜨고, 운영 DB·운영 Kafka·실제 외부 서비스·실제 계정과 토큰에 붙이지 않는다. 가려야 할 열쇠는 `.sos-evidence.json` 의 `effects.mask` 에, 실행마다 바뀌는 값의 열쇠는 `effects.volatile` 에 적는다.

## 쓰는 법

1. 언어 폴더의 파일을 프로젝트에 복사한다. 예: `python/effects.sh` 와 `python/effects_harness.py` 를 `effects/` 에
2. 스크립트가 저장소 루트의 `effects.sh` 가 아니면 `.sos-evidence.json` 에 경로를 적는다: `{ "effects": { "script": "effects/effects.sh" } }`
3. 하네스 맨 위 「프로젝트에 맞게 바꾸는 곳」에서 앱을 띄우는 법, 기록할 표(`TABLES`), 토픽(`TOPICS`), 흉내 낼 서비스의 환경 변수, 시나리오를 고친다. 시나리오 이름에는 그 시나리오가 증명하는 AC ID(`AC-01`)를 넣는다
4. 커밋한 뒤 `sos:ship` 을 돌린다. 스크립트는 작업 트리가 아니라 커밋을 뽑은 임시 폴더에서 돈다

- Python: `uv` 가 필요하다. `pyproject.toml` 이 있으면 프로젝트 환경에 하네스 패키지를 더해 돌고, 없으면(이 예시) 그 패키지만으로 돈다. `example_app.py` 는 예시 앱이다 — 지우고 `SOS_FX_APP=<모듈>:<속성>` 으로 바꾼다
- TypeScript: Node 22.18 이상(타입을 걷어 `.ts` 를 바로 돈다)과 npm 이 필요하다. 사본에는 `node_modules` 가 없어서 `npm ci` 와 하네스 패키지 설치를 실행마다 한다(npm 캐시로 두 번째부터 빠르다). 앱 모듈은 `SOS_FX_APP_MODULE`(기본 `./src/app.ts`). 하네스는 ES 모듈이라 `package.json` 에 `"type": "commonjs"` 가 적힌 프로젝트에서는 파일 이름을 `effects-harness.mts` 로 바꾸고 `effects.sh` 의 `HARNESS` 도 고친다
- Kotlin: 프로젝트의 Gradle 래퍼와 Kotlin JVM 플러그인이 필요하다. `effects.gradle.kts` 를 `effects/` 에 두고 `build.gradle.kts` 에 `apply(from = "effects/effects.gradle.kts")` 를 더하고, `EffectsHarness.kt` 는 `src/effects/kotlin/` 에 둔다. 앱의 메인 클래스는 `SOS_FX_MAIN_CLASS`
- 컨테이너: docker 가 있어야 한다. podman 이면 `DOCKER_HOST=unix://$XDG_RUNTIME_DIR/podman/podman.sock` 와 `TESTCONTAINERS_RYUK_DISABLED=true` 를 둔다
- 버전: 하네스가 쓰는 패키지와 이미지의 버전은 각 `effects.sh` 의 `*_VERSION` 줄 한 곳에 있고, 바로 위 `# renovate:` 주석으로 Renovate 가 올린다. 이미지는 태그와 다이제스트로 고정한다

## 입력

`sos_effects.py` 는 HEAD 와 merge-base 를 `git archive` 로 임시 폴더 둘에 뽑고, 그 폴더를 현재 폴더로 해서 부른다.

| 부르는 꼴 | 하는 일 |
|---|---|
| `bash effects.sh --list` | 시나리오 이름을 한 줄에 하나씩 stdout 에. 이름 안의 `AC-\d+`(낱말 경계)가 그 시나리오의 AC 다. AC ID 가 없는 이름은 돌지 않는다 |
| `bash effects.sh "<시나리오>"` | 그 시나리오를 돌리고 효과 JSON 하나를 stdout 에 |

- 같은 커밋은 늘 같은 효과를 내야 한다. 그래서 실행마다 새 DB 를 띄운다. 시각·UUID·`<ID>` 번호는 `sos_effects.py` 가 고정 글자로 바꾸지만, 실행마다 바뀌는 다른 값은 `effects.volatile` 에 적는다
- 스팬 그림이 필요 없으면 스팬 파일을 쓰지 않아도 된다. 그 AC 는 「N/A: OpenTelemetry 없음」이 된다

## 출력

stdout 에는 효과 JSON 하나만 쓴다. 로그·진행 상황·앱의 출력은 stderr 로 보낸다(세 하네스는 실행 동안 stdout 을 stderr 로 돌린다). 네 열쇠가 모두 있어야 한다.

```json
{
  "response": {"status": 201, "headers": {"content-type": "application/json"}, "body": {"id": 1, "status": "paid"}},
  "db_rows": {"orders": [{"id": 1, "item": "book", "qty": 2, "status": "paid"}]},
  "events": [{"topic": "order.created", "key": null, "value": {"order_id": 1}}],
  "outbound_http": [{"method": "POST", "path": "/charges", "query": {}, "headers": {"content-type": "application/json"}, "body": {"amount": 1200}, "status": 201}]
}
```

| 열쇠 | 값 |
|---|---|
| `response` | 앱의 응답. 상태 코드, 남길 헤더(`KEEP_HEADERS`), 본문(JSON 이면 읽은 값) |
| `db_rows` | 표 이름 → 줄 목록. 줄 순서는 `sos_effects.py` 가 정렬한다 |
| `events` | 발행된 이벤트 목록 (Kafka 메시지, 아웃박스 줄) |
| `outbound_http` | 앱이 바깥으로 보낸 요청. WireMock 요청 기록 `GET /__admin/requests` 에서 오래된 것부터 만든다 |

- 헤더는 `KEEP_HEADERS` 에 든 것만 남긴다. `Authorization`·`Cookie` 같은 자격 증명은 효과 JSON 에 들어가지 않는다
- 스팬은 `SOS_EFFECTS_SPANS` 파일에 OTLP JSON(문서 하나 또는 줄마다 하나)이나 단순 목록 `[{"service", "name", "span_id", "parent_id", "start"}]` 으로 쓴다. 다른 서비스의 자식 스팬마다 화살표 하나가 그려진다. WireMock 은 스팬을 내지 않으므로, Python·Kotlin 하네스는 `peer.service` 속성이 있는 클라이언트 스팬에 그 서비스의 자식 스팬을 하나 더해 쓴다

## 환경 변수

`sos_effects.py` 가 실행마다 넘긴다.

| 변수 | 뜻 |
|---|---|
| `SOS_EFFECTS_SIDE` | `base`(merge-base 사본) 또는 `head`(HEAD 사본) |
| `SOS_EFFECTS_SPANS` | 스팬을 쓸 파일 경로. 읽은 뒤 지워진다 |
| `SOS_EFFECTS_REPO` | 실제 저장소 루트. 캐시를 둘 때 쓴다. 사본이 아니므로 여기에 결과를 쓰거나 파일을 고치지 않는다 |

하네스가 읽는 것(예시가 쓰는 이름): `SOS_FX_POSTGRES_IMAGE`·`SOS_FX_WIREMOCK_IMAGE`·`SOS_FX_KAFKA_IMAGE`(`effects.sh` 가 고정한 이미지), `SOS_FX_APP`(Python), `SOS_FX_APP_MODULE`(TypeScript), `SOS_FX_MAIN_CLASS`·`SOS_FX_ARG`(Kotlin). 모든 시나리오 실행의 합은 `SOS_EFFECTS_TIMEOUT`(기본 900초)을 넘지 못한다.

## 종료 코드

| 코드 | 뜻 | `sos_effects.py` 의 판정 |
|---|---|---|
| `0` | 효과 JSON 을 냈다 | HEAD 면 그 AC 를 기록, merge-base 면 「변경 전」 값 |
| `1` | 시나리오가 실패했다 (컨테이너, 앱, 호출) | HEAD 면 `FAIL`, merge-base 면 「변경 전 실패」 |
| `2` | 쓰는 법이 틀렸거나, 없는 시나리오거나, 필요한 도구가 없다 | `1` 과 같다 |

0 이 아닌 코드는 모두 실패다. HEAD 쪽 실패, JSON 이 아닌 출력, 네 열쇠가 빠진 출력, 시간 초과는 `FAIL` 이고 `sos:done` 으로 돌아간다. merge-base 에 시나리오가 없거나 실패한 것은 `FAIL` 이 아니다 — 새 기능의 시나리오는 변경 전에 없을 수 있다.
