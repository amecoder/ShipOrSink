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
| K1 (AC-01) | 패널에서 켜고 끄면 sos 설정이 바뀐다 | `bash tests/test-run-to-done.sh RD-001` | exit 0 | |
| K2 (AC-02) | 승인과 측정 설계가 다 있으면 비우기 요청을 받는다 | `bash tests/test-run-to-done.sh RD-002` | exit 0 | |
| K3 (AC-03) | 하나라도 빠지면 비우지 않고 이유를 알린다 | `bash tests/test-run-to-done.sh RD-003` | exit 0 | |
| K4 (AC-04) | 비운 뒤 승인을 다시 묻지 않고 완료까지 간다 | — | 수동 | |
| K5 (AC-05) | 끄면 지금과 똑같다 | `bash tests/test-run-to-done.sh RD-005` | exit 0 | |
| K6 (AC-04) | 규칙 알림이 켜졌을 때만 나온다 | `bash tests/test-run-to-done.sh RD-004` | exit 0 | |

## 결과

재는 중.
