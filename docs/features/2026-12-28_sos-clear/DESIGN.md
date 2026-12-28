---
type: design
project: ShipOrSink
date: 2026-12-28
status: approved
approved_by: 사용자 (2026-12-28 「구현 뒤 설정 만들기」)
---

# 사람이 비우는 명령 `/sos-clear` — 설계

## 흐름

1. 사람이 `/sos-clear` 를 친다. 앱은 `/clear` 가 아니라서 세션을 끄지 않고 엔진에 넘긴다(앱에서 확인할 가정)
2. mod 의 `command.run` 훅이 받아 접수된 자동 비우기 요청을 지우고, 0.5초 뒤 비우기를 건다
3. 그 사이 새 글이 없으면 `$.command.run({ command: 'clear' })` 를 부른다. 엔진은 세션이 쉴 때 실행한다
4. 저장 훅이 열린 작업을 `HANDOFF.md` 에 적고, 깨우기 훅이 `[clear-resume]` 턴을 시작한다. 두 훅은 고치지 않는다

## 바꾸는 파일

| 파일 | 바꾸는 것 |
|---|---|
| `plugins/sos-continue/hooks/continue.ts` | 명령 등록·처리, 안내 줄, 비우기 함수 함께 쓰기, 문구 |
| `plugins/sos-continue/hooks/clear.test.ts` | 새 시험 |
| `plugins/sos-continue/.claude-plugin/plugin.json` | 설명 |
| `plugins/sos/hooks/context_guard.py` | 부탁할 명령 고르는 문장 |
| `plugins/sos/output-styles/beginner-friendly.md` | 부탁할 명령 고르는 규칙 한 줄 |
| `plugins/sos/skills/mods/SKILL.md`, `plugins/sos/scripts/sos_mods.py`, `README.md` | mod 설명 |
| `plugins/sos-clear-probe/`, `.claude-plugin/marketplace.json`, `tests/test-mods.sh` | 시험용 mod 지우기 |
| `tests/test-sos-clear.sh` | 문구·묶음·회귀 시험과 mod 시험 감싸기 |

`continue.ts` 는 지금 278줄이다. 400줄 안에 든다.

## 보이는 글 — 지금과 바뀐 뒤

| 자리 | 지금 | 바뀐 뒤 |
|---|---|---|
| 명령 목록 | 없음 | `/sos-clear` — 세션을 켠 채 대화를 비우고 열린 작업을 이어 간다 |
| 명령을 친 뒤 | — | 대화를 비울게. 저장된 열린 작업이 있으면 새 대화가 이어 가. |
| 새 글이 먼저 왔을 때 | — | sos-continue: 새 글이 와서 비우지 않았어. 비우려면 /sos-clear 를 다시 입력해 줘. |
| 자동 비우기를 건너뛸 때 | …: <이유>. /clear 를 직접 입력해 줘. | …: <이유>. /sos-clear 를 직접 입력해 줘. |
| 비우기가 거절될 때 | /clear 를 직접 입력해 줘. | 그대로 |
| Claude 의 부탁 | `/clear` 해 줘 | 안내 줄이 있으면 `/sos-clear` 해 줘 |

안내 줄(Claude 만 읽는다): `[sos-continue] /sos-clear 를 쓸 수 있다. 사용자에게 대화 비우기를 부탁할 때 /clear 대신 /sos-clear 를 알려 준다. 앱에서 /clear 는 세션을 꺼서 열린 작업이 저절로 이어지지 않을 수 있다.`

## 고장 날 때

- 안내 줄을 못 붙이면 Claude 는 지금처럼 `/clear` 를 부탁한다
- 비우기가 거절되면 알림과 기록을 남기고 대화는 그대로다
- 되돌리기: `/sos:mods off continue` 로 명령을 끈다. 코드는 PR 을 revert 한다
