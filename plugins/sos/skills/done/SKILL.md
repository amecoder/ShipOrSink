---
name: done
description: >-
  Write done.sh (one check per acceptance criterion), freeze it, and loop
  fixes until it exits 0 or stalls. Stage 4 of sos:cycle, or any task with a
  checkable finish ("될 때까지 고쳐 줘"). Not for open-ended exploration.
---

# sos:done — 완료 조건 루프

계약, 예시 스크립트, 기준선과 동결, 멈춤 조건, 약화 금지 규칙, 무인 실행(스텔스)은 모두 [done-loop.md](../../references/done-loop.md) 에 있다. 이 문서를 그대로 따른다.

## 이 플러그인에서 달라지는 것

- **AC 출처**: `tdd`·`full` 은 SPEC.md 의 AC 와 TC.md 를 쓴다. AC 하나에 `check` 한 줄을 두고, 그 줄은 그 AC 의 TC 테스트들을 돌린다. 예: `check AC-03 uv run --frozen pytest -q -k "tc_003"`.
- **시안**: 사람이 눈으로 판단하는 것(화면, 사용자가 읽는 문구, CLI 출력, 보고서 모양)을 바꾸는 요청이면 done.sh 를 쓰기 전에 [design-preview.md](../../references/design-preview.md) 대로 as-is·to-be 시안을 만들고 컨펌받는다. 그 폴더의 `preview/PREVIEW.md` 에 `상태: 컨펌`(스텔스는 `상태: 결정`) 줄이 생기기 전에는 done.sh 도 구현 코드도 쓰지 않는다. 컨펌된 시안을 AC 에 반영한다.
- **quick**: 요청에서 AC 를 뽑아 `.git/sos/done/<브랜치>/done.sh` 에 쓴다. 위치 계산 스니펫은 done-loop.md 계약 절에 있다.
- **테스트는 잠겨 있다**: 루프 안에서 실패를 고칠 때 제품 코드만 고친다. 테스트를 고쳐야 할 것 같으면 멈추고 `sos:regress` 로 간다.
- **멈추면**: BLOCKED 보고에 Done Loop 표, 마지막 done.sh 출력, 시도한 가설 목록을 붙인다.

## 끝나는 조건

`done.sh` 가 exit 0 이고, 그 출력 전문(`DONE n/n` 포함)이 보고에 있다.
