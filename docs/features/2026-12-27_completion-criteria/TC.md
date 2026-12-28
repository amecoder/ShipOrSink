---
type: spec
project: ShipOrSink
date: 2026-12-27
status: approved
approved_by: 코디네이터 (2026-12-27, 사용자가 자는 동안 자율 진행을 승인함)
---

# 완료 기준요건 출력 — 테스트 케이스

[SPEC.md](SPEC.md) 의 AC 마다 뽑았다. 종류는 N 정상, B 경계, E 오류, R 회귀다. 테스트 위치는 `파일::함수` 이고 함수 이름에 TC 번호가 들어 있다.

- `cr` = `tests/test-measure-criteria.sh` (스크립트, 시험마다 임시 git 저장소)
- `wire` = `tests/test-measure-criteria-wiring.sh` (스텔스·훅·문서·기존 시험)

| TC ID | AC | 종류 | 입력/조건 | 기대 결과 | 테스트 위치 | 상태 |
|---|---|---|---|---|---|---|
| TC-001-1 | AC-01 | N | 기계 줄 둘, 수동 줄 하나(결과 칸 「사람이 봤다」) | exit 0, 머리 줄 `\| # \| 기준요건 \| 확인 명령 \| 통과 기준 \| 결과 \|`, 줄 순서 K1·K2·K3, 기계 줄 「아직 재지 않음」, 수동 줄 「사람이 봤다」 | `cr::tc_001_1` | todo |
| TC-001-2 | AC-01 | N | 줄 명령이 `touch made.txt` | `made.txt` 가 생기지 않고 파일 sha256 이 같다 | `cr::tc_001_2` | todo |
| TC-001-3 | AC-01 | B | 결과 칸 없는 표의 수동 줄 | 「수동 — 사람이 적는다」 | `cr::tc_001_3` | todo |
| TC-002-1 | AC-02 | E | 절 없음 / 절에 표 없음 / 머리 줄만 | 셋 다 exit 2, 표준 오류에 「완료 기준요건」 | `cr::tc_002_1` | todo |
| TC-002-2 | AC-02 | E | `통과 기준` 칸이 없는 표 | exit 2, 「통과 기준」을 말함 | `cr::tc_002_2` | todo |
| TC-002-3 | AC-02 | E | 줄 번호 `X1`, 같은 `K1` 두 번 | exit 1, 그 줄 결과 칸에 「줄 오류」, 다른 줄은 그대로 나옴 | `cr::tc_002_3` | todo |
| TC-002-4 | AC-02 | E | 명령 칸이 맨 글 / 인라인 코드 둘 | exit 1, 「명령」을 말함 | `cr::tc_002_4` | todo |
| TC-002-5 | AC-02 | E | 통과 기준 `통과하면`, `exit 0 · exit 1`, `수동 · exit 0`, `exit 300`, `출력에 「」` | 다섯 다 그 줄만 줄 오류, exit 1 | `cr::tc_002_5` | todo |
| TC-002-6 | AC-02 | E | 없는 파일, 폴더, 인자 없음, 모르는 인자, `--timeout abc`, `--timeout 0` | 모두 exit 2 | `cr::tc_002_6` | todo |
| TC-002-7 | AC-02 | B | 기준요건 칸에 `A \| B` | 그 줄 칸 수가 다섯이고 `A \| B` 가 그대로 | `cr::tc_002_7` | todo |
| TC-003-1 | AC-03 | N | `true`=exit 0, `false`=exit 0, `false`=exit 1, `python3 -c '…exit(3)'`=exit 3 | PASS·FAIL·PASS·PASS, FAIL 칸에 `exit 1`, `CRITERIA 3/4 (수동 0)`, exit 1 | `cr::tc_003_1` | todo |
| TC-003-2 | AC-03 | N | `echo hello world` 출력에 「hello」, `echo bye` 출력에 「hello」, 표준 오류에만 `oops` | PASS·FAIL(「없음」)·PASS | `cr::tc_003_2` | todo |
| TC-003-3 | AC-03 | N | `exit 0 · 출력에 「hi」`: `echo hi` / `bash -c 'echo hi; exit 1'` | PASS / FAIL | `cr::tc_003_3` | todo |
| TC-003-4 | AC-03 | N | 기계 줄 둘 통과, 수동 줄 하나 | 수동 줄 `MANUAL`, `CRITERIA 2/2 (수동 1)`, exit 0 | `cr::tc_003_4` | todo |
| TC-003-5 | AC-03 | B | 모두 수동 | exit 1, `CRITERIA 0/0 (수동 2)` | `cr::tc_003_5` | todo |
| TC-003-6 | AC-03 | B | 마지막 줄 `last-line`, 300자 줄 | 근거에 「last-line」, 긴 줄은 120자에서 잘리고 `…` | `cr::tc_003_6` | todo |
| TC-004-1 | AC-04 | E | `--timeout 2`, `sleep 30` 다음 `true` | 첫 줄 FAIL 「시간 초과」, 둘째 PASS, 10초 안에 끝남 | `cr::tc_004_1` | todo |
| TC-004-2 | AC-04 | E | 손자 `sleep 60` 을 남기는 명령, `--timeout 2` | 끝난 뒤 손자가 살아 있지 않음 | `cr::tc_004_2` | todo |
| TC-004-3 | AC-04 | E | `--total 2`, `sleep 5` 두 줄 | 둘 다 FAIL, 10초 안에 끝남 | `cr::tc_004_3` | todo |
| TC-004-4 | AC-04 | B | 64 MiB 출력 뒤 `THE-END` | PASS, 근거에 `THE-END`, 자식 최대 메모리 < 40 MiB | `cr::tc_004_4` | todo |
| TC-004-5 | AC-04 | B | 찾을 글이 64 KiB 조각 경계에 걸침(앞 글 65533~65537 바이트) | 다섯 다 PASS | `cr::tc_004_5` | todo |
| TC-004-6 | AC-04 | E | 없는 프로그램, 잘못된 줄 뒤의 바른 줄 | 없는 프로그램 FAIL 「실행할 수 없음」, 바른 줄 PASS, exit 1 | `cr::tc_004_6` | todo |
| TC-005-1 | AC-05 | N | 문서가 `docs/features/x/` 에 있고 명령 `ls docs` 출력에 「features」 | PASS (저장소 루트에서 돎) | `cr::tc_005_1` | todo |
| TC-005-2 | AC-05 | E | `echo a > m1`, `touch m2; touch m3`, `true && touch m4`, `echo $HOME`, `ls *`, `FOO=1 env`, `touch m5 \| cat`, `(touch m6)`, `touch m7 &` | 모두 줄 오류(「셸」), `m*` 파일 없음 | `cr::tc_005_2` | todo |
| TC-005-3 | AC-05 | N | `bash -c 'echo a \| tr a b'` 출력에 「b」 | PASS | `cr::tc_005_3` | todo |
| TC-005-4 | AC-05 | N | 기계 줄 둘 | 표준 오류에 문서 경로와 「명령 2개」 | `cr::tc_005_4` | todo |
| TC-005-5 | AC-05 | E | git 저장소 밖 문서에 `--run` | exit 2 | `cr::tc_005_5` | todo |
| TC-005-6 | AC-05 | E | 출력 `a\|b</details>&<x>` 와 ESC 문자 | 근거에 `a\|b&lt;/details&gt;&amp;&lt;x&gt;`, ESC 없음, 칸 수 다섯 | `cr::tc_005_6` | todo |
| TC-006-1 | AC-06 | N | K1(AC-01) 통과, K2(AC-02) 실패, K3(AC 없음) 통과, `--acs AC-01` | K2 「뒤 작업」, `CRITERIA 2/2`, exit 0 | `cr::tc_006_1` | todo |
| TC-006-2 | AC-06 | N | 같은 표, `--acs AC-02` | K2 FAIL, exit 1 | `cr::tc_006_2` | todo |
| TC-006-3 | AC-06 | B | K4(AC-01, AC-03), `--acs AC-03` | K4 를 돌림 | `cr::tc_006_3` | todo |
| TC-006-4 | AC-06 | E | `--acs foo` | exit 2 | `cr::tc_006_4` | todo |
| TC-007-1 | AC-07 | R | 절 없는 옛 문서에 `design` | exit 0, 표준 오류에 「알림」과 「완료 기준요건」 | `cr::tc_007_1` | todo |
| TC-007-2 | AC-07 | N | 바른 절 | `design` exit 0, 알림 없음 | `cr::tc_007_2` | todo |
| TC-007-3 | AC-07 | E | 절에 잘못된 줄 / 표 없음 | `design` exit 1, 「완료 기준요건」 | `cr::tc_007_3` | todo |
| TC-007-4 | AC-07 | R | `docs/features/*/MEASURE.md` 전부 | 바꾸기 전 스크립트(`fc21908`)와 `design`·`result` 종료 코드가 같다 | `cr::tc_007_4` | todo |
| TC-008-1 | AC-08 | N | 기준요건 표가 있는 승인된 기능 폴더 | `start` exit 0 | `wire::tc_008_1` | todo |
| TC-008-2 | AC-08 | E | 절을 뺀 것 / 잘못된 줄 | `start` exit 1, 「완료 기준요건」 | `wire::tc_008_2` | todo |
| TC-008-3 | AC-08 | E | 시작 뒤 결과까지 채웠는데 기준요건 줄 `false` = exit 0 | `merge-ok` exit 1, 머지 명령 없음, 「K2」 | `wire::tc_008_3` | todo |
| TC-008-4 | AC-08 | N | 같은 저장소, 실패 줄이 `K2 (AC-02)` 이고 작업 T1 은 AC-01 만 | `merge-ok` exit 0 | `wire::tc_008_4` | todo |
| TC-009-1 | AC-09 | N | `done.sh` 를 말하는 완료 보고, 표 없음 | `criteriaTable` 알림 | `wire::tc_009_1` | todo |
| TC-009-2 | AC-09 | N | 같은 보고에 기준요건 표 / `CRITERIA 5/5` 줄 | 알림 없음 | `wire::tc_009_2` | todo |
| TC-009-3 | AC-09 | B | 작은 일 보고(기능 문서를 말하지 않음) | `criteriaTable` 없음 | `wire::tc_009_3` | todo |
| TC-009-4 | AC-09 | B | 표가 코드 블록 안에만 | 알림 | `wire::tc_009_4` | todo |
| TC-009-5 | AC-09 | N | 설정 `measure_check=false` | 출력 없음 | `wire::tc_009_5` | todo |
| TC-010-1 | AC-10 | N | `references/measure.md` | `## 완료 기준요건` 절, 그 아래 첫 블록이 `criteria` exit 0, 「셸」·`bash -c`·「비밀」 | `wire::tc_010_1` | todo |
| TC-010-2 | AC-10 | N | spec·ship·cycle 스킬, quick-mode | spec: `criteria`·승인 묶음, ship 2단계: `criteria --run`·「PR 을 만들지 않는다」·「가설·검증」, PR 표 `\| 기준요건 \|`, cycle 스텔스: `criteria`, quick: Step 3·4 사이 `criteria --run` | `wire::tc_010_2` | todo |
| TC-010-3 | AC-10 | N | 출력 스타일 | 「작업을 시작할 때」와 「작업 완료 보고」 두 절에 「완료 기준요건」 | `wire::tc_010_3` | todo |
| TC-011-1 | AC-11 | R | 기존 시험 목록 | 모두 exit 0 | `wire::tc_011_1` | todo |
| TC-012-1 | AC-12 | N | 이 기능 `MEASURE.md` | `result` exit 0, `criteria` exit 0 | `wire::tc_012_1` | todo |
