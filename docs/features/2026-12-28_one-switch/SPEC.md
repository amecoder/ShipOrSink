---
type: spec
project: ShipOrSink
date: 2026-12-28
status: approved
approved_by: 사용자 (2026-12-28 「완료하고 릴리즈 및 적용 다하고 리포트해줘, 확인 생략」)
---

# 승인된 일은 스위치 하나로 끝까지 — 스펙과 설계

사용자 결정(2026-12-28): 「승인된 일은 끝까지」(`run_to_done`)와 스텔스를 하나로 합친다. 스위치를 켜면 승인된 일을 스텔스 장치가 끌고 가고, 대화가 차면 비우며 이어 간다. 어디까지 갈지는 승인 문서에 적는다.

## 지금 안 되는 까닭

- `run_to_done` 은 Claude 에게 알리기만 한다. Claude 가 답을 끝내면 거기서 멈춘다
- 스텔스는 턴이 끝날 때마다 다음 단계를 시켜서, 비우기가 실행될 틈이 없다. 컨텍스트 가드도 알리지 않는다
- 스텔스는 세션 번호에 묶인다. 비우면 번호가 바뀌어 이어지지 않는다

## 용어

- **승인된 일**: 기능 폴더의 `SPEC.md`·`TC.md`·`DESIGN.md`·`MEASURE.md` 머리에 모두 `status: approved` 가 있고, `done.sh.approved` 와 측정 설계, 「완료 기준요건」 표가 있는 일. 스텔스 시작 점검이 보는 것에 `MEASURE.md` 의 승인 표시를 더한 것이다(스위치를 켰을 때만)
- **끝나는 곳**: `SPEC.md` 머리의 `until:` 값. `pr`, `merge`, `release` 가운데 하나다

## Acceptance Criteria

- **AC-01 (시작)**: `run_to_done` 이 켜져 있고 문서가 승인되면, Claude 가 묻지 않고 스텔스를 시작하도록 알린다. 문서가 모자라면 시작하지 않고 빠진 것을 말한다. 꺼져 있으면 지금처럼 `/sos:cycle --stealth` 로만 시작한다
- **AC-02 (끝나는 곳)**: `until` 이 없거나 세 값 밖이면 시작 점검이 실패한다. `pr` 이면 PR 을 만든 뒤 그 작업을 끝낸 것으로 보고 머지 명령을 막는다. `merge` 면 지금의 머지 관문을 거친다
- **AC-03 (릴리스)**: `until: release` 면 `release_tag:` 도 있어야 한다. 모든 작업이 머지된 뒤에만, 그 이름의 태그 만들기·푸시와 GitHub 릴리스를 통과시킨다. 다른 태그, 패키지·이미지 배포, 강제 푸시, 기본 브랜치 푸시는 그대로 막는다
- **AC-04 (비울 틈)**: 스텔스 중에 사용량이 `context_guard_pct` 이상이면 Stop 훅이 다음 단계 대신 비우기 요청을 시킨다. mod 가 접수하면 그 턴은 끝나게 둔다
- **AC-05 (이어받기)**: 비운 뒤 새 대화가 같은 작업 폴더에서 스텔스를 넘겨받아 같은 작업과 단계에서 이어 간다. 다른 폴더의 세션이나 비우기로 시작하지 않은 세션은 넘겨받지 못한다
- **AC-06 (못 비웠을 때)**: 요청이 거절되거나 비우기가 실행되지 않으면 스텔스는 멈추지 않고 다음 단계로 간다. 같은 단계에서 요청을 되풀이하지 않는다
- **AC-07 (원격)**: 휴대폰에서 시작한 일도 스텔스 중이면 비운다. 사람이 글을 쓰면 스텔스가 먼저 멈추므로, 대화하는 중에는 비우지 않는다
- **AC-08 (패널)**: 설정 화면에 `auto_continue` 스위치를 더한다. 「승인된 일은 끝까지」의 설명을 새 동작에 맞춘다. 스텔스 스위치는 따로 만들지 않는다
- **AC-09 (회귀)**: 스위치를 끄면 `until` 점검 말고는 지금과 같다. 사람이 글을 쓰면 멈추는 것, 완료 조건 잠금, 머지 관문은 켜도 그대로다

## 설계

| 곳 | 바꾸는 것 |
|---|---|
| `plugins/sos/scripts/sos_stealth.py` | `until`·`release_tag` 읽기와 시작 점검, 작업 상태 `pr`, `MEASURE.md` 승인 점검 |
| `plugins/sos/hooks/stealth_guard.py`, `plugins/sos/scripts/sos_stealth_until.py` (새) | 끝나는 곳에 맞춘 머지·태그·릴리스 판정 |
| `plugins/sos/hooks/stealth_loop.py` | 사용량이 차면 비우기를 시키고, 접수되면 턴을 끝내게 둔다 |
| `plugins/sos/hooks/stealth_handoff.py` (새) | 비우며 끝난 세션이 남긴 표시를 새 세션이 넘겨받는다. 저장된 목록이 없으면 첫 턴을 깨운다 |
| `plugins/sos/scripts/sos_continue.py`, `sos_run_to_done.py` | `--feature` 요청은 이 세션이 돌리는 스텔스의 폴더일 때만 받는다 |
| `plugins/sos-continue/hooks/continue.ts` | 스텔스의 요청이면 원격이어도 받는다. 건너뛰면 스텔스를 다시 잇는다 |
| `plugins/sos/hooks/run_to_done.py` | 알림 문구. 승인되면 스텔스를 시작하게 한다 |
| `plugins/sos-board/hooks/options.ts` | `auto_continue` 스위치, 설명 |
| `plugins/sos/skills/cycle/SKILL.md`, `skills/spec/SKILL.md`, README | `until` 쓰는 법, 바뀐 흐름 |

### 구현 전에 앱에서 확인할 것

- **P1**: Stop 훅이 턴을 끝내게 둔 뒤 mod 의 비우기가 실행되고, 새 대화가 입력 없이 시작한다
- **P2**: mod 가 비우기를 건너뛰었을 때 새 턴을 스스로 시작할 수 있다

둘 가운데 하나라도 안 되면 구현하지 않고 멈춰서 알린다.

2026-12-28 별도 세션(Claude Code 2.1.358)에서 둘 다 됐다. 앱 창이 아니라 터미널에서 확인했다.

## 바뀌는 결정

- `run_to_done` 이 요구하는 문서가 둘에서 넷과 `done.sh.approved` 로 는다. 0.20.0 에서 두 문서로 쓰던 일은 스위치만으로 이어 가지 못한다
- 원격으로 받은 글의 턴에서는 비우지 않는다는 결정(자동 이어 가기 D9)에 AC-07 의 예외가 생긴다
- 기존 스텔스 문서에는 `until:` 한 줄을 더해야 한다. CHANGELOG 에 옮기는 법을 쓴다

## 하지 않는 것

- 승인 없이 시작하기. `status: approved` 는 사람이 승인한 뒤에만 적는다
- 되짚기 장치 바꾸기
- 터미널에서 비우기. 지금처럼 데스크톱 앱에서만 비운다. 터미널의 스텔스는 압축을 쓴다
