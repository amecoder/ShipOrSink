---
name: update
description: >-
  Update the installed sos plugin to the latest release: refresh the shiporsink
  marketplace, update sos@shiporsink through the claude plugin command line,
  and report the versions before and after plus what is left to do (run
  /reload-plugins or start a new session). Use when the user types /sos:update,
  asks to update sos ("sos 업데이트", "sos 최신으로"), or asks whether sos is
  current. Never edits plugin folders or project files by hand.
---

# sos:update — sos 플러그인 업데이트

새 버전이 있으면 세션을 시작할 때 `update-check.py` 훅이 알려 준다. 이 스킬은 그 알림을 본 사용자가 부르는 업데이트 명령이다.

## 순서

1. **지금 버전**: 이 스킬의 Base directory 에서 두 단계 위가 설치본(`SOS_ROOT`)이다. `$SOS_ROOT/.claude-plugin/plugin.json` 의 `version` 을 읽는다.
2. **최신 버전**: `git ls-remote --tags --refs https://github.com/amecoder/ShipOrSink.git` 에서 `vX.Y.Z` 정식판 태그의 최댓값을 읽는다. 읽지 못하면 이유를 보고하고 업데이트는 그대로 진행한다.
   사용자가 최신인지 묻기만 했으면 여기서 두 버전을 보고하고 끝낸다.
   **이미 최신이면**(지금 버전이 최신 버전과 같거나 더 높으면) 3단계를 건너뛰고 "sos 0.4.0, 이미 최신"처럼 보고하고 끝낸다. 최신 버전을 읽지 못했을 때만 3단계로 간다.
3. **업데이트**: 아래 두 명령을 차례로 돌린다. 각 명령의 출력과 종료 코드를 그대로 확인한다.
   ```bash
   claude plugin marketplace update shiporsink    # marketplace catalog
   claude plugin update sos@shiporsink            # the plugin itself
   ```
4. **보고**: 전후 버전을 쓴다. 예: "sos 0.2.2 → 0.3.0". 이미 최신이면 그렇게 쓴다. 실패한 명령은 출력 한 줄을 그대로 옮기고, 성공했다고 쓰지 않는다.
5. **다음 할 일**: 버전이 바뀌었으면 새 버전은 **지금 세션에서 `/reload-plugins` 를 치거나 새 세션을 열어야** 적용된다고 알린다. 이 스킬은 reload 를 대신 할 수 없다.

## 자동 업데이트를 원하면

Claude Code 에는 마켓플레이스별 자동 업데이트가 있고, shiporsink 같은 서드파티 마켓플레이스는 기본으로 꺼져 있다. 켜는 법은 두 가지다.

- `/plugin` → **Marketplaces** → shiporsink 의 자동 업데이트 토글
- 설정 파일에 `extraKnownMarketplaces.shiporsink.autoUpdate: true`

켜면 Claude Code 가 첫 메시지 뒤 백그라운드에서 갱신하고 `Plugin updated: sos · Run /reload-plugins to apply` 를 띄운다. 이 스킬은 사용자 설정 파일을 고치지 않는다 — 방법만 알려 준다.

## 하지 않는 것

- `~/.claude/plugins/` 아래 파일이나 목록 파일을 직접 고치는 것. 플러그인은 `claude plugin` 명령으로만 바꾼다.
- 프로젝트 파일을 고치는 것. 표준 갱신은 `sos:setup`(`apply.sh --upgrade`)이 한다.

## 알림 끄기

세션 시작 알림이 필요 없으면 환경 변수 `SOS_UPDATE_CHECK=off` 를 둔다. GitHub 에 닿지 않는 환경이면 알림은 조용히 건너뛴다.

## 끝나는 조건

두 명령의 결과와 전후 버전을 보고했고, 버전이 바뀌었으면 reload 안내를 했다.
