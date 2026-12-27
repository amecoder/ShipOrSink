---
type: plan
project: ShipOrSink
date: 2026-12-26
status: approved
approved_by: 사용자 (2026-12-26 대화 승인)
---

# 완료 측정 설계 — 구현 계획

## 배경

`BRIEF.md` 「문제 정의」와 같다. 완료를 통과·실패로만 재고, 가설·기준선·판정 기준·재측정이 강제되지 않는다.

## 목표

모든 sos 작업이 완료를 어떻게 잴지 먼저 설계하고, 끝난 뒤 같은 방법으로 다시 재서 채택·기각과 전후 수치를 문서와 화면에 남긴다.

## 범위

### 포함

- `MEASURE.md` 틀과 검사 스크립트 `measure-check.py`(설계 검사·결과 검사·PR 표 출력)
- `sos:spec`·`sos:tc`·`sos:ship`·`quick` 모드·스텔스 시작과 머지 관문에서 검사
- 출력 스타일: 작은 일 세 줄, 완료 보고 첫 줄, 새 열쇠말 줄
- 답 검사 훅 `measure-check.sh`/`measure_check.py` 와 플러그인 설정 `measure_check`(기본 켬)
- 패널 mod: 새 열쇠말 다섯 개 읽기와 상세 화면 칸
- 버전(sos 0.17.0, 두 mod 0.15.0)과 CHANGELOG

### 제외 (Phase 0 합의 기준)

`BRIEF.md` 「이번 범위 외」와 같다.

## 기술 접근

판정은 문서 안 문자열이 아니라 스크립트 종료 코드로 한다(`rules/testing.md` 「게이트를 만들 때」의 강한 근거). `measure-check.py` 하나가 세 관문(스펙·ship·스텔스)에서 같은 판정을 낸다. 답 검사는 `decision_shape.py` 와 같은 구조(UserPromptSubmit, 직전 답을 읽고 알림만, fail-open)를 따른다.

### 검토한 대안 (기각)

- SPEC.md 안에 측정 절: SPEC 은 승인 뒤 동결이라 나중 결과를 쓰면 승인 내용이 바뀐 것처럼 보인다(결정 6)
- AC 마다 가설 표: `done.sh` 가 이미 AC 마다 재서 겹친다(결정 3)
- 답을 막는 훅: 질문 하나에도 표를 요구하게 된다(결정 5)

## 영향 범위

### 수정 파일

- `plugins/sos/output-styles/beginner-friendly.md`
- `plugins/sos/skills/spec/SKILL.md`, `skills/tc/SKILL.md`, `skills/ship/SKILL.md`, `skills/cycle/SKILL.md`
- `plugins/sos/references/brainstorm-design.md`, `references/quick-mode.md`
- `plugins/sos/scripts/sos_stealth.py`
- `plugins/sos/hooks/hooks.json`, `plugins/sos/.claude-plugin/plugin.json`
- `plugins/sos-board/hooks/keys.ts`, `hooks/detail.tsx`, `types/index.d.ts`
- `CHANGELOG.md`, 두 mod 의 `plugin.json`

### 신규 파일

- `plugins/sos/references/measure.md`(틀과 규칙), `plugins/sos/scripts/measure-check.py`
- `plugins/sos/hooks/measure-check.sh`, `plugins/sos/hooks/measure_check.py`
- `tests/test-measure-check.sh`, `tests/test-measure-hook.sh`

## 리스크

- 답 검사가 승인을 구하는 답을 잘못 알아보면 쓸데없는 알림이 난다. 되짚기 장치와 같은 표식(「이해한」「진행할까」)만 보고, 캐묻기 질문 라운드(`추천:` 번호 질문)는 뺀다
- 열쇠말 `측정 문서:` 가 기존 다섯 열쇠말과 섞여 기존 목록 읽기가 바뀌면 안 된다. 기존 패널 시험이 그대로 통과해야 한다

## 가정 사항

`BRIEF.md` 「가정」과 같다.
