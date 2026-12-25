---
type: design
project: ShipOrSink
date: 2026-12-24
status: approved
approved_by: 사용자 (2026-12-24 대화 승인, 초안 Fable 5.2)
---

# ship 의 증거 단계 — TDD 설계 & 아키텍처

기능 폴더 `docs/features/2026-12-24_ship-evidence/`. AC 는 [SPEC.md](SPEC.md), 테스트 케이스는 [TC.md](TC.md), 결정과 이유는 [DECISIONS.md](DECISIONS.md) 에 있다.

## 아키텍처

그림 없이 흐름을 글로 적는다(상자 다섯 개짜리 한 줄 흐름이라 그림이 더하는 것이 없다).

```
sos:ship 7단계(증거)
  └─ sos_evidence.py run <기준>
       1. 작업 트리가 깨끗한지 본다 ─ 아니면 ERROR(exit 2)
       2. 바뀐 파일을 가른다 ─ 대상 아님 → N/A · 네이티브만 → SKIP「지원 안 함」
       3. 도구를 본다(gh 버전, npx --no-install playwright) ─ 없으면 SKIP「건너뜀: …」
       4. AC 시나리오를 고른다(제목의 AC ID, 스텔스면 required_acs) ─ 없으면 SKIP
       5. 템플릿을 임시 폴더에 복사해 Playwright 를 돌린다 ─ 실패면 FAIL(exit 1)
       6. 결과 JSON 에서 AC 별 파일을 모으고 가림 표식을 확인한다
       7. 파일을 <sos>/results/<HEAD>/evidence@<기준>/ 로 옮기고 evidence@<기준>.json 을 쓴다
sos:ship 9단계(PR)
  ├─ sos_evidence.py body <기준> --summary-file F  → 본문 파일 + --attach 인자
  ├─ gh pr create --body-file <본문 파일> --attach …        (ship 이 실행)
  └─ sos_evidence.py verify <기준> --pr N
다시 찍을 때(HEAD 가 바뀜)
  └─ run → sos_evidence.py update <기준> --pr N   (gh pr view → 영역 교체 → gh pr edit → verify)
스텔스 merge-ok
  └─ sos_evidence.py gate <기준> --head H --pr N   (다시 찍지 않고 대조)
```

## 인터페이스 정의

### `sos_evidence.py`

```
sos_evidence.py [--cwd DIR] run    <base> [--e2e-dir DIR] [--preview-dir DIR]
sos_evidence.py [--cwd DIR] body   <base> --summary-file FILE
sos_evidence.py [--cwd DIR] update <base> --pr N
sos_evidence.py [--cwd DIR] verify <base> --pr N
sos_evidence.py [--cwd DIR] gate   <base> --head SHA --pr N
```

| 명령 | exit 0 | exit 1 | exit 2 |
|---|---|---|---|
| `run` | `PASS`·`N/A`·`SKIP` | `FAIL`(→ `sos:done`) | `ERROR`(저장소 아님, 커밋 안 된 변경, 설정 파일 깨짐) |
| `body` | 본문 파일을 썼다 | 이 HEAD 의 결과가 없거나 `FAIL`·`ERROR` | 실행 오류 |
| `update` | 본문을 바꾸고 대조까지 맞았다 | 이 HEAD 의 결과가 없음, 끝 표식 없음, 대조 실패 | `gh` 실패 |
| `verify` | 맞다 | 어긋난다 | `gh` 실패 |
| `gate` | 관문 통과 | 막힘(이유를 한 줄씩) | 실행 오류 |

