---
type: measure
project: ShipOrSink
date: 2027-01-01
status: approved
approved_by: 사용자 (2027-01-01 「응」, 시안과 스펙대로 만들기)
---


# 돌고 있는 일과 자동 비우기 상태 — 측정 문서

## 가설

비우지 못한 이유와 돌고 있는 일을 패널에 그리면, 대화 기록이나 `/sos-continue` 를 찾아보지 않고도 왜 멈췄는지 알 수 있다. 지금 패널은 둘 다 보이지 않는다.

## 기준선

2027-01-01, 커밋 `91bbed4` 에서 쟀다.

- `grep -rlE "agent\.list|background_tasks|session_crons|sos-continue" plugins/sos-board/hooks` → 0개 파일. 패널은 돌고 있는 일도 비우기 결과도 읽지 않는다
- 이 컴퓨터의 `sos-continue` 기록(2026-12-28 12:42 부터 2026-12-31 21:04 까지): 비우지 못한 일 9번(건너뜀 5, 거절 3, 취소 1). 패널에 이유가 보인 것 0번
- `bash tests/test-board-running.sh` → 시험만 넣은 커밋에서 28개 실패, 5개 통과(지금도 맞는 「보이지 않는다」 쪽)

## 판정 기준

- 채택: 비우지 못하는 다섯 경우(거절, 건너뜀, 취소, 실행 실패, 재시도 안내 뒤 거절)의 이유가 5/5 보이고, 에이전트·셸·워크플로·예약이 4/4 보이고, 10분 동안 토큰이 그대로인 에이전트에 표시가 붙는다. 앱의 실제 창에서도 거절 한 번과 에이전트 하나가 보인다
- 기각: 하나라도 빠지거나, 정상으로 일하는 에이전트에 변화 없음이 붙거나, 비밀값이 든 셸 명령이 화면에 나오거나, 비우는 조건이 달라진다

## 측정 방법

- `bash tests/test-board-running.sh` — 비우기 줄(AC-01, AC-02, AC-03), 돌고 있는 일(AC-04, AC-05, AC-06, AC-07, AC-08), 숨김과 실패와 부담(AC-09, AC-10, AC-11)
- `bash tests/test-mods.sh` 와 `bash tests/test-continue-mod.sh` — 회귀(AC-12)
- 앱의 실제 창에서 거절 한 번과 에이전트 하나를 만들어 패널을 본다. 휴대폰 앱에서도 같은 창을 연다

## 완료 기준요건

| # | 기준요건 | 확인 명령 | 통과 기준 | 결과 |
|---|---|---|---|---|
| K1 (AC-01, AC-03) | 비우기 줄이 상태마다 맞게 나오고, 설정이 꺼지면 없다 | `bash tests/test-board-running.sh BR-01` | exit 0 | |
| K2 (AC-02) | 비우지 못한 다섯 경우의 이유가 모두 보인다 | `bash tests/test-board-running.sh BR-02` | exit 0 | |
| K3 (AC-04) | 에이전트의 하는 일, 시간, 토큰이 보이고 끝나면 사라진다 | `bash tests/test-board-running.sh BR-04` | exit 0 | |
| K4 (AC-05, AC-06) | 셸, 워크플로, 모니터, 예약이 보이고 끝난 것은 사라진다 | `bash tests/test-board-running.sh BR-05` | exit 0 | |
| K5 (AC-07) | 10분 그대로면 표시가 붙고, 9분이거나 토큰이 늘면 붙지 않는다 | `bash tests/test-board-running.sh BR-07` | exit 0 | |
| K6 (AC-08, AC-09) | 빈 묶음, sos 의 내부 작업, 셸 명령 원문이 보이지 않는다 | `bash tests/test-board-running.sh BR-08` | exit 0 | |
| K7 (AC-10, AC-11) | 읽기에 실패해도 패널이 돌고, 도는 것이 없으면 읽지 않는다 | `bash tests/test-board-running.sh BR-10` | exit 0 | |
| K8 (AC-12) | mod 세 개의 기존 시험이 모두 통과한다 | `bash tests/test-mods.sh` | exit 0 · 출력에 「FAIL=0」 | |
| K9 | 앱의 실제 창에서 비우지 못한 이유와 도는 에이전트가 보인다 | — | 수동 | 일부 — 터미널의 실제 창에서 에이전트와 셸이 보이고 끝나면 사라졌다. 앱의 비우기 줄은 설치 뒤에 본다 |
| K10 | 휴대폰 앱에서 패널이 보이는지 확인하고 결과를 README 에 적는다 | — | 수동 | 아직 — README 에 확인하지 못했다고 적었다 |
| K11 | 독립 리뷰에서 잘못 보이거나 비우기를 바꾸는 [필수] 0건 | — | 수동 | 통과 — codex 3번, [필수] 5·3·0건 |

## 결과

2027-01-01, 커밋 `7c4dce7` 에서 같은 명령으로 다시 쟀다.

- `git grep -lE "agent\.list|background_tasks|session_crons|sos-continue" -- plugins/sos-board/hooks` → 0개에서 6개 파일
- `bash tests/test-board-running.sh` → 28개 실패에서 0개 실패. 리뷰에서 찾은 결함의 시험을 더해 39개가 통과한다
- 비우지 못하는 다섯 경우의 이유 5/5, 에이전트·셸·워크플로·예약 4/4 가 보인다. 변화 없음은 9분에 붙지 않고 12분에 붙는다
- 전체 검사: bats 467개(건너뜀 19), 셸 65개 파일, 실패 0
- 터미널의 실제 창: 에이전트와 셸이 보이고, 끝난 뒤 묶음이 사라졌다

앱의 실제 창에서 비우지 못한 이유가 보이는지는 아직 재지 않았다. 휴대폰 앱도 그렇다. 채택 기준에 앱 확인이 들어 있어서, 설치한 뒤 앱에서 볼 때까지 판정하지 않는다.

판정: 보류
