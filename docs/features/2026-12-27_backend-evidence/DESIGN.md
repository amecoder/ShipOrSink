---
type: design
project: ShipOrSink
date: 2026-12-27
status: approved
approved_by: 사용자 (2026-12-27 대화 승인, D1 추천대로)
---

# ship 의 백엔드 증거 — TDD 설계 & 아키텍처

AC 는 [SPEC.md](SPEC.md), 테스트 케이스는 [TC.md](TC.md), 결정은 [DECISIONS.md](DECISIONS.md) 에 있다. 화면 증거([2026-12-24_ship-evidence](../2026-12-24_ship-evidence/DESIGN.md))의 결과 기록·증거 영역·관문 틀을 그대로 쓴다.

## 아키텍처

```
sos:ship 7단계(증거)
  ├─ sos_evidence.py run <기준>          화면 증거 (그대로)
  └─ sos_effects.py run <기준>           백엔드 증거
       1. 작업 트리가 깨끗한지 본다 ─ 아니면 ERROR(exit 2)
       2. 바뀐 파일을 가른다 ─ 백엔드 파일 없음 → N/A
       3. merge-base·HEAD 를 git archive 로 임시 폴더 둘에 뽑는다
       4. 의존 그래프: 두 사본에서 import 를 뽑아 새 의존을 고른다 (sos_effects_deps)
       5. HEAD 사본에 effects.sh 가 없으면 SKIP「건너뜀: effects.sh 없음」(의존 그래프는 남김)
       6. HEAD 사본에서 --list → AC ID 가 든 시나리오(스텔스면 required_acs) ─ 없으면 SKIP
       7. 시나리오마다 HEAD·merge-base 에서 돌려 JSON 을 받고, 고정 글자·가림 뒤 차이를 낸다 (sos_effects_diff)
          HEAD 실패·JSON 아님·열쇠 빠짐·시간 초과 → FAIL(exit 1)
       8. HEAD 쪽 스팬 파일을 시퀀스로 바꾼다 (sos_effects_trace)
       9. effects@<기준>.json 을 쓴다
sos:ship 9단계(PR)
  └─ sos_evidence.py body/update/verify  ← 영역을 만들 때 효과 결과로 「## 백엔드 증거」 절을 덧붙이고 대조한다 (sos_effects_pr)
스텔스 merge-ok
  └─ sos_effects.py gate <기준> --head H --pr N
```

## 파일과 책임

| 파일 | 책임 | 작업 |
|---|---|---|
| `plugins/sos/scripts/sos_effects.py` | 명령(`run`, `gate`), 파일 가르기, 사본 뽑기, 시나리오 실행, 결과 쓰기 | T1, T5(gate) |
| `plugins/sos/scripts/sos_effects_diff.py` | 고정 글자 바꾸기, 가림, 평평하게 펴서 차이 내기 | T1 |
| `plugins/sos/scripts/sos_effects_deps.py` | import 뽑기, 새 의존 고르기, Mermaid flowchart | T2 |
| `plugins/sos/scripts/sos_effects_trace.py` | 스팬 읽기, Mermaid sequenceDiagram | T3 |
| `plugins/sos/scripts/sos_effects_pr.py` | 백엔드 증거 절 그리기, 영역에서 꺼내기, 대조 | T5 |
| `plugins/sos/scripts/sos_evidence.py`·`sos_evidence_pr.py` | 설정의 `effects` 열쇠 받기(T1), 영역에 절 잇기(T5) | T1, T5 |
| `plugins/sos/scripts/sos_results.py`·`sos_stealth_merge.py` | `effects` 검사 이름과 관문 | T1(이름), T5(관문) |
| `plugins/sos/standards/common/testing-templates/effects/` | 예시 템플릿 세 언어 | T4 |
| `plugins/sos/skills/ship/SKILL.md`·`cycle/SKILL.md`·`references/backend-evidence.md` | 문서 연결 | T5 |

## 인터페이스 정의

### `sos_effects.py`

