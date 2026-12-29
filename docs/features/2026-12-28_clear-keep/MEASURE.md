---
type: measure
project: ShipOrSink
date: 2026-12-28
status: approved
approved_by: 사용자 (2026-12-28 「이어 할 일이 있을 때만 붙잡기」, 두 PR 진행 승인)
---

# 앱에서 `/clear` 만 쳐도 이어 가기 — 측정 문서

## 가설

설정 `keep_on_clear` 를 켜고 이어 할 일을 남긴 데스크톱 앱 세션에서 `/clear` 를 치면, 세션이 꺼지지 않고 새 대화가 입력 없이 이어 간다.

## 기준선

- 2026-12-28 16:36:58, 리눅스 앱: 붙잡기 작업 없이 친 `/clear` 에서 `Stopping session` 1건. 첫 글을 보내야 시작했다(`docs/plans/2026-12-28_앱-clear-세션-유지-측정.md` 「나」)
- RED: 새 mod 시험 15개 실패(기능 없음), 되짚기 예외 2개 실패, 설정·문구 9개 실패

## 판정 기준

- 채택(리눅스): 아래 표의 K1~K7 과 K9 가 모두 통과한다
- 기각: K1 이나 K6 이 실패하면 넣지 않는다
- K8 을 재기 전에는 「맥 미확인」으로 적고, 맥에서는 켜지 않는다

## 측정 방법

- 기계 줄: `bash tests/test-clear-keep.sh CK-00N`(샌드박스 밖에서 돌린다)
- 앱 줄: 시험용 mod 가 이 브랜치의 `keep.ts` 를 설정이 켜진 것으로 돌린다. 앱 로그는 `~/.config/Claude/logs/main.log` 와 `remote-control.log` 다
- `done.sh` 는 따로 두지 않는다. 앞서 승인받은 K 번호가 완료 조건이고(AC-01 = K1 … AC-08 = K8), 기계 줄은 `measure-check.py criteria --run` 이 돌린다
- 전체: `python3 scripts/test_changed.py`

## 완료 기준요건

| # | 기준요건 | 확인 명령 | 통과 기준 | 결과 |
|---|---|---|---|---|
| K1 | 켜면 `/clear` 뒤 이어 간다 (`Stopping session` 0건, `[clear-resume]` 로 시작) | — | 수동 | 통과: 21:37 `/clear` 에서 0건, 입력 없이 시작 |
| K2 | 끄면 지금과 같다 | `bash tests/test-clear-keep.sh CK-002` | exit 0 | 통과 |
| K3 | 이어 할 일이 없으면 붙잡지 않는다 | `bash tests/test-clear-keep.sh CK-003` | exit 0 | 통과 |
| K4 | 세션마다 하나만 돈다 | `bash tests/test-clear-keep.sh CK-004` | exit 0 | 통과 |
| K5 | 끝날 때 턴을 만들지 않는다 (시험) | `bash tests/test-clear-keep.sh CK-005` | exit 0 | 통과 |
| K6 | 원격에서 새 세션이 열린다 (`admitted (new`, `Starting local session`) | — | 수동 | 통과 — 2026-12-29 09:10, 리눅스 |
| K7 | 자동 비우기, `/sos-clear`, 되짚기 장치의 기존 시험이 모두 통과한다 | `bash tests/test-clear-keep.sh CK-009` | exit 0 | 통과 |
| K8 | 맥 앱에서도 K1·K6 이 된다 | — | 수동 | 맥 미확인 |
| K9 | 앱에서 작업이 끝날 때 새 턴이 0번이다 (K5 의 앱 확인) | — | 수동 | 통과: T1 에서 새 턴 0번 |
| K10 | 되짚기 예외와 설정·설명을 포함한 이 기능의 시험이 모두 통과한다 | `bash tests/test-clear-keep.sh` | exit 0 | 통과 |

## 구현 전 측정

- **T1 통과** (2026-12-28 20:53~20:58, 리눅스 앱): 작업이 제시간에 끝나면 알림이 오고, 그대로 두면 턴이 시작된다. mod 가 `prompt.submit` 에서 버리면 새 턴 0번이었다. mod 가 `TaskStop` 으로 끝내면 알림이 오지 않았다
- **T2 재는 중** (2026-12-28 21:13 시작): 8시간 뒤에 작업이 살아 있는지 본다
- **T3 재는 중**: mod 가 띄운 작업이 있을 때 원격에서 새 세션을 연다

## K1 재는 순서 (리눅스 앱)

