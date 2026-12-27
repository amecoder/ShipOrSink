---
type: state
project: ShipOrSink
date: 2026-12-27
---

# ship 의 백엔드 증거 — 진행 상태

판정은 `done.sh` 출력이고, 아래 표는 그 출력을 옮겨 적은 것뿐이다.

```yaml
mode: tdd
stage: build  # T1
done:
  script: docs/features/2026-12-27_backend-evidence/done.sh
  frozen: docs/features/2026-12-27_backend-evidence/done.sh.frozen
  tests_frozen_at: null
lock: none
```

## 작업

| 작업 | AC | 단계 | PR |
|---|---|---|---|
| T1 효과 기록 | AC-01~08 | 대기 | |
| T2 의존 그래프 | AC-09 | 대기 | |
| T3 트레이스 그림 | AC-10 | 대기 | |
| T4 예시 템플릿 | AC-11 | 대기 | |
| T5 연결 | AC-12~16 (AC-15 수동) | 대기 | |

## 기준선 (2026-12-27, 구현 전)

`DONE 1/15`. AC-16(화면 증거 기존 시험)만 PASS, 나머지 14개는 시험 파일이 없어 FAIL, ERROR 없음. AC-15 는 MANUAL.
