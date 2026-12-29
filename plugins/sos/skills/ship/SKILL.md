---
name: ship
description: >-
  Final checks (build, lint, tests, done.sh, test-weakening diff,
  independent review) and a PR with a results table. Last stage of
  sos:cycle, or when asked ("PR 만들어 줘"). Asks before pushing; never merges.
---

# sos:ship — 검증하고 PR 까지

`SOS_ROOT` 는 이 스킬의 Base directory 에서 두 단계 위다. 명령에는 `$SOS_ROOT` 를 그 절대 경로로 펼쳐 쓰고 `cd` 를 붙이지 않는다 — 셸에는 그 변수가 없고, 되짚기 장치는 잠긴 턴에서 펼친 경로만 통과시킨다. 검증 단계 세부는 [verify-compound.md](../../references/verify-compound.md) 다.

## 순서

1. **검증 묶음**: 빌드, 타입 검사, 린트, 전체 테스트를 돌린다. 프로젝트의 `ast-grep` 린트 규칙(`sgconfig.yml`, `lint-rules/`)도 돌린다:
   ```bash
   python3 "$SOS_ROOT/scripts/lint-rules-check.py" origin/main   # 기준 브랜치에 맞춘다
   ```
   지금 커밋의 파일을 임시 폴더로 꺼내 `ast-grep test --skip-snapshot-tests` 와 `ast-grep scan --error` 를 돌린다. 규칙 파일이 없으면 `N/A` 로 넘어간다. 규칙이 있는데 `ast-grep` 이 없거나 낮은 버전이면 FAIL 이고 출력의 설치 명령을 사용자에게 보인다. 걸린 줄마다 `note` 가 고치는 법을 말한다. 하나라도 실패하면 `sos:done` 루프로 돌아간다.
2. **완료 조건**: `bash <done.sh 절대 경로>` 로 다시 돌려 exit 0 을 확인한다. 스텔스 중이면 대신 `python3 "$SOS_ROOT/scripts/sos_stealth.py" done-check` 를 돌려 exit 0 을 확인한다 — 이 작업과 이미 머지한 작업의 AC 만 보고, 아직 하지 않은 작업의 FAIL 은 뺀다.

   **측정 결과**: 기능 폴더의 `MEASURE.md`(quick 은 `$DONE_DIR/MEASURE.md`) 「측정 방법」 명령을 다시 돌려 「결과」 절에 다시 잰 값과 `판정: 채택` 또는 `판정: 기각` 한 줄을 적는다. 그다음 `python3 "$SOS_ROOT/scripts/measure-check.py" result <MEASURE.md 절대 경로>` 를 돌린다. exit 1 이면 PR 을 만들지 않는다. stderr 의 빠진 칸을 채우고 다시 돌린다. `기각` 도 통과다 — 결과에 맞춰 가설이나 판정 기준을 고치지 않고 표에 그대로 적는다. exit 0 이 나오면 `MEASURE.md` 를 커밋한 뒤 3단계로 간다(quick 의 `$DONE_DIR` 는 커밋되지 않는 자리라 해당 없다). 커밋하지 않은 변경이 남으면 7단계 증거의 `run` 이 ERROR 를 낸다. 9단계 PR 본문의 「가설·검증」 절에는 `python3 "$SOS_ROOT/scripts/measure-check.py" table <MEASURE.md 절대 경로>` 가 낸 표를 붙인다([measure.md](../../references/measure.md)).

   **완료 기준요건**: 이어서 `python3 "$SOS_ROOT/scripts/measure-check.py" criteria <MEASURE.md 절대 경로> --run` 을 돌린다(스텔스면 `--acs` 에 이 작업과 머지한 작업의 AC 를 쉼표로). 표의 명령을 셸 없이 저장소 루트에서 하나씩 돌려 결과 칸을 채운다. exit 0 이 아니면(FAIL·잘못된 줄은 1, 표를 읽을 수 없으면 2) criteria 의 FAIL 줄을 고치기 전에는 PR 을 만들지 않는다 — `sos:done` 으로 돌아간다. exit 0 이면 `--run` 출력 표와 마지막 `CRITERIA` 줄을 PR 본문 「가설·검증」 절의 표 아래에 그대로 붙이고, 완료 보고 「반영 후 결과」에도 같은 표를 낸다.
