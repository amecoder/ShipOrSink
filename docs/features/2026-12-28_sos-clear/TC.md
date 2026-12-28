---
type: tc
project: ShipOrSink
date: 2026-12-28
status: approved
approved_by: 사용자 (2026-12-28 「구현 뒤 설정 만들기」)
---

# 사람이 비우는 명령 `/sos-clear` — 테스트 케이스

종류는 N 정상, B 경계, E 오류, R 회귀다. `mod` 는 `plugins/sos-continue/hooks/clear.test.ts`, `sh` 는 `tests/test-sos-clear.sh` 다. 시험 이름은 앞 기능과 겹치지 않게 `SC-` 로 시작한다.

| TC ID | AC | 종류 | 입력/조건 | 기대 결과 | 위치 |
|---|---|---|---|---|---|
| SC-001-1 | AC-01 | N | 데스크톱·터미널에서 세션 시작 | `sos-clear` 등록, 설명 있음, `immediate` 없음 | `mod` |
| SC-002-1 | AC-02 | N | 데스크톱에서 명령 한 번 | 0.5초 전 0번, 뒤 1번 비움 | `mod` |
| SC-002-2 | AC-02 | B | `auto_continue` 끔 / 터미널 / 원격 글 / 다른 예약 / 도는 에이전트 / 목록 없음 | 여섯 경우 모두 1번 비움 | `mod` |
| SC-002-3 | AC-02 | B | 엔진이 명령 줄 `/sos-clear` 를 새 글로도 알림 | 스스로 취소하지 않고 1번 비움 | `mod` |
| SC-003-1 | AC-03 | B | 명령 뒤 0.5초 안에 새 글 | 0번, 알림 하나, 기록 하나 | `mod` |
| SC-004-1 | AC-04 | B | 자동 요청 접수 → 명령 → 턴 끝 | 1번 | `mod` |
| SC-004-2 | AC-04 | B | 명령 두 번 잇달아 | 1번 | `mod` |
| SC-004-3 | AC-04 | N | 비운 뒤 새 대화에서 명령 다시 | 다시 1번 비움 | `mod` |
| SC-005-1 | AC-05 | E | 엔진이 비우기를 거절 | 알림에 `/clear`, 기록에 이유, 다음 명령은 동작 | `mod` |
| SC-006-1 | AC-06 | N | SessionStart 네 가지(startup·resume·clear·compact) | 안내 줄 한 번씩 | `mod` |
| SC-006-2 | AC-06 | B | 다른 훅이 붙인 글이 있음 | 그 글과 안내 줄이 모두 있음 | `mod` |
| SC-007-1 | AC-07 | N | 자동 비우기 거절·건너뜀 | 문구에 `/sos-clear` | `mod` |
| SC-007-2 | AC-07 | N | 가드 알림 세 갈래 | 부탁하는 두 갈래에 `/sos-clear` 와 `/clear` 고르는 조건이 있고, compact 만 켠 갈래에는 없음 | `sh` |
| SC-007-3 | AC-07 | N | 출력 스타일 | 고르는 규칙이 있음 | `sh` |
| SC-007-4 | AC-07 | E | `/sos-clear` 등록에 실패한 창에서 자동 비우기 거절·취소·건너뜀 | 문구에 `/clear` 가 있고 `/sos-clear` 는 없음 | `mod` |
| SC-008-1 | AC-08 | R | 사람이 `/clear` 실행 | 엔진의 비우기 1번, mod 기록·알림 없음 | `mod` |
| SC-008-2 | AC-08 | N | mod 코드와 시험 중 도구 호출 | `CronCreate` 0번 | `mod` |
| SC-009-1 | AC-09 | N | 마켓플레이스·폴더·README·mods 설명 | 시험용 mod 0, `/sos-clear` 있음 | `sh` |
| SC-010-1 | AC-10 | R | 관련 기존 시험 일곱 개 | 모두 FAIL=0 | `sh` |
