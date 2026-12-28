---
type: brief
project: ShipOrSink
date: 2026-12-28
status: approved
approved_by: 사용자 (2026-12-28 「구현 뒤 설정 만들기」)
---

# 사람이 비우는 명령 `/sos-clear` — 기획 요약

## 문제 정의

데스크톱 앱에서 사람이 `/clear` 를 치면, 걸린 일(예약, `/loop` 깨우기, 백그라운드 작업)이 없을 때 앱이 세션을 끈 뒤 비운다. 그러면 `SessionStart:clear` 가 오지 않아 깨우기 훅이 돌지 않고, 사람이 첫 글을 보내야 일이 이어진다.
요청 원문은 `docs/plans/2026-12-28_clear-이어하기-15번-요청-원문.md`(요청 15번)다.

## 조사로 확인한 것 (2026-12-28, 리눅스 데스크톱 앱 45.8.2)

- 앱은 `/clear` 를 엔진에 보내기 **전에** 세션을 끌지 정한다(`canClearInProcess`). 걸린 일이 없으면 엔진에 알리지 않고 세션을 끈다. 그래서 mod 가 `/clear` 를 받는 순간 예약을 거는 방법은 쓸 수 없다
- 리눅스 앱에서도 같다. 앱 로그의 `Stopping session` 다음 `Clearing session` 이 12-21~12-24 에 네 번 있다. 예약이 있던 12-28 10:27 비우기에는 없다
- mod 가 `$.command.run({ command: 'clear' })` 로 실행한 `/clear` 는 세션을 끄지 않았고 저장 훅과 깨우기 훅이 모두 돌았다(맥 시험 2026-12-26 15:01, `docs/features/2026-12-27_auto-continue/DECISIONS.md` D1)

## 한 문장

사람이 `/sos-clear` 를 치면 mod `sos-continue` 가 세션을 켠 채 `/clear` 를 실행하고, 새 대화가 저장된 열린 작업을 입력 없이 이어 간다.

## 타겟과 이유

데스크톱 앱에서 스스로 대화를 비우는 사람. 지금은 Claude 가 미리 `[clear-keepalive]` 예약을 걸어야 이어지는데, Claude 가 잊거나 되짚기 장치가 턴을 잠그면 빠진다.

## 성공 지표

예약이 없는 앱 세션에서 `/sos-clear` 를 치면 앱 로그에 `Stopping session` 이 없고, `[clear-resume]` 턴이 입력 없이 시작된다.

## 제외와 남는 빈틈

- `/clear` 를 그대로 치면 지금과 같다. 앱이 정하는 일이라 sos 가 바꿀 수 없다(요청의 원하는 결과 1번을 `/clear` 로는 채우지 못한다)
- 개인 설정의 `[clear-keepalive]` 규칙 고치기: 맥 확인 뒤 설정 저장소에서 한다
- 릴리스와 태그: 앱에서 확인한 뒤 따로 승인받는다
