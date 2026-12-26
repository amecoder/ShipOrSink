---
name: doctor
description: >-
  Check the command-line tools sos needs (git, bash, python3, jq required; gh,
  codex, agy, playwright, ast-grep optional), show install commands for the missing ones,
  and run them only after the user approves. Use on /sos:doctor, "sos 점검",
  "도구 확인", or when a sos step fails because a tool is missing.
---

# sos:doctor — 도구 점검

플러그인 설치로는 명령줄 도구가 깔리지 않는다. 그래서 이 스킬이 빠진 도구를 찾고 설치 명령을 보여 준다. 설치는 사용자가 승인한 뒤에만 한다.

## 도구

| 도구 | 구분 | 쓰는 곳 |
|---|---|---|
| `git`, `bash`, `python3` | 필수 | 모든 단계와 훅 |
| `jq` | 필수 | 번들 표준의 훅 |
| `gh` | 선택 | `sos:ship` 의 PR, 증거 단계의 첨부(2.99.0 이상, 낮으면 올리는 명령을 보여 준다), 스텔스 머지 |
| `codex` | 선택 | 스텔스 토론, 독립 리뷰 |
| `agy` | 선택 | 스텔스 토론 |
| `playwright` | 선택 | 시안 먼저(as-is·to-be 스크린샷), `sos:ship` 증거 단계의 E2E 촬영 |
| `ast-grep` | 선택 | `sos:ship`·스텔스 관문의 린트 규칙 검사(`lint-rules/`) |

`codex`·`agy` 가 없으면 스텔스 토론은 Claude 하위 에이전트끼리 한다. `playwright` 가 없으면 시안은 HTML 경로와 텍스트로만 보여 준다. `ast-grep` 이 없으면 프로젝트에 린트 규칙이 있을 때 린트 규칙 검사가 FAIL 이다(규칙이 없으면 N/A).

## 순서

1. **점검**: 이 스킬의 Base directory 에서 두 단계 위가 설치본(`SOS_ROOT`)이다. 아래를 돌리고 출력과 종료 코드를 그대로 확인한다. 종료 코드 1 은 필수 도구가 빠졌다는 뜻이다.
   ```bash
   python3 "$SOS_ROOT/scripts/sos-doctor.py"   # table of tools, exit 1 if a required tool is missing
   ```
2. **보고**: 있는 도구는 버전과 함께, 없는 도구는 쓰는 곳과 설치 명령을 함께 쓴다. 다 있으면 그렇게 쓰고 끝낸다.
3. **설치 승인**: 없는 도구의 설치 명령을 모아 보여 주고 설치할지 묻는다. `sudo` 가 들어간 명령은 비밀번호를 물으니 사용자가 `! <명령>` 으로 직접 돌리게 안내한다.
4. **설치**: 승인받은 명령만 하나씩 돌리고, 끝나면 1단계를 다시 돌려 결과를 보고한다. 실패한 명령은 출력 한 줄을 그대로 옮기고 성공했다고 쓰지 않는다.
5. **로그인 안내**: `gh`·`codex`·`agy` 는 깔린 뒤 로그인이 필요하다. 로그인은 사용자가 직접 한다(`! gh auth login` 처럼). 로그인 여부(`codex login status`)는 Claude Code 샌드박스 밖에서 확인한다. 자격 증명 파일을 숨기는 샌드박스 설정이 있으면 안에서는 로그아웃으로 보인다 — [external-review.md](../../references/external-review.md).

## 하지 않는 것

- 승인 없이 설치하기
- 설치 명령에 버전을 바꿔 넣거나 `@latest` 를 붙이기. 스크립트가 보여 준 명령을 그대로 쓴다
- 사용자 설정 파일 고치기

## 끝나는 조건

점검 결과를 보고했고, 설치했다면 다시 점검한 결과까지 보고했다.
