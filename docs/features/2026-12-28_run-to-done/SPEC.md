---
type: spec
project: ShipOrSink
date: 2026-12-28
status: approved
approved_by: 사용자 (2026-12-28 「승인된 문서가 있는 일만」, 완료 조건 A1~A5 와 함께 승인)
---

# 승인된 일은 끝까지 이어 하기 — 스펙과 설계

사용자 요청(2026-12-28): 스펙, 완료 조건, 측정 조건을 다 정했으면 그 뒤로는 묻지 않고 완료까지 가고, 대화가 차면 스스로 비우고 이어 한다. 이 설정을 작업 현황 패널에서 켜고 끈다.

## 지금과 다른 점

`auto_continue` 는 컨텍스트 가드가 기준을 넘으면 어떤 일이든 스스로 비우고 이어 간다. 문서가 승인됐는지는 보지 않는다. 새 설정 `run_to_done` 은 승인된 문서가 있는 일만 이어 가고, 그 확인을 스크립트가 한다. 두 설정은 따로 켠다.

## 용어

- **승인된 일**: 기능 폴더 `docs/features/<이름>/` 의 `SPEC.md` 와 `MEASURE.md` 머리에 모두 `status: approved` 가 있고, `measure-check.py design` 을 통과하고, 「완료 기준요건」 표가 있는 일

## Acceptance Criteria

- **AC-01 (패널)**: 작업 현황 패널의 설정 화면에 「승인된 일은 끝까지」와 「/clear 때 세션 켜 두기」 스위치가 있다. 누르면 sos 설정 `run_to_done`·`keep_on_clear` 가 바뀐다. 값이 없으면 꺼짐으로 보인다
- **AC-02 (받기)**: `run_to_done` 이 켜져 있고 승인된 일의 폴더를 주면 비우기 요청 줄을 낸다. `auto_continue` 가 꺼져 있어도 된다. mod 와 되짚기 장치가 그 명령을 받는다
- **AC-03 (거절)**: 폴더를 안 줬거나, 저장소의 `docs/features/` 밖이거나, 문서가 없거나, 승인 표시가 없거나, 측정 설계나 기준요건 표가 모자라면 요청 줄을 내지 않고 이유를 말한다
- **AC-04 (묻지 않기)**: 켜져 있으면 새 글마다, 그리고 비운 뒤 새 대화가 시작될 때 Claude 에게 규칙을 알린다. 승인된 일은 다시 승인을 묻지 않고, 완료 기준요건을 모두 통과할 때까지 이어 간다. 멈추는 때는 셋이다. 문서에 없는 결정이 필요할 때, 문서에 없는 되돌리기 어려운 행동이 필요할 때, 같은 실패가 진척 없이 세 번일 때. 커밋·PR·머지는 승인한 문서에 적힌 데까지만 한다
- **AC-05 (회귀)**: 끄면 지금과 같다. 기존 시험이 모두 통과한다

## 설계

| 곳 | 바꾸는 것 |
|---|---|
| `plugins/sos/.claude-plugin/plugin.json` | 설정 `run_to_done`(기본 꺼짐) |
| `plugins/sos/scripts/sos_run_to_done.py` (새) | 승인된 일인지 판정한다. 읽기만 한다 |
| `plugins/sos/scripts/sos_continue.py` | `request --feature <폴더>` 를 받는다. 폴더 없는 `request` 는 지금처럼 `auto_continue` 만 본다 |
| `plugins/sos/hooks/run_to_done.py` (새) | 새 글과 `/clear` 뒤 시작 때 규칙을 알린다 |
| `plugins/sos/hooks/context_guard.py` | 켜져 있으면 `--feature` 가 붙은 명령을 알려 준다 |
| `plugins/sos/hooks/restate_continue.py` | 잠긴 턴에서도 `request --feature <폴더>` 를 통과시킨다. 셸 기호가 있거나 `run_to_done` 이 꺼져 있으면 막는다 |
| `plugins/sos-continue/hooks/continue.ts` | 같은 명령을 알아듣는다. 폴더가 있는 요청은 `run_to_done`, 없는 요청은 `auto_continue` 가 켜져 있을 때 받는다. `run_to_done` 만 켜졌으면, 답 끝의 이어 할 일이 모두 그 기능 폴더를 적었을 때만 비운다 |
| `plugins/sos-board/hooks/options.ts` | 스위치 두 개. 값이 없으면 꺼짐인 설정을 구분한다 |

비우는 조건은 `auto_continue` 와 같다. 데스크톱 앱에서만, 원격으로 받은 글의 턴이 아닐 때만, 컨텍스트 가드 기준을 넘었을 때만 비운다. 답 끝에 이어 할 일이 있어야 하고, 답이 결정을 묻고 있으면 비우지 않는다.

## 하지 않는 것

- 단계마다 비우기. 기준을 넘었을 때만 비운다
- 되짚기 장치 바꾸기. 비운 뒤의 새 대화는 원래 잠기지 않는다. 사용자가 새 글을 보내면 지금처럼 잠긴다
- 완료 판정을 새로 만들기. `measure-check.py criteria --run` 이 그대로 판정한다
- 머지와 릴리스
