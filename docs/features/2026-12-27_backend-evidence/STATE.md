---
type: state
project: ShipOrSink
date: 2026-12-27
---

# ship 의 백엔드 증거 — 진행 상태

판정은 `done.sh` 출력이고, 아래 표는 그 출력을 옮겨 적은 것뿐이다.

```yaml
mode: tdd
stage: build  # T2
done:
  script: docs/features/2026-12-27_backend-evidence/done.sh
  frozen: docs/features/2026-12-27_backend-evidence/done.sh.frozen
  tests_frozen_at: c405f8f  # T1 RED; T2 RED = the commit 「테스트: 백엔드 증거 T2 의존 그래프 시험 (RED)」
lock: tests/test-ship-effects.sh tests/_effects_lib.sh tests/fixtures/effects/ tests/test-ship-effects-deps.sh
```

## 작업

| 작업 | AC | 단계 | PR |
|---|---|---|---|
| T1 효과 기록 | AC-01~08 | 머지 | #126 |
| T2 의존 그래프 | AC-09 | build | |
| T3 트레이스 그림 | AC-10 | 대기 | |
| T4 예시 템플릿 | AC-11 | 대기 | |
| T5 연결 | AC-12~16 (AC-15 수동) | 대기 | |

## 기준선 (2026-12-27, 구현 전)

`DONE 1/15`. AC-16(화면 증거 기존 시험)만 PASS, 나머지 14개는 시험 파일이 없어 FAIL, ERROR 없음. AC-15 는 MANUAL.

## 잠금을 푼 기록

- 2026-12-27 T1: `tc_005_1` 이 결과를 `json.dumps(…, sort_keys=True)` 로 꺼내 한글이 `\uc2dc…` 로 바뀌어 `<시각>` 을 찾지 못했다. 시험 버그라 `ensure_ascii=False` 만 더하고 다시 잠갔다. 기대 값과 케이스 수는 그대로다
- 2026-12-27 T1 리뷰: codex 리뷰 [필수] 12건. 결함 10건을 고치고 둘(D6·D7)은 SPEC 변경 델타로 뜻을 분명히 했다. 회귀 시험은 잠긴 파일을 건드리지 않고 새 파일 `tests/test-ship-effects-review.sh` 에 두었다(25건, 고치기 전 코드에서 17건 실패)
- 2026-12-27 T1 재리뷰: [필수] 4건. 3건을 고치고(출력 읽기, 칸 전체 가림의 행 순서) 1건은 받아들인 한계(D8)로 적었다. 회귀 시험 r2 3건 더함(고치기 전 코드에서 5건 실패)
- 2026-12-27 T1 수정분 리뷰 반영: 끝난 뒤에도 남은 프로세스가 출력을 계속 쓰면 읽던 쪽이 끝없이 쌓던 것을 고쳤다(끝나면 더 받지 않고, 한 갈래 32 MiB 까지만). 회귀 시험 r3_1 을 더했다. 처음 쓴 r3_1 은 `capture` 가 그룹을 끄는 것이 `setsid` 보다 먼저 와서 쓰는 프로세스가 뜨지 않아 아무것도 재지 않았다. 뜰 때까지 기다리고 떴는지도 보게 고쳤다. 고치기 전 코드에서는 메모리 상한 2 GB 아래 `MemoryError` 로 실패한다. 상한 없이 돌리면 머신 메모리를 다 쓰니(실제로 앱이 꺼졌다) 옛 코드로 잴 때는 `ulimit -v` 를 건다. 결과 회귀 33/33, 잠긴 시험 97/97, `done.sh` AC-01~08 PASS(DONE 9/15, 나머지는 T2~T5)
- 2026-12-27 70b65a7 리뷰(codex): [필수] 2건, [제안] 1건. 둘 다 상한을 넘은 출력의 앞부분만으로 판정하던 것이라(`--list` 뒤쪽 시나리오가 빠짐, 뒤에 붙은 두 번째 JSON 이 버려짐) 넘친 것을 표시해 실패로 본다. 회귀 시험 r4 2건 더함(고치기 전 코드에서 2건 실패). [제안]은 `r3_1` 의 pid 파일에 바깥 셸 pid 가 적혀 정리가 실제 `yes` 를 끄지 못한다는 것이다. 이번 범위 밖이라 고치지 않았다(`yes` 는 읽는 쪽이 닫히면 SIGPIPE 로 끝난다). 결과 회귀 35/35, 잠긴 시험 97/97, AC-01~08 PASS
