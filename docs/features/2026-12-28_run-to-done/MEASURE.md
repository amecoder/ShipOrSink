---
type: measure
project: ShipOrSink
date: 2026-12-28
status: approved
approved_by: 사용자 (2026-12-28 「승인된 문서가 있는 일만」)
---

# 승인된 일은 끝까지 이어 하기 — 측정 문서

## 가설

설정 `run_to_done` 을 켜면 승인된 일은 대화를 비워도 사용자에게 묻지 않고 완료 기준요건을 모두 통과할 때까지 이어 간다.

## 기준선

2026-12-28, 첫째 PR 커밋 `2d229eb` 에서 쟀다.

- `grep -c run_to_done plugins/sos/.claude-plugin/plugin.json` → 0 (설정이 없다)
- `grep -cE "auto_continue|keep_on_clear" plugins/sos-board/hooks/options.ts` → 0 (패널에 스위치가 없다)
- `python3 plugins/sos/scripts/sos_continue.py request --feature docs/features/2026-12-28_clear-keep` → exit 2 (모르는 인자)

## 판정 기준

- 채택: K1~K5 가 모두 통과한다. K4 에서 한 번 이상 비우고 중간 질문이 0번이다
- 기각: 중간에 승인을 다시 묻거나, 승인되지 않은 일을 이어 간다

## 측정 방법

- AC-01~AC-05: `bash tests/test-run-to-done.sh RD-00N` (샌드박스 밖에서 돌린다)
- K4 의 앱 확인: 승인된 작은 시험용 기능 하나를 리눅스 앱에서 돌리고, 비운 횟수와 중간 질문 수를 대화 기록에서 센다

## 완료 기준요건

| # | 기준요건 | 확인 명령 | 통과 기준 | 결과 |
|---|---|---|---|---|
| K1 (AC-01) | 패널에서 켜고 끄면 sos 설정이 바뀐다 | `bash tests/test-run-to-done.sh RD-001` | exit 0 | PASS — exit 0, 끝 줄 「PASS=5 FAIL=0」 |
| K2 (AC-02) | 승인과 측정 설계가 다 있으면 비우기 요청을 받는다 | `bash tests/test-run-to-done.sh RD-002` | exit 0 | PASS — exit 0, 끝 줄 「PASS=32 FAIL=0」 |
| K3 (AC-03) | 하나라도 빠지면 비우지 않고 이유를 알린다 | `bash tests/test-run-to-done.sh RD-003` | exit 0 | PASS — exit 0, 끝 줄 「PASS=132 FAIL=0」 |
| K4 (AC-04) | 비운 뒤 승인을 다시 묻지 않고 완료까지 간다 | — | 수동 | 아직 재지 않음 |
| K5 (AC-05) | 끄면 지금과 똑같다 | `bash tests/test-run-to-done.sh RD-005` | exit 0 | PASS — exit 0, 끝 줄 「PASS=11 FAIL=0」 |
| K6 (AC-04) | 규칙 알림이 켜졌을 때만 나온다 | `bash tests/test-run-to-done.sh RD-004` | exit 0 | PASS — exit 0, 끝 줄 「PASS=31 FAIL=0」 |

## 결과

2026-12-28, 커밋 `587901d`, 리눅스.

- `measure-check.py criteria --run`: CRITERIA 5/5 (수동 1). 새 시험은 구현 전 104개 실패에서 0개 실패(200개 통과)가 됐다
- 기준선과 같은 명령: `grep -c run_to_done plugins/sos/.claude-plugin/plugin.json` 0 → 1, 패널의 `keep_on_clear` 0 → 있음, `request --feature` 는 모르는 인자(exit 2)에서 판정한 답(exit 0 이나 3)으로 바뀌었다
- 관련 시험: 셸 49개 묶음과 bats 173개에서 실패 0. 돌리는 중에 고친 `test-run-to-done.sh` 는 최종 코드로 다시 돌렸다
- 승인 표시 판정: 무작위 머리말 15만 개를 PyYAML 과 대조했다. 승인으로 읽은 64,221개 가운데 틀린 것 0개
- 리뷰: codex 여섯 번, [필수] 3·2·1·1·1·1. 모두 고쳤다. 마지막 1건은 멀쩡한 제목까지 거절한다는 지적이고, 고친 뒤에는 리뷰 대신 위 대조로 확인했다
- 릴리스 리뷰(#145): 승인된 기능으로 요청하고 승인 안 된 일을 이어 할 일로 남기면 비우던 것을 막았다. codex 세 번, [필수] 1·2·0. 최종 커밋의 전체 검사는 셸 62개 파일과 bats 467개(건너뜀 19)에서 실패 0
- 남은 것: K4. 승인된 작은 일을 앱에서 돌려 비운 횟수와 중간 질문 수를 센다. 그때까지 판정하지 않는다
