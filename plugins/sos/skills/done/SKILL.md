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
- **시안**: 화면, 사용자가 읽는 문구, CLI 출력, 보고서 모양처럼 사람이 눈으로 판단하는 결과물을 바꾸는 요청인데 기능 폴더 `docs/features/<YYYY-MM-DD>_<기능>/preview/`(없으면 오늘 날짜와 브랜치 끝 이름으로 `docs/features/<YYYY-MM-DD>_<브랜치 끝 이름>/preview/`. 커밋되지 않는 `.git/sos/done/` 에는 두지 않는다)의 `PREVIEW.md` 에 `상태: 컨펌` 또는 `상태: 결정` 줄이 아직 없으면, done.sh 를 쓰기 전에 [design-preview.md](../../references/design-preview.md) 대로 그 폴더에 as-is·to-be 시안을 만든다. 테스트로 판정하는 출력(API 응답, `--json` 같은 기계용 출력)과 오타·철자만 고치는 변경은 대상이 아니다. 평소에는 시안 컨펌 질문으로 답을 끝내고, 다른 질문에 대한 승인은 시안 컨펌이 아니다. 스텔스에서는 결정자가 고르고 `상태: 결정` 을 적는다. 그 줄이 생기기 전에는 done.sh 도 구현 코드도 쓰지 않는다. 컨펌된 시안을 AC 에 반영한다.
- **quick**: 요청에서 AC 를 뽑아 `.git/sos/done/<브랜치>/done.sh` 에 쓴다. 위치 계산 스니펫은 done-loop.md 계약 절에 있다.
- **테스트는 잠겨 있다**: 루프 안에서 실패를 고칠 때 제품 코드만 고친다. 테스트를 고쳐야 할 것 같으면 멈추고 `sos:regress` 로 간다.
- **멈추면**: BLOCKED 보고에 Done Loop 표, 마지막 done.sh 출력, 시도한 가설 목록을 붙인다.

## 끝나는 조건

`done.sh` 가 exit 0 이고, 그 출력 전문(`DONE n/n` 포함)이 보고에 있다.
