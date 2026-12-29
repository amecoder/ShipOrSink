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
| K10 (AC-01, AC-05) | 앱에서 비우며 묻지 않고 적힌 데까지 간다 | — | 수동 | 통과 — 2026-12-29 10:38~10:41, 리눅스 앱. 비움 1번, 질문 0번, PR 에서 멈춤 |

## 결과

2026-12-29, 커밋 `9cd9dba` 와 시험 틀 한 줄, 리눅스.

- `measure-check.py criteria --run`: CRITERIA 9/9 (수동 1). 새 시험은 구현 전 58개 실패에서 0개 실패가 됐다
- 기준선과 같은 자리: 찬 대화의 Stop 훅이 비우기를 시킨 것 0번 → 1번, 비운 뒤의 새 세션이 이어 간 것 0번 → 1번, 승인된 태그의 `git tag`·`gh release create` 는 모두 머지된 뒤 exit 2 → 0, 패널의 `auto_continue` 0 → 있음. 스텔스 중 컨텍스트 가드는 그대로 조용하다
- 실제 엔진: 앱과 같은 방식(stream-json, Claude Code 2.1.358)으로 띄운 세션에서 승인 글 하나로 시작해 한 번 비우고, 질문 0번으로 `until: pr` 에서 끝났다. 162초. 플러그인 복사본의 설정 값(기준 25%)과 `gh` 는 시험용이다. 첫 실행에서는 하위 에이전트의 보고가 스텔스를 멈추는 문제가 나와 고쳤다
- 전체 검사: 셸 63묶음, bats 467개(건너뜀 19) 실패 0. `test-measure-criteria-wiring.sh` 는 시험 틀에 `until:` 을 더한 뒤 다시 돌렸다
- 리뷰: codex 세 번, [필수] 9·5·0. 릴리스 리뷰는 다섯 번, [필수] 4·1·1·1·0
- 릴리스 0.21.0(`2443d07`) 직전에 K1~K6 을 다시 돌려 실패 0. 전체 검사도 셸 63묶음, bats 467개(건너뜀 19) 실패 0. 리눅스 설치본은 0.21.0 이고 태그와 파일 내용이 같다
- 앱에서 `auto_continue` 로 한 번 비우고 저절로 이어 갔다(2026-12-29 00:20, 리눅스 앱). `run_to_done` 으로 한 것이 아니라 K10 으로 세지 않는다
- K10 (2026-12-29, 리눅스 앱, sos 0.21.0, sos-continue 0.4.0, Claude Opus 5.6 1M): 비공개 시험 저장소에서 작업 하나짜리 기능을 두 번 돌렸다. 시험 세션은 `start_session` 으로 열었고 승인 글도 그것으로 넣었다

| 볼 것 | 첫 시험 (기준 15%) | 두 번째 시험 (기준 13%) |
|---|---|---|
| 비운 횟수 | 0번 | 1번 (10:38:47 접수, 10:38:51 비움) |
| 중간 질문 | 0번 | 0번 |
| 멈춘 자리 | PR, 머지 안 함 | PR, 머지 안 함 |
| `Stopping session` | 재지 않음 | 0건 |
| 판정 | 하지 않음 | 채택 |

- 첫 시험이 비우지 않은 까닭: 사용량은 답이 끝날 때(Stop 훅)만 본다. 첫 답이 끝날 때 약 149,800토큰으로 15%(150,000)에 못 미쳤고, 그 뒤로는 답 하나로 끝까지 갔다
- 비운 뒤: 새 대화가 스텔스를 넘겨받아 같은 작업 T1 을 이어 갔고, 상태는 `finished`, 작업은 `pr` 로 끝났다. 사람의 글은 0번이다
- 끝난 뒤 `context_guard_pct` 와 `run_to_done` 을 원래대로 돌렸다

판정: 채택. K1~K10 이 모두 통과했다. 비운 뒤 이어 가지 못하거나, 중간에 묻거나, `until` 을 넘어 머지하는 일은 두 시험에서 없었다.

## 시험에서 찾은 문제

2026-12-29 에 셋 다 고쳤다. 앱에서 다시 돌려 보지는 않았고, 아래 시험으로 확인했다.

- **F1**: 앱이 보낸 「시작한 세션이 턴을 끝냈다」 알림을 되짚기 장치가 새 글로 보고 턴을 잠갔다. 승인받은 일의 마무리까지 막혔다. 고침: 알림만 온 글은 직전 상태를 두고, 뒤에 붙은 사람 말만으로 승인을 판정한다(`tests/test-restate-gate.sh` G44)
- **F2**: 비운 뒤 훅이 만든 `HANDOFF.md` 와 `.claude/sessions/` 때문에 ship 의 증거 검사가 「커밋하지 않은 변경」으로 실패했다. 시험 세션은 스펙에 없는 `HANDOFF.md` 와 `.claude/sessions/.gitignore` 를 PR 에 넣어 풀었다. `HANDOFF.md` 는 sos 저장 훅이나 개인 저장 훅이, `.claude/sessions/` 는 시험 기계의 개인 보관 스크립트가 만든다. 고침: 열린 작업 목록만 달라진 `HANDOFF.md` 와 추적하지 않는 세션 기록은 변경으로 세지 않는다(`tests/test-session-records.sh`)
- **F3**: 잠금 훅이 다른 파일에 쓸 글 안의 `done.sh` 나 테스트 경로만 보고 셸 명령을 막았다. 재현됐다. 고침: 다른 명령이 붙은 `cat` here-doc, `git commit -F -`, `gh pr … --body-file -`, 글만 쓰는 Python 은 글로 읽는다(`tests/test-stealth-guard.sh` G-text). `rm`·`cp`·`mv`·`tee` 가 든 명령이 잠긴 경로를 읽기만 해도 막히는 것은 그대로다

## 확인하지 못한 것

- 실제 GitHub 릴리스까지 가는 `until: release`, 맥 앱
- 작업이 여럿인 기능을 앱에서 돌리는 것
