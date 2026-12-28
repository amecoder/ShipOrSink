---
type: measure
project: ShipOrSink
date: 2026-12-28
status: approved
approved_by: 사용자 (2026-12-28 「완료하고 릴리즈 및 적용 다하고 리포트해줘, 확인 생략」)
---

# 승인된 일은 스위치 하나로 끝까지 — 측정 문서

## 가설

`run_to_done` 하나를 켜면 승인된 일이 대화를 비우면서도 사람에게 묻지 않고, 승인 문서의 `until` 에 적힌 데까지 간다. 지금은 비우면 스텔스가 끊긴다.

## 기준선

2026-12-28, 커밋 `d5f8163`, 리눅스. 임시 저장소에 도는 스텔스 상태를 만들고 훅을 직접 불렀다.

- `python3 plugins/sos/hooks/stealth_loop.py stop` (사용량 75%, 기준 40%) → `block` 1번. 비우기 요청을 시킨 것 0번
- `bash plugins/sos/hooks/context-guard.sh` (스텔스 중 75%) → 알림 0줄
- `python3 plugins/sos/hooks/stealth_loop.py stop` (비운 뒤의 새 세션 번호) → 이어 간 것 0번
- `python3 plugins/sos/hooks/stealth_guard.py` 에 `git tag v0.21.0` 과 `gh release create v0.21.0` → 둘 다 exit 2
- `grep -c auto_continue plugins/sos-board/hooks/options.ts` → 0

## 판정 기준

- 채택: K1~K10 이 모두 통과한다. K10 에서 한 번 이상 비우고, 질문이 0번이고, `until` 에 적힌 데서 끝난다
- 기각: 비운 뒤 이어 가지 못하거나, 중간에 묻거나, `until` 을 넘어 머지·릴리스하거나, 승인 안 된 일을 시작한다

## 측정 방법

- AC-01~AC-09: `bash tests/test-one-switch.sh OS-00N` (샌드박스 밖에서 돌린다)
- K10: 비공개 시험 저장소의 승인된 작은 기능을 리눅스 앱에서 돌린다. `context_guard_pct` 를 낮춰 비우기를 일으키고, 대화 기록에서 비운 횟수, 질문 수, 멈춘 자리를 센다. 끝나면 값을 되돌린다
- 전체: 셸 시험과 bats 를 나눠 동시에 돌린다

## 완료 기준요건

| # | 기준요건 | 확인 명령 | 통과 기준 | 결과 |
|---|---|---|---|---|
| K1 (AC-01) | 켜져 있고 승인됐을 때만 시작하게 한다 | `bash tests/test-one-switch.sh OS-001` | exit 0 | PASS — exit 0, 끝 줄 「PASS=20 FAIL=0」 |
| K2 (AC-02) | `until` 대로 PR 이나 머지에서 끝난다 | `bash tests/test-one-switch.sh OS-002` | exit 0 | PASS — exit 0, 끝 줄 「PASS=27 FAIL=0」 |
| K3 (AC-03) | 적힌 태그의 릴리스만 연다 | `bash tests/test-one-switch.sh OS-003` | exit 0 | PASS — exit 0, 끝 줄 「PASS=63 FAIL=0」 |
| K4 (AC-04) | 대화가 차면 비울 틈을 준다 | `bash tests/test-one-switch.sh OS-004` | exit 0 | PASS — exit 0, 끝 줄 「PASS=17 FAIL=0」 |
| K5 (AC-05) | 새 대화가 같은 단계를 넘겨받는다 | `bash tests/test-one-switch.sh OS-005` | exit 0 | PASS — exit 0, 끝 줄 「PASS=41 FAIL=0」 |
| K6 (AC-06) | 못 비워도 멈추지 않는다 | `bash tests/test-one-switch.sh OS-006` | exit 0 | PASS — exit 0, 끝 줄 「PASS=25 FAIL=0」 |
| K7 (AC-07) | 원격에서 시작한 일도 비운다 | `bash tests/test-one-switch.sh OS-007` | exit 0 | PASS — exit 0, 끝 줄 「PASS=2 FAIL=0」 |
| K8 (AC-08) | 패널에서 켜고 끄면 설정이 바뀐다 | `bash tests/test-one-switch.sh OS-008` | exit 0 | PASS — exit 0, 끝 줄 「PASS=6 FAIL=0」 |
| K9 (AC-09) | 끄면 지금과 같다 | `bash tests/test-one-switch.sh OS-009` | exit 0 | PASS — exit 0, 끝 줄 「PASS=12 FAIL=0」 |
| K10 (AC-01, AC-05) | 앱에서 비우며 묻지 않고 적힌 데까지 간다 | — | 수동 | 아직 재지 않음 |

## 결과

2026-12-29, 커밋 `9cd9dba` 와 시험 틀 한 줄, 리눅스.

- `measure-check.py criteria --run`: CRITERIA 9/9 (수동 1). 새 시험은 구현 전 58개 실패에서 0개 실패가 됐다
- 기준선과 같은 자리: 찬 대화의 Stop 훅이 비우기를 시킨 것 0번 → 1번, 비운 뒤의 새 세션이 이어 간 것 0번 → 1번, 승인된 태그의 `git tag`·`gh release create` 는 모두 머지된 뒤 exit 2 → 0, 패널의 `auto_continue` 0 → 있음. 스텔스 중 컨텍스트 가드는 그대로 조용하다
- 실제 엔진: 앱과 같은 방식(stream-json, Claude Code 2.1.358)으로 띄운 세션에서 승인 글 하나로 시작해 한 번 비우고, 질문 0번으로 `until: pr` 에서 끝났다. 162초. 플러그인 복사본의 설정 값(기준 25%)과 `gh` 는 시험용이다. 첫 실행에서는 하위 에이전트의 보고가 스텔스를 멈추는 문제가 나와 고쳤다
- 전체 검사: 셸 63묶음, bats 467개(건너뜀 19) 실패 0. `test-measure-criteria-wiring.sh` 는 시험 틀에 `until:` 을 더한 뒤 다시 돌렸다
- 리뷰: codex 세 번, [필수] 9·5·0. 릴리스 리뷰는 다섯 번, [필수] 4·1·1·1·0
- 릴리스 0.21.0(`2443d07`) 직전에 K1~K6 을 다시 돌려 실패 0. 전체 검사도 셸 63묶음, bats 467개(건너뜀 19) 실패 0. 리눅스 설치본은 0.21.0 이고 태그와 파일 내용이 같다
- 앱에서 `auto_continue` 로 한 번 비우고 저절로 이어 갔다(2026-12-29 00:20, 리눅스 앱). `run_to_done` 으로 한 것이 아니라 K10 으로 세지 않는다
- 남은 것: K10. 데스크톱 앱에서 처음부터 끝까지 돌려 본다. 그때까지 판정하지 않는다
