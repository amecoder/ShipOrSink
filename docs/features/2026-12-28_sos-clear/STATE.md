---
type: state
project: ShipOrSink
date: 2026-12-28
---

# 사람이 비우는 명령 `/sos-clear` — 진행 상태

판정은 `done.sh` 출력이다. 이 문서는 그 출력을 옮겨 적은 것이다.

```yaml
mode: tdd
stage: build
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

## 잠금을 푼 기록

없음
