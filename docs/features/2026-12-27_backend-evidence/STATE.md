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
  tests_frozen_at: c405f8f  # T1 RED
lock: tests/test-ship-effects.sh tests/_effects_lib.sh tests/fixtures/effects/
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

## 잠금을 푼 기록

- 2026-12-27 T1: `tc_005_1` 이 결과를 `json.dumps(…, sort_keys=True)` 로 꺼내 한글이 `\uc2dc…` 로 바뀌어 `<시각>` 을 찾지 못했다. 시험 버그라 `ensure_ascii=False` 만 더하고 다시 잠갔다. 기대 값과 케이스 수는 그대로다
- 2026-12-27 T1 리뷰: codex 리뷰 [필수] 12건. 결함 10건을 고치고 둘(D6·D7)은 SPEC 변경 델타로 뜻을 분명히 했다. 회귀 시험은 잠긴 파일을 건드리지 않고 새 파일 `tests/test-ship-effects-review.sh` 에 두었다(25건, 고치기 전 코드에서 17건 실패)
- 2026-12-27 T1 재리뷰: [필수] 4건. 3건을 고치고(출력 읽기, 칸 전체 가림의 행 순서) 1건은 받아들인 한계(D8)로 적었다. 회귀 시험 r2 3건 더함(고치기 전 코드에서 5건 실패)