1. 이 창에 붙잡기 작업 `sleep 57600` 하나만 있고 다른 백그라운드 작업과 예약이 없을 때, 사용자가 `/clear` 를 친다(`/sos-clear` 가 아니다). 아무 글도 보내지 않는다
2. 새 대화가 앱 로그를 본다: `grep -E "(Stopping|Clearing) session local_f2ff206d|CLI session ID changed" ~/.config/Claude/logs/main.log | tail`. 그 시각의 `Stopping session` 이 0건이고 `[clear-resume]` 로 저절로 시작했으면 통과다. 1건이면 기각이고 멈춘다
3. `pgrep -xa sleep` 으로 작업이 남아 있는지 본다(샌드박스 밖에서)
4. 치우기: 시험용 mod `keep-probe` 는 2026-12-29 에 지웠다

## 결과

2026-12-28, 커밋 `f70b8e8`, 리눅스.

- 관련 시험: 셸 시험 44개 실패 0건, bats 173개 통과 0개 실패, markdownlint 지적 0건. mod 시험 107개 통과(기준선은 새 시험 15개 실패)
- 리뷰: codex 다섯 번. [필수] 4·1·1·1·0. 첫 리뷰의 1건(잠긴 턴에서 mod 의 `TaskStop` 이 통과한다)은 반영하지 않았다. 이유는 DESIGN.md 「되짚기 장치」에 있다
- 앱에서 본 것: 실제 `keep.ts` 가 `sleep 57600` 을 하나 띄웠고, 시험용으로 남긴 옛 작업은 끝냈다. 샌드박스 밖이라 빈 `.mcp.json` 도 남지 않았다
- K1 통과 (2026-12-28 21:37:22, 리눅스 앱): `/clear` 만 쳤다. `Stopping session` 은 기준선 1건에서 0건이 됐고, 새 대화가 `[clear-resume]` 로 입력 없이 시작했다. `sleep 57600` 은 그대로 살아 있었고 예약은 없었다
- T2 첫 측정은 무효다 (2026-12-29). 시험용 mod 가 띄운 작업은 22:33 까지 같은 번호로 살아 있었다. 22:32 에 설치한 sos-continue 0.3.0 이 `keep_on_clear` 가 꺼진 채 같은 이름의 작업을 「남은 것」으로 보고 치웠다. 그 뒤로는 작업이 생겼다가 다음 턴에 사라지기를 되풀이했다. 시험용 mod 의 기록과 두 `keep.ts` 를 맞춰 본 결론이고, 따로 재현하지는 않았다

## T2 두 번째 측정 (2026-12-29 07:38 시작)

- 가설: 시험용 mod 가 없으면 붙잡기 작업은 마지막 답 뒤 8시간 동안 살아 있고, 그 뒤 스스로 끝난다
- 바꾼 것: 시험용 mod `keep-probe` 를 지우고 리눅스에서 `keep_on_clear` 를 켰다. 설치본 sos-continue 의 `keep.ts` 로 잰다
- 측정: `~/.cache/sos-keep-measure/log.tsv`. systemd 사용자 서비스 `sos-keep-measure` 가 5분마다 24시간 동안 `sleep 57600` 의 번호와 부모, 앱 로그의 마지막 `Stopping session` 을 적는다. Claude 의 예약은 그것도 세션을 붙잡아 쓰지 않는다
- 기준: 마지막 답 뒤 7시간 30분에 살아 있고 8시간 10분에 없으면 채택한다. 그 전에 사라지거나 앱이 이 세션(`local_f2ff206d-…`)을 끄면 기각한다
- 재는 동안 이 창에 글을 쓰면 8시간을 새로 센다. 답의 열린 작업에 `(진행 중)` 이 없으면 mod 가 바로 치우는 것이 정상이다
- 채택이면 설정을 켠 채로 두고, 기각이면 끈다. 끝나면 `systemctl --user stop sos-keep-measure`
- K6 통과 (2026-12-29 09:10:03): 휴대폰에서 연 새 세션이 `admitted (new, nudge poll)` 로 받아들여지고 `Starting local session` 이 찍혔다. 그때 붙잡기 작업은 07:38:35 에 뜬 그대로 살아 있었다
- 시작 시각은 이 창의 마지막 답이 끝난 때다. 07:38 뒤에도 이 창에 글이 오가서 여러 번 새로 셌다. 판정할 때 대화 기록에서 마지막 답의 시각을 읽는다

- T2 두 번째 측정도 무효다 (2026-12-29): 07:38 에 뜬 작업은 15:38 까지 같은 번호로 살아 있었지만, 이 창에 글이 계속 오가서 「마지막 답 뒤 8시간」은 채우지 못했다. 15:40 에 데스크톱 앱이 다시 켜지며 작업도 끝났다. 글이 없던 가장 긴 시간은 07:38~09:10 이다. 창을 쓰지 않을 때 다시 잰다
- 남은 것: T2, K8. 그때까지 판정하지 않는다
