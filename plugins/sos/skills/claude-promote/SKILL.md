---
name: claude-promote
description: >-
  Show which features of a personal Claude Code settings repo have been
  promoted into sos and what changed since: fetch the remote main of the repo
  named by SOS_PROMOTE_REPO, run the catalog checks (unowned files, per-feature
  status) and list the promotion candidates for the user to pick. Read-only.
  Use only when the user types /sos:claude-promote or asks for the sos
  promotion status. Does not copy, edit or commit anything.
disable-model-invocation: true
---

# sos:claude-promote — 개인 설정의 sos 승격 현황

개인 Claude Code 설정을 git 저장소로 관리하면서 그 기능을 하나씩 sos 에 옮길 때 쓰는 장부 확인이다. 그 저장소 루트의 `sos-promote.toml`(기능 목록)을 읽어, 무엇이 옮겨졌고 옮긴 뒤 무엇이 또 바뀌었는지 보여 준다.

이 스킬은 **원격 저장소의 `main` 만** 읽는다. 로컬 사본은 pull 여부, 브랜치, 커밋 안 된 변경과 상관없이 보지 않는다.

## 준비

- 사용자 `settings.json` 의 `env` 에 읽을 저장소를 적는다. 예: `"SOS_PROMOTE_REPO": "<owner>/<repo>"`. git URL 이나 경로도 된다.
- 비공개 저장소면 이 머신의 git 이 GitHub 에 인증돼 있어야 한다(`gh auth status`).
- Python 3.11 이상(`tomllib`).

## 순서

1. **설치본 위치**: 이 스킬의 Base directory 에서 두 단계 위가 설치본(`SOS_ROOT`)이다.
2. **미분류 확인**: 아래 명령을 돌린다. 샌드박스 안에서는 GitHub 인증이 막힐 수 있으니, 원격 오류가 나면 샌드박스 밖에서 다시 돌린다.
   ```bash
   python3 "$SOS_ROOT/scripts/claude-promote.py" unowned   # files no feature covers
   ```
3. **현황 표**: 이어서 돌린다.
   ```bash
   python3 "$SOS_ROOT/scripts/claude-promote.py" status    # state and commits since the last promotion
   ```
4. **보고**: 첫 줄의 `원격 … main @ <커밋>` 을 그대로 옮겨 어느 시점을 읽었는지 밝힌다. 그다음 세 묶음으로 정리한다.
   - **미분류**: 어느 기능에도 없는 파일. 목록에 넣을지 사용자가 정한다
   - **승격 대기**: 옮기기로 정했고 아직 sos 에 없는 기능
   - **다시 바뀐 기능**: 상태가 `승격됨` 인데 「반영 뒤」 가 `N커밋` 인 기능
5. **고르기**: 이번에 옮길 기능을 사용자에게 묻는다. 고른 기능의 바뀐 내용을 보려면 캐시 저장소에서 diff 를 읽는다. 캐시 경로는 `~/.cache/sos/promote/` 아래 저장소 이름 폴더이고, `SOS_PROMOTE_CACHE` 로 바꿀 수 있다.
   ```bash
   git --git-dir="<캐시 경로>" diff <synced>..main -- <조각의 파일>
   ```

## 결과 읽는 법

- **종료 코드**: 0 정상, 1 `unowned --strict` 에서 미분류 있음, 2 설정이나 목록 오류, 3 원격을 받지 못함. 3 이면 옛 캐시로 답하지 않는다 — 원인을 그대로 보고한다.
- **「반영 뒤」 칸**: `최신` 은 반영한 뒤 그 기능의 조각이 그대로라는 뜻이다. `—` 는 아직 반영한 적이 없다는 뜻이다.
- **상태 다섯 가지**: 승격됨, 승격 대기, 실험 중(쓰는 중이고 옮길지 미정), 개인 전용, 안 옮김.

## 목록 형식

`sos-promote.toml` 의 형식과 조각 문법은 스크립트 머리 주석(`scripts/claude-promote.py`)이 정본이다. 짧게는 이렇다.

```toml
[meta]
roots = ["config/hooks", "config/rules"]   # unowned scans these

[[feature]]
id = "gate"
name = "Turn gate"
state = "승격됨"
sos = "plugins/sos/hooks/"
synced = "<commit of the settings repo last reflected in sos>"
pieces = ["config/hooks/gate.py", "config/settings.json::hooks~gate", "config/CLAUDE.md#Gate rule"]
```

## 하지 않는 것

- sos 나 설정 저장소의 파일을 고치거나 커밋하는 것. 옮기기와 목록 갱신은 사용자가 고른 뒤 따로 한다.
- 로컬 사본을 읽거나 pull 하는 것.
