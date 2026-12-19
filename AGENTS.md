# AGENTS.md

모든 코딩 에이전트(Claude Code, Codex, Gemini 등)가 이 저장소에서 지키는 공통 규칙이다. 저장소 관리 규칙은 [CLAUDE.md](CLAUDE.md) 에 있다.

## 언어

- 대화, 문서, 커밋 메시지는 한국어로 작성한다.
- 코드 주석은 영어로 작성한다.

## 작업 원칙

- 변경 전 `git status && git branch` 로 현재 상태를 확인한다.
- 파일을 수정하기 전에 관련 파일을 먼저 읽는다.
- 사용자 변경사항을 되돌리지 않는다.
- 검색은 `rg` 또는 `rg --files` 를 우선 사용한다.
- 작업은 feature 브랜치에서 하고 PR 로 머지한다. main 직접 커밋은 머지 직후 `HANDOFF.md`·`CHANGELOG.md` 갱신에만 쓴다.

## 코딩 기준

- 불변성을 우선한다. 직접 mutation 대신 새 객체·배열을 만든다.
- 함수는 가능하면 50줄 이하, 파일은 가능하면 800줄 이하로 유지한다.
- 중첩은 4단계를 넘기지 않는다.
- 하드코딩된 시크릿을 금지한다.
- 테스트를 약하게 만들어 통과시키지 않는다. 테스트 파일 삭제, skip 추가, 단언 감소는 `docs/TEST-LEDGER.md` 의 사람 승인이 있어야 한다(`plugins/sos/scripts/test-diff-check.py`).
- 임시방편 주석(hack, 임시 등)을 남기지 않는다. 억제 주석·속성(`# noqa`, `eslint-disable`, `@SuppressWarnings` 등)에는 대상 규칙과 사유를 함께 적는다. 예외는 `docs/COMMENT-LEDGER.md` 의 사람 승인이 있어야 한다(`plugins/sos/scripts/comment-check.py`).

## 리팩터링 기준

- 기능 변경과 리팩터링을 같은 PR 에 섞지 않는다.
- 동작 보존이 목표라면 먼저 characterizing test 또는 회귀 테스트를 만든다.
- 변경은 작고 되돌릴 수 있는 단계로 나눈다.

## 검증

- 관련 린트, 타입체크, 테스트를 실행한다. 이 저장소는 `bats --jobs 8 tests/*.bats` 와 `tests/test-*.sh` 다.
- 실행하지 못한 검증은 이유와 남은 리스크를 최종 응답과 `HANDOFF.md` 에 기록한다.
