---
type: measure
project: ShipOrSink
date: 2026-12-27
status: approved
approved_by: 코디네이터 (2026-12-27, 사용자가 자는 동안 자율 진행을 승인함)
---

# 컨텍스트 자동 이어 가기 — 측정 문서

이 기능의 완료를 이 문서로 잰다. 설계 네 칸과 「완료 기준요건」 표는 구현 전에, 결과는 측정 단계에서 채운다.

## 가설

설정 `auto_continue` 를 켠 데스크톱 앱 세션에서 sos 가 비우기 요청을 받으면 턴이 끝난 뒤 `/clear` 를 한 번 실행한다. 저장·이어 하기 훅도 sos 가 함께 맡는다. 그러면 사람 없이도 열린 작업이 저장되고 새 대화가 그 목록으로 이어 간다. 그리고 열린 작업이 빠지거나 겹치거나 다른 기기 목록이 섞이지 않는다. 지금 sos 에는 저장·이어 하기 훅도, 비우기 요청도, mod 도 없다.

## 기준선

구현 전 `feat/auto-continue` 머리(`d2a09b8`, main 과 같음)에서 쟀다(2026-12-27 21:40 무렵).

- 완료 검사: `bash docs/features/2026-12-27_auto-continue/done.sh` → `DONE 0/17`, exit 1 (시험 파일이 없어 17개 모두 FAIL, ERROR 0)
- 설정·등록: `grep -c auto_continue plugins/sos/.claude-plugin/plugin.json` → 0, `grep -c resume_ plugins/sos/hooks/hooks.json` → 0, `plugins/sos-continue` 없음, 마켓플레이스의 `sos-continue` 0
- 가드 문구: `context_guard.py` 의 「직접 실행할 수 없다」 1곳(자동 비우기 문구 없음)
- `restate_gate.py` 895줄(상한 800 초과)
- 요청 문서 재현 표(개인 훅으로 잰 「지금」): 요청 9번 — 시작 뒤 들어온 목록이 사라짐, 10번 — 옛 목록이 남아 겹침, 11번 — 다른 기기 목록이 섞이고 지워질 수 있음, 13번 — 일곱 줄 가운데 「둘다 고치자」만 풀림. sos 판 수치는 RED 출력이 기준선이다(STATE 「RED」)
- 기존 시험(샌드박스 안): `test-restate-gate.sh` PASS=1307, `test-mods.sh` 14, `test-sos-mods.sh` 23, `test-board-task-map.sh` 55, `test-output-style.sh` 40, `test-decision-shape.sh` 20, `test-decision-mode.sh` 34, `test-measure-check.sh` 61, `test-measure-hook.sh` 73, `test-measure-docs.sh` 65, `test-measure-criteria.sh` 147, 모두 FAIL=0. `test-context-guard.sh` 는 샌드박스 안 FAIL=22, 밖에서 PASS=53 FAIL=0(환경 탓)

## 판정 기준

- 채택: `done.sh` 가 `DONE 17/17` exit 0 이고, 이 문서에 `criteria --run` 을 돌린 결과의 기계 줄이 모두 PASS 이며, 위 기존 시험이 모두 FAIL=0
- 기각(반증 조건): 보여 주지 않은 목록이나 다른 기기 목록이 저장 훅에 지워지거나, 개인 훅이 있는 머신에서 sos 훅이 두 번째 저장·깨우기를 하거나, 다른 세션 id·하위 에이전트의 요청으로 mod 가 비우거나, 한 요청에 두 번 비우거나, 잠긴 턴에서 요청 명령 밖의 쓰기 명령이 통과하면 기각

## 측정 방법

전후 같은 명령과 같은 입력이다. `done.sh` 의 같은 AC 줄이 아래 명령을 부른다.