```
sos_effects.py [--cwd DIR] run  <base>
sos_effects.py [--cwd DIR] gate <base> --head SHA [--pr N]
```

| 명령 | exit 0 | exit 1 | exit 2 |
|---|---|---|---|
| `run` | `PASS`·`N/A`·`SKIP` | `FAIL`(→ `sos:done`) | `ERROR`(저장소 아님, 기준 없음, 커밋 안 된 변경, 설정 깨짐, 사본 뽑기 실패, 도중에 HEAD·작업 트리가 바뀜) |
| `gate` | 통과 | 막힘(이유를 줄마다) | 실행 오류 |

- `run` 의 stdout 마지막 줄은 `EFFECTS <상태> <한 줄 설명>` 이다. 예: `EFFECTS PASS AC 2개, 차이 7줄, 새 의존 1`, `EFFECTS SKIP 건너뜀: effects.sh 없음`
- 시작할 때 `ERROR`「기록 중」을 먼저 써서, 도중에 멈춘 실행이 옛 `PASS` 를 남기지 않게 한다(화면 증거와 같다)
- 환경 변수: `SOS_EFFECTS_TIMEOUT`(모든 시나리오 실행의 합, 기본 900초)

### 효과 기록 스크립트 약속

- 사본 폴더를 현재 폴더로 해서 `bash <script> --list` 와 `bash <script> <시나리오>` 로 부른다
- `--list`: stdout 에 시나리오 이름을 한 줄에 하나씩. 이름 안의 `AC-\d+`(낱말 경계)가 그 시나리오의 AC 다
- `<시나리오>`: stdout 에 효과 JSON 하나. 로그는 stderr 로. exit 0 이 성공
- 받는 환경 변수: `SOS_EFFECTS_SIDE`(`base`·`head`), `SOS_EFFECTS_SPANS`(스팬을 쓸 파일 경로), `SOS_EFFECTS_REPO`(실제 저장소 루트, 캐시용)

### 설정 `.sos-evidence.json` 의 `effects`

```json
{ "effects": { "script": "effects.sh", "mask": ["email", "phone"], "volatile": ["request_id"] } }
```

`load_settings` 가 `effects` 열쇠를 받는다. 모르는 열쇠·틀린 타입은 `SettingsError`(exit 2). `volatile` 열쇠의 값은 `<값>` 으로 바꾼다.

### 고정 글자와 가림 (`sos_effects_diff`)

순수 함수다. 아래 순서로 바꾸고, 열쇠는 사전순으로 걷는다. 순서를 고정해야 같은 입력이 늘 같은 글자가 되기 때문이다.

1. 가림: 열쇠 이름이 가림 목록에 있으면(대소문자 무시) 값을 `<가림>` 으로 바꾼다. 값이 바뀌었는지는 원래 값의 sha256 앞 12자로만 견주고, 그 해시는 디스크에 쓰지 않는다
2. 시각과 `volatile` 열쇠의 값을 바꾼다
3. `db_rows` 의 표마다 줄을 정렬한다. 정렬 열쇠는 ID 를 `<ID>` 로 바꾼 JSON 글이다
4. 정렬된 순서로 걸으며 ID·UUID 에 `<ID-n>` 번호를 붙인다

차이는 네 칸을 각각 `경로 → 값` 으로 평평하게 펴서 낸다(`orders[0].status`). 바뀐 경로마다 `section`·`path`·`before`·`after` 를 가진 줄 하나가 생긴다. 안 바뀐 칸은 `path` 가 `null` 인 줄 하나(「차이 없음」)다. 가린 값이 바뀐 경로는 `before`·`after` 대신 `"masked": true` 를 갖는다.

### 효과 결과 (`effects@<base>.json`)

