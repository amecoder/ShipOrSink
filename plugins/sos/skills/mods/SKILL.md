---
name: mods
description: >-
  List, install, turn on and turn off the sos mods (board: work board pane,
  marks: colored reply text, continue: /sos-clear and auto-continue)
  via the claude plugin CLI. Only on /sos:mods.
disable-model-invocation: true
---

# sos:mods — sos mod 설치하고 켜고 끄기

mod 는 Claude 화면을 바꾸는 플러그인이다. sos 는 세 개를 따로 내서, 쓰는 사람이 골라 설치하고 언제든 끄고 켠다.

| 이름 | 플러그인 | 하는 일 |
|---|---|---|
| `board` | `sos-board@shiporsink` | 답의 맥락 줄과 열린 작업 목록을 옆 패널에 모아 보인다. `/fold` 로 열고 닫는다 |
| `marks` | `sos-marks@shiporsink` | 답의 강조 표시를 색으로 그린다. 좋은 결과는 초록, 문제는 빨강이다 |
| `continue` | `sos-continue@shiporsink` | 사람이 `/sos-clear` 를 치면 세션을 켠 채 대화를 비우고 열린 작업을 이어 간다. 컨텍스트 가드가 기준을 넘고 Claude 가 비우기를 요청하면 턴이 끝난 뒤 `/clear` 를 한 번 실행한다. 이 자동 비우기는 sos 설정 `auto_continue` 나, 승인된 기능 문서가 있는 일만 이어 가는 `run_to_done` 을 켜야 한다. 설정 `keep_on_clear` 를 켜면 데스크톱 앱에서 `/clear` 만 쳐도 세션이 꺼지지 않는다 |

mod 는 샌드박스 밖에서 사용자 권한으로 도는 코드다. 그래서 따로 설치하고, 끄면 코드가 실행되지 않는다.

## 순서

이 스킬의 Base directory 에서 두 단계 위가 설치본(`SOS_ROOT`)이다. 사용자가 친 인자를 그대로 넘긴다.

```bash
python3 "$SOS_ROOT/scripts/sos_mods.py" <인자>    # 인자 없음 또는 list · install <이름> · on <이름> · off <이름>
```

1. **인자가 없으면** 목록과 상태(켜짐, 꺼짐, 설치 안 됨)를 그대로 보여 준다.
2. **install·on·off 면** 스크립트가 `claude plugin install|enable|disable` 을 부른다. 출력과 종료 코드를 그대로 옮긴다. 종료 코드가 0 이 아니면 성공했다고 쓰지 않는다.
3. **적용 안내**: 스크립트가 출력한 적용 방법을 그대로 전한다. `board`·`continue` 는 `/reload-plugins` 나 새 창, `marks` 는 `/reload-plugins` 다음 `/clear` 가 필요하다. 이 스킬은 reload 를 대신 할 수 없다.

## 하지 않는 것

- 사용자가 `/sos:mods` 를 직접 치지 않았는데 mod 를 설치하거나 켜는 것. 이 스킬은 슬래시 명령으로만 돈다.
- `settings.json` 이나 `~/.claude/plugins/` 아래 파일을 직접 고치는 것.
- shiporsink 의 세 mod 말고 다른 플러그인을 다루는 것.
- 지우기. 지우려면 `claude plugin uninstall sos-board@shiporsink` 처럼 사용자가 직접 치게 안내만 한다.

## 끝나는 조건

명령의 결과를 그대로 보고했고, 바꿨으면 적용 방법을 안내했다.
