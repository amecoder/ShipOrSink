---
type: measure
project: ShipOrSink
date: 2026-12-26
status: approved
approved_by: 사용자 (2026-12-26 대화 승인)
---

# 완료 측정 설계 — 측정 문서

이 기능 자체의 완료를 이 문서로 잰다. 설계 네 칸은 구현 전에, 결과는 ship 전에 채운다.

## 가설

측정 설계 기능을 넣으면, 측정 설계가 빠진 기능은 스텔스 시작과 머지 관문에서 막히고, 측정 세 줄이 빠진 승인 답과 판정이 빠진 완료 보고는 다음 답 직전에 알림을 받는다. 지금 sos 는 셋 다 아무 말 없이 통과시킨다.

## 기준선

구현 전에 잰다. 앞 두 줄은 `feat/measure-design` 머리(`c9284a4`), 뒤 두 줄은 RED 커밋 직전의 `feat/measure-core`(`6bfc93d` 위, 새 시험만 더한 트리)에서 쟀다.

- 측정 관련 문장: `grep -c '가설:' plugins/sos/output-styles/beginner-friendly.md` → 0
- 판정 스크립트: `test -f plugins/sos/scripts/measure-check.py; echo $?` → 1 (없음)
- 새 시험(RED 커밋 직후, `feat/measure-core` 의 `6bfc93d` 위): `bash tests/test-measure-check.sh` → PASS=4 FAIL=42, `bash tests/test-measure-hook.sh` → PASS=16 FAIL=36 (출력이 없어야 하는 케이스는 훅이 없어도 통과한다), `bash tests/test-measure-docs.sh` → PASS=15 FAIL=46
- 스텔스 시작: MEASURE.md 없는 승인된 기능 폴더에서 `sos_stealth.py start` 종료 코드 → 0 (`bash tests/test-stealth-run.sh TC-006-1` 이 exit 1 을 기대하고 0 을 받음). `bash tests/test-stealth-run.sh TC-006` → PASS=3 FAIL=7 (결과가 빈 채로 `merge-ok` 도 exit 0)

## 판정 기준

- 채택: 같은 시험이 FAIL=0 이고(AC-02·03·06·09·10·11·12·13 을 맡은 케이스 전부), 스텔스 시작이 MEASURE.md 없을 때 exit 1, 기존 시험 전부 통과(AC-15)
- 기각(반증 조건): 측정 설계가 빠진 입력 가운데 하나라도 관문을 통과하거나 알림 없이 지나가면 기각. 기존 시험 하나라도 실패해도 기각

## 측정 방법

전후 같은 명령과 같은 입력이다.

- AC-02·AC-03·AC-07: `bash tests/test-measure-check.sh`
- AC-09·AC-10·AC-11: `bash tests/test-measure-hook.sh`
- AC-06: `bash tests/test-stealth-run.sh`
- AC-12·AC-13: 패널 시험(`tests/test-mods.sh` 가 부르는 bun 시험)
- AC-15: `bats --jobs 8 tests/*.bats` 와 `tests/test-*.sh` 전부
- `done.sh` 의 같은 AC 줄이 위 명령을 부른다

## 결과

ship 전에 같은 명령으로 다시 잰 값을 적는 자리다.

<ship 전에 같은 명령으로 다시 재서 적는다. 마지막 줄은 `판정: 채택` 또는 `판정: 기각`>
