---
type: spec
project: ShipOrSink
date: 2026-12-27
status: approved
approved_by: 코디네이터 (2026-12-27, 사용자가 자는 동안 자율 진행을 승인함)
---

# 컨텍스트 자동 이어 가기 — 테스트 케이스

[SPEC.md](SPEC.md) 의 AC 마다 뽑았다. 종류는 N 정상, B 경계, E 오류, R 회귀(옮긴 개인 시험 포함)다. 위치는 `파일::케이스` 이고 케이스 이름에 TC 번호가 들어 있다. 시험 스크립트는 TC 앞부분을 인자로 받아 그 케이스만 돌리고, 맞는 케이스가 없으면 exit 1 이다.

- `save` = `tests/test-resume-save.sh` (저장 훅, 보여 준 기록, 기기 — 다른 훅을 함께 부르는 통합 케이스 포함)
- `start` = `tests/test-resume-start.sh` (깨우기·첫 글·복구 훅, 개인 훅과 겹치지 않기)
- `auto` = `tests/test-auto-continue.sh` (설정, 가드 문구, 요청 스크립트, 되짚기 장치, 출력 스타일, mod 묶기, 회귀)
- `mod` = `plugins/sos-continue/hooks/continue.test.ts` (`claude plugin test`), 감싸는 스크립트 `tests/test-continue-mod.sh`