- `run` 의 stdout 마지막 줄은 `EVIDENCE <상태> <한 줄 설명>` 이다. PR 표의 증거 줄 결과 칸에 이 설명을 옮긴다. 예: `EVIDENCE PASS AC 2개, 스크린샷 3, 영상 1`, `EVIDENCE SKIP 건너뜀: gh 2.45.0`, `EVIDENCE SKIP 지원 안 함: 네이티브 화면`
- `body` 의 stdout 은 첫 줄에 본문 파일 경로, 그다음 줄부터 `--attach` 와 파일 경로를 한 줄에 하나씩 낸다. 본문 파일은 증거 파일과 같은 폴더(`<sos>/results/<HEAD>/evidence@<기준>/pr-body.md`)에 써서 `./AC-01-1.png` 참조가 그 폴더 기준으로 풀린다
- 환경 변수: `SOS_EVIDENCE_TIMEOUT`(Playwright 한도, 기본 300초), `SOS_EVIDENCE_NPX`·`SOS_EVIDENCE_GH`(시험에서 가짜 실행 파일을 가리킬 때만. 평소에는 `PATH` 의 `npx`·`gh`)
- `gh` 최소 버전은 `GH_MIN_ATTACH = (2, 99, 0)` 한 곳에 둔다. `sos-doctor.py` 는 같은 값을 자기 표에 두고, 테스트가 두 값이 같은지 본다

### 증거 결과 (`evidence@<base>.json`)

`sos_results.write_result` 에 `extra: dict | None` 인자를 더해 기존 여섯 칸 뒤에 붙인다. 기존 호출과 기존 결과 파일은 그대로다.

```json
{
  "check": "evidence", "head": "<sha>", "base": "<sha>", "status": "PASS",
  "details": ["AC 2개, 스크린샷 3, 영상 1"], "at": "…",
  "scope": ["AC-01", "AC-02"],
  "mask": 1,
  "as_is": [{"ac": null, "path": "evidence@<기준>/as-is.png", "sha256": "…"}],
  "acs": [
    {"id": "AC-01", "title": "AC-01 로그인 버튼이 오른쪽 위에 보인다", "result": "passed",
     "files": [{"kind": "screenshot", "path": "evidence@<기준>/AC-01-1.png", "sha256": "…"}],
     "notes": []}
  ]
}
```

- `path` 는 `<sos>/results/<HEAD>/` 기준 상대 경로다. `scope` 는 스텔스 범위(`null` 이면 전부), `mask` 는 가림 선택자 수
- `kind` 는 `screenshot`·`video`. `notes` 는 「영상 뺌: 가림 실패」, 「가림 적용 안 됨」 같은 사람이 읽는 줄

### 프로젝트 설정 `.sos-evidence.json` (없어도 된다)

```json
{ "e2eDir": "e2e", "mask": ["[data-private]", ".user-email"] }
```

저장소 루트에 둔다. `e2eDir` 기본은 `e2e`, `mask` 기본은 빈 목록. 모르는 열쇠나 틀린 타입은 `ERROR` 다.

### 증거 전용 설정 템플릿 `playwright.evidence.config.ts`

- `@playwright/test` 를 불러오지 않고 객체를 `export default` 한다. 임시 폴더에서는 프로젝트의 모듈을 찾지 못하기 때문이다
- 환경 변수로 받는다: `SOS_EVIDENCE_PROJECT`(E2E 의 package.json 이 있는 폴더), `SOS_EVIDENCE_TEST_DIR`, `SOS_EVIDENCE_OUT`, `SOS_EVIDENCE_BASE_CONFIG`(프로젝트의 Playwright 설정, 있으면), `SOS_EVIDENCE_VIEWPORT_WIDTH`(as-is 가 있으면), `SOS_EVIDENCE_MASK`(JSON 배열)
- 프로젝트 설정이 있으면 불러와 `webServer`·`use.baseURL`·`use.storageState` 를 물려받고, 상대 경로(`testDir`, `webServer.cwd`)를 프로젝트 폴더 기준 절대 경로로 바꾼다
- 덮는 것: `use.screenshot: { mode: "on", fullPage: true }`, `reporter: [["json", { outputFile }]]`, `outputDir`, `retries: 0`, `workers: 1`, 프로젝트는 chromium 하나를 둘로 나눈다 — `evidence`(`grepInvert: /@video/`, `video: "off"`)와 `evidence-video`(`grep: /@video/`, `video: "on"`)
- 주석: 시험용 계정과 고정 데이터를 쓴다, 실제 고객 데이터가 보이는 환경에 붙이지 않는다, 가림은 `evidence-fixture.ts` 를 쓴다