3. **회귀**: `sos:regress` 묶음 모드를 부른다.
4. **테스트 약화 검사**:
   ```bash
   python3 "$SOS_ROOT/scripts/test-diff-check.py" origin/main   # 기준 브랜치에 맞춘다
   ```
   exit 1 이면 PR 을 만들지 않는다. 출력의 `BLOCK` 줄(삭제, skip 추가, 단언문 감소)마다 `sos:regress` 로 ledger 승인을 받아야 한다.
5. **주석 검사**:
   ```bash
   python3 "$SOS_ROOT/scripts/comment-check.py" origin/main   # 기준 브랜치에 맞춘다
   ```
   이 브랜치에서 새로 더한 줄 가운데 주석과 억제 표시만 본다. exit 1 이면 PR 을 만들지 않는다. `BLOCK` 줄은 두 가지다. `stopgap` 은 hack·workaround·임시 같은 임시방편 낱말이 든 주석이다. 지우거나 할 일을 바르게 적는다. `suppress` 는 대상 규칙이나 사유가 없는 억제 표시다(`# noqa`, `eslint-disable`, `@SuppressWarnings` 등). 출력에 나온 형식대로 대상 규칙과 사유를 적는다. 꼭 남겨야 하는 줄은 `docs/COMMENT-LEDGER.md` 표(`| file | line_text | reason | approved_by | approved_at |`, 칸 안의 `|` 는 `\|`)에 승인 칸을 비운 채 줄을 더하고 사람에게 승인을 받는다. 승인 칸은 사람이 채운다. exit 2 는 실행 오류다.
