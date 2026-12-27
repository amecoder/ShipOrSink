---
type: measure
project: ShipOrSink
date: 2026-12-27
status: approved
approved_by: 사용자 (2026-12-27 대화 승인, D1 추천대로)
---

# ship 의 백엔드 증거 — 측정 문서

계획 문서 「가설과 검증 (빈칸 3-2, PR 5)」를 이 기능의 AC 번호에 잇는다. 설계 네 칸은 구현 전에, 결과는 ship 전에 채운다.

## 가설

백엔드 파일을 바꾼 PR 을 ship 하면, 프로젝트의 `effects.sh <시나리오>` 를 변경 전(merge-base)과 후(HEAD) 커밋에서 돌린 효과 차이가 AC 시나리오마다 표로 PR 본문에 붙고, 붙일 수 없으면 이유가 남는다. 지금은 백엔드만 바꾼 PR 의 증거가 `N/A` 이고 본문에 백엔드 증거가 하나도 없다.

## 기준선

구현 전 `feat/backend-evidence` 머리(`1065c17`)에서 쟀다.

- 검사 이름 수: `python3 -c "import sys;sys.path.insert(0,'plugins/sos/scripts');import sos_results as r;print(len(r.CHECK_NAMES))"` → 4 (`effects` 없음)
- 백엔드 증거 스크립트: `test -f plugins/sos/scripts/sos_effects.py; echo $?` → 1 (없음)
- ship 스킬의 백엔드 증거 줄: `grep -c '백엔드 증거' plugins/sos/skills/ship/SKILL.md` → 0
- 화면 증거 기존 시험: `bash tests/test-ship-evidence.sh`, `-pr`, `-wiring`, `-mask` → 넷 다 exit 0 (26초, 20초, 6초, 6초)
- 완료 검사: `bash docs/features/2026-12-27_backend-evidence/done.sh` → `DONE 1/15`, exit 1 (AC-16 만 PASS, 나머지 14개는 시험 파일이 없어 FAIL)

## 판정 기준

- 채택: `bash docs/features/2026-12-27_backend-evidence/done.sh` 가 `DONE 15/15` 로 exit 0 이고, AC-15 실제 확인에서 `verify` exit 0, 표에 실제 차이, 같은 커밋 재기록 차이 0, Mermaid 그림이 보임
- 기각(반증 조건): 판정 ①~⑦ 에 이은 AC(① AC-04·05·15, ② AC-03·06, ③ AC-01, ④ AC-10, ⑤ AC-09, ⑥ AC-08·13, ⑦ AC-07) 가운데 하나라도 FAIL 이거나, 가린 표본 문자열이 결과 폴더나 PR 본문에 하나라도 나오거나, 화면 증거 기존 시험이 하나라도 실패하면(AC-16) 기각

## 측정 방법

전후 같은 명령과 같은 입력이다. `done.sh` 의 같은 AC 줄이 아래 명령을 부른다.

- AC-01~AC-08: `bash tests/test-ship-effects.sh TC-0NN`
- AC-09: `bash tests/test-ship-effects-deps.sh TC-009`
- AC-10: `bash tests/test-ship-effects-trace.sh TC-010`
- AC-11: `bash tests/test-ship-effects-templates.sh TC-011`
- AC-12~AC-14: `bash tests/test-ship-effects-wiring.sh TC-0NN`
- AC-16: `bash tests/test-ship-evidence.sh`, `-pr`, `-wiring`, `-mask`
- AC-15: 일회용 비공개 저장소의 실제 PR 에서 `sos_effects.py run` 두 번, `sos_evidence.py verify`, GitHub 화면 확인(수동)

## 결과

작업마다 ship 전에 같은 명령으로 다시 재서 더한다. 아직 재지 않은 것은 줄 끝에 적는다.

