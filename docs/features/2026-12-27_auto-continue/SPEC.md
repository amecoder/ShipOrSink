---
type: spec
project: ShipOrSink
date: 2026-12-27
status: approved
approved_by: 코디네이터 (2026-12-27, 사용자가 자는 동안 자율 진행을 승인함)
---

# 컨텍스트 자동 이어 가기 — 기능 명세

근거는 같은 폴더 `BRIEF.md`, 코디네이터의 맡기는 글, 요청 문서 「sos 에 요청할 것」 1~14번이다. 열어 둔 것을 정한 기록은 `DECISIONS.md` 다.

## 용어

- **저장 훅**: 세션이 끝날 때(SessionEnd, 모든 이유) 마지막 답의 「열린 작업」 블록과 `끝냄:` 줄을 프로젝트 `HANDOFF.md` 의 `<!-- open-tasks:start -->`·`<!-- open-tasks:end -->` 사이에 세션별 절로 저장하는 훅(`resume_save.py`)
- **세션 절**: `<!-- open-tasks:session id=<id> saved=<ISO 시각> device=<기기> -->` 한 줄로 시작하는 목록 하나. `device=` 가 없는 절은 「표식 없는 절」이다
- **기기**: 환경 변수 `SOS_DEVICE`(영문·숫자·`_`·`-` 1~32자)가 있으면 그 값, 없으면 `mac`·`linux`·`windows`(파이썬 `sys.platform` 에서)
- **보여 준 기록**: 훅이 새 대화에 붙인 세션 절의 `(HANDOFF 경로, 절 id, saved 값, 기기 표식)` 을 받은 세션 id 와 함께 적은 줄들. 자리는 `${CLAUDE_PLUGIN_DATA}/resume/shown.tsv`
- **깨우기 훅**: `/clear` 직후(SessionStart `clear`, `asyncRewake`) 저장된 목록을 표준 오류로 내고 exit 2 로 새 턴을 시작하는 훅(`resume_wake.py`)
- **늦은 깨우기 훅**: 앱이 비운 세션의 첫 입력이 명령일 때 저장된 목록으로 새 턴을 시작하는 훅(SessionStart `startup|resume`, `asyncRewake`, `resume_late.py` · D40)
- **첫 글 훅**: 앱이 `/clear` 없이 비운 세션의 첫 글에 저장된 목록을 붙이는 훅(UserPromptSubmit, `resume_first.py`)
- **복구 훅**: compact·clear 직후 `HANDOFF.md` 발췌와 git 상태를 넣는 훅(SessionStart `compact|clear`, `resume_recover.py`)
- **비우기 요청**: Claude 가 Bash 로 `python3 '<sos>/scripts/sos_continue.py' request` 를 돌려 받는 요청 줄 `[sos-continue] request id=<16진수> session=<세션 id>`
- **이어 할 일**: 열린 작업 번호 줄 가운데 `(진행 중)` 이나 「`/clear` 뒤에 시작」이 적힌 줄
- **개인 훅**: 사용자 `settings.json`(`CLAUDE_CONFIG_DIR` 또는 `~/.claude`)의 `hooks` 에 등록된 명령 가운데 `handoff-open-tasks.sh`·`clear-resume-wake.sh`·`clear-resume-first-prompt.sh`·`session-compact-recover.sh` 를 부르는 것

## 기능 요구사항

- FR-01: 저장·이어 하기 훅을 sos 가 제공하고 켜고 끌 수 있다(요청 1·5)
- FR-02: 설정을 켠 데스크톱 앱 세션은 조건을 채우면 턴이 끝난 뒤 스스로 `/clear` 를 한 번 하고, 새 대화가 이어 간다(요청 1·2·8)
- FR-03: 조건이 빠지거나 비울 수 없으면 지금처럼 사용자에게 `/clear` 를 부탁한다(요청 3·8)
- FR-04: 열린 작업이 빠지거나 겹치지 않고 다른 기기 목록을 건드리지 않는다(요청 9~12)
- FR-05: 되짚기 장치가 이 기능을 막지 않고, 사용자의 글이 아닌 메시지로 잠금 상태가 바뀌지 않으며, 선택지 하나를 고른 답을 승인으로 센다(요청 4·13·14)

