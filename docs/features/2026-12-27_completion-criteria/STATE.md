---
type: state
project: ShipOrSink
date: 2026-12-27
---

# 완료 기준요건 출력 — 진행 상태

판정은 `done.sh` 출력이고, 아래는 그 출력을 옮겨 적은 것뿐이다.

```yaml
mode: tdd
stage: tc
done:
  script: docs/features/2026-12-27_completion-criteria/done.sh
  frozen: docs/features/2026-12-27_completion-criteria/done.sh.frozen
  tests_frozen_at: null  # the RED commit
lock: off  # this repository installs no sos settings (CLAUDE.md)
branch: feat/completion-criteria
```

## 기준선 (2026-12-27, 구현 전)

`DONE 0/12`, exit 1. 시험 파일이 없어 12개 모두 FAIL, ERROR 없음.