### 가림 픽스처 템플릿 `evidence-fixture.ts`

프로젝트가 E2E 폴더에 복사해 `import { test, expect } from "./evidence-fixture"` 로 쓴다. `SOS_EVIDENCE_MASK` 가 없으면 `@playwright/test` 의 `test` 와 똑같이 동작한다.

- 자동 픽스처가 테스트마다 한다: (1) 컨텍스트에 가림 스타일을 넣는다 — `context.addInitScript` 로 새 문서마다, 그리고 첫 이동 뒤 `page.addStyleTag` 로 한 번 더 넣고 넣어졌는지 `page.evaluate` 로 확인한다 (2) 테스트가 끝나면 `page.screenshot({ mask, fullPage: true })` 로 찍어 `sos-evidence` 라는 이름으로 붙인다 (3) `sos-mask` 라는 이름의 JSON 첨부(`{"screenshot": true, "video": true|false}`)를 남긴다. 스타일 넣기나 확인이 실패하면 `video: false`
- `sos_evidence.py` 는 가림 목록이 있을 때 `sos-mask` 첨부가 있는 테스트만 받는다. 받는 파일은 `sos-evidence` 스크린샷과, `video: true` 일 때의 영상뿐이다. Playwright 의 자동 스크린샷은 가려지지 않으므로 버린다

### `sos_evidence_pr.py` (영역 문법)

```
<!-- sos:evidence:start -->
## 화면 증거

찍은 커밋 `<HEAD 앞 12자>` · AC n개 · 스크린샷 n · 영상 n

### 바꾸기 전 (as-is)
![as-is](./as-is.png)            ← 없으면 「새 화면」

### AC-01 — <E2E 제목에서 ID 와 태그를 뺀 글>
![AC-01 1](./AC-01-1.png)
./AC-02-1.webm                    ← 영상은 빈 줄 뒤 한 줄에 참조만
<note 가 있으면 한 줄씩>
<!-- sos:evidence:end -->
```

- 순수 함수: `render_region(result) -> str`, `replace_region(body, region) -> str`(영역이 없으면 끝에 더하고, 표식이 짝이 안 맞으면 `ValueError`), `parse_region(body) -> {sha, acs: {id: [url]}, local_refs: [..]}`, `compare(result, parsed, pr_head) -> list[str]`
- 올린 주소는 `https://` 로 시작하는 참조로 센다. `./` 로 시작하는 참조가 남아 있으면 올리기 실패다
- `update`: `gh pr view N --json body,headRefOid` → `replace_region` → 임시 본문 파일 → `gh pr edit N --body-file F --attach …` → 다시 `gh pr view` → `compare`

### 스텔스 관문

- `sos_results.CHECK_NAMES` 와 `sos_stealth_merge.GATE_CHECKS` 에 `evidence` 를 더한다
- `check_problems` 는 `evidence` 를 다른 검사와 다르게 다룬다: 결과 파일을 지우고 다시 돌리지 않고, `sos_evidence.py gate <base> --head <head> --pr <N>` 을 부른다. `gate` 가 하는 일은 (1) 바뀐 파일을 다시 갈라 대상이 아니면 `N/A` 를 직접 쓰고 통과 (2) 대상이면 결과가 `PASS` 여야 하고, 기록된 파일이 모두 있고 sha256 이 같아야 하고, `compare` 가 비어야 한다. 손으로 쓴 `N/A`·`PASS` 는 (1)·(2)에서 걸린다
- `check_problems(root, head, git)` 에 `pr` 인자가 더해진다. `CHECK_TIMEOUT`(60초) 안에 끝난다 — `gh pr view` 한 번과 해시 계산뿐이다