6. **독립 리뷰**: 새 컨텍스트 서브에이전트에게 SPEC.md 와 `git diff <기준>...HEAD` 를 주고 "모든 AC 가 구현됐고 TC 의 경계·오류 경우에 테스트가 있는지"를 보게 한다. 스타일 지적은 건너뛰게 한다. `--review` 면 독립 모델(예: codex)의 적대 리뷰를 더한다. codex 는 Claude Code 샌드박스 밖에서 돌린다([external-review.md](../../references/external-review.md)) — [verify-compound.md](../../references/verify-compound.md#적대-게이트-ⓑ--spec-grounded-최종-코드-리뷰-공통-하드-게이트-pr-생성-직전).
7. **증거**: 화면 증거를 찍고 백엔드 증거를 기록한다. 시안 폴더가 있으면 `--preview-dir` 로 넘겨 as-is 와 같은 너비로 찍는다.
   ```bash
   python3 "$SOS_ROOT/scripts/sos_evidence.py" run origin/main --preview-dir docs/features/<기능>/preview   # 기준 브랜치에 맞춘다. 시안이 없으면 --preview-dir 를 뺀다
   python3 "$SOS_ROOT/scripts/sos_effects.py" run origin/main   # 백엔드 증거: 변경 전·후 커밋에서 effects.sh 시나리오의 효과를 기록한다
   ```
   마지막 줄 `EVIDENCE <상태> <설명>` 의 설명을 PR 표의 증거 줄에 옮긴다. `N/A` 는 화면 파일을 바꾸지 않은 것이다. `SKIP` 은 찍거나 올릴 수 없는 것(「지원 안 함: 네이티브 화면」, 「건너뜀: gh 2.45.0」 등)이라 표에 이유를 적고 넘어간다. `FAIL`(E2E 실패, 앱이 뜨지 않음, 시간 초과)이면 PR 을 만들지 않고 `sos:done` 으로 돌아간다. `ERROR` 는 출력대로 고친다(커밋하지 않은 변경 등). 세션이 끝날 때 훅이 남긴 기록(`HANDOFF.md` 의 열린 작업 목록, `.claude/sessions/`)은 커밋하지 않은 변경으로 세지 않으니, 검사를 통과시키려고 PR 에 넣지 않는다. 찍은 파일은 작업 트리 밖에 남고 커밋하지 않는다. 화면 AC 의 E2E 제목에는 `AC-01` 처럼 AC ID 가 있어야 시나리오로 잡힌다.

   백엔드 증거는 마지막 줄 `EFFECTS <상태> <설명>` 의 설명을 PR 표의 「백엔드 증거」 줄에 옮긴다. `N/A` 는 백엔드 파일을 바꾸지 않은 것이다. `SKIP` 은 「건너뜀: effects.sh 없음」이나 「건너뜀: AC 시나리오 없음」이라 표에 이유를 적는다. `FAIL`(HEAD 시나리오 실패, 효과 JSON 아님, 시간 초과)이면 PR 을 만들지 않고 `sos:done` 으로 돌아간다. `ERROR` 는 출력대로 고친다. 효과 기록 스크립트 약속, 설정 열쇠, 상태별 뜻은 [backend-evidence.md](../../references/backend-evidence.md) 에 있다.

   PR 뒤에 머지를 판정하는 다른 도구가 이 결과를 읽게 하려면 [verify-compound.md](../../references/verify-compound.md#pr-뒤-판정-도구와-잇기) 를 본다.

   PR 은 9단계에서 `body` 가 만든 본문으로 연다. `body` 는 효과 결과가 `PASS`·`SKIP` 이면 증거 영역에 화면 절 뒤로 「백엔드 증거」 절(표와 Mermaid 그림, 첨부 없음)을 붙이고, `FAIL`·`ERROR` 면 본문을 만들지 않는다. `body` 의 첫 줄은 본문 파일이고, 나머지 줄은 `gh` 에 그대로 넘길 `--attach` 인자다. PR 을 연 바로 뒤에 `verify` 로 올라간 증거를 대조한다. exit 0 이어야 하고, 이 대조가 올린 주소를 고정한다. PR 을 연 뒤 커밋이 바뀌면(리뷰 반영, rebase, merge) 두 `run` 으로 다시 찍고 `update` 로 본문의 증거 영역만 바꾼다. `update` 는 바꾼 뒤 `verify` 까지 돌린다.
   ```bash
   python3 "$SOS_ROOT/scripts/sos_evidence.py" body origin/main --summary-file <요약 파일>   # 첫 줄: 본문 파일, 나머지: --attach 인자
   python3 "$SOS_ROOT/scripts/sos_evidence.py" verify origin/main --pr <번호>
   python3 "$SOS_ROOT/scripts/sos_evidence.py" update origin/main --pr <번호>   # 커밋이 바뀐 뒤, run 다음에
   ```
8. **겹침 검사**: 푸시 직전에 기본 브랜치를 받아 오고, 이 브랜치가 갈라진 뒤 기본 브랜치에서도 같은 파일이 바뀌었는지 본다.
   ```bash
   git fetch origin
   bash "$SOS_ROOT/scripts/stale-branch.sh" --base origin/main   # 기준 브랜치에 맞춘다
   ```
   exit 0 이면 넘어간다. 검사할 수 없을 때도 0 이지만 stderr 에 `건너뜀:` 과 이유가 나온다. 그때는 이유(기준 브랜치가 없음, 얕은 clone 등)를 고쳐 다시 돌리고, 고칠 수 없으면 PR 표의 겹침 줄에 「건너뜀」과 이유를 적는다.

   exit 1 이면 `git rebase origin/main` 으로 다시 얹는다. 이미 푸시한 브랜치라면 강제 푸시를 하지 않으려고 rebase 대신 `git merge origin/main` 으로 합친다. 출력에 나온 겹친 파일마다 기본 브랜치 쪽 변경이 살아 있는지 diff 로 직접 확인한다. 코드가 바뀌었으니 1~7단계(주석 검사, 리뷰, 증거 포함)를 다시 돌리고, 8단계를 다시 돌려 exit 0 이 나와야 푸시한다. 이미 PR 이 있으면 증거는 `run` 뒤 `update` 로 바꾼다. 그사이 기본 브랜치가 또 움직였으면 같은 절차를 되풀이한다.

   rebase 나 merge 에서 충돌이 나면 `git rebase --abort`(merge 였으면 `git merge --abort`)로 브랜치를 원래대로 돌린다. 충돌을 고치는 일은 사용자에게 알리고 함께 정한다. 스텔스에서는 되돌린 뒤 그 작업을 실패로 보고 cycle 「스텔스」 5번(재시도 한 번, 그다음 초안)으로 간다.
9. **PR**: 푸시와 PR 생성 전에 사용자에게 한 번 묻는다. 본문 맨 위에 쉬운 말 요약 2~3줄을 두고, 아래 표를 붙인다. 이 요약과 표를 요약 파일에 써서 7단계의 `body` 에 주고, 나온 본문 파일과 `--attach` 인자로 `gh pr create --body-file <본문 파일> <나머지 줄>` 을 돌린 뒤 `verify` 를 돌린다.

   | 검사 | 명령 | 결과 |
   |---|---|---|
   | 테스트 | `pytest -q` | 42 passed |
   | 완료 조건 | `bash <done.sh 절대 경로>` | DONE 5/5, exit 0 |
   | 측정 | `measure-check.py result <MEASURE.md>` | 채택 (FAIL 3 → 0) 또는 기각과 이유 |
   | 기준요건 | `measure-check.py criteria <MEASURE.md> --run` | CRITERIA 5/5 (수동 1) |
   | 테스트 약화 | `test-diff-check.py origin/main` | OK |
   | 주석 검사 | `comment-check.py origin/main` | OK |
   | 린트 규칙 | `lint-rules-check.py origin/main` | PASS (규칙 8개) 또는 N/A |
   | 리뷰 | 독립 서브에이전트 | 지적 0건 |
   | 증거 | `sos_evidence.py run origin/main` | PASS AC 2개, 스크린샷 2, 영상 1 (verify exit 0) 또는 N/A |
   | 백엔드 증거 | `sos_effects.py run origin/main` | PASS AC 2개, 차이 7줄, 새 의존 1 (verify exit 0) 또는 SKIP 과 이유 또는 N/A |
   | 겹침 | `stale-branch.sh --base origin/main` | exit 0 |

10. **잠금 풀기**: PR 이 열리면 `bash "$SOS_ROOT/scripts/sos-lock.sh" off`. 리뷰 반영으로 다시 고칠 때는 `sos:build` 가 다시 잠근다.
11. **학습 남기기**(선택): [verify-compound.md Phase 4](../../references/verify-compound.md#phase-4-compound-학습-환류) 대로 `docs/solutions/` 에 배운 것을 남긴다. 같은 학습이 이미 있으면 새 파일 대신 그 파일의 `seen` 을 올리고, 두 번째로 나온 기계로 찾을 수 있는 실수는 린트 규칙 후보로 알린다(같은 절 Step 10·12). 규칙은 이 PR 에서 만들지 않는다.

머지는 하지 않는다. 머지는 사용자가 한다.

## 끝나는 조건

PR 이 열렸고, 본문에 검사 결과 표와 「가설·검증」 표가 있고, `measure-check.py result` 와 `criteria --run` 이 exit 0 이고, 「가설·검증」 아래에 기준요건 표가 있고, 약화 검사와 주석 검사가 OK 이고, 린트 규칙 검사가 PASS 나 N/A 이고, 푸시한 커밋에서 겹침 검사가 exit 0 이다(건너뛰었으면 표에 「건너뜀」과 이유가 있다). 증거는 푸시한 커밋의 결과가 `PASS` 이고 `verify` 가 exit 0 이거나, `N/A` 다. `SKIP` 이면 표의 증거 줄에 이유가 있다. 백엔드 증거는 푸시한 커밋의 효과 결과가 `PASS` 나 `SKIP`(표에 이유)이고 `verify` 가 exit 0 이거나, `N/A` 다.
