---
type: measure
project: ShipOrSink
date: 2026-12-27
status: approved
approved_by: 코디네이터 (2026-12-27, 사용자가 자는 동안 자율 진행을 승인함)
---

# 완료 기준요건 출력 — 측정 문서

이 기능 자체의 완료를 이 문서로 잰다. 설계 네 칸과 「완료 기준요건」 표는 구현 전에, 결과는 ship 전에 채운다. 이 문서가 새 절을 처음 쓰는 문서다.

## 가설

`measure-check.py criteria --run` 을 넣으면, `MEASURE.md` 「완료 기준요건」 표의 명령을 돌려 결과 칸까지 채운 표와 `CRITERIA 통과/전체` 줄이 나오고, 하나라도 실패하면 exit 1 이라 ship 과 스텔스 머지가 멈춘다. 지금 sos 에는 `criteria` 명령이 없고(쓰는 법 오류 exit 1), 어느 스킬·출력 스타일에도 기준요건 표가 없다.

## 기준선

구현 전 `feat/completion-criteria` 머리(`fc21908`, main 과 같음)에서 쟀다.

- 완료 검사: `bash docs/features/2026-12-27_completion-criteria/done.sh` → `DONE 0/12`, exit 1 (시험 파일이 아직 없어 12개 모두 FAIL, ERROR 0)
- 새 명령: `python3 plugins/sos/scripts/measure-check.py criteria x` → exit 1, 쓰는 법 오류(명령 없음)
- 문서의 기준요건 낱말: `grep -c '완료 기준요건' plugins/sos/references/measure.md plugins/sos/skills/spec/SKILL.md plugins/sos/skills/ship/SKILL.md plugins/sos/output-styles/beginner-friendly.md` → 네 파일 모두 0
- 기존 시험(샌드박스 안): `bash tests/test-measure-check.sh` PASS=61, `test-measure-hook.sh` PASS=73, `test-measure-docs.sh` PASS=65, `test-stealth.sh` PASS=83, `test-stealth-run.sh` PASS=137, `test-stealth-scope.sh` PASS=54, `test-stealth-guard.sh` PASS=140, `test-output-style.sh` PASS=40, `test-decision-mode.sh` PASS=34, `test-board-task-map.sh` PASS=55, `test-skill-frontmatter.sh` PASS=27, `test-ship-evidence-wiring.sh` PASS=65, 모두 FAIL=0. `test-stealth-compact.sh` 는 샌드박스 안에서 FAIL=4, 밖에서 PASS=69 FAIL=0 (환경 탓, 이 기능과 무관)

## 판정 기준

- 채택: `done.sh` 가 `DONE 12/12` exit 0 이고, 이 문서에 `criteria --run` 을 돌린 결과가 `CRITERIA 15/15 (수동 1)` exit 0 이며, 위 기존 시험이 모두 FAIL=0
- 기각(반증 조건): 셸 문법 줄이 하나라도 실행되거나(표시 파일이 생김), 끝나지 않는 명령이 시간 한도에서 멈추지 않거나, 기준요건이 실패한 기능이 스텔스 머지 관문을 통과하거나, 기존 `MEASURE.md` 하나라도 `design`·`result` 종료 코드가 바뀌면 기각

## 측정 방법

전후 같은 명령과 같은 입력이다. `done.sh` 의 같은 AC 줄이 아래 명령을 부른다.

- AC-01~AC-07: `bash tests/test-measure-criteria.sh TC-0NN`
- AC-08~AC-12: `bash tests/test-measure-criteria-wiring.sh TC-0NN`
- 전체: `bash docs/features/2026-12-27_completion-criteria/done.sh` 와 `python3 plugins/sos/scripts/measure-check.py criteria docs/features/2026-12-27_completion-criteria/MEASURE.md --run`

## 완료 기준요건

| # | 기준요건 | 확인 명령 | 통과 기준 | 결과 |
|---|---|---|---|---|
| K1 (AC-01) | 돌리지 않고 표만 낸다 | `bash tests/test-measure-criteria.sh TC-001` | exit 0 | |
| K2 (AC-02) | 읽을 수 없는 표와 잘못된 줄을 가른다 | `bash tests/test-measure-criteria.sh TC-002` | exit 0 | |
| K3 (AC-03) | 명령을 돌려 PASS·FAIL·MANUAL 과 CRITERIA 줄을 낸다 | `bash tests/test-measure-criteria.sh TC-003` | exit 0 | |
| K4 (AC-04) | 시간 한도·큰 출력·없는 프로그램에 멈추지 않는다 | `bash tests/test-measure-criteria.sh TC-004` | exit 0 | |
| K5 (AC-05) | 셸 없이 저장소 루트에서 돌고 근거를 이스케이프한다 | `bash tests/test-measure-criteria.sh TC-005` | exit 0 | |
| K6 (AC-06) | 맡은 AC 의 줄만 본다 | `bash tests/test-measure-criteria.sh TC-006` | exit 0 | |
| K7 (AC-07) | 옛 문서는 design 이 알림만 한다 | `bash tests/test-measure-criteria.sh TC-007` | exit 0 | |
| K8 (AC-08) | 스텔스 시작·머지 관문이 기준요건을 본다 | `bash tests/test-measure-criteria-wiring.sh TC-008` | exit 0 | |
| K9 (AC-09) | 표 없는 기능 완료 보고에 알림 | `bash tests/test-measure-criteria-wiring.sh TC-009` | exit 0 | |
| K10 (AC-10) | 참고 문서·스킬·출력 스타일 | `bash tests/test-measure-criteria-wiring.sh TC-010` | exit 0 | |
| K11 (AC-11) | 기존 시험이 그대로 통과 | `bash tests/test-measure-criteria-wiring.sh TC-011` | exit 0 | |
| K12 (AC-12) | 이 문서가 result·criteria 를 통과 | `bash tests/test-measure-criteria-wiring.sh TC-012` | exit 0 | |
| K13 (전체) | 완료 검사 전부 통과 | `bash docs/features/2026-12-27_completion-criteria/done.sh` | exit 0 · 출력에 「DONE 12/12」 | |
| K14 | 새 시험과 done.sh 가 shellcheck 를 통과 | `shellcheck tests/test-measure-criteria.sh tests/test-measure-criteria-wiring.sh docs/features/2026-12-27_completion-criteria/done.sh` | exit 0 | |
| K15 | 바꾼 Python 이 ruff 를 통과 | `ruff check plugins/sos/scripts/measure_criteria.py plugins/sos/scripts/measure-check.py plugins/sos/scripts/sos_stealth_merge.py plugins/sos/scripts/sos_stealth.py plugins/sos/hooks/measure_check.py` | exit 0 | |
| K16 | 독립 리뷰(codex) [필수] 0건 | — | 수동 | codex 2번, [필수] 7·3건 모두 고침, 2차 수정은 다시 받지 않음 |