### `sos-doctor.py`

`Tool` 에 `min_version: tuple[int, ...] | None` 과 `upgrade: str` 을 더한다. `gh` 는 `(2, 99, 0)`, 올리는 명령은 `brew upgrade gh`(brew 가 있을 때)와 공식 설치 안내 주소다. 버전을 읽지 못하면 올리는 명령 없이 지금처럼 보여 준다. 종료 코드는 그대로다(`gh` 는 선택 도구).

## 테스트 계획

모든 테스트는 `tests/_lib.sh` 를 쓰는 셸 테스트다. 케이스 하나가 함수 하나(`tc_003_1`)이고, 스크립트에 `TC-003` 같은 접두어를 주면 그 AC 의 케이스만 돈다. 접두어에 맞는 케이스가 없으면 exit 1 이다(빈 실행이 통과로 읽히지 않게). 인자가 없으면 전부 돈다. `done.sh` 는 테스트 파일이 아직 없을 때도 exit 127 이 아니라 exit 1 이 되게 `bash -c "$RUN" <파일> <접두어>` 로 부른다 — 뒤 작업의 파일이 없는 동안 스텔스 판정이 고장으로 읽지 않게(DECISIONS D-19). 케이스 전체 목록은 TC.md 다.

### Unit / Integration Tests (가짜 `gh`·`npx`)

| 파일 | 대상 | AC 매핑 |
|---|---|---|
| `tests/test-ship-evidence.sh` | `run`: 가르기, 도구, 실행, 결과, 스텔스 범위, 템플릿 | AC-01~06, AC-13 |
| `tests/test-ship-evidence-mask.sh`(TC-012) | 가림 표식 처리 | AC-12 |
| `tests/test-ship-evidence-pr.sh` | `body`·`update`·`verify`, as-is 짝 | AC-07~10 |
| `tests/test-ship-evidence-wiring.sh` | 스킬 문서, 관문, doctor, 연결 안내, 삭제 | AC-14~19 |

`tests/_evidence_lib.sh` 가 가짜를 만든다.

- 가짜 `npx`: 인자와 `SOS_EVIDENCE_*` 환경을 로그에 적고, 시나리오 파일(테스트가 준비)에 따라 Playwright JSON 리포트와 스크린샷·영상 파일을 `SOS_EVIDENCE_OUT` 에 만든다. `--no-install playwright --version` 에는 버전을 찍거나 실패한다. `--list` 에는 시나리오의 제목 목록을 낸다
- 가짜 `gh`: `--version` 은 시나리오의 버전을 찍는다. `pr create`·`pr edit` 는 인자를 로그에 적고, `--body-file` 의 `./파일` 참조 가운데 `--attach` 로 받은 것을 `https://github.com/user-attachments/assets/<일련번호>` 로 바꿔 상태 파일에 저장한다. `pr view --json` 은 저장한 본문과 `headRefOid` 를 낸다

### E2E Test (실제 Playwright)

| 파일 | 시나리오 | AC 매핑 |
|---|---|---|
| `tests/test-ship-evidence-mask.sh`(TC-011) | `tests/fixtures/evidence-app/` 의 정적 화면 둘(둘 다 `.private` 안에 `SECRET7Q4X`)을 가림 있이·없이 찍고, 스크린샷과 `ffmpeg` 로 뽑은 프레임을 `tesseract` 로 읽는다 | AC-11 |

