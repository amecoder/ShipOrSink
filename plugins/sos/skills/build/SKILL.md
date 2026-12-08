---
name: build
description: >-
  TDD from an approved TC.md: commit failing tests, lock them, then write
  the minimum code to pass. Stage 3 of sos:cycle, or when asked ("TDD 로
  구현"). Needs a TC.md (sos:tc).
---

# sos:build — TDD 구현과 테스트 잠금

`SOS_ROOT` 는 이 스킬의 Base directory 에서 두 단계 위다. 자세한 RED·GREEN·REFACTOR 절차는 [implement-tdd.md](../../references/implement-tdd.md) 다.

## 순서

0. **시안**: 사람이 눈으로 판단하는 것(화면, 문구, CLI 출력, 보고서 모양)을 바꾸는데 기능 폴더(없으면 [design-preview.md](../../references/design-preview.md#저장-위치) 의 규칙으로 정한 폴더)의 `preview/PREVIEW.md` 에 `상태: 컨펌` 또는 `상태: 결정` 줄이 없으면, 테스트를 쓰기 전에 [design-preview.md](../../references/design-preview.md) 대로 시안부터 컨펌받는다. 테스트는 컨펌된 시안을 기준으로 쓴다.
1. **RED**: TC.md 의 행마다 테스트를 쓴다. 테스트 이름에 TC 번호를 넣는다(`test_tc_003_1_...`). 돌려서 **실패 이유가 "기능이 없어서"인지** 확인한다. 문법 오류나 import 오류로 실패하면 RED 가 아니다.
2. **RED 커밋**: 테스트만 커밋한다. 이 커밋 해시를 STATE.md `tests_frozen_at` 에 적는다.
3. **잠금**: 테스트 위치를 잠근다.
   ```bash
   bash "$SOS_ROOT/scripts/sos-lock.sh" on tests/      # 프로젝트 테스트 위치에 맞춰 패턴을 준다
   ```
   잠긴 동안 테스트 파일을 고치거나 지우면 훅이 막는다(exit 2).
4. **GREEN**: 테스트를 통과하는 최소한의 코드를 쓴다.
5. **REFACTOR**: 제품 코드만 정리한다. 테스트는 잠겨 있다.

## 테스트가 막힐 때

훅이 "잠긴 테스트"라고 막으면 우회하지 않는다. 다른 명령이나 다른 도구로 같은 파일을 고치려 하지 않는다.

- 테스트가 스펙과 다르게 보이면 멈추고 사용자에게 묻는다. 스펙이 바뀐 것이면 `sos:regress` 로 가서 TEST-LEDGER 에 줄을 쓰고 사람 승인을 기다린다.
- 새 TC 가 필요하면 `sos:tc` 로 돌아가 표에 행을 더하고, 사용자가 승인한 뒤 잠금을 잠시 풀고(`sos-lock.sh off`) 그 테스트만 더한 다음 다시 잠근다. 푼 이유를 STATE.md 에 남긴다.

## 끝나는 조건

RED 커밋이 있고, 잠금이 켜져 있고(`sos-lock.sh status` exit 0), 테스트가 통과한다. 다음은 `sos:done`.
