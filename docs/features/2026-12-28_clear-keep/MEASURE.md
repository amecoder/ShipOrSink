---
type: measure
project: ShipOrSink
date: 2026-12-28
status: approved
approved_by: 사용자 (2026-12-28 「이어 할 일이 있을 때만 붙잡기」, 두 PR 진행 승인)
---

# 앱에서 `/clear` 만 쳐도 이어 가기 — 측정 문서

## 가설

설정 `keep_on_clear` 를 켜고 이어 할 일을 남긴 데스크톱 앱 세션에서 `/clear` 를 치면, 세션이 꺼지지 않고 새 대화가 입력 없이 이어 간다.

## 기준선

- 2026-12-28 16:36:58, 리눅스 앱: 붙잡기 작업 없이 친 `/clear` 에서 `Stopping session` 1건. 첫 글을 보내야 시작했다(`docs/plans/2026-12-28_앱-clear-세션-유지-측정.md` 「나」)
- RED: 새 mod 시험 15개 실패(기능 없음), 되짚기 예외 2개 실패, 설정·문구 9개 실패

## 판정 기준

- 채택(리눅스): 아래 표의 K1~K7 과 K9 가 모두 통과한다
- 기각: K1 이나 K6 이 실패하면 넣지 않는다
- K8 을 재기 전에는 「맥 미확인」으로 적고, 맥에서는 켜지 않는다

## 측정 방법

- 기계 줄: `bash tests/test-clear-keep.sh CK-00N`(샌드박스 밖에서 돌린다)
- 앱 줄: 시험용 mod 가 이 브랜치의 `keep.ts` 를 설정이 켜진 것으로 돌린다. 앱 로그는 `~/.config/Claude/logs/main.log` 와 `remote-control.log` 다
- `done.sh` 는 따로 두지 않는다. 앞서 승인받은 K 번호가 완료 조건이고(AC-01 = K1 … AC-08 = K8), 기계 줄은 `measure-check.py criteria --run` 이 돌린다
- 전체: `python3 scripts/test_changed.py`

## 완료 기준요건

| # | 기준요건 | 확인 명령 | 통과 기준 | 결과 |
|---|---|---|---|---|
| K1 | 켜면 `/clear` 뒤 이어 간다 (`Stopping session` 0건, `[clear-resume]` 로 시작) | — | 수동 | |
| K2 | 끄면 지금과 같다 | `bash tests/test-clear-keep.sh CK-002` | exit 0 | |
| K3 | 이어 할 일이 없으면 붙잡지 않는다 | `bash tests/test-clear-keep.sh CK-003` | exit 0 | |
| K4 | 세션마다 하나만 돈다 | `bash tests/test-clear-keep.sh CK-004` | exit 0 | |
| K5 | 끝날 때 턴을 만들지 않는다 (시험) | `bash tests/test-clear-keep.sh CK-005` | exit 0 | |
| K6 | 원격에서 새 세션이 열린다 (`admitted (new`, `Starting local session`) | — | 수동 | |
| K7 | 되짚기 예외, 설정과 설명, 자동 비우기와 `/sos-clear` 의 기존 시험이 모두 통과한다 | `bash tests/test-clear-keep.sh` | exit 0 | |
| K8 | 맥 앱에서도 K1·K6 이 된다 | — | 수동 | |
| K9 | 앱에서 작업이 끝날 때 새 턴이 0번이다 (K5 의 앱 확인) | — | 수동 | |

## 구현 전 측정

- **T1 통과** (2026-12-28 20:53~20:58, 리눅스 앱): 작업이 제시간에 끝나면 알림이 오고, 그대로 두면 턴이 시작된다. mod 가 `prompt.submit` 에서 버리면 새 턴 0번이었다. mod 가 `TaskStop` 으로 끝내면 알림이 오지 않았다
- **T2 재는 중**: 8시간 뒤에 작업이 살아 있는지 본다
- **T3 재는 중**: mod 가 띄운 작업이 있을 때 원격에서 새 세션을 연다

## 결과

재는 중.