- AC-02~AC-04: `bash tests/test-resume-save.sh TC-0NN`
- AC-05~AC-08: `bash tests/test-resume-start.sh TC-0NN`
- AC-12·AC-13: `bash tests/test-continue-mod.sh TC-0NN` (`claude plugin test plugins/sos-continue`)
- 나머지: `bash tests/test-auto-continue.sh TC-0NN`
- 전체: `bash docs/features/2026-12-27_auto-continue/done.sh` 와 `python3 plugins/sos/scripts/measure-check.py criteria docs/features/2026-12-27_auto-continue/MEASURE.md --run`

## 완료 기준요건

줄마다 AC 하나를 잇고, 끝의 다섯 줄은 기능 밖 기준(전체 완료 검사, 린트, mod 검사, 맥 확인)이다.

| # | 기준요건 | 확인 명령 | 통과 기준 | 결과 |
|---|---|---|---|---|
| K1 (AC-01) | 두 설정과 훅 등록, 끄면 네 훅이 조용 | `bash tests/test-auto-continue.sh TC-001` | exit 0 | |
| K2 (AC-02) | 저장 훅이 개인 시험대로 저장하고 기기를 적는다 | `bash tests/test-resume-save.sh TC-002` | exit 0 | |
| K3 (AC-03) | 보여 준 목록만 바뀐다 | `bash tests/test-resume-save.sh TC-003` | exit 0 | |
| K4 (AC-04) | 다른 기기 목록을 붙이지도 지우지도 않는다 | `bash tests/test-resume-save.sh TC-004` | exit 0 | |
| K5 (AC-05) | 깨우기 훅이 개인 시험대로 깨운다 | `bash tests/test-resume-start.sh TC-005` | exit 0 | |
| K6 (AC-06) | 첫 글 훅이 개인 시험대로 붙인다 | `bash tests/test-resume-start.sh TC-006` | exit 0 | |
| K7 (AC-07) | 복구 훅이 거른 발췌를 넣는다 | `bash tests/test-resume-start.sh TC-007` | exit 0 | |
| K8 (AC-08) | 개인 훅이 있으면 물러난다 | `bash tests/test-resume-start.sh TC-008` | exit 0 | |
| K9 (AC-09) | 가드 문구가 둘로 나뉜다 | `bash tests/test-auto-continue.sh TC-009` | exit 0 | |
| K10 (AC-10) | 요청 스크립트가 조건대로 접수·거절한다 | `bash tests/test-auto-continue.sh TC-010` | exit 0 | |
| K11 (AC-11) | 되짚기 장치 예외와 다른 세션 메시지 | `bash tests/test-auto-continue.sh TC-011` | exit 0 | |
| K12 (AC-12) | mod 가 이 세션 요청만 받는다 | `bash tests/test-continue-mod.sh TC-012` | exit 0 | |
| K13 (AC-13) | mod 가 턴 뒤 한 번만 비우고 조건이 빠지면 부탁한다 | `bash tests/test-continue-mod.sh TC-013` | exit 0 | |
| K14 (AC-14) | 선택지 하나를 고른 답 승인 | `bash tests/test-auto-continue.sh TC-014` | exit 0 | |
| K15 (AC-15) | 출력 스타일 문장 | `bash tests/test-auto-continue.sh TC-015` | exit 0 | |
| K16 (AC-16) | mod 묶기 | `bash tests/test-auto-continue.sh TC-016` | exit 0 | |
| K17 (AC-17) | 기존 시험이 그대로 통과 | `bash tests/test-auto-continue.sh TC-017` | exit 0 | |
| K18 (전체) | 완료 검사 전부 통과 | `bash docs/features/2026-12-27_auto-continue/done.sh` | exit 0 · 출력에 「DONE 17/17」 | |
| K19 | 새 시험과 done.sh 가 shellcheck 를 통과 | `shellcheck tests/test-resume-save.sh tests/test-resume-start.sh tests/test-auto-continue.sh tests/test-continue-mod.sh docs/features/2026-12-27_auto-continue/done.sh` | exit 0 | |
| K20 | 새 Python 이 ruff 를 통과 | `ruff check plugins/sos/hooks/restate_tables.py plugins/sos/hooks/resume_lib.py plugins/sos/hooks/resume_transcript.py plugins/sos/hooks/resume_save.py plugins/sos/hooks/resume_wake.py plugins/sos/hooks/resume_first.py plugins/sos/hooks/resume_late.py plugins/sos/hooks/resume_recover.py plugins/sos/hooks/restate_app.py plugins/sos/hooks/restate_continue.py plugins/sos/hooks/restate_choice.py plugins/sos/hooks/restate_gate.py plugins/sos/hooks/context_guard.py plugins/sos/scripts/sos_continue.py plugins/sos/scripts/sos_mods.py` | exit 0 | |
| K21 | mod 가 validate 를 통과 | `claude plugin validate plugins/sos-continue` | exit 0 | |
| K23 | 리뷰 1차 회귀 케이스 | `bash tests/test-auto-continue-review.sh` | exit 0 | |
| K22 | 맥 앱에서 실제로 비우고 이어 간다 | — | 수동 | 통과 — 2026-12-29 10:02~10:03, 아이맥 앱, sos 0.21.0, sos-continue 0.4.0(아이맥 세션이 알린 결과). 접수, 비움, 입력 없는 이어 가기가 모두 됐다. 첫 글은 사람이 친 것이 아니라 다른 세션이 넣었다. 앞선 실패와 못 본 것은 아래 「맥 재시험」 |