| TC ID | AC | 종류 | 입력/조건 | 기대 결과 | 위치 |
|---|---|---|---|---|---|
| TC-001-1 | AC-01 | N | `plugin.json`, README | `auto_continue` boolean 기본 false, `resume_hooks` boolean 기본 true, README 표에 두 줄 | `auto::tc_001_1` |
| TC-001-2 | AC-01 | N | `hooks.json` | 저장 SessionEnd(빈 matcher), 깨우기 SessionStart clear asyncRewake, 첫 글 UserPromptSubmit, 복구 SessionStart compact\|clear 각 한 번 | `auto::tc_001_2` |
| TC-001-3 | AC-01 | B | `resume_hooks=false` 로 네 훅 | 모두 exit 0, 출력 없음, HANDOFF·데이터 폴더 그대로 | `auto::tc_001_3` |
| TC-002-1 | AC-02 | R | H1: 블록 둘이 있는 기록, clear 종료 | 마지막 블록만, 첫 `##` 제목 앞, 세션 앞 8자, 본문 보존 | `save::tc_002_1` |
| TC-002-2 | AC-02 | R | H2·H3: 다시 clear, logout·other 종료 | 표식 1쌍, 새 내용, 다른 종료도 저장 | `save::tc_002_2` |
| TC-002-3 | AC-02 | R | H4·H5: 블록 없음, 코드 블록·하위 에이전트 | 파일 그대로, 실제 블록만 | `save::tc_002_3` |
| TC-002-4 | AC-02 | R | H6·H7·H9: `없음`, 파일 없음, 깨진 입력 | 없음으로 교체, 새로 만듦, exit 0·Traceback 없음 | `save::tc_002_4` |
| TC-002-5 | AC-02 | R | H11·H15·H16: 두 세션, 다른 목록 있을 때 없음, 네 세션 동시 | 항목 3, 자기 목록만 지움, 항목 4 | `save::tc_002_5` |
| TC-002-6 | AC-02 | R | H14·H17: 옛 형식 블록, 제목 단계·옛 `####` 절 | 옛 블록 보존, 단계 건너뜀 없음 | `save::tc_002_6` |
| TC-002-7 | AC-02 | R | H18~H21: `끝냄:` 줄 | 개수·순서·5개 제한, 없음과 함께 남음 | `save::tc_002_7` |
| TC-002-8 | AC-02 | R | H22·H23: 열쇠말 줄, 들여쓰지 않은 목록 | 줄 보존, 번호 항목 수 | `save::tc_002_8` |
| TC-002-9 | AC-02 | N | `SOS_DEVICE=boxa` 로 저장 | 표식 줄에 `device=boxa` | `save::tc_002_9` |
| TC-003-1 | AC-03 | N | 깨우기 훅이 절 둘을 보여 준 세션이 끝남 | 두 절이 이 세션 목록으로 바뀜 | `save::tc_003_1` |
| TC-003-2 | AC-03 | R | 시작 전에 저장됐지만 보여 준 기록에 없는 절(요청 9번 재현) | 남음 | `save::tc_003_2` |
| TC-003-3 | AC-03 | B | `/clear` 로 시작한 기록만 있고 보여 준 기록 없음 | 다른 절 남음 | `save::tc_003_3` |
| TC-003-4 | AC-03 | E | 기록 자리가 폴더 / 읽을 수 없는 파일 | 자기 절만 바뀌고 다른 절 남음, exit 0 | `save::tc_003_4` |
| TC-003-5 | AC-03 | B | 기록의 id 는 같고 saved 가 다름 | 남음 | `save::tc_003_5` |
| TC-003-6 | AC-03 | R | 첫 글 훅으로 목록을 받은 세션이 끝남(요청 10번 재현) | 옛 목록이 이 세션 목록으로 바뀜, 겹치지 않음 | `save::tc_003_6` |
| TC-004-1 | AC-04 | R | 맥 세션이 리눅스 표식 목록이 있는 파일로 시작하고 끝남(요청 11번 재현) | 깨우기 글에 리눅스 목록 없음, 끝난 뒤 리눅스 절 그대로 | `save::tc_004_1` |
| TC-004-2 | AC-04 | E | 보여 준 기록에 다른 기기 절이 적혀 있음 | 저장 훅이 그 절을 남김 | `save::tc_004_2` |
| TC-004-3 | AC-04 | N | 표식 없는 절 | 깨우기·첫 글·복구에 보이고, 기록에 있으면 바뀜 | `save::tc_004_3` |
| TC-004-4 | AC-04 | N | 패널 `parseSaved` 가 `device=linux` 절을 읽음 | 이름표 `세션 … · 리눅스 · … 저장` | `save::tc_004_4` (`plugins/sos-board/hooks/handoff-device.test.ts`) |
| TC-005-1 | AC-05 | R | W1: 목록 있음 | exit 2, stdout 빔, stderr 에 HANDOFF·열린 작업 | `start::tc_005_1` |
| TC-005-2 | AC-05 | R | W2·W9: 규칙 글 | 진행 중·예정·결정 대기·멈춘다·더하지 않는다·합쳐·「/clear 뒤에 시작」·(사용자), `자기야` 없음 | `start::tc_005_2` |
| TC-005-3 | AC-05 | R | W3·W4·W5·W6 | HANDOFF 없음·표식 없음·없음·startup/resume/compact·깨진 입력 모두 조용 | `start::tc_005_3` |
| TC-005-4 | AC-05 | R | W8·W10: 세션별 형식, 8개 | exit 2, 8개 모두, 표식 줄 남음, 밖 본문 없음 | `start::tc_005_4` |
| TC-005-5 | AC-05 | R | W11: 400줄 | 잘림 안내와 경로, 9000B 이하 | `start::tc_005_5` |
| TC-005-6 | AC-05 | R | W12: 열쇠말·끝난 일 | 그대로, 끝난 일만 있으면 조용 | `start::tc_005_6` |
| TC-006-1 | AC-06 | R | F1·F2: derived-from via clear 첫 글 | JSON additionalContext, 항목, 「첫 글이 먼저」, 판정 기록 injected | `start::tc_006_1` |
| TC-006-2 | AC-06 | R | F3 | 깨우기 훅과 규칙 줄이 같다 | `start::tc_006_2` |
| TC-006-3 | AC-06 | R | F4·F4b·F5·F6·F7 | 조용, clear-command 판정은 한 줄 | `start::tc_006_3` |
| TC-006-4 | AC-06 | R | F8: 깨진 입력, 없는 기록 파일 | 조용, no-transcript 판정 | `start::tc_006_4` |
| TC-006-5 | AC-06 | R | F10: 기록 파일 없음 경로 | 아직 안 보여 준 닫힌 목록에만, 터미널·`sdk-cli` 조용 | `start::tc_006_5` |
| TC-006-6 | AC-06 | R | F11 | 열쇠말·끝난 일 그대로 | `start::tc_006_6` |
| TC-006-7 | AC-06 | N | 앱이 비운 뒤 첫 입력이 명령(startup·resume, 기록 파일이 늦게 생김) | exit 2, stderr 에 목록과 까닭, 보여 준 기록 | `start::tc_006_7` |
| TC-006-8 | AC-06 | B | 글이 먼저·답이 있음·SessionStart:clear·`/sos-clear`·오래된 명령·프롬프트 명령·입력 없음·파생 아님·터미널·설정 끔·목록 없음·깨진 입력 | 모두 조용 | `start::tc_006_8` |
| TC-006-9 | AC-06 | B | 깨운 뒤 다시 엶·깨운 직후의 글·글이 먼저(sos·개인 훅)·로컬 명령 뒤 프롬프트 명령·쓰는 중인 줄 | 한 대화에 목록은 한 번 | `start::tc_006_9` |
| TC-007-1 | AC-07 | R | R1·R2·R3 | 백업 경로 안내 없음, 리마인더, 블록 안 제목 안 셈 | `start::tc_007_1` |
| TC-007-2 | AC-07 | N | 다른 기기 절이 있는 HANDOFF, 개인 문장 | 발췌에 다른 기기 절 없음, 「한글 응답」 없음 | `start::tc_007_2` |
| TC-008-1 | AC-08 | N | 사용자 settings 에 개인 훅 넷 | sos 네 훅 모두 조용, 파일 그대로 | `start::tc_008_1` |
| TC-008-2 | AC-08 | B | 개인 저장 훅만 있음 / settings 깨짐 | 저장만 물러나고 깨우기는 돈다 / 모두 돈다 | `start::tc_008_2` |
| TC-009-1 | AC-09 | N | auto_continue 꺼짐 | 「사용자에게 /clear 를 요청한다」, 「직접 실행할 수 없다」 | `auto::tc_009_1` |
| TC-009-2 | AC-09 | N | 켜짐 | 조건 넷, `[clear-keepalive]` 는 세지 않음, 이 플러그인 절대 경로의 요청 명령, 「mod 접수」 있을 때·없을 때 | `auto::tc_009_2` |
| TC-009-3 | AC-09 | B | 켜짐 + resume_hooks 꺼짐 | 꺼진 문구 | `auto::tc_009_3` |
| TC-010-1 | AC-10 | N | 조건 모두 채움 | exit 0, `request id=<hex> session=<sid>` | `auto::tc_010_1` |
| TC-010-2 | AC-10 | E | off·no-save·headless·no-session·no-transcript·below·guard-off | 각 이유, exit 3 | `auto::tc_010_2` |
| TC-010-3 | AC-10 | E | 인자 없음·모르는 인자, 깨진 대화 기록 | exit 2 / 거절, Traceback 없음, 파일 안 생김 | `auto::tc_010_3` |
| TC-010-4 | AC-10 | B | resume_hooks 꺼짐 + 개인 저장 훅 | 접수 | `auto::tc_010_4` |
| TC-011-1 | AC-11 | N | 잠긴 턴, 요청 명령(맨 경로·따옴표) | 통과 | `auto::tc_011_1` |
| TC-011-2 | AC-11 | E | 다른 인자, 다른 폴더 같은 이름, `clear_session` | 막음 | `auto::tc_011_2` |
| TC-011-3 | AC-11 | N | 잠김/풀림 상태에서 다른 세션·팀원 메시지 | 상태 그대로, 사용자 말이 붙으면 판정 | `auto::tc_011_3` |
| TC-012-1 | AC-12 | N | 이 세션 요청 줄 결과 | context 에 「mod 접수」 | `mod::TC-012-1` |
| TC-012-2 | AC-12 | E | 다른 세션 id / 하위 에이전트 / 터미널 | 「mod 거절: 이유」, 대기 없음 | `mod::TC-012-2` |
| TC-012-3 | AC-12 | B | 오류 결과 / 요청 줄 없음 | 그대로 | `mod::TC-012-3` |
| TC-012-6 | AC-12 | R | 화면 종류가 없고 실행 환경이 `claude-desktop` | 접수, 한 번 비움 | `mod::TC-012-6` |
| TC-012-7 | AC-12 | E | 화면 종류가 없고 실행 환경이 앱이 아님 / 터미널·vscode 화면 | 거절, 읽은 두 값을 보임 | `mod::TC-012-7` |
| TC-012-8 | AC-12 | R | 요청 명령에 다른 명령·기호가 붙음(실제로 실패한 모양 7개) | 접수 없이 「mod 재시도」, 단독 재실행은 접수 | `mod::D41` |
| TC-012-9 | AC-12 | R | 원격 접속(`bridge`) 글의 턴 / 요청 뒤에 온 원격 글 / 결정을 묻는 답 | 접수하고 한 번 비움 / 비우지 않음 / 비우지 않음 | `mod::TC-012-9` |
| TC-013-1 | AC-13 | N | 접수 뒤 조건 채운 turn.complete | 훅 뒤 clear 한 번, 두 번째 turn.complete 에 다시 안 함 | `mod::TC-013-1` |
| TC-013-2 | AC-13 | E | 목록 없음·이어 할 일 없음·묶음·중단 | 비우지 않음, 답 아래 이유 | `mod::TC-013-2` |
| TC-013-3 | AC-13 | E | 도는 에이전트, keepalive 밖 예약, 예약 못 읽음 | 비우지 않음 | `mod::TC-013-3` |
| TC-013-4 | AC-13 | B | keepalive 만 있음 / CronList 없음 | 비움 | `mod::TC-013-4` |
| TC-013-5 | AC-13 | E | 비우기 전 새 글 / command.run 거절 | 안 비움 / toast·기록 | `mod::TC-013-5` |
| TC-013-6 | AC-13 | N | `/sos-continue`, `reset`, 하위 에이전트 turn.complete | 기록 보임·비움, 무시 | `mod::TC-013-6` |
| TC-014-1 | AC-14 | N | 범위 있는 답 뒤 「리눅스」(선택지 「리눅스가 맡기」) | 풀림 | `auto::tc_014_1` |
| TC-014-2 | AC-14 | N | 범위 있는 답 뒤 「빼기」 | 풀림 | `auto::tc_014_2` |
| TC-014-3 | AC-14 | E | 범위 없는 답 뒤 「빼기」 | 잠김 | `auto::tc_014_3` |
| TC-014-4 | AC-14 | E | 「리눅스 말고 맥은 어때?」 | 잠김 | `auto::tc_014_4` |
| TC-014-5 | AC-14 | E | 선택지 둘에 맞는 앞부분 | 잠김 | `auto::tc_014_5` |
| TC-014-6 | AC-14 | E | 「지금은 두기」, 「보류」 | 잠김 | `auto::tc_014_6` |
| TC-014-7 | AC-14 | R | 「둘다 고치자」 | 풀림 | `auto::tc_014_7` |
| TC-015-1 | AC-15 | N | 출력 스타일 | ①~④ 문장, O3 통과 | `auto::tc_015_1` |
| TC-016-1 | AC-16 | N | 마켓플레이스·`sos_mods.py`·README·`test-mods.sh` | `sos-continue` 등록, `continue` 목록·설치, 시험 대상 | `auto::tc_016_1` |
| TC-017-1 | AC-17 | R | 기존 시험 18개(되짚기·가드·mod 둘·패널 지도·출력 스타일·묶음 둘·스텔스 다섯·측정 다섯) | 모두 exit 0 | `auto::tc_017_1` |
