---
type: plan
project: ShipOrSink
date: 2026-12-28
status: approved
approved_by: 사용자 (2026-12-28 「구현 뒤 설정 만들기」)
---

# 사람이 비우는 명령 `/sos-clear` — 계획

브랜치 `feat/sos-clear`, PR 하나로 한다. 요청 1~14번은 PR #133 으로 이미 머지됐다.

1. 시험 먼저(RED): mod 시험, 문구·묶음 시험을 쓰고 실패를 확인해 커밋한다
2. mod: `/sos-clear` 등록과 실행, 새 대화 안내 줄, 알림 문구
3. sos: 가드 문구, 출력 스타일, `/sos:mods` 설명, README
4. 시험용 mod `sos-clear-probe` 를 지우고 `docs/plans/2026-12-27_clear-이어하기-맥-시험.md` 를 「그만둠」으로 닫는다. 새 맥 시험 순서는 [MEASURE.md](MEASURE.md) 에 있다
5. 완료 검사, 전체 검사, codex 독립 리뷰 한 번([필수] 가 있으면 고친 부분만 다시), PR, 머지
6. 머지 직후 main 에서 `CHANGELOG.md`·`HANDOFF.md` 갱신. HANDOFF 의 맥 칸에서 「시험 1~4」를 새 시험으로 바꾼다
7. 사람이 리눅스 앱에서 `/sos-clear` 를 확인한다. 통과하면 릴리스를 승인받고, 맥에서도 확인한다

## 멈추는 조건

- 앱 확인에서 세션이 꺼지면 가설을 기각하고 릴리스하지 않는다. 원인과 되돌리기 안을 보고한다
- 리뷰가 세 번 넘게 [필수] 를 내면 멈추고 보고한다
