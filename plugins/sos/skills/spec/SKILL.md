---
name: spec
description: >-
  Turn a feature request into approved BRIEF, PLAN, SPEC (numbered AC) and
  DESIGN by asking what is undecided; records a delta when a SPEC changes.
  Stage 1 of sos:cycle, or when asked ("스펙 뽑아줘"). Not for obvious small
  fixes.
---

# sos:spec — 기획과 스펙

## 순서

1. **캐묻기**: `Skill` 도구로 `sos:grill` 을 부른다. 질문 받는 방식(한 번에, 하나씩, 문서)은 그 스킬이 정한다. BRIEF 에 넣을 항목은 [brainstorm-design.md](../../references/brainstorm-design.md#phase-0-brainstorm-기획-브레인스토밍--briefmd) 를 따른다. 사실은 코드와 문서에서 직접 찾고, 결정만 사용자에게 묻는다.
2. **문서**: [brainstorm-design.md Phase 1](../../references/brainstorm-design.md#phase-1-design-문서-생성) 대로 `docs/features/<YYYY-MM-DD>_<기능>/` 에 BRIEF·PLAN·SPEC·DESIGN 을 쓰고 섹션별 승인을 받는다.
   화면, 사용자가 읽는 문구, CLI 출력, 보고서 모양처럼 사람이 눈으로 판단하는 것을 바꾸면 DESIGN 을 승인받기 전에 [design-preview.md](../../references/design-preview.md) 대로 as-is·to-be 시안을 보여 주고 컨펌받는다.
3. **AC 쓰기**: SPEC.md 의 AC 는 `AC-01` 부터 번호를 붙이고, 관찰 가능한 결과로 쓴다. 예: "틀린 비밀번호로 로그인하면 401 과 `invalid_credentials` 를 돌려준다". 구현 방법은 쓰지 않는다. 번호는 다시 쓰지 않는다.
4. **측정 설계**: [measure.md](../../references/measure.md) 의 틀로 기능 폴더에 `MEASURE.md` 를 쓰고 가설·기준선·판정 기준·측정 방법 네 절을 채운다. 기준선은 지금 트리에서 명령을 실제로 돌려 잰 값이다. 새 시험의 FAIL 수는 `sos:build` 의 RED 커밋 때 더한다. 측정 방법의 명령마다 맡는 AC 번호를 붙인다.
   SPEC 승인을 구하기 전에 `python3 "<sos>/scripts/measure-check.py" design docs/features/<기능>/MEASURE.md` 가 exit 0 인지 확인한다(`<sos>` 는 이 스킬의 Base directory 에서 두 단계 위). exit 1 이면 stderr 의 빠진 절을 채우고 다시 돌린다. 결과 절은 비워 두고 `sos:ship` 전에 채운다.
5. **완료 기준요건**: AC 를 정하면서 같은 `MEASURE.md` 에 「완료 기준요건」 표를 쓴다([measure.md](../../references/measure.md#완료-기준요건)). 기준요건마다 확인 명령 하나와 통과 기준(`exit N`, `출력에 「글」`, ` · ` 로 이은 것, 또는 `수동`)을 적고, 맡는 AC 번호를 `K3 (AC-05)` 처럼 붙인다. 기능 전체가 끝나야 맞는 줄(전체 `done.sh` 등)은 `K9 (전체)` 로 쓴다 — 스텔스로 작업을 나누면 이 줄은 표에 나온 AC 가 모두 범위에 든 마지막 작업에서만 잰다. 번호만 쓴 줄(`K10`)은 어느 작업에서나 맞아야 하는 것(린트 등)에만 쓴다 — 작업마다 잰다. 리뷰 [필수] 0건처럼 기계가 못 재는 것은 `수동` 줄로 넣는다. 명령은 셸 없이 저장소 루트에서 돈다.
   SPEC 승인을 구하기 전에 `python3 "<sos>/scripts/measure-check.py" criteria docs/features/<기능>/MEASURE.md` 가 exit 0 인지 확인하고, 그 출력 표를 사용자에게 보이는 승인 묶음에 그대로 넣는다 — 무엇을 보고 끝났다고 할지를 승인받는 것이다.

6. **끝나는 곳**: SPEC.md 머리에 `until:` 을 적는다. `pr`(PR 까지), `merge`(머지까지), `release`(머지한 뒤 릴리스까지) 가운데 하나다. 사용자가 말하지 않았으면 `pr` 로 적는다. `release` 면 `release_tag: v1.2.0` 처럼 태그 이름도 적는다. SPEC 승인을 구하는 답에 이 값을 일상어로 보인다 — 플러그인 설정 `run_to_done` 이 켜져 있으면 승인한 뒤 여기까지 묻지 않고 가기 때문이다. 승인을 받으면 SPEC.md 와 함께 `MEASURE.md` 머리도 `status: approved` 로 바꾼다.

## 기존 스펙이 바뀔 때 — 변경 델타

이미 SPEC.md 가 있으면 SPEC.md 맨 아래 `## 변경 델타` 표에 바뀌는 동작을 한 줄씩 적는다.

| 날짜 | AC | 변경 | 이유 |
|---|---|---|---|
| 2026-11-26 | AC-03 → AC-07 | 401 대신 429(잠금 후) | 무차별 대입 막기 |

- 바뀐 AC 는 지우지 않고 `~~AC-03~~ → AC-07` 로 남기고 새 번호를 준다.
- 델타가 하나라도 있으면 다음 단계 전에 `sos:regress` 의 충돌 점검을 부른다. 옛 테스트와 부딪히는 것을 구현 전에 찾기 위해서다.

## 끝나는 조건

SPEC.md 의 모든 AC 가 관찰 가능한 결과로 적혔고, `MEASURE.md` 가 `measure-check.py design` 과 `criteria` 를 통과했고, 기준요건 표를 승인 묶음에 보였고, 사용자가 SPEC 을 승인했다. 델타가 있으면 `sos:regress` 충돌 점검까지 끝났다.