```json
{
  "check": "effects", "head": "<sha>", "base": "<sha>", "status": "PASS",
  "details": ["AC 2개, 차이 7줄, 새 의존 1"], "at": "…",
  "scope": ["AC-01", "AC-02"], "script": "effects.sh",
  "acs": [
    {"id": "AC-01", "scenario": "AC-01 주문을 만들면 201", "base_state": "ok",
     "rows": [{"section": "response", "path": "status", "before": 200, "after": 201}],
     "trace": {"state": "ok", "mermaid": "sequenceDiagram\n…"},
     "effects": {"base": {…}, "head": {…}}}
  ],
  "deps": {"new": [["app/orders.py", "app/payments.py"]], "removed": 0, "mermaid": "flowchart LR\n…"}
}
```

- `base_state`: `ok`·`없음`(「변경 전 없음」)·`실패`(「변경 전 실패」)
- `trace.state`: `ok`·`없음`(「N/A: OpenTelemetry 없음」)·`깨짐`(「스팬을 읽지 못했어」)
- `effects` 는 고정 글자·가림 뒤의 값이다

### 의존 그래프 (`sos_effects_deps`)

- 사본 폴더 하나를 받아 `set[(from, to)]` 를 낸다. 마디는 Python·TypeScript·JavaScript 는 저장소 기준 파일 경로, Kotlin·Java 는 패키지 이름이다
- Python: `ast` 로 `import a.b`·`from a.b import c`·상대 import 를 읽고, 사본 안의 `a/b.py`·`a/b/__init__.py`(루트와 `src/` 아래)로 풀리는 것만 남긴다
- TypeScript·JavaScript: `import … from '…'`·`import('…')`·`require('…')`·`export … from '…'` 의 `./`·`../` 지정자를 확장자 후보(`.ts`, `.tsx`, `.js`, `.jsx`, `.mjs`, `.cjs`, `/index.*`)로 풀어 사본 안 파일만 남긴다
- Kotlin·Java: 파일의 `package` 선언을 마디로, `import x.y.Z` 의 `x.y` 가 사본 안에 선언된 패키지면 화살표
- 테스트 파일은 뺀다. 그림: 새 화살표와 그 양 끝 마디에 닿는 옛 화살표만 그리고(60개 넘으면 새 화살표만), 새 화살표는 `linkStyle <번호> stroke:#d33,stroke-width:3px`

### 트레이스 (`sos_effects_trace`)

- OTLP JSON(`resourceSpans[].resource.attributes` 의 `service.name`, `scopeSpans[].spans[]` 의 `spanId`·`parentSpanId`·`name`·`startTimeUnixNano`)과 단순 목록을 모두 받아 `(service, name, span_id, parent_id, start)` 로 맞춘다
- 부모가 다른 서비스인 스팬마다 `부모서비스->>자식서비스: 이름` 한 줄, `start` 순서. 참여자는 처음 나온 순서. 이름의 Mermaid 특수 글자(`;`, `#`, 줄바꿈)는 바꾼다
- 스팬 속성 값은 그림에 넣지 않는다(가림 대상이 될 수 있는 값이 그림에 들어가지 않게)

### 백엔드 증거 절 (`sos_effects_pr`)

````
## 백엔드 증거

기록한 커밋 `<HEAD 12>` · AC 2개, 차이 7줄, 새 의존 1

### 효과 기록

#### AC-01 — 주문을 만들면 201

| 칸 | 자리 | 바꾸기 전 | 바꾼 뒤 |
|---|---|---|---|
| response | status | 200 | 201 |
| db_rows | 차이 없음 | | |

### 의존 그래프
```mermaid
flowchart LR …
```

### 트레이스 흐름
#### AC-01
```mermaid
sequenceDiagram …
```
````

