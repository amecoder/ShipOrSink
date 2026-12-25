---
type: state
project: ShipOrSink
date: 2026-12-24
---

# ship 의 증거 단계 — 진행 상태

스텔스 실행 중이다(2026-12-24 시작, 결정자 Fable 5.2). 판정은 `done.sh` 출력이고, 아래 체크박스는 그 출력을 옮겨 적은 것뿐이다.

```yaml
done:
  script: docs/features/2026-12-24_ship-evidence/done.sh
  frozen: docs/features/2026-12-24_ship-evidence/done.sh.frozen
  tests_frozen_at: f916ce6  # T1 RED snapshot commit
  loop_iter: 0
  stall: 0
```

## 작업

작업마다 build, done, ship, 리뷰, 머지 순서로 간다. PR 번호는 머지 때 적는다.

| 작업 | AC | 단계 | PR |
|---|---|---|---|
| T1 증거 찍기와 결과 기록 | AC-01~06, AC-13 | build (RED f916ce6, 테스트 잠금) | |
| T2 가림 | AC-11, AC-12 | 대기 | |
| T3 PR 본문 증거 영역 | AC-07~10 | 대기 | |
| T4 ship 과 스텔스 연결 | AC-14~16, AC-20 | 대기 | |
| T5 doctor 안내와 정리 | AC-17~19 | 대기 | |

## 기준선 (2026-12-24, 구현 전)

`DONE 0/19`, 19개 모두 FAIL, ERROR 없음. AC-20 은 MANUAL.
