---
type: design
project: ShipOrSink
date: 2026-12-27
status: approved
approved_by: 코디네이터 (2026-12-27, 사용자가 자는 동안 자율 진행을 승인함)
---

# 컨텍스트 자동 이어 가기 — TDD 설계 & 아키텍처

AC 는 [SPEC.md](SPEC.md), 테스트 케이스는 [TC.md](TC.md), 결정은 [DECISIONS.md](DECISIONS.md) 에 있다.

## 흐름

가드 알림에서 새 대화의 첫 턴까지, 한 번의 자동 이어 가기가 지나는 길이다. 화살표마다 거절하는 갈래가 있고, 거절하면 지금처럼 사람에게 `/clear` 를 부탁한다.

```
[가드] context_guard.py  사용량 ≥ 기준
   ├─ auto_continue 꺼짐 / 저장 없음 → 「사용자에게 /clear 를 요청한다. Claude 는 직접 실행할 수 없다」
   └─ 켜짐 → 조건 + 요청 명령  python3 '<sos>/scripts/sos_continue.py' request
                │  (잠긴 턴에서도 되짚기 장치가 이 명령만 통과시킨다: restate_continue.allowed)
                ▼
[스크립트] sos_continue.py request   설정·세션·사용량을 보고
   ├─ 거절 → [sos-continue] refused reason=… , exit 3
   └─ 접수 → [sos-continue] request id=<hex> session=<sid> , exit 0   (파일 없음)
                ▼
[mod] sos-continue  tool.call(Bash) 결과를 듣는다 — 같은 세션 · 주 대화 · 데스크톱 · 원격 아님
   ├─ 거절 → context 에 「mod 거절: 이유」
   └─ 접수 → context 에 「mod 접수」, $.store 에 pending{id, sid}
                ▼  Claude 는 /clear 를 부탁하지 않고 열린 작업에 이어 할 일을 적고 끝낸다
[mod] turn.complete(주 대화)  pending 이 이 세션 것이면 한 번만 꺼내 조건을 다시 본다
   ├─ 빠짐 → { text: 「자동으로 비우지 않았다: 이유 …」 } (답 아래), 기록
   └─ 채움 → $.clock.after(0.5 s) → 새 글이 없었으면 $.command.run({ command: 'clear' })
                ▼  (거절되면 toast·기록)
[훅] SessionEnd  resume_save.py   마지막 열린 작업 → HANDOFF.md 세션 절(device=…)
[훅] SessionStart clear  resume_wake.py (asyncRewake)  자기 기기·표식 없는 절 → stderr, exit 2, 보여 준 기록
     SessionStart compact|clear  resume_recover.py   발췌(블록은 거른 것) + git
     UserPromptSubmit  resume_first.py   앱이 비운 세션의 첫 글에 목록, 보여 준 기록
```

## 모듈

옮기는 훅의 공통 해석은 `resume_lib.py` 하나에 두고, 되짚기 장치의 새 판정은 `restate_gate.py` 밖에 둔다.

| 파일 | 맡는 일 | 줄 예산 |
|---|---|---|
| `hooks/resume_lib.py` | 설정(`resume_hooks`), 개인 훅 찾기, 기기, 세션 절 읽기·쓰기(`Section`), 기기 거르기, 목록 자르기(6000바이트), 규칙 글, 보여 준 기록 읽기·쓰기, 판정 기록 | ≤ 400 |
| `hooks/resume_transcript.py` | 대화 기록에서 마지막 열린 작업 블록·`끝냄:` 줄 찾기(옛 `handoff-open-tasks.sh` 의 Found·block_in·done_in) | ≤ 200 |
| `hooks/resume_save.py` | SessionEnd: 남길 절 고르기(자기 절·보여 준 절만 바꿈, 다른 기기 절은 남김), 렌더, 잠금, 원자적 쓰기 | ≤ 300 |
| `hooks/resume_wake.py` | SessionStart clear: 목록 + 규칙을 stderr, exit 2 | ≤ 100 |
| `hooks/resume_first.py` | UserPromptSubmit: 두 길(기록 파일 있음/없음), additionalContext | ≤ 200 |
| `hooks/resume_recover.py` | SessionStart compact\|clear: 앞부분 발췌(두 번째 `##` 제목 전, 60줄), 핵심 절, git | ≤ 150 |
| `hooks/restate_app.py` | 앱이 보낸 글 판정(`<task-notification>`, 세션 사이 알림, CI, 다른 세션·팀원 메시지) — `restate_gate.py` 에서 옮김 | ≤ 80 |
| `hooks/restate_continue.py` | 잠긴 턴에 통과시킬 비우기 요청 명령인지 | ≤ 60 |
| `hooks/restate_choice.py` | 기존 「둘다 ~자」 + 새 「선택지 하나」 판정 | ≤ 200 |
| `scripts/sos_continue.py` | `request`: 조건을 보고 요청 줄 또는 거절 줄 | ≤ 200 |
| `hooks/context_guard.py` | 알림 문구를 auto_continue 로 나눔 | 기존 + 30 |
| `plugins/sos-continue/hooks/continue.ts` | mod: 요청 받기, 턴 뒤 비우기, `/sos-continue` 기록 | ≤ 300 |