## 비기능 요구사항

- 훅은 어떤 입력에도 실패를 밖으로 내지 않는다: 저장·복구·첫 글 훅은 exit 0, 깨우기 훅은 깨울 때만 exit 2. 파이썬 Traceback 을 출력하지 않는다
- 열린 작업은 잃지도 겹치지도 않는다: 읽지 못한 기록·파일은 지우지 않는 쪽으로 판정한다
- 파일에 비밀 값을 쓰지 않는다. 비우기 요청은 파일을 만들지 않는다
- 파일 800줄, 함수 50줄 이하. 코드 주석·식별자는 영어, 문서는 한국어. 공개 저장소라 `자기야`·개인 경로를 쓰지 않는다

## Acceptance Criteria

- **AC-01 (설정)**: `plugin.json` 에 `auto_continue`(boolean, 기본 `false`)와 `resume_hooks`(boolean, 기본 `true`)가 있고 README 설정 표에 두 줄이 있다. `resume_hooks` 가 `false` 면 저장·깨우기·첫 글·복구 훅 넷이 아무것도 쓰거나 출력하지 않고 exit 0 이다. `hooks.json` 은 넷을 SessionEnd(빈 matcher)·SessionStart `clear`(`asyncRewake: true`)·UserPromptSubmit·SessionStart `compact|clear` 에 한 번씩 등록한다
- **AC-02 (저장 훅 옮기기)**: 개인 `test-handoff-open-tasks.sh` 의 H1~H9·H11~H23 이 sos 판에서 같은 결과다(마지막 블록만, 코드 블록·하위 에이전트 무시, `없음` 처리, 새 파일 만들기, 네 세션 동시 종료, 제목 단계, `끝냄:` 세기, 들여쓰지 않은 목록, 깨진 입력에 exit 0). 새로 쓰는 세션 표식 줄에 `device=<기기>` 가 들어간다
- **AC-03 (보여 준 목록만 지우기 · 요청 9·10)**: 저장 훅은 자기 세션 절과, 보여 준 기록에서 이 세션이 받은 `(경로, id, saved)` 가 그대로인 절만 바꾼다. 세션 시작 전에 저장됐어도 기록에 없는 절은 남는다. 기록 파일을 읽을 수 없으면 자기 절 말고는 지우지 않는다. 깨우기 훅과 첫 글 훅(두 길 모두)은 붙인 절을 기록에 남기고, 첫 글 훅으로 목록을 받은 세션이 끝나면 그 목록은 이 세션의 목록으로 바뀐다. `/clear` 로 시작했다는 사실만으로는 지우지 않는다
- **AC-04 (기기 표식 · 요청 11)**: 깨우기·첫 글·복구 훅은 자기 기기 절과 표식 없는 절만 붙이고 다른 기기 절은 붙이지 않는다. 저장 훅은 다른 기기 절을 지우지 않는다. 표식 없는 절은 AC-03 규칙으로만 지운다. 작업 현황 패널은 세션 이름표에 기기를 보인다(`세션 aaaa1111 · 리눅스 · 12-22 14:54 저장`)
- **AC-05 (깨우기 훅 옮기기)**: 개인 `test-clear-resume-wake.sh` W1~W6·W8~W12 가 같은 결과다(목록이 있으면 exit 2·stderr, 없거나 `clear` 가 아니면 조용, 깨진 입력 exit 0, 8개 항목 모두, 6000바이트에서 줄 단위로 자르고 경로 안내, 열쇠말·끝난 일 줄 그대로). 규칙 글에 `자기야` 가 없고 `(사용자)` 를 시작하지 않는 표시로 적는다
- **AC-06 (첫 글 훅 옮기기)**: 개인 `test-clear-resume-first-prompt.sh` F1~F8·F10·F11 이 같은 결과다(derived-from via clear 이고 SessionStart:clear·답이 없는 첫 글에 붙임, 기록 파일이 아직 없으면 데스크톱 앱에서 아직 안 보여 준 닫힌 목록에만 붙임, 판정 줄 기록, 깨우기 훅과 같은 규칙 줄). 판정 기록은 `${CLAUDE_PLUGIN_DATA}/resume/resume.log` 에 남는다
- **AC-07 (복구 훅 옮기기)**: 개인 `test-session-compact-recover.sh` R1~R3 이 같은 결과이고, 발췌 안의 open-tasks 블록은 자기 기기·표식 없는 절만 남긴다. 개인 규칙 문장(한글 응답·커밋 메시지 한글)을 넣지 않는다
- **AC-08 (개인 훅과 겹치지 않기 · 요청 7)**: 사용자 `settings.json` 에 개인 훅이 있으면 그와 같은 일을 하는 sos 훅은 아무것도 하지 않는다(저장 훅은 `handoff-open-tasks.sh`, 깨우기는 `clear-resume-wake.sh`, 첫 글은 `clear-resume-first-prompt.sh`, 복구는 `session-compact-recover.sh`). 그 파일을 읽을 수 없거나 없으면 sos 훅이 돈다
- **AC-09 (가드 문구 · 요청 6)**: `auto_continue` 가 꺼져 있거나 저장 훅이 없으면 알림은 지금처럼 「사용자에게 /clear 를 요청한다」와 「Claude 는 /clear 를 직접 실행할 수 없다」를 말한다. 켜져 있고 저장이 되면 알림은 비우는 조건(검증까지 끝남, 사용자 결정 대기 없음, 백그라운드 작업·예약 없음 — `[clear-keepalive]` 는 세지 않음), 이 플러그인의 스크립트 절대 경로로 쓴 요청 명령, 「mod 접수」 줄이 있을 때와 없을 때 할 일을 말한다. 어느 쪽에도 `자기야` 가 없다
- **AC-10 (비우기 요청 스크립트)**: `sos_continue.py request` 는 `auto_continue` 가 켜져 있고, 저장이 되고(`resume_hooks` 켬 또는 개인 저장 훅), `CLAUDE_CODE_ENTRYPOINT` 가 `sdk-` 로 시작하지 않고, `CLAUDE_CODE_SESSION_ID` 가 있고, 그 세션 대화 기록의 사용량이 `context_guard_pct` 이상일 때만 요청 줄과 안내를 찍고 exit 0 이다. 그 밖에는 `[sos-continue] refused reason=<off|no-save|headless|no-session|no-transcript|below|guard-off|error>` 와 「사용자에게 /clear 를 부탁한다」를 찍고 exit 3 이다. 인자가 틀리면 exit 2. 어느 경우에도 파일을 만들거나 바꾸지 않고 Traceback 이 없다
- **AC-11 (되짚기 장치 예외 · 요청 4)**: 잠긴 턴에서 명령 전체가 `python3 <이 플러그인 scripts/sos_continue.py 의 정확한 절대 경로> request`(경로는 따옴표로 감싸도 됨)일 때만 통과하고, 다른 인자·다른 경로의 같은 이름 파일·상대 경로·링크·`..`·같은 호출 안의 `cd`·변수·`&&`·`;`·파이프·`mcp__ccd_session_mgmt__clear_session` 은 막는다(리뷰 1차 D25). `<cross-session-message …>…</cross-session-message>`·`<teammate-message …>…</teammate-message>` 로만 된 글은 잠금 상태를 바꾸지 않는다(잠긴 턴은 잠긴 채, 풀린 턴은 풀린 채). 그런 글 앞뒤에 사용자의 말이 붙으면 지금처럼 판정한다
- **AC-12 (mod — 요청 받기)**: mod `sos-continue` 는 이 세션 주 대화의 Bash 호출이 요청 명령 그 자체이고(D26), 설정 파일의 `auto_continue` 가 켜져 있고, 결과에 이 세션 id 의 요청 줄이 있으면 결과의 `context` 에 「[sos-continue] mod 접수」 줄을 더한다. 다른 세션 id, 하위 에이전트의 호출, 데스크톱 앱이 아닌 화면이면 「[sos-continue] mod 거절: <이유>」 줄을 더하고 비우지 않는다. 원격 접속(`bridge`)으로 받은 글의 턴도 접수한다(D42). 요청 명령에 다른 명령이나 기호가 붙었으면 받지 않고 「[sos-continue] mod 재시도」 줄로 명령만 단독으로 다시 실행하게 한다(D41). 그 밖의 오류난 결과와 요청 줄이 없는 결과는 그대로 둔다
- **AC-13 (mod — 턴 뒤 한 번 비우기 · 요청 2·3·8)**: 접수한 턴의 `turn.complete`(주 대화)에서 답이 끝까지 왔고, 답에 열린 작업 목록과 이어 할 일이 있고, 답이 사용자 결정을 묻지 않고(`고를 수 있는 건`·`진행할까`), 돌고 있는 에이전트가 없고, `[clear-keepalive]` 밖의 예약이 없으면 훅이 끝난 뒤 `$.command.run({ command: 'clear' })` 를 한 번 부른다. 한 요청에 한 번만 비우고, 턴이 끝난 뒤 비우기 직전까지 새 글이 하나라도 오면 비우지 않는다(D27). 예약 목록을 못 읽으면 비우지 않는다(D33). 조건이 빠지면 비우지 않고 답 아래에 「자동으로 비우지 않았다: <이유>. /clear 를 직접 입력해 줘」를 보인다. 실행이 거절되면 알림(toast)과 기록에 이유를 남긴다. `/sos-continue` 는 기록을 보이고 `reset` 은 비운다
- **AC-14 (선택지 하나 승인 · 요청 13)**: 직전 답이 승인을 구하고(되짚기 표식) 「이해한」 범위 문장이 있으며 묶음 선택지가 있을 때, 글 전체가 선택지 하나의 이름이거나 선택지 하나에만 맞는 앞부분이면 턴을 푼다. 요청 문서 재현 표 일곱 줄이 「고친 뒤」 칸대로다(범위 있는 답 뒤 「리눅스」·「빼기」 풀림, 범위 없는 답 뒤 「빼기」 잠김, 「리눅스 말고 맥은 어때?」 잠김, 선택지 둘에 맞는 앞부분 잠김, 「지금은 두기」 잠김, 「둘다 고치자」 풀림)
- **AC-15 (출력 스타일 · 요청 12·14)**: 출력 스타일이 ① 다른 기기에 넘긴다고 말하기 전에 최신 `HANDOFF.md` 의 그 기기 칸에 그 일이 있는지 보고 없으면 적는다, ② 파일·외부 상태를 바꾸는 결정의 묶음 위에 범위와 완료 조건을 「이해한」 문장으로 적는다, ③ 가드 알림이 비우기 요청 명령을 주면 조건을 채웠을 때 그 명령을 돌리고 「mod 접수」 줄이 있으면 `/clear` 를 부탁하지 않는다, ④ 열린 작업을 끝낼 때 `끝냄: <일>` 줄을 쓴다를 말한다. 스타일 공개 검사(O3)를 통과한다
- **AC-16 (mod 묶기)**: 마켓플레이스에 `sos-continue`(`./plugins/sos-continue`)가 있고, `/sos:mods` 가 `continue` 를 알며(목록·설치·켜기·끄기), `tests/test-mods.sh` 가 그 mod 를 validate·test 하고 개인 낱말이 없음을 본다. README mod 표에 줄이 있다
- **AC-17 (회귀)**: 기존 시험(`test-restate-gate.sh`, `test-context-guard.sh`, `test-mods.sh`, `test-sos-mods.sh`, `test-board-task-map.sh`, `test-output-style.sh`, `test-decision-shape.sh`, `test-decision-mode.sh`, 스텔스·측정 시험)이 이 기능 전과 같이 통과한다

## 변경 델타

| 날짜 | AC | 변경 | 이유 |
|---|---|---|---|
| 2026-12-28 | ~~AC-12·AC-13 의 안내 문구~~ → [`/sos-clear` 명세](../2026-12-28_sos-clear/SPEC.md) AC-07 | mod 가 비우지 않을 때 `/clear` 대신 `/sos-clear` 를 가리킨다. 접수·거절·비우기 조건은 그대로다 | 앱에서 `/clear` 를 치면 세션이 꺼져 이어지지 않는다 |