## 결과

GREEN 커밋 `cac1534` 위에서 같은 명령으로 다시 쟀다(2026-12-27, 샌드박스 밖).

- 완료 검사: `bash docs/features/2026-12-27_auto-continue/done.sh` → `DONE 0/17` 에서 `DONE 17/17`, exit 0 (237초)
- AC 별(PASS/FAIL, RED → GREEN): AC-01 2/12 → 14/0, AC-02~04 27/58 → 51/0·19/0·15/0, AC-05~08 15/76 → 36/0·36/0·11/0·8/0, AC-09 4/10 → 14/0, AC-10 1/30 → 31/0, AC-11 17/6 → 23/0, AC-12·13 1/2 → 3/0·3/0(mod 시험 19개 모두 통과), AC-14 8/4 → 12/0, AC-15 1/4 → 5/0, AC-16 1/6 → 7/0, AC-17 → 18/0
- 이 문서: `python3 plugins/sos/scripts/measure-check.py criteria docs/features/2026-12-27_auto-continue/MEASURE.md --run` → `CRITERIA 21/21 (수동 1)`, exit 0. K22(맥 확인)는 MANUAL
- 재현 표(요청 9~11): 시작 전에 저장됐지만 뒤에 들어온 목록 — 사라짐 → 남음(TC-003-2). 첫 글 훅으로 받은 세션이 끝남 — 겹침 → 이 세션 목록으로 바뀜(TC-003-6). 리눅스 표식 목록이 있는 맥 세션 — 섞여 보임 → 깨우기 글에 없고 그대로 남음(TC-004-1). 기록을 못 읽음 — 다른 목록을 지우지 않음(TC-003-4)
- 재현 표(요청 13): 일곱 줄 모두 「고친 뒤」 칸대로 — 범위 있는 답 뒤 「리눅스」·「빼기」 잠김 → 풀림, 나머지 다섯 줄은 그대로(TC-014)
- 요청 4: 다른 세션·팀원 메시지가 풀린 턴을 다시 잠그던 것(FAIL 3) → 상태 그대로(TC-011-3). 잠긴 턴의 요청 명령 막힘 → 통과, 다른 인자·다른 경로·`clear_session` 은 막힘(TC-011-1·2)
- 기존 시험: TC-017 의 18개 모두 FAIL=0. 그 밖에 바뀐 파일과 관련된 `test-live-options.sh` 89/0, `test-chat-hooks.sh` 185/0, `test-skill-frontmatter.sh` 27/0, `test-doctor.sh` 24/0, `test-update-check.sh` 17/0, `test-test-changed.sh` 46/0, `bats tests/hooks.bats` 62/62, `bats tests/templates.bats tests/lint.bats tests/release.bats tests/pins.bats` 42/42
- 린트: shellcheck(K19), ruff 0.15.4 check(K20), 새 Python 파일의 `ruff format --check`, `mypy --strict`(새·바꾼 파일에 오류 0, 기존 `sos_evidence_*`·`sos_effects.py` 의 오류 10건은 이 기능과 무관), markdownlint-cli2 0.23.2 로 바꾼 문서 12개 0건, `claude plugin validate plugins/sos-continue` 통과(아이콘 없음 경고만)
- 크기: `restate_gate.py` 895줄 → 800줄. 새 파일 모두 400줄 이하, 50줄 넘는 함수 없음