## 데이터

- 세션 표식 줄: `<!-- open-tasks:session id=<id> saved=<ISO> device=<기기> -->`. 읽을 때 `device=` 는 없어도 된다(옛 절). 패널의 정규식(`[^>]*`)은 이미 덧붙은 칸을 견딘다
- 보여 준 기록 `resume/shown.tsv`: 한 줄에 `<받은 세션 id>\t<HANDOFF 절대 경로>\t<절 id>\t<saved 값>`. 쓸 때 잠그고 마지막 1000줄만 남긴다. 저장 훅은 「이 세션 id」 줄만 본다. 첫 글 훅의 「아직 안 보여 줌」은 「어느 세션 id 든」 줄을 본다
- 판정 기록 `resume/resume.log`: `<시각> <훅> <세션 앞 8자> <판정>` 한 줄씩. 글 원문은 남기지 않는다
- mod `$.store`: `pending`(`{ id, sid, at }`), `log`(최근 200줄, `{ at, event, … }`)

## 실패에 대한 태도

기준은 하나다. 고장 난 장치가 남은 일을 지우거나 세션을 막으면 안 되고, 확실하지 않으면 비우지 않는다.

| 자리 | 고장 나면 |
|---|---|
| 저장·복구·첫 글 훅 | exit 0, 출력 없음, 원인은 `resume/errors.log`(쓸 수 있을 때) |
| 깨우기 훅 | 깨울 것이 확실할 때만 exit 2, 그 밖은 exit 0 |
| 보여 준 기록 읽기 실패 | 저장 훅은 자기 절만 바꿈(남의 목록을 지우지 않음) |
| 개인 훅 찾기 실패 | sos 훅이 돈다(저장이 빠지는 것보다 겹치는 쪽이 낫다 — 같은 세션 id 절은 바꿔 쓰므로 저장은 겹쳐도 하나다) |
| 스크립트 | exit 2(쓰는 법)·3(거절), Traceback 없음 |
| mod 의 hook | `.catch` 가 `next(e)` 로 넘긴다(요청을 못 받으면 접수 줄이 없어 Claude 가 /clear 를 부탁) |
| 예약·에이전트 목록을 못 읽음 | 비우지 않음 |

## TDD 순서

1. RED: `tests/test-resume-save.sh`(TC-002~TC-004), `tests/test-resume-start.sh`(TC-005~TC-008), `tests/test-auto-continue.sh`(TC-001, TC-009~TC-011, TC-014~TC-017), `plugins/sos-continue/hooks/continue.test.ts` + 감싸는 `tests/test-continue-mod.sh`(TC-012, TC-013)
2. GREEN 1: 훅 옮기기(resume_*) — TC-001 일부, TC-002~TC-008
3. GREEN 2: 되짚기 장치(restate_app·restate_continue·restate_choice) — TC-011, TC-014
4. GREEN 3: 스크립트·가드·mod·마켓플레이스·스타일·README — TC-009, TC-010, TC-012, TC-013, TC-015, TC-016
