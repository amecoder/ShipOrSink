---
type: state
project: ShipOrSink
date: 2026-12-28
---

# 사람이 비우는 명령 `/sos-clear` — 진행 상태

판정은 `done.sh` 출력이다. 이 문서는 그 출력을 옮겨 적은 것이다.

```yaml
mode: tdd
stage: done  # 앱 확인(K13·K14)은 머지 뒤 사람이 한다
done:
  script: docs/features/2026-12-28_sos-clear/done.sh
  frozen: docs/features/2026-12-28_sos-clear/done.sh.frozen
  tests_frozen_at: RED 커밋 「테스트: 사람이 비우는 명령 /sos-clear 시험 (RED)」
lock: tests/test-sos-clear.sh tests/test-mods.sh plugins/sos-continue/hooks/clear.test.ts
branch: feat/sos-clear
base: 272c505
```

## RED (2026-12-28)

`DONE 0/10`. mod 시험은 22개 실패, 37개 통과(기존 36개와 SC-008-1)다. 실패 이유는 모두 `/sos-clear` 와 안내 줄이 없어서다. `tests/test-mods.sh` 에서는 지울 시험용 mod 를 대상에서 뺐다.

## GREEN 중간 (2026-12-28)

`DONE 8/10`, mod 시험 58 통과 1 실패. AC-05 와 AC-10 이 같은 시험 SC-005-1 때문에 실패한다.

- SC-005-1 은 기록에 `past a Stop` 이 있는지 본다. mod 시험 도구는 가짜 명령이 던진 오류 글을 넘기지 않고 `no implementation for command.run` 으로 바꾼다. 기능은 이유를 기록하고 있고, 시험이 찾는 글자가 틀렸다
- 고칠 안: 글자 대신 `clear-refused` 기록에 빈 값이 아닌 이유가 있는지 본다. 함께 더할 시험: SC-002-3(엔진이 `/sos-clear` 줄을 새 글로도 알릴 때 스스로 취소하지 않음)
- 시험이 잠겨 있어 사용자 승인을 받고 고쳤다(아래 기록)

옛 시험 `continue.test.ts` 의 TC-013-2 기대값 한 줄은 SPEC 「변경 델타」대로 `/clear` 에서 `/sos-clear` 로 바꿨다. 이 파일은 잠금 대상이 아니다.

## 잠금을 푼 기록

- 2026-12-28, 사용자 승인 「시험 고치기」: `clear.test.ts` 의 SC-005-1 기대값 한 줄을 고치고 SC-002-3 을 더했다. 고친 뒤 같은 세 파일을 다시 잠갔다

## 리뷰

- 1차 (codex, 2026-12-28): [필수] 3 · [제안] 1, 모두 반영. 회귀 시험은 잠금 밖의 새 파일 `plugins/sos-continue/hooks/clear-review.test.ts`(SCR-1~4)다. 고치기 전 5개 실패
  1. `/sos-clear 사용법을 …` 처럼 명령으로 시작하는 새 글을 새 글로 세지 않던 것
  2. 비우기가 끝나기 전에 다시 치면 두 번 비우던 것. 고치다가 「거절된 뒤 명령이 막히는」 틈도 찾아 시험을 더했다
  3. 기다리는 동안 다른 `/clear` 나 이어 열기로 대화가 바뀌면 새 대화를 비우던 것
  4. 명령 등록에 실패해도 안내 줄을 붙이던 것
- 2차 (codex, 고친 커밋만): [필수] 2 · [제안] 1, 모두 반영. 회귀 시험 SCR-5~7(고치기 전 3개 실패)
  1. 비우는 중에 다시 친 명령이, 첫 비우기가 먼저 끝나면 한 번 더 비우던 것
  2. 명령을 받아 저장소를 고치는 사이에 대화가 바뀌면 새 대화의 비우기를 걸던 것
  3. `/sos-continue` 등록이 실패하면 `/sos-clear` 등록을 건너뛰던 것
- 3차 (codex, 고친 커밋만): [필수] 1, 반영. 회귀 시험 SCR-8(고치기 전 실패). 저장소 정리가 실패하면 명령은 오류로 끝나는데 대화는 비우던 것. 이제 정리가 실패해도 말한 대로 비운다
- 4차 (codex, 고친 커밋만): [필수] 0 · [제안] 1. 로그 저장이 실패하는 경우의 시험을 더하자는 제안은 반영하지 않았다. 기록만 빠지고 비우기에는 영향이 없다
