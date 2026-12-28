---
type: measure
project: ShipOrSink
date: 2026-12-28
status: approved
approved_by: 사용자 (2026-12-28 「구현 뒤 설정 만들기」)
---

# 사람이 비우는 명령 `/sos-clear` — 측정 문서

## 가설

예약이 없는 데스크톱 앱 세션에서 사람이 `/sos-clear` 를 치면 세션이 꺼지지 않고, 새 대화가 저장된 열린 작업을 입력 없이 이어 간다. 지금 `/clear` 는 같은 조건에서 세션을 꺼서 이어지지 않는다.

## 기준선

2026-12-28, main `272c505` 에서 쟀다.

- 리눅스 앱 로그: `grep -hE "Stopping session|Clearing session" ~/.config/Claude/logs/main*.log` → 같은 세션의 두 줄이 같은 초에 이어진 비우기 4번(12-21, 12-22 두 번, 12-24)
- `/sos-clear`: `grep -c "sos-clear'" plugins/sos-continue/hooks/continue.ts` → 0
- 기존 시험(샌드박스 밖): `bash tests/test-mods.sh` → PASS=17 FAIL=0, `bash tests/test-sos-mods.sh` → PASS=25 FAIL=0, `bash tests/test-context-guard.sh` → PASS=53 FAIL=0, `bash tests/test-output-style.sh` → PASS=40 FAIL=0, `bash tests/test-continue-mod.sh TC-012` 와 `TC-013` → 각각 PASS=3 FAIL=0
- RED(시험만 더한 때): `bash docs/features/2026-12-28_sos-clear/done.sh` → `DONE 0/10`, `bash tests/test-sos-clear.sh` → PASS=10 FAIL=29, mod 시험은 새 시험 23개 가운데 22개 실패(지금도 맞는 SC-008-1 만 통과)

## 판정 기준

- 채택: 아래 표의 기계 줄이 모두 통과하고, 리눅스 앱과 맥 앱에서 한 번씩 친 `/sos-clear` 모두 `Stopping session` 0건에 `[clear-resume]` 턴이 입력 없이 시작된다
- 기각(반증 조건): 어느 앱에서든 세션이 꺼지거나 새 대화가 저절로 시작되지 않는다. 한 번 친 명령이 두 번 비운다. mod 가 예약을 만든다
- 맥을 재기 전에는 「리눅스에서 채택, 맥 미확인」으로 적는다

## 측정 방법

- AC-01~AC-10: `bash tests/test-sos-clear.sh SC-0NN`. `done.sh` 의 같은 AC 줄이 같은 명령을 부른다
- 앱 확인(K13·K14)은 머지 뒤 사람이 한다
  1. `claude plugin marketplace update shiporsink` 다음 `/sos:mods install continue`(이미 있으면 `claude plugin update sos-continue@shiporsink`), 그다음 앱을 다시 켠다
  2. 새 세션에서 `CronList` 가 비었는지 묻고, 답 끝 열린 작업에 「`/clear` 뒤에 시작」인 `(진행 중)` 일 하나를 적게 한다
  3. `/sos-clear` 를 치고 아무것도 입력하지 않은 채 30초 기다린다
  4. 앱 로그에서 그 시각의 `Stopping session` 과, 새 대화 첫 턴이 `[clear-resume]` 인지 본다. 로그 자리는 리눅스 `~/.config/Claude/logs/main.log`, 맥 `~/Library/Logs/Claude/main.log` 다

## 완료 기준요건

| # | 기준요건 | 확인 명령 | 통과 기준 | 결과 |
|---|---|---|---|---|
| K1 (AC-01) | 명령 목록에 `/sos-clear` 가 있다 | `bash tests/test-sos-clear.sh SC-001` | exit 0 | |
| K2 (AC-02) | 어디서 치든 한 번 비운다 | `bash tests/test-sos-clear.sh SC-002` | exit 0 | |
| K3 (AC-03) | 새 글이 먼저 오면 비우지 않는다 | `bash tests/test-sos-clear.sh SC-003` | exit 0 | |
| K4 (AC-04) | 겹쳐도 한 번만 비운다 | `bash tests/test-sos-clear.sh SC-004` | exit 0 | |
| K5 (AC-05) | 거절되면 알리고 기록한다 | `bash tests/test-sos-clear.sh SC-005` | exit 0 | |
| K6 (AC-06) | 새 대화마다 안내 줄이 붙는다 | `bash tests/test-sos-clear.sh SC-006` | exit 0 | |
| K7 (AC-07) | mod 가 있으면 `/sos-clear` 를 부탁한다 | `bash tests/test-sos-clear.sh SC-007` | exit 0 | |
| K8 (AC-08) | 원래 `/clear` 와 예약을 건드리지 않는다 | `bash tests/test-sos-clear.sh SC-008` | exit 0 | |
| K9 (AC-09) | 시험용 mod 가 없고 설명이 있다 | `bash tests/test-sos-clear.sh SC-009` | exit 0 | |
| K10 (AC-10) | 관련 기존 시험이 통과한다 | `bash tests/test-sos-clear.sh SC-010` | exit 0 | |
| K11 (전체) | 완료 검사가 모두 통과한다 | `bash docs/features/2026-12-28_sos-clear/done.sh` | exit 0 · 출력에 「DONE 10/10」 | |
| K12 | 독립 리뷰 [필수] 0건 | — | 수동 | codex 네 번: [필수] 3·2·1·0 |
| K13 | 리눅스 앱에서 꺼지지 않고 이어 간다 | — | 수동 | 2026-12-28 12:52:57 통과: 앱 로그에서 이 비우기 때 `Stopping session` 0건, 1초 뒤 새 대화로 바뀌고 `[clear-resume]` 턴이 입력 없이 시작했다. 확인 못 한 것: 목록에 `(진행 중)` 일이 없어 실제로 이어서 하는지는 못 봤다 |
| K14 | 맥 앱에서 꺼지지 않고 이어 간다 | — | 수동 | 2026-12-28 13:25:25 통과(맥 세션이 알린 결과, sos 0.19.0): 앱 로그의 13:24~13:27 에 이 세션의 `Stopping session` 0건, 1초 뒤 새 대화에서 `[clear-resume]` 턴이 입력 없이 시작했다. 깨우기는 그 맥의 개인 훅이 맡았고 sos 의 이어 하기 훅은 아니다. 확인 못 한 것: 목록에 `(진행 중)` 일이 없어 실제로 이어서 하는지는 못 봤다 |

## 결과

2026-12-28, main `31dfd33` 위에서 같은 명령으로 다시 쟀다.

- 완료 검사: `bash docs/features/2026-12-28_sos-clear/done.sh` → `DONE 0/10` 에서 `DONE 10/10`
- mod 시험: `claude plugin test plugins/sos-continue` → 37 통과·22 실패(시험만 더한 때)에서 71 통과·0 실패
- 전체 검사: bats 467개 모두 통과, `tests/test-*.sh` 60개 파일 모두 실패 0(리뷰 1차를 고친 커밋에서). 그 뒤에는 `plugins/sos-continue/` 와 이 문서들만 바뀌어 그와 관련된 시험을 다시 돌렸다
- 앱 확인: 리눅스 앱 통과(K13), 맥 앱 통과(K14). 두 번 모두 목록에 `(진행 중)` 일이 없었다

판정: 채택. 리눅스 앱과 맥 앱 모두 `Stopping session` 0건이고 `[clear-resume]` 턴이 입력 없이 시작했다. 새 대화가 `(진행 중)` 일을 실제로 이어서 하는 것은 아직 못 봤다.