- 순수 함수: `render_section(result) -> str | None`(`N/A` 면 `None`), `section_of(region_text) -> str | None`, `section_problems(result, body) -> list[str]`
- 화면 쪽 `parse_region` 은 영역 글을 `\n## 백엔드 증거` 앞에서 자르고, 잘린 글에 `## 화면 증거` 가 없으면 화면 증거 절이 없는 것(`None`)으로 본다. 화면 결과 `N/A` 와 맞는다
- `render_region(result, backend=None)`: 화면 절(지금과 같다) 뒤, 끝 표식 앞에 백엔드 절. 화면 절이 필요 없고(`body` 에서 `PASS` 가 아님, `update` 에서 `N/A`) 백엔드 절만 있으면 영역 안에 백엔드 절만
- 칸 값은 짧은 JSON 글로(60자에서 자르고 `…`), 줄바꿈·제어 글자는 공백, `&`·`<`·`>`·`\|`·`\`·백틱·`*`·`~`·`[`·`]`·`#`·`@`·`!` 는 HTML 엔티티(D11). AC 마다 30줄까지
- Mermaid 글은 백틱을 `'` 로, `<!--` 를 폭 없는 공백으로 끊고, `#` 로 시작하는 줄은 들여 쓴다. 그래서 값이 펜스·영역 표식·절 제목이 되지 못한다
- 결과의 모양이 `run` 이 쓰는 것과 다르면(`acs` 가 목록이 아님 등) 그리지 않고 `ResultError` — `body`·`update` exit 1, `verify`·관문은 막음

### 스텔스 관문

- `GATE_CHECKS` 에 `effects` 를 더하고 `effects_problems(root, head, base, pr)` 가 `sos_effects.py gate` 를 부른다(화면의 `evidence_problems` 와 같은 꼴)
- `run` 은 결과에 `recorder`(`by` 와, `at`·`recorder` 를 뺀 결과의 sha256 `digest`)를 쓴다. `PASS`·`SKIP` 은 이 표시가 맞아야 본문·관문에 쓰이고, `PASS` 는 AC 가 하나 이상이어야 한다. `status` 가 글이 아닌 결과는 「효과 결과 형식이 맞지 않아」(T5 리뷰). 설정 `effects.script` 는 `posixpath.normpath` 로 맞춘 뒤 본다
- `gate`: 다시 갈라 백엔드 파일이 없으면 `N/A` 를 직접 쓰고 통과. 있으면 결과가 HEAD·기준이 같고 `PASS` 여야 한다. `SKIP` 은 이유가 「건너뜀: effects.sh 없음」이고 HEAD 트리에 스크립트가 정말 없을 때만 통과(D1). 그다음 PR 본문의 백엔드 절이 `render_section` 과 같아야 한다

## 작업 나누기

| 작업 | AC | 시험 파일 |
|---|---|---|
| T1 효과 기록 | AC-01~08 | `tests/test-ship-effects.sh` |
| T2 의존 그래프 | AC-09 | `tests/test-ship-effects-deps.sh` |
| T3 트레이스 그림 | AC-10 | `tests/test-ship-effects-trace.sh` |
| T4 예시 템플릿 | AC-11 | `tests/test-ship-effects-templates.sh` |
| T5 연결 | AC-12~16 | `tests/test-ship-effects-wiring.sh`, 기존 `tests/test-ship-evidence*.sh` |

작업마다 기능 브랜치에서 RED 커밋 → 구현 → `done.sh` 의 그 AC → 리뷰 → 머지. 다음 작업은 main 에서 `feat/backend-evidence-T2` 처럼 새로 딴다.

## 테스트 계획

- 가짜 `effects.sh`: 시험 저장소에 커밋으로 넣는다. 시나리오마다 정해진 JSON 을 내되 시각·UUID 는 매번 새로 만들고(`date +%s%N`, `uuidgen` 대신 `/proc/sys/kernel/random/uuid` 또는 파이썬), 호출을 로그 파일(`$SOS_EFFECTS_REPO` 밖 시험 폴더)에 남긴다
- 변경 전·후 값 차이는 두 커밋의 가짜 스크립트가 다른 값을 내게 해서 만든다
- 가림 시험은 결과 폴더 전체를 `grep -r` 해서 표본 문자열이 없는지 본다
- 의존 시험은 Python·TypeScript·Kotlin 파일 몇 개짜리 트리를 두 커밋으로 만든다
- 연결 시험은 화면 증거 시험의 가짜 `gh`(`tests/_evidence_lib.sh`)를 다시 쓴다