리뷰 1차 반영 뒤(`6e38ab2`, 샌드박스 밖에서 다시 잼):

- 회귀 시험: `bash tests/test-auto-continue-review.sh` → PASS=56 FAIL=0 (고치기 전 `6160cbf` 에서 PASS=18 FAIL=38). mod 시험 31개 모두 통과(R1 12개, 고치기 전 10개 실패)
- 완료 검사: `DONE 17/17`, exit 0. 이 문서: `CRITERIA 22/22 (수동 1)`, exit 0(K23 리뷰 회귀 줄을 더함)
- 코디네이터 전체 검사에서 실패로 보였던 셋을 따로 다시 돌렸다: `test-restate-gate.sh` 1307/0(「바꾼 말에 다른 낱말이 섞이면 잠김」 포함), `test-mods.sh` 17/0(`claude plugin test sos-continue` 31 pass), `test-board-task-map.sh` 55/0, `test-measure-criteria-wiring.sh TC-011` 14/0. 셋 다 그 검사가 이 판을 고치는 도중(RED 커밋 뒤·수정 전)의 파일을 읽은 때였다
- 린트: shellcheck, ruff 0.15.4 check·format(바꾼 파일), mypy --strict(바꾼 파일 0건), markdownlint 0건, `bats tests/lint.bats` 3/3, 패널 시험 229/229. `restate_gate.py` 800줄, 50줄 넘는 함수 없음

리뷰 2차 반영 뒤(`fb6d960`, 샌드박스 밖, 마지막 리뷰):

- 회귀 시험: `bash tests/test-auto-continue-review.sh` → PASS=67 FAIL=0 (고치기 전 `a8c9234` 에서 PASS=62 FAIL=5). mod 시험 36개 모두 통과(고치기 전 3개 실패)
- 완료 검사 `DONE 17/17` exit 0, 이 문서 `CRITERIA 22/22 (수동 1)` exit 0
- 따로 다시 돌린 셋: `test-restate-gate.sh` 1307/0, `test-mods.sh` 17/0, `test-board-task-map.sh` 55/0. 패널 시험 실패 0
- 린트: ruff 0.15.4 check·format, mypy --strict(바꾼 파일 0건), shellcheck, markdownlint 0건, `claude plugin validate plugins/sos-continue` 통과

판정: 채택. 반증 조건(보여 주지 않은 목록·다른 기기 목록 삭제, 개인 훅과 이중 동작, 다른 세션·하위 에이전트 요청으로 비움, 한 요청에 두 번 비움, 잠긴 턴의 다른 쓰기 통과)은 시험에서 하나도 일어나지 않았다. 맥 앱의 실제 동작(K22)은 처음에 실패했고, 고친 판(D39)은 2026-12-29 에 리눅스 앱과 아이맥 앱에서 됐다.

## 맥에서 확인한 것

