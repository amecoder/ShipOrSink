---
type: state
project: ShipOrSink
date: 2026-12-27
---

# 컨텍스트 자동 이어 가기 — 진행 상태

판정은 `done.sh` 출력이고, 아래는 그 출력을 옮겨 적은 것뿐이다.

```yaml
mode: tdd
stage: spec  # docs committed; RED next
done:
  script: docs/features/2026-12-27_auto-continue/done.sh
  frozen: docs/features/2026-12-27_auto-continue/done.sh.frozen
  tests_frozen_at: null  # the commit 「테스트: 컨텍스트 자동 이어 가기 시험 (RED)」
lock: null  # set at RED
branch: feat/auto-continue
```

## 기준선 (2026-12-27, 구현 전)

`DONE 0/17`, exit 1. 시험 파일이 없어 17개 모두 FAIL, ERROR 없음.
