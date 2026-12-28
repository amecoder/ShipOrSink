---
type: plan
project: ShipOrSink
date: 2026-12-27
status: approved
approved_by: 코디네이터 (2026-12-27, 사용자가 자는 동안 자율 진행을 승인함)
---

# 컨텍스트 자동 이어 가기 — 구현 계획

## 배경

sos 에는 컨텍스트 가드(`context_guard.py`, 기준을 넘으면 알림)와 되짚기 장치(`restate_gate.py`)가 있다. 열린 작업 저장·이어 하기 훅 다섯 개(557줄, 시험 포함 1204줄)는 사용자 개인 설정(claude-setting-sync 의 `config/hooks/`)에만 있다. 맥 시험으로 비우는 방법은 mod 의 `$.command.run({ command: 'clear' })` 로 정해졌다.

## 목표

요청 1~14번을 한 브랜치(`feat/auto-continue`)에서 끝낸다. 문서 → RED → GREEN → 측정 순서다.

## 범위

- 포함
  - 저장·이어 하기 훅 다섯 개를 sos 로 옮기기: Python 모듈 `resume_lib.py`·`resume_transcript.py`·`resume_save.py`·`resume_wake.py`·`resume_first.py`·`resume_recover.py`, `hooks.json` 등록, 설정 `resume_hooks`
  - 요청 9~11번(보여 준 목록만 지우기, 첫 글에 붙인 목록도 셈, 기기 표식), 패널이 기기 표식을 읽기
  - 비우기 요청 스크립트 `scripts/sos_continue.py request`, 설정 `auto_continue`, 컨텍스트 가드 문구 둘로 나누기
  - 새 mod `plugins/sos-continue/`(마켓플레이스, `/sos:mods` 목록, `tests/test-mods.sh`)
  - 되짚기 장치: 이 세션의 비우기 요청 명령 예외, 다른 세션·팀원 메시지가 잠금 상태를 바꾸지 않기, 선택지 하나를 고른 답 승인(13번)
  - 출력 스타일: 비우기 요청 규칙, 기기 칸 확인(12번), 묶음 위 「이해한」 범위 문장(14번)
  - README 설정 표와 mod 표
- 제외: BRIEF 의 「제외」

## 기술 접근

1. 옮기는 훅은 셸 대신 Python 하나로 쓴다. 목록 자르기·세션 절 읽기·기기 거르기·보여 준 기록을 한 모듈(`resume_lib.py`)이 맡아, 네 훅이 같은 해석을 쓴다
2. 비우기 신호는 이 세션의 도구 결과다. 스크립트가 요청 줄을 찍고, mod 가 같은 세션의 그 Bash 결과를 듣고 접수 줄을 붙인다. 파일을 남기지 않는다(DECISIONS D3)
3. mod 는 턴이 끝날 때(`turn.complete`) 조건을 다시 보고, 훅 밖에서(`$.clock.after`) `/clear` 를 한 번 실행한다
4. 개인 훅이 사용자 설정에 등록돼 있으면 같은 일을 하는 sos 훅이 물러난다(D6)

## 작업 순서

문서 커밋 → RED(새 시험 네 파일과 mod 시험) → GREEN(훅 옮기기 / 되짚기 장치 / 스크립트·가드·mod / 문서) → 측정 결과 커밋. 푸시·PR 은 하지 않는다(코디네이터 범위).

## 위험

- mod 시험 도구는 실제 앱의 `/clear` 를 돌리지 못한다. 세션이 켜진 채 비워지는지, 예약 없이도 되는지는 맥에서 확인한다(MEASURE 「확인하지 못한 것」)
- `restate_gate.py` 는 이미 800줄을 넘는다(895줄). 새 판정은 다른 모듈에 두고 이 파일은 줄인다