2026-12-28 맥 앱에서 사람이 `/sos-clear` 를 쳤을 때 맥 세션이 알린 결과다(sos 0.19.0, sos-continue 0.2.0, Claude Code 2.1.358). 자동 비우기도 같은 방식으로 `/clear` 를 실행하지만, 자동으로 비운 것은 아니라서 K22 는 아직이다.

- 예약이 없어도 mod 가 실행한 `/clear` 에 앱이 세션을 끄지 않았다(요청 8번, D11). 앱 로그의 그 시각 전후에 이 세션의 `Stopping session` 이 0건이다
- 예약이 없을 때 `CronList` 는 `No scheduled jobs.` 한 줄을 낸다(D33). mod 가 「예약 없음」으로 읽는 모양이다
- 요청 스크립트와 가드는 맥 앱에서 끝까지 돌았다(「컨텍스트 43%, 기준 40%」). `$.settings.read()` 도 `auto_continue` 를 돌려준다(D26): 설정이 꺼졌다는 거절이 아니라 그 뒤의 화면 판정에서 거절됐다

## 확인하지 못한 것

- 맥에서 사람이 입력창에 직접 친 글의 턴에서도 비우는지. K22 의 시험은 다른 세션이 넣은 첫 글로 했다
- 허락을 묻는 모드에서 `$.command.run` 이 묻는지
- 예약이 있을 때의 실제 `CronList` 출력 모양: 머리글 줄이 있으면 mod 가 「예약 목록을 읽지 못했다」로 늘 비우지 않는다(D33)
- 다른 세션 메시지가 `prompt.submit` 을 일으켜 대기 중인 비우기를 취소하는지
- 리눅스·터미널: 터미널은 접수하지 않으므로(D12) 동작이 바뀌지 않는다.

## 리눅스 앱에서 본 것

- 리눅스 앱에서 `auto_continue` 로 스스로 비운 결과(2026-12-29): 00:20:10 요청 접수, 00:20:28 비움, 새 대화가 `[clear-resume]` 로 입력 없이 이어 갔다. 이 세션의 `Stopping session` 은 0건이다. 시각은 sos-continue 의 기록과 앱 로그에서 읽었다

## 맥 재시험 (K22)

아이맥의 세션 두 개가 대화 기록과 앱 로그를 읽고 알린 결과다. 이 저장소의 리눅스 세션이 직접 보지는 못했다.

- sos-continue 0.2.0 (2026-12-28 14:34 무렵): 접수 뒤 「데스크톱 앱이 아니다」로 거절. 고친 것은 D39
- sos-continue 0.2.1 (2026-12-28 20:51:24, 23:32:32): 요청 두 건을 「원격 접속(Remote Control)으로 받은 글의 턴이다」로 거절. 의도한 동작이라 실패로 세지 않는다. 원격 접속 글의 `origin.kind` 가 실제로 `bridge` 로 온다는 뜻이다(D9). 「데스크톱 앱이 아니다」는 나오지 않았다
- sos-continue 0.4.0 (2026-12-29): 10:02:51 접수(컨텍스트 13%, 시험용 기준 5%), 10:03:03 `/clear` 실행(`origin=plugin`), 10:03:04 새 대화가 입력 없이 `[clear-resume]` 로 시작, 10:03:20 2단계를 마치고 멈춤. 앱 로그에 10:02:50~10:03:10 의 `Stopping session` 은 0건이고, 앱 세션 번호는 그대로인 채 대화 번호만 바뀌었다(10:03:04 `CLI session ID changed`)

시험의 조건은 이렇다.

- 아이맥 세션이 사용자 승인을 받아 `start_session` 으로 새 세션을 열고 시험 글을 첫 글로 넣었다
- 폴더는 `sos-clear-test`, 모델은 claude-sonnet-5-6 이다. 앱을 다시 켜지 않았다
- 끝난 뒤 시험용으로 낮춘 `context_guard_pct` 를 원래대로(키 없음) 돌렸다
