---
type: state
project: ShipOrSink
date: 2026-12-27
---

# 컨텍스트 자동 이어 가기 — 진행 상태

판정은 `done.sh` 출력이고, 아래는 그 출력을 옮겨 적은 것뿐이다.

```yaml
mode: tdd
stage: red  # RED committed; GREEN next
done:
  script: docs/features/2026-12-27_auto-continue/done.sh
  frozen: docs/features/2026-12-27_auto-continue/done.sh.frozen
  tests_frozen_at: null  # the commit 「테스트: 컨텍스트 자동 이어 가기 시험 (RED)」
lock: tests/_resume_lib.sh tests/test-resume-save.sh tests/test-resume-start.sh tests/test-auto-continue.sh tests/test-continue-mod.sh plugins/sos-continue/hooks/continue.test.ts plugins/sos-board/hooks/handoff-device.test.ts  # by agreement, as in the earlier features
branch: feat/auto-continue
```

## 기준선 (2026-12-27, 구현 전)

`DONE 0/17`, exit 1. 시험 파일이 없어 17개 모두 FAIL, ERROR 없음.

## RED (2026-12-27)

새 시험 네 파일·공용 도우미 `tests/_resume_lib.sh`·mod 시험 `plugins/sos-continue/hooks/continue.test.ts`·패널 시험 `plugins/sos-board/hooks/handoff-device.test.ts` 를 커밋했다. 기존 `tests/test-mods.sh`(새 mod 를 validate·test 대상에 더함)와 `tests/test-sos-mods.sh`(`continue` 목록·설치 두 줄)도 함께 고쳤다. 이 뒤로 새 시험 파일은 잠근다 — 고치려면 아래 「잠금을 푼 기록」에 이유를 적는다.

샌드박스 안에서 돌린 결과(PASS/FAIL):

- `bash tests/test-resume-save.sh` → 27/58 (훅 파일이 없어 exit 126, 「남는다·없다」꼴 검사만 우연히 통과)
- `bash tests/test-resume-start.sh` → 15/76
- `bash tests/test-continue-mod.sh` → 1/2 (mod 모듈 없음)
- `bash tests/test-auto-continue.sh TC-001`·`TC-009`·`TC-010`·`TC-011`·`TC-014`·`TC-015`·`TC-016` → 2/12, 4/10, 1/30, 17/6, 8/4, 1/4, 1/6
- 되짚기 장치 기준선(요청 13번 표): 범위 있는 답 뒤 「리눅스」·「빼기」·앞부분 「원래 기기로」는 지금 잠김(FAIL 4), 나머지 다섯 줄(잠김 넷·「둘다 고치자」 풀림)은 지금도 기대대로다. 다른 세션·팀원 메시지는 풀린 턴을 다시 잠근다(FAIL 3, 요청 4번 재현). 잠긴 턴에서 요청 명령은 막힌다(FAIL 3)

## 잠금을 푼 기록

(없음)
