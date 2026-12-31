---
type: design
project: ShipOrSink
date: 2027-01-01
status: approved
approved_by: 사용자 (2027-01-01 「응」, 시안과 스펙대로 만들기)
---


# 돌고 있는 일과 자동 비우기 상태 — 설계

## 정보가 오는 길

| 보일 것 | 읽는 곳 | 언제 |
|---|---|---|
| 비우기 결과 | `sos-continue` 의 새 값 `last` (`{ at, event, why, isApp }`) | 결과가 바뀔 때 |
| 에이전트 | `$.agent.list()` 의 `label`, `type`, `status`, `startTime`, `tokenCount` | 도는 것이 있는 동안 5초마다 |
| 셸, 워크플로, 모니터 | `classic.Stop` 의 `background_tasks` | 답이 끝날 때 |
| 예약 | `classic.Stop` 의 `session_crons` | 답이 끝날 때 |
| 작업이 끝남 | `prompt.submit` 의 `task-notification` 에 든 작업 번호 | 알림이 올 때 |

## 바꾸는 파일

| 파일 | 바꾸는 것 |
|---|---|
| `plugins/sos-continue/hooks/continue.ts`, `last.ts` (새) | 기록을 남기는 자리마다 마지막 결과를 `last` 값으로도 내놓는다. 새 대화가 시작되면 새로 쓴다 |
| `plugins/sos-continue/types/index.d.ts` (새) | `last` 값의 모양 |
| `plugins/sos-board/hooks/running.ts` (새) | 목록을 읽어 줄로 바꾸는 순수 함수, 변화 없음 판정 |
| `plugins/sos-board/hooks/watch.ts` (새) | 5초 읽기를 켜고 끄기, `classic.Stop` 과 알림 듣기 |
| `plugins/sos-board/hooks/clearline.ts` (새) | 비우기 줄의 글 |
| `plugins/sos-board/hooks/list.tsx`, `view.tsx`, `panel.tsx`, `kit.tsx`, `first.ts`, `types/index.d.ts` | 새 묶음과 비우기 줄 그리기 |

`run_to_done` 만 켜져 있으면 승인된 일만 스스로 비운다. 그래서 비우기 줄이 「승인된 일이면」으로 시작하고, 손으로 비우라는 옛 안내도 그대로 보인다. 앱이 아닌 화면(`isApp` 이 거짓)에서는 스스로 비우지 않으므로 비우기 줄을 그리지 않는다.

## 정한 것과 이유

- **D1. 새 mod 를 만들지 않고 `sos-board` 에 넣는다.** 창을 하나 더 열지 않아도 되고, 사용량 막대와 이유가 한곳에 보인다
- **D2. 비우기 이유는 `sos-continue` 가 내놓은 값을 읽는다.** 답 아래에 붙는 글을 다시 해석하면 문구가 바뀔 때 깨진다
- **D3. 변화 없음은 10분이다.** 에이전트가 앞에서 돌리는 셸 명령은 최대 10분까지 갈 수 있고 그동안 토큰이 늘지 않는다. 더 짧게 잡으면 정상인 일에 경고가 붙는다
- **D4. 셸에는 변화 없음 표시를 붙이지 않는다.** 셸이 일하고 있는지 알 수 있는 값이 없다
- **D5. 셸 명령의 원문을 보이지 않는다.** 화면 공유나 휴대폰에서 비밀값이 드러날 수 있다

## 받아들이는 한계

- 답을 쓰는 도중에 띄운 셸은 그 답이 끝나야 나온다
- 끝났다는 알림이 오지 않은 작업은 다음 답이 끝날 때까지 남아 있을 수 있다. 그래서 기준 시각을 함께 적는다
- 앱의 작업 목록과 일부 겹친다. 이 패널은 비우기 이유, 토큰, 변화 없음을 더 보여 준다