- T1(2026-12-27, `05b69b2`): `bash docs/features/2026-12-27_backend-evidence/done.sh` → `DONE 9/15` (AC-01~08·AC-16 PASS, T2~T5 의 AC-09~14 는 시험 파일이 없어 FAIL — 아직 재지 않음). `bash tests/test-ship-effects.sh` → PASS=97 FAIL=0. 검사 이름 수 4 → 5
- 이 저장소에 돌린 `sos_effects.py run origin/main` → `EFFECTS SKIP 건너뜀: effects.sh 없음` (D1 의 경우)
- T2(2026-12-27, `97fe660`): `bash docs/features/2026-12-27_backend-evidence/done.sh` → `DONE 10/15` (AC-01~09·AC-16 PASS, T3~T5 의 AC-10~14 는 시험 파일이 없어 FAIL — 아직 재지 않음). `bash tests/test-ship-effects-deps.sh` → PASS=25 FAIL=0 (RED `b925e78` 에서 PASS=10 FAIL=15). T1 시험 `test-ship-effects.sh` PASS=97 FAIL=0, 회귀 `test-ship-effects-review.sh` PASS=35 FAIL=0 그대로. 이 저장소에 돌린 `sos_effects.py run origin/main` → SKIP 결과에도 `deps` 가 있다(`new` 0, 「새로 생긴 의존 없음」 — 이 브랜치의 새 import 는 `sys.path` 로 잇는 `plugins/sos/scripts/` 안이라 루트·`src/` 기준 풀이에 잡히지 않는다)
- T3(2026-12-27, `f9ec0bf`): `bash docs/features/2026-12-27_backend-evidence/done.sh` → `DONE 11/15` (AC-01~10·AC-16 PASS, T4·T5 의 AC-11~14 는 시험 파일이 없어 FAIL — 아직 재지 않음). `bash tests/test-ship-effects-trace.sh TC-010` → PASS=65 FAIL=0 (RED `a9718d9` 에서 PASS=24 FAIL=41; TC-010-1~5 에 더해 깨진 입력·중첩·크기·이름 주입·가림·고리·중복 ID 를 본 TC-010-6~10). T1 시험 97/97, T1 회귀 35/35, T2 시험 25/25, T2 회귀 20/20 그대로. `ruff check`·`ruff format --check`(새 파일)·`shellcheck`·`pyright` 깨끗
- T4(2026-12-27, `78d82b2`): `bash docs/features/2026-12-27_backend-evidence/done.sh` → `DONE 12/15` (AC-01~11·AC-16 PASS, T5 의 AC-12~14 는 시험 파일이 없어 FAIL — 아직 재지 않음). `bash tests/test-ship-effects-templates.sh TC-011` → PASS=68 FAIL=0 (RED `2a0debf` 에서 PASS=0 FAIL=68). T1 시험 97/97, T1 회귀 35/35, T2 시험 25/25, T2 회귀 20/20, T3 시험 65/65, T3 회귀 72/72 그대로. `bats tests/pins.bats tests/renovate.bats tests/templates.bats` 48/48. `ruff check`·`ruff format --check`·`shellcheck`·`markdownlint-cli2` 깨끗, `pyright` 는 설치 안 된 시험 패키지 import 말고 오류 없음, TypeScript 하네스는 패키지를 깐 임시 폴더에서 `tsc --strict` 통과, Kotlin 하네스는 임시 Gradle 프로젝트(Kotlin 2.4.21, JDK 25)에서 컴파일되고 `--list` 가 돈다. 실제 실행(이 머신, podman 소켓 `DOCKER_HOST` + `TESTCONTAINERS_RYUK_DISABLED=true`, 샌드박스 밖): Python 예시를 루트에 둔 일회용 git 저장소에서 HEAD 가 값만 600→700 으로 바꾸게 하고 `sos_effects.py run main` → `EFFECTS PASS AC 2개, 차이 3줄, 새 의존 0`(약 25초), `events`·`outbound_http` 의 `amount` 차이와 `api->>payments` 그림이 나왔고, 다시 돌린 결과의 `acs` 가 처음과 같았다. 남은 컨테이너 없음
- T5(2026-12-27, `57beaeb`): `bash docs/features/2026-12-27_backend-evidence/done.sh` → `DONE 15/15` (AC-01~14·AC-16 PASS, AC-15 MANUAL — 아직 재지 않음). `bash tests/test-ship-effects-wiring.sh TC-012` → PASS=50 FAIL=0, `TC-013` → PASS=29 FAIL=0, `TC-014` → PASS=25 FAIL=0 (RED `7baa75d` 에서 26/24, 12/17, 2/23). 화면 증거 기존 시험 넷 PASS=210·94·65·48 FAIL=0 (AC-16). 검사 이름 수 5, 관문 검사 4 → 5(`effects`), ship 스킬의 `grep -c '백엔드 증거'` 0 → 6
- AC-15(2026-12-27, sos 스크립트는 `8ff04c9` 와 같은 내용): 일회용 비공개 저장소 `amecoder/sos-effects-trial-20261227` 의 PR https://github.com/amecoder/sos-effects-trial-20261227/pull/1 (Python 예시 템플릿 그대로, 바꾼 것은 `example_app.py` 의 가격 600→650·결제 상태 paid→confirmed·응답의 `total`, 설정 `effects.mask: ["email"]`). podman(`DOCKER_HOST=unix://$XDG_RUNTIME_DIR/podman/podman.sock`, `TESTCONTAINERS_RYUK_DISABLED=true`)에서 `sos_effects.py run main` → `EFFECTS PASS AC 2개, 차이 7줄, 새 의존 0`(약 27초). 차이 줄: AC-01 은 response 2·db_rows 1·events 1·outbound_http 1, AC-02 는 response 1·outbound_http 1(db_rows·events 는 「차이 없음」). 같은 커밋을 다시 기록 → `acs`·`deps`·`details` 가 바이트 단위로 같다(재기록 차이 0). `sos_evidence.py run main` → N/A, `body` exit 0, `gh pr create`, `verify --pr 1` → exit 0. GitHub `POST /markdown`(gfm, 저장소 맥락)이 두 트레이스 블록을 `data-type="mermaid"`·`render-enrichment-target` 으로 냈다(그림으로 그려짐). 표의 `&#91;0&#93;` 은 `[0]` 으로 보인다. 의존 그래프는 새 import 가 없어 「새로 생긴 의존 없음」이라 flowchart 는 이 PR 에 없다. 시험 컨테이너는 남지 않았다. 저장소 지우기는 사용자가 한다

판정: 채택 (done.sh 15/15, AC-15 실제 확인에서 verify exit 0·세 칸의 실제 차이·재기록 차이 0·Mermaid 그려짐)
