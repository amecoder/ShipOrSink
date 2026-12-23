---
name: help
description: >-
  Recommend 1-3 sos skills or built-in agents for the user's situation, or
  list them all. Use on /sos:help, "뭐 쓰면 돼", "다음 단계 뭐야". Not when
  a skill is already named.
---

# sos:help — 지금 무엇을 쓰면 되나

`$ARGUMENTS` 나 직전 대화에 상황이 있으면 아래 표에서 1~3개를 추천한다. 추천마다 왜 그것인지 한 줄과 바로 쓸 수 있는 예시 한 줄을 붙인다. 상황이 없거나 「다 보여 줘」면 3절의 전체 목록을 보여 준다.

## 1. 개발 흐름이면 지금 단계부터

기능을 만들거나 고치는 일이면 지금 어느 단계인지 짚는다. 프로젝트에 `docs/features/*/STATE.md` 가 있거나 quick 모드의 `$(git rev-parse --absolute-git-dir)/sos/done/<브랜치>/STATE.md`(브랜치 이름의 `/` 는 `%2F`)가 있으면 읽어서 멈춘 단계를 알려 준다.

| 지금 상황 | 추천 |
|---|---|
| 새 저장소이고 린터·포매터·규칙이 없다 | `/sos:setup` |
| 무엇을 만들지 아직 흐리다 | `/sos:grill` 또는 `/sos:spec` |
| 스펙이 있고 무엇을 시험할지 정할 차례 | `/sos:tc` |
| 시험 케이스가 있고 구현할 차례 | `/sos:build` |
| 다 통과할 때까지 고쳐야 한다 | `/sos:done` |
| 스펙이 바뀌어 옛 시험과 부딪힌다 | `/sos:regress` |
| 다 됐고 PR 을 올릴 차례 | `/sos:ship` |
| PR 마다 검사가 돌게 하고 싶다 | `/sos:ci` |
| 처음부터 끝까지 맡기고 싶다 | `/sos:cycle` (작으면 `/sos:cycle quick`) |
| LLM 기능의 품질을 재고 회귀를 보고 싶다 | `/sos:eval` |

## 2. 그 밖의 상황

| 상황 | 추천 |
|---|---|
| sos 가 쓰는 명령줄 도구가 있는지 확인 | `/sos:doctor` |
| sos 를 최신 판으로 올리기 | `/sos:update` |
| 작업 현황 패널이나 글자 색칠 mod 를 설치하거나 켜고 끄기 | `/sos:mods` |
| 넓은 범위에서 코드나 파일 위치 찾기 | `Explore` 에이전트 |
| 구현 계획과 순서 세우기 | `Plan` 에이전트 |
| 여러 단계짜리 조사나 작업을 따로 맡기기 | `general-purpose` 에이전트 |

에이전트는 Claude Code 에 기본으로 들어 있는 것만 추천한다. 사용자가 직접 만든 스킬이나 에이전트가 더 맞아 보이면 3절 목록에서 찾아 이름을 함께 알려 준다.

## 3. 전체 목록

```bash
SOS_ROOT="<이 스킬의 Base directory>/../.."
for f in "$SOS_ROOT"/skills/*/SKILL.md; do        # sos skills
  printf '/sos:%s\n' "$(basename "$(dirname "$f")")"
done
claude plugin list 2>/dev/null                    # installed plugins (their skills are /<plugin>:<skill>)
ls .claude/skills .claude/agents 2>/dev/null       # this project's own skills and agents
```

sos 스킬마다 위 표의 설명을 한 줄씩 붙이고, 그다음 다른 플러그인, 이 프로젝트의 스킬과 에이전트 순서로 묶어 보여 준다.