- `SOS_EVIDENCE_REAL=1` 이 없고 도구(`tesseract`, `ffmpeg`, 시험용 `node_modules`)가 없으면 건너뛴다고 적고 통과한다. `SOS_EVIDENCE_REAL=1` 이면 도구가 없는 것이 실패다. `done.sh` 는 이 값을 준다
- `tests/fixtures/evidence-app/package.json` 은 `@playwright/test` 를 핀하고 잠금 파일을 둔다. `scripts/install-dev-tools.sh` 가 `npm ci` 와 그 판의 chromium 설치, `tesseract` 설치 안내를 맡는다(버전은 `*_VERSION` 변수와 Renovate 주석)
- 표본 문자열은 48px 이상 굵은 글씨로 둔다. 대조 실행(가림 없음)에서 읽히지 않으면 그 시험은 실패다
- 한 번 실행이 20초 안에 끝나게 한다(영상 2초, 프레임 초당 2장). `done.sh` 의 `LIMIT` 은 31초다

### 수동

AC-20: 구현자가 `sos-evidence-trial-20261224` 를 만들 승인을 받은 뒤, AC 2개짜리 화면 변경 PR 을 ship 하고 `verify` 출력·본문·화면 갈무리를 PR 4 본문에 붙인다. 끝나면 저장소를 지울 승인을 다시 받는다.

## 태스크 분해

작업마다 PR 하나다. 순서대로 머지하고, 앞 작업이 머지된 뒤 다음 작업을 시작한다. T3 까지는 어느 스킬도 `sos_evidence.py` 를 부르지 않으므로 사용자에게 보이는 동작은 T4 에서 바뀐다.

| ID | 제목 | AC | 의존 | 크기 |
|---|---|---|---|---|
| T1 | 증거 찍기와 결과 기록 | AC-01, AC-02, AC-03, AC-04, AC-05, AC-06, AC-13 | 없음 | 큼 |
| T2 | 가림 | AC-11, AC-12 | T1 | 중간 |
| T3 | PR 본문 증거 영역 | AC-07, AC-08, AC-09, AC-10 | T1 | 중간 |
| T4 | ship 과 스텔스 연결 | AC-14, AC-15, AC-16, AC-20 | T2, T3 | 중간 |
| T5 | doctor 안내와 정리 | AC-17, AC-18, AC-19 | T4 | 작음 |

스텔스 시작 인자:

```
--task "T1:증거 찍기와 결과 기록:AC-01,AC-02,AC-03,AC-04,AC-05,AC-06,AC-13"
--task "T2:가림:AC-11,AC-12"
--task "T3:PR 본문 증거 영역:AC-07,AC-08,AC-09,AC-10"
--task "T4:ship 과 스텔스 연결:AC-14,AC-15,AC-16,AC-20"
--task "T5:doctor 안내와 정리:AC-17,AC-18,AC-19"
```

### T1: 증거 찍기와 결과 기록

- **파일**: `plugins/sos/scripts/sos_evidence.py`(새), `sos_results.py`(`evidence`, `extra`), `standards/common/testing-templates/playwright.evidence.config.ts`(새), `tests/test-ship-evidence.sh`, `tests/_evidence_lib.sh`, `scripts/test_changed.py`
- **AC 매핑**: AC-01, AC-02, AC-03, AC-04, AC-05, AC-06, AC-13
- **의존성**: 없음
- **복잡도**: high
- **메모**: 가림 목록이 있으면 이 작업에서는 `SKIP`「가림 적용 안 됨」으로 둔다(T2 가 채운다). 가리지 않은 파일이 결과에 들어가는 판이 머지되지 않게 하기 위해서다. 템플릿이 임시 폴더에서 실제로 도는지는 `tests/fixtures/evidence-app/` 없이 손으로 한 번 확인하고 PR 본문에 적는다

### T2: 가림

- **파일**: `standards/common/testing-templates/evidence-fixture.ts`(새), `sos_evidence.py`(표식 처리), `tests/test-ship-evidence-mask.sh`, `tests/fixtures/evidence-app/`, `scripts/install-dev-tools.sh`
- **AC 매핑**: AC-11, AC-12
- **의존성**: T1
- **복잡도**: medium
- **메모**: `tesseract` 설치(`brew install tesseract`)는 구현자가 한다