## 결과

GREEN 커밋 `72e0ff7` 위에서 같은 명령으로 다시 쟀다(2026-12-27).

- 새 시험: `bash tests/test-measure-criteria.sh` → PASS=147 FAIL=0 (RED 에서 PASS=36 FAIL=111). `bash tests/test-measure-criteria-wiring.sh TC-008` … `TC-011` → 11/0, 8/0, 23/0, 14/0 (RED 에서 4/7, 6/2, 0/23, 14/0)
- 새 명령: `python3 plugins/sos/scripts/measure-check.py criteria x` → 쓰는 법 오류 exit 1 에서, 파일을 읽을 수 없다는 exit 2 로
- 문서의 기준요건 낱말: 네 파일 0·0·0·0 → 6·1·1·2
- 기존 시험(샌드박스 밖): TC-011 이 부르는 13개 셸 시험과 `bats tests/templates.bats` 모두 통과, `bats tests/lint.bats` 3/3(shellcheck 전체 포함), markdownlint-cli2 0.23.2 로 바꾼 문서 27개 0건
- 셸 문법 줄 11가지는 하나도 돌지 않았다(TC-005-2 의 표시 파일 0개). 끝나지 않는 명령은 2초 한도에서 멈췄고(TC-004-1), 64 MiB 출력에서 자식 최대 메모리는 약 13 MiB 였다(TC-004-4)
- 옛 문서: `docs/features/` 의 `MEASURE.md` 셋 모두 `design`·`result` 종료 코드가 `fc21908` 의 스크립트와 같다(TC-007-4)
- 완료 검사: `bash docs/features/2026-12-27_completion-criteria/done.sh` → `DONE 0/12` 에서 `DONE 12/12`, exit 0 (샌드박스 밖, 385초 — 아래 `criteria --run` 과 나란히 돌림)
- 이 문서: `python3 plugins/sos/scripts/measure-check.py criteria docs/features/2026-12-27_completion-criteria/MEASURE.md --run` → `CRITERIA 15/15 (수동 1)`, exit 0. K1~K15 모두 PASS, K16(독립 리뷰)은 MANUAL 로 아직 사람이 적지 않음
- 그 실행에서 수동 줄 결과 칸이 「MANUAL — 수동 — 사람이 적는다」로 같은 말을 두 번 썼다. 「MANUAL — 사람이 적는다」로 고쳤다(판정에는 영향 없음, TC-001·TC-003 다시 통과)

리뷰 1차 반영 뒤(`cb1fe15`, 샌드박스 밖에서 다시 잼):

- 회귀 시험: `bash tests/test-measure-criteria-review.sh` → PASS=34 FAIL=0 (고치기 전 `c75ac7b` 에서 PASS=6 FAIL=28)
- `python3 scripts/test_changed.py` → 관련 셸 시험·bats·markdownlint 15개 모두 통과(rc 0)
- 이 문서: `python3 plugins/sos/scripts/measure-check.py criteria docs/features/2026-12-27_completion-criteria/MEASURE.md --run` → `CRITERIA 15/15 (수동 1)`, exit 0. K13 은 `(전체)` 로 바꿨고 `done.sh` 는 그 안에서 `DONE 12/12`
- `sos_stealth_merge.gate` 60줄 → 43줄

리뷰 2차 반영 뒤(`9f4dad3`, 샌드박스 밖, 마지막 리뷰라 이 수정분은 다시 리뷰받지 않음):

- 회귀 시험: `bash tests/test-measure-criteria-review.sh` → PASS=45 FAIL=0 (r2 네 케이스는 고치기 전 `f8a4c4f` 에서 PASS=0 FAIL=11)
- `python3 scripts/test_changed.py` → 「선택한 검사 모두 통과」 rc 0
- 이 문서: `python3 plugins/sos/scripts/measure-check.py criteria docs/features/2026-12-27_completion-criteria/MEASURE.md --run` → `CRITERIA 15/15 (수동 1)`, exit 0, K13 (전체) 안의 `done.sh` → `DONE 12/12`. K16 결과 칸은 사람이 적는 칸이라 리뷰 경과를 적었다

판정: 채택 (done.sh 12/12, CRITERIA 15/15, 셸 줄 실행 0, 옛 문서 종료 코드 변화 0)
