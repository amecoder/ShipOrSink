---
type: state
project: ShipOrSink
date: 2026-12-27
---

# 컨텍스트 자동 이어 가기 — 진행 상태

판정은 `done.sh` 출력이고, 아래는 그 출력을 옮겨 적은 것뿐이다.

```yaml
mode: tdd
stage: done  # reviewed twice (codex); the second review was the last; PR not opened (coordinator's scope)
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

## 검증 (2026-12-27)

`DONE 17/17` exit 0(샌드박스 밖, 237초), `CRITERIA 21/21 (수동 1)` exit 0. 자세한 수치는 `MEASURE.md` 「결과」.

작업 중 한 번, 이 세션의 되짚기 장치가 턴을 잠가 `tests/test-sos-mods.sh` Edit 하나가 막혔다(22:10 무렵). 우회하지 않고 멈췄고, 코디네이터가 사용자 승인으로 풀렸다고 알린 뒤 같은 Edit 을 다시 했다.

## 잠금을 푼 기록

- 2026-12-27 GREEN 1(훅 옮기기) 중: 시험 도구 결함 셋을 고쳤다. 기대 값과 케이스 수는 그대로다. ① `tests/_resume_lib.sh` 가 시험용 HOME 으로 `python3` 을 불러, 버전 관리 껍데기(asdf)가 exit 126 으로 실패했다 — 시작할 때 실제 인터프리터 경로(`sys.executable`)를 `PY` 에 받아 쓴다. `tests/test-auto-continue.sh` 의 가드·스크립트 실행도 같은 이유로 HOME 을 바꾸지 않거나 `PY` 를 쓴다. ② `handoff_with` 가 `$(section …)` 끝의 빈 줄이 사라진 채 절을 이어 붙여, 다음 절 표식 줄이 앞 절 마지막 줄에 붙었다 — 절 사이에 빈 줄 둘을 다시 넣는다. ③ `tests/test-resume-start.sh` TC-005-5 가 앞 케이스에서 남은 보여 준 기록을 읽었다 — 그 케이스 시작에서 기록을 지운다
- 2026-12-27 GREEN 3(스크립트·가드·mod) 중: 시험 결함 다섯을 고쳤다. 기대 값과 케이스 수는 그대로다. ① `tests/test-auto-continue.sh` 의 `req` 가 인자가 없을 때 `request` 를 채워 넣어 「인자 없음」 케이스가 실제로 인자를 주었다 — `"$@"` 그대로 넘긴다. ② TC-010-3 이 깨진 대화 기록을 기준 시각 뒤에 써서 「파일을 안 만든다」 검사가 그 파일을 셌다 — 기록을 기준 시각 전에 따로 만든다. ③ 가드 문구 케이스가 자동 compact 기본값(켜짐)으로 돌아 /clear 문구가 나오지 않았다 — 그 케이스만 `autoCompactEnabled: false` 설정을 둔다. ④ mod 시험의 TC-012-2(다른 세션)·TC-012-3 이 엔진 자리 훅을 뒤에 하나 더 걸었는데 먼저 건 훅이 답했다 — `world` 의 Bash 답을 바꿀 수 있게 했다. ⑤ `tests/test-sos-mods.sh` 의 목록 줄 기대가 이름 칸 폭(6자)을 넘는 `continue` 의 빈칸 수와 달랐다 — 출력 그대로 한 칸으로 고쳤다. 그리고 `tests/test-mods.sh` 의 「모델·에이전트 호출 없음」 검사가 에이전트 목록 읽기(`$.agent.list()`)까지 막아, 읽기만은 빼도록 고쳤다(DECISIONS D22)
- 2026-12-27 리뷰 1차(codex, `origin/main..8bab745`): [필수] 8건, [제안] 3건. 회귀 케이스는 새 파일 `tests/test-auto-continue-review.sh`(r1_1~r1_11, r1_mod)와 `plugins/sos-continue/hooks/review.test.ts`(R1-3·4·5·10)에 두었다. 고치기 전 셸 PASS=18 FAIL=38, mod R1 시험 12개 가운데 10개 실패
  - 그 뒤 고치면서 회귀 시험 결함 하나를 고쳤다: `review.test.ts` 의 `world(on, auto = true)` 가 `undefined` 를 기본값 `true` 로 바꿔 「설정 없음」 케이스가 켜짐으로 돌았다 — `'missing'` 으로 설정 칸을 비운다. 그리고 `continue.test.ts` 의 `world` 에 `auto_continue` 켜짐 설정을 더했다(mod 가 설정을 직접 읽게 된 뒤 기존 케이스의 전제, D26). 기대 값과 케이스 수는 그대로다
- 2026-12-27 리뷰 2차(codex, `8bab745..37127aa`, **마지막 리뷰 — 이 수정분은 다시 리뷰받지 않는다**, 코디네이터 결정): [필수] 2건, [제안] 2건. 회귀 케이스를 같은 두 파일에 더했다(셸 r2_3·r2_4·r2_mod, mod R2-1·R2-2). 고치기 전 셸 PASS=62 FAIL=5, mod 36개 가운데 3개 실패. mod 시험의 엔진 자리 Bash 답은 호출마다 새 16자리 id 를 내게 바꿨다(두 파일 `world`·`fresh` — 같은 id 를 다시 받지 않게 한 뒤 기존 케이스의 전제). 기대 값과 케이스 수는 그대로다