### T3: PR 본문 증거 영역

- **파일**: `plugins/sos/scripts/sos_evidence_pr.py`(새), `sos_evidence.py`(`body`·`update`·`verify`, as-is 너비), `tests/test-ship-evidence-pr.sh`
- **AC 매핑**: AC-07, AC-08, AC-09, AC-10
- **의존성**: T1(T2 와는 파일이 겹치지만 순서대로 머지하므로 충돌은 T3 브랜치를 새로 딸 때 없다)
- **복잡도**: medium

### T4: ship 과 스텔스 연결

- **파일**: `skills/ship/SKILL.md`, `skills/cycle/SKILL.md`, `sos_stealth_merge.py`, `sos_evidence.py`(`gate`), `tests/test-ship-evidence-wiring.sh`, 단계 번호를 가리키는 기존 문서·테스트
- **AC 매핑**: AC-14, AC-15, AC-16, AC-20
- **의존성**: T2, T3
- **복잡도**: medium
- **메모**: AC-20(수동)은 이 작업이 머지할 수 있는 상태가 된 뒤, 사람 승인을 받아 한다. 스텔스에서는 관문이 MANUAL 을 세지 않으므로 T4 는 머지되고, AC-20 은 STEALTH-REPORT 의 「사람이 할 일」에 남는다. 되짚기 장치의 허용 명령 목록(`restate_runs.py`)에 `sos_evidence.py` 를 더해야 하면 이 작업에서 한다

### T5: doctor 안내와 정리

- **파일**: `sos-doctor.py`, `skills/doctor/SKILL.md`, `references/verify-compound.md`, `skills/ship/SKILL.md`(링크 한 줄), `standards/docs/guides/assets/autopilot-flow.*`(삭제), `tests/test-ship-evidence-wiring.sh`
- **AC 매핑**: AC-17, AC-18, AC-19
- **의존성**: T4(ship 문서를 같이 고친다)
- **복잡도**: low

## 파일 구조

```
plugins/sos/
├── scripts/
│   ├── sos_evidence.py            새 — CLI, 가르기, 도구 확인, 실행, 결과 (≤ 500줄 목표)
│   ├── sos_evidence_pr.py         새 — 영역 만들기·바꾸기·읽기·대조 (≤ 250줄 목표)
│   ├── sos_results.py             수정
│   ├── sos_stealth_merge.py       수정
│   └── sos-doctor.py              수정
├── skills/{ship,cycle,doctor}/SKILL.md   수정
├── references/verify-compound.md  수정
└── standards/
    ├── common/testing-templates/playwright.evidence.config.ts   새
    ├── common/testing-templates/evidence-fixture.ts             새
    └── docs/guides/assets/autopilot-flow.{excalidraw,svg}       삭제
tests/
├── _evidence_lib.sh               새 — 가짜 gh·npx
├── test-ship-evidence.sh          새
├── test-ship-evidence-mask.sh     새
├── test-ship-evidence-pr.sh       새
├── test-ship-evidence-wiring.sh   새
└── fixtures/evidence-app/         새 — 정적 화면 둘, E2E 하나, package.json(핀)
```

## 구현 순서

작업마다 같다.

1. 그 작업의 TC 를 테스트로 쓴다(RED). 스크립트가 없을 때도 테스트 파일은 `FAIL` 을 찍고 exit 1 로 끝나야 한다(`[ -f "$SCRIPT" ] || { bad …; }`) — exit 127 이면 `done.sh` 가 고장으로 읽는다
2. 통과할 최소 코드를 쓴다(GREEN)
3. 정리한다(REFACTOR). 함수 50줄, 파일 800줄을 넘으면 나눈다
4. `python3 scripts/test_changed.py` 로 관련 테스트를 돌리고, 머지 직전에 전체 검사를 한 번 돌린다
