---
type: state
project: ShipOrSink
date: 2026-12-27
---

# 완료 기준요건 출력 — 진행 상태

판정은 `done.sh` 출력이고, 아래는 그 출력을 옮겨 적은 것뿐이다.

```yaml
mode: tdd
stage: done  # GREEN 72e0ff7, measured; PR not opened (coordinator's scope)
done:
  script: docs/features/2026-12-27_completion-criteria/done.sh
  frozen: docs/features/2026-12-27_completion-criteria/done.sh.frozen
  tests_frozen_at: null  # the commit 「테스트: 완료 기준요건 출력 시험 (RED)」
lock: tests/test-measure-criteria.sh tests/test-measure-criteria-wiring.sh  # by agreement; no sos lock hook here (CLAUDE.md)
branch: feat/completion-criteria
```

## 기준선 (2026-12-27, 구현 전)

`DONE 0/12`, exit 1. 시험 파일이 없어 12개 모두 FAIL, ERROR 없음.

## RED (2026-12-27)

새 시험 두 파일과 공용 도우미 `tests/_lib.sh` 의 `measure_doc`(기준요건 한 줄을 더함, 두 번째 인자로 바꾸거나 `none` 으로 뺌)을 커밋했다. 이 뒤로 두 시험 파일은 잠근다 — 고치려면 아래 「잠금을 푼 기록」에 이유를 적는다.

- `bash tests/test-measure-criteria.sh TC-001` … `TC-007` → PASS/FAIL 3/9, 4/30, 5/20, 8/14, 4/23, 1/8, 11/7
- `bash tests/test-measure-criteria-wiring.sh TC-008` … `TC-012` → 4/7, 6/2, 0/23, 14/0, 0/2
- 지금도 통과하는 것은 「명령이 돌지 않았다」, 「시간 안에 끝났다」처럼 명령이 없어도 참인 줄과, 회귀 케이스 TC-007-4·TC-011(옛 문서·기존 시험이 그대로인지)이다

## GREEN (2026-12-27, `72e0ff7`)

잠긴 두 시험 파일은 고치지 않았다. GREEN 뒤 `bats tests/lint.bats` 의 shellcheck 가 공용 도우미 `measure_doc` 을 인자 없이 부르는 스텔스 시험 네 곳에 SC2119(info)를 냈다. 두 번째 인자를 더해서 생긴 것이라 `tests/_lib.sh` 함수 머리에 `# shellcheck disable=SC2120` 과 이유를 달았다(잠긴 파일 아님, 동작 변화 없음).

## 잠금을 푼 기록

없음.
