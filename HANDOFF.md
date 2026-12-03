# HANDOFF.md

<!-- open-tasks:start -->
## 직전 세션 열린 작업 — 세션이 끝날 때 자동 저장 (세션별 · 새로 저장한 목록이 위)

<!-- open-tasks:session id=7d50c381-4b48-448b-a2b6-132e4bcf748d saved=2026-12-03T07:03:36+09:00 -->
### 세션 7d50c381 · 2026-12-03 05:45 에 쓴 목록 · 2026-12-03 07:03 저장 (/clear)

열린 작업 (이 세션)
  1. 새로 찾은 작은 결함 둘을 0.4.1 에 넣을지. 추천: 0.4.2 로 미루고 0.4.1 은 지금대로 (결정 대기)
  2. `/clear` 이어하기 누락 고치기(출력 스타일 규칙 한 줄, 훅 안내문 한 줄, 훅 테스트 추가)를 어디서 할지. 추천: 클로드 코드 세팅 세션 (결정 대기)
  3. Trivy 템플릿 강화 제안 두 가지(Trivy 버전 고정, SARIF 주석 바로잡기)를 반영할지 (결정 대기)
  4. 릴리스 PR 0.4.1 — 위 1번이 정해지면 시작. 태그와 GitHub 릴리스는 따로 승인 (결정 대기)
  5. 시험 폴더 로그아웃. 릴리스까지 끝나면 정리해도 돼 (자기야)
  6. 되짚기 장치 읽기 목록과 승인 판정을 개인 설정 훅에도 맞추기. PR #19 의 판정과 테스트, `readlink` 를 잘못 막은 일, 선택지 이름으로 고른 답을 승인으로 안 받는 일도 함께. 클로드 코드 세팅 세션에서 해 (자기야)
  7. 개인 설정 저장소 `sos-promote.toml` 에서 지운 `pr-review` 항목 정리. 클로드 코드 세팅 세션에서 해 (자기야)
  8. GitHub Actions 다시 켜기 (보류)

<!-- open-tasks:end -->

## ▶ 지금 할 일 (2026-11-27 작성)

sos 를 원래 저장소(비공개 dev-standards) 없이 혼자 운영할 수 있게 보강한다. 원래 저장소는 프리징된다.
조사·계획 정본: `docs/reports/2026-11-27_sos-단독-운영-보강-조사.md` — 먼저 읽는다.

**단독 운영 보강 PR 4개 모두 머지 (2026-11-28).** `v0.2.0` 태그·GitHub 릴리스 생성(2026-11-28, `a60e5b0`). 이어서 PR #5(squash `041bc81`)로 템플릿 주석의 옛 저장소 이름을 정리하고 `v0.2.1` 릴리스. PR #7(squash `aa18268`, 2026-11-29)로 실제 적용에서 찾은 템플릿 결함 넷을 고치고 `v0.2.2` 릴리스. PR #8·#9(문서)와 PR #10(squash `073c388`, 2026-11-30, 업데이트 알림 훅·`/sos:update`)을 묶어 `v0.3.0` 릴리스 — 설계 `docs/specs/2026-11-30_업데이트-알림-설계.md`.

**PR #11 머지 (squash `b1b5f62`, 2026-12-01)** — `/sos:claude-promote` 승격 현황 스킬(슬래시 전용). 개인 설정 저장소의 원격 `main` 에 있는 `sos-promote.toml` 기능 목록을 읽어, 어느 기능이 sos 로 옮겨졌고 옮긴 뒤 또 바뀌었는지 보여 준다. 버전은 그대로이고 0.4.0 에 묶는다. 그전에는 이 저장소에서 `SOS_PROMOTE_REPO=<owner>/<repo> python3 plugins/sos/scripts/claude-promote.py status` 로 돌린다.

**PR #13 머지 (squash `efc0ce4`, 2026-12-01)** — 0.4.0 PR A: 출력 스타일 `sos:beginner-friendly`, 묶음 모양 검사(플러그인 설정 `decision_shape`, 기본 꺼짐), `/sos:update` 최신이면 건너뛰기. 계획 정본은 `docs/plans/2026-12-01_sos-0.4.0-계획.md`(승인됨) — 다음은 PR B(되짚기 장치), PR C(릴리스 0.4.0). 이 머신에서는 개인 설정에 같은 훅이 있으니 sos 스위치를 켜지 않는다.

**PR #14 머지 (squash `458826e`, 2026-12-01)** — 0.4.0 PR B: 되짚기 장치(플러그인 설정 `restate_gate`, 기본 꺼짐)와 승인하는 말 바꾸기(`approval_words`), 표시 문장 "진행할까". 원본 테스트 253건 가운데 개인 전용 26건을 빼고 옮겼고, 결과는 계획서 「진행 기록」에 있다. 다음은 PR C(릴리스 0.4.0) — 태그와 GitHub 릴리스는 따로 승인받는다.

**PR #15 머지 (squash `50923a5`, 2026-12-01)** — 0.4.0 PR C: `plugin.json` 0.4.0, CHANGELOG `## 0.4.0` 절, README 「선택 기능 켜기」. 태그 `v0.4.0`(`50923a5`)과 GitHub 릴리스를 같은 날 승인받아 만들었다. 이 머신은 0.4.0 으로 올렸고, 설치·출력 스타일·꺼진 훅은 `claude -p` 디버그 기록으로 확인했다(계획서 「진행 기록」). H5 의 `restate_gate` 는 2026-12-02 개인 설정이 없는 시험 폴더에서 확인했다(켜면 막고 끄면 통과 · 계획서 「진행 기록」). `decision_shape` 는 아직 못 봤고, 한 줄 글에 승인하는 말이 섞이면 승인으로 판정되는 결함을 찾았다(`docs/worklog/2026-12-02_작업-기록.md`).

**sos 전체 기능 시험 (2026-12-02)** — 개인 설정이 없는 시험 폴더에서 21개 기능을 실제 세션으로 돌려 17개 통과, 결함 9건과 작은 결함 2건을 찾았다(`docs/reports/2026-12-02_sos-전체-시험-결함.md`). 수정 계획(0.4.1, PR 다섯 개)은 `docs/plans/2026-12-02_sos-결함-수정-계획.md` 이고 같은 날 승인됐다(정할 것 세 가지는 추천대로). 오늘 문서는 **PR #16(squash `59dfc59`, 2026-12-02)** 으로 따로 머지했다(코드 PR 과 섞지 않음). PR 1 은 **PR #17(squash `d3e8022`, 2026-12-02)** 로 머지했다(B3·B4·B5, bats 427/427). PR 2 는 **PR #18(squash `6cf6fd8`, 2026-12-02)** 로 머지했다(B6·B7·B9). PR 3 은 **PR #19(squash `708cff3`, 2026-12-02)** 로 머지했다(B1·B2, 되짚기 테스트 302/302, bats 430/430). 명령 앞 변수 대입은 계획보다 좁혀 안전한 이름만 허용했다(같은 날 사용자 승인 · 계획서 「진행 기록」). 개인 설정 훅에도 같은 판정과 테스트를 맞춰야 한다(클로드 코드 세팅 세션). PR 4 는 **PR #20(squash `3fa5936`, 2026-12-02)** 로 머지했다(B8, bats 432/432). `security-engineer` 검토를 두 번 받아 찾은 우회 14건을 테스트로 고정했고, 그래서 주석·YAML 데이터 본문만 빼도록 계획보다 좁혔다(계획서 「진행 기록」). PR 5 는 **PR #21(squash `1b2b08b`, 2026-12-03)** 로 머지했다(N1·N2). 코드 PR 다섯 개가 모두 끝났다. 재측정은 **PR #22(squash `4eafaf7`, 2026-12-03)** 로 기록했다 — 재현 11건 모두 기대 동작, 사람 손 6회 → 1회(목표 0회 미달, 남은 1회는 영어 답에 표시 문장이 빠진 승인 재요청). 새로 본 작은 결함 셋은 계획서 「재측정」에 있다 — 2026-12-03 사용자 결정으로 0.4.2 로 미룬다. 같은 날 Trivy 강화 제안(작업 기록 2026-12-02 1절)을 **PR #23(squash `1c22036`, 2026-12-03)** 으로 0.4.1 에 넣었다 — `ci-docker.yml` 에 `TRIVY_VERSION`(v0.76.2, Renovate 주석)을 두고, SARIF 는 업로드 단계를 더하지 않고 주석만 실제 동작대로 고쳤다(사용자 결정). `/clear` 이어하기 누락은 클로드 코드 세팅 세션에서 고친다(사용자 결정). 릴리스 PR 은 **PR #24(squash `8211929`, 2026-12-03)** 로 머지했다(`plugin.json` 0.4.1). 태그 `v0.4.1`(`8211929`)과 GitHub 릴리스(본문은 CHANGELOG 의 `## 0.4.1` 절)를 같은 날 승인받아 만들었고, 이 머신의 sos 도 0.4.1 로 올렸다. 0.4.2 는 계획 `docs/plans/2026-12-03_sos-0.4.2-계획.md`(2026-12-03 승인)로 진행 중이다. C1·C2(잠금 훅 상대 경로)는 **PR #25(squash `02ab54f`, 2026-12-03)** 로 머지했다 — 독립 리뷰 두 번, 우회 36건을 검사로 고정. C3·C4(되짚기 장치 읽기 명령, 영어 표식)는 **PR #26(squash `2135aad`, 2026-12-03)** 으로 머지했다 — 독립 리뷰 [필수] 0건. 릴리스 PR 은 **PR #27(squash `10a3843`, 2026-12-03)** 로 머지했다(`plugin.json` 0.4.2). 태그 전에 실제 세션에서 다섯 가지를 확인해 **PR #28(squash `54b60cc`)** 로 계획서에 남겼고, 태그 `v0.4.2`(`10a3843`)와 GitHub 릴리스를 같은 날 승인받아 만들었다. 이 머신의 sos 도 0.4.2 로 올렸다. 남은 한계(`bash -c`, `tar`·`unzip`·`patch`, 저장소 밖 셸 폴더)는 계획서 「남은 한계」에 있다. 같은 날 사용자 결정으로 이 한계를 0.4.3 에서 고친다 — 계획 `docs/plans/2026-12-03_sos-0.4.3-계획.md`(승인됨, D3·D1·D2 순서). D3(린트)은 **PR #29(squash `17f1153`, 2026-12-03)** 로 머지했다. 다음은 D1(잠금 훅 검사 틈) — 계획서 「D1 구현 메모」대로 새 세션에서 시작한다. 그 뒤 D2, 릴리스 0.4.3. 전체 bats 를 `--jobs 8` 로 돌리면 메모리 부족으로 멈춘 적이 있어 `--jobs 4` 로 돌린다. 재측정에 쓸 시험 폴더(빈 설정 + sos, 로그인됨)와 tmux 조종 스크립트는 이 세션 scratchpad 의 `h5/` 에 있다 — 재부팅되면 사라지니 다시 만든다(작업 기록 2절).

**PR #12 머지 (squash `5e0efde`, 2026-12-01)** — 설정 이식 전수조사 보고서 `docs/reports/2026-12-01_sos-설정-이식-전수조사.md`(개인 이름은 일반 말로 바꿈)와 `.gitignore` 의 홈 설정 파일 12개.

### GitHub Actions 멈춤 (2026-12-01 사용자 결정)
- 워크플로 6개(`ci`·`pr-checks`·`security-review`·`ai-ready-guard`·`renovate`·`template-freshness`)를 `gh workflow disable` 로 멈췄다. 파일은 그대로다. 다시 켤 시점은 정하지 않았다
- 멈춘 동안 PR 은 로컬에서 `bats --jobs 8 tests/*.bats`, `tests/test-*.sh`, `npx markdownlint-cli2@<ci.yml 의 버전> "**/*.md"` 로 확인하고 머지한다. Gradle 테스트는 샌드박스 밖에서 돌린다(`~/.gradle` 잠금 파일)
- 다시 켤 때: `for w in ci pr-checks security-review ai-ready-guard renovate template-freshness; do gh workflow enable "$w.yml" --repo amecoder/ShipOrSink; done`
- 주의: 열린 작업 자동 저장 훅이 이 파일 맨 위에 쓰는 제목 단계가 markdownlint MD001 에 걸린다(#12 에서 손으로 고침). 훅이 다시 쓰면 또 걸리니, 개인 설정의 그 훅 제목 단계를 고쳐야 한다

### 최종 그림 (2026-12-01 사용자 결정)
- 글로벌 Claude Code 설정의 좋은 기능을 하나씩 sos 에 옮겨, **sos 플러그인 하나만 설치하면** 그 기능을 쓸 수 있게 한다. 프로젝트마다 복사하는 설치는 없다
- 옮긴 현황은 `/sos:claude-promote` 가 장부다. 실험은 개인 설정에서 하고, 써 본 것만 옮긴다("섞기")

### 다음 작업 — 출력 스타일·되짚기 장치 제공 (0.4.0 · 2026-11-30 결정, 12-01 켜는 방식 변경)
- **켜는 방식이 바뀌었다(2026-12-01)**: 프로젝트 `.claude/` 에 깔지 않고 **플러그인에 담고, 스위치는 사용자 설정에 둔다.** 출력 스타일은 `/output-style` 에서 고르고, 훅은 사용자 `settings.json` 의 `env` 같은 스위치가 켜져 있을 때만 동작한다. 플러그인 설정 항목으로 스위치를 받을 수 있는지는 설계 때 공식 문서로 확인한다. 이 기준으로 계획을 다시 써서 컨펌받는다
- ~~플러그인에 늘 켜 두지 않고 sos 표준의 선택 구성요소로 넣는다. `sos:setup`·`apply.sh` 로 프로젝트 `.claude/` 에 깔고 뺀다~~ (2026-12-01 위 방식으로 바뀜)
- 묶음: 출력 스타일 + 되짚기 장치 + 정할 것 묶음 모양 검사, 각각 따로 켜고 끈다. 번역투 검사·`/clear` 뒤 이어 하기·열린 작업 자동 저장은 넣지 않는다
- 한국어 전용. 기본 호칭 "사용자", 승인 말은 지금 목록을 기본값으로 하고 프로젝트 설정에서 바꾼다
- 공개 저장소라 개인 호칭·개인 문서 경로·날짜별 개인 결정 기록을 걷어 낸다
- 플러그인도 출력 스타일을 담을 수 있다(`output-styles/<이름>.md`, `/output-style` 에 `sos:<이름>` 으로 보임 — 공식 문서 확인)
- 함께 고칠 것: 확인만 묻는 답("승인으로 봐도 돼?")에 표시 문장이 없어 다음 "응"이 승인으로 안 잡힌 일(2026-11-30). 그런 답에도 표시 문장을 넣게 안내하거나 장치가 받아 주게 한다 다음 릴리스 절차는 `CLAUDE.md` 「릴리스」.

### 사용자 결정 (2026-11-27)
- PR 네 개로 나눠 순서대로 진행: 1 설치 안내·설명서 → 2 테스트·CI·협업 장치 → 3 CLAUDE.md·AGENTS.md → 4 유지보수
- `.dev-standards.manifest`·`dev-standards:issue-gate` 같은 프로그램용 이름은 유지, 주석·라벨 이름표만 sos 로
- 협업 장치(이슈 폼·라벨·ruleset·CODEOWNERS·PR 템플릿·PR 정책·보안 리뷰 게이트·ai-ready 가드)는 PR 2 에 같이 넣는다
- `.clinerules-*` 는 옮기지 않는다
- Renovate 설정(`renovate.json`·`renovate.yml`)은 PR 4 가 아니라 PR 2 에서 같이 넣는다(2026-11-27 사용자 결정) — PR 2 판정 기준 "실패 61 이하"는 그대로, `template-freshness.yml` 도 PR 2 로 당겼다(같은 날 결정) — PR 4 에는 릴리스 절차·CHANGELOG 규칙만 남는다
- 원래 저장소의 이력 문서는 옮기지 않는다 — 이 저장소는 공개라 비공개 내용을 넣지 않는다
- sos 설정은 글로벌 `~/.claude` 와 따로 `plugins/sos/standards/common/` 한 곳에만 둔다. ShipOrSink 저장소 자신에게는 `.claude/`·`.githooks/` 를 깔지 않는다 — dogfooding 테스트에서 그 비교를 지웠다. `.github/` 협업 파일은 이 저장소용이라 넣고, 템플릿과의 비교도 남긴다

### 진행 상태
| PR | 브랜치 | 상태 |
|---|---|---|
| 1 | `feat/standalone-1-install-docs` | ✅ PR #1 머지 (squash 2502d42, 2026-11-27) — 안내 92→0줄, `standards/README.md` 설명서, 이름표·복사 흔적 정리, 테스트 4/4 |
| 2 | `feat/standalone-2-tests-ci` | ✅ PR #2 머지 (squash dbd909c, 2026-11-27) — 테스트·CI·협업 장치·Renovate·최신성 검사 이식. 첫 Actions 실행에서 bats 9건 실패 → 러너 24.04 고정·Go·TS·Python 테스트 결함 수정 후 16개 체크 전부 통과. Fable 5.2 전수 리뷰 [필수] 2건 반영 |
| 3 | `feat/standalone-3-agent-docs` | ✅ PR #3 머지 (squash 2fc599e, 2026-11-27) — CI 17개 통과, 루트 CLAUDE.md(관리 규칙)·AGENTS.md(공통 규칙), 출처 주석 4 → 0, AGENTS 한도 테스트 skip 제거 후 통과, 문서 수치 검사가 루트 문서까지 보게(QUOTE_COUNT 14/16/13/10) |
| 4 | `feat/standalone-4-maintenance` | ✅ PR #4 머지 (squash a60e5b0, 2026-11-28) — 버전 0.2.0, CHANGELOG 버전 절, CLAUDE.md 「릴리스」, `tests/release.bats` 4/4. CI 17개 통과 |

### 원본 파일 가져오기
원래 저장소의 로컬 clone 에서 커밋 `3d0eb76` 기준으로 가져온다 — `git -C <원래 저장소 clone> show 3d0eb76:<파일>`. clone 위치는 이 머신의 작업 폴더에서 찾는다(공개 저장소라 경로를 적지 않는다)

### 원래 저장소에서 이어 받을 메모
원래 저장소 `HANDOFF.md` 의 「작업 대기열」(T1·T2 등, 모두 ✅)에 각 작업의 「남은 일」과 「함정」이 있다 — 예: 커버리지 게이트가 Rust·Java·Kotlin·Swift 엔 전체 80% 검사가 없음, 전체 bats 는 `--jobs 8` 로 약 6분, 이 머신에 Gradle·cargo-llvm-cov 없음. PR 2 를 시작하기 전에 읽는다

### PR 1 에서 정한 것 (다음 PR 이 알아야 할 것)
- 안내문의 표준 폴더 경로는 `$SOS_STANDARDS` 변수로 쓴다. 값 구하는 법은 `plugins/sos/standards/README.md` 「설치」 한 곳에만 둔다
- 일부러 남긴 `dev-standards`: `.dev-standards.manifest`, `dev-standards:issue-gate`, Grafana 대시보드 `tags` 값, setup 스킬의 트리거 문구 "dev-standards 적용"
- 원래 있던 문제 발견: `apply.sh --help` 가 색 코드(`\033[…`)를 81곳에서 글자 그대로 찍는다(unquoted heredoc 을 `cat` 으로 출력). PR 2 에서 테스트와 함께 고친다(2026-11-27 사용자 결정)
- 플러그인 버전은 PR 4 에서 0.2.0 으로 올렸다(2026-11-27 사용자 결정)

### 나중에 할 것 (PR 2 첫 CI 에서 나옴)
- CI bats 잡은 `ubuntu-24.04` 고정. 2026-11-28 draft PR #6 으로 26.04 에서 시험했다(닫음·브랜치 삭제). 실패 5개, 원인 2가지:
  - SwiftLint 검사 4개 — 리눅스 바이너리가 `libxml2.so.2` 를 못 찾는다(exit 127). 26.04 로 옮기려면 SwiftLint 설치 방식을 먼저 바꾼다
  - actionlint 검사 1개 — 핀 버전 1.7.12 가 `ubuntu-26.04` 라벨을 모른다. 26.04 를 아는 actionlint 버전으로 올려야 한다
  - 예전에 본 pytest `PYTHONPATH` 실패는 이번에 재현되지 않았다
- 사용자 CI 템플릿 6개를 2026-11-29 시험 저장소 `amecoder/sos-ci-trial`(공개·보관됨)에서 26.04 와 24.04 로 같이 돌렸다. 잡 25개 모두 두 러너 결과가 같다 — 26.04 만의 문제는 없다(이미지 ubuntu-26.04 20261122.9.1). 커버리지 게이트(uvx·pipx)도 26.04 에서 통과
- 같은 시험에서 두 러너 모두 실패한 것 (템플릿 결함, 26.04 와 무관) — 아래 셋은 PR #7(`aa18268`, 0.2.2)로 고쳤다. Docker 빌드·Trivy 단계를 실제 Actions 에서 돌려 보는 일은 아직 안 했다:
  - ci-typescript Prettier 검사 — 표준이 깔아 주는 `vitest.config.ts`·`.dependency-cruiser.cjs` 와 복사한 워크플로 파일이 `prettier --check` 를 통과하지 못한다
  - typescript-react `eslint.config.mjs` 가 `eslint-config-next` 를 쓰는데 bootstrap 이 `next` 를 깔지 않는다(Next 가 아닌 React 는 린트 실패) · `.prettierrc` 의 Tailwind 플러그인은 비 Tailwind 프로젝트에서 지워야 한다
  - ci-docker — `hadolint-action` 기본 실패 기준이 info 라 `USER nobody`(DL3066 info) 하나로 실패하고 빌드·Trivy 가 건너뛰어졌다. 그래서 저장 태그(해시 7자리, 109번 줄)와 Trivy 태그(전체 해시, 146번 줄) 불일치는 실행으로 확인하지 못했다(파일로는 확인)
  - 시험 쪽 원인이라 템플릿 결함 아님: ci-kotlin OWASP 는 NVD API 키 없음, ci-python pip-audit 는 시험 프로젝트가 고른 pytest 8.4.2 의 취약점

### 결정 대기
- ruleset(main-protection-solo)은 보류(2026-11-28 사용자 결정) — 걸면 머지 뒤 main 직접 문서 커밋이 막힌다. 라벨 11개만 반영했다
- 2026-12-01 다시 보류로 정했다 — Actions 를 멈춘 동안 걸면 필수 검사(`pr-policy`·`security-review`)가 돌지 않아 모든 PR 머지가 막힌다. Actions 를 다시 켤 때 main 직접 문서 커밋 방식과 함께 정한다

### 정한 것 (2026-11-28)
- bats 잡의 26.04 이전은 미룬다 — GitHub 가 `ubuntu-24.04` 러너 종료를 공지하면 옮긴다. 할 일은 「나중에 할 것」의 SwiftLint 설치 방식·actionlint 버전 두 가지
  - 2026-12-01 다시 미루기로 정했다 — Actions 가 멈춰 있어 고친 결과를 실제 26.04 러너에서 확인할 수 없다
- architecture 그림은 다시 그리지 않는다 — 원래 그림은 autopilot 이 있던 옛 구조다. 구조 설명은 README·CLAUDE.md 로 충분하다
  - 2026-11-29 사용자 결정으로 바뀜: 옛 그림은 살리지 않고, 지금 구조로 새 그림 2장(`docs/assets/sos-flow`·`test-lock`)을 그려 `docs/architecture.md`·`docs/philosophy.md` 에 넣었다(PR #8 `252d275`). 공개 문서라 Obsidian 에는 복사하지 않는다

- PR #8 사실 대조에서 찾은 플러그인 설명의 어긋남 두 곳(`cycle` quick 행, `test-diff-check.py` 장부 위치 주석)은 PR #9(`f00c6fe`)에서 실제 동작에 맞췄다. 장부를 HEAD 에서 읽게 코드를 바꾸는 안은 `sos:ship` 흐름이 바뀌어 하지 않았다(2026-11-30 사용자 결정)

### 로컬 환경 메모
- 이 머신의 Dart·Ruby 검사 10개 실패는 asdf 기본 버전이 없어서였다. `~/.tool-versions` 에 `dart 3.13.7`·`ruby 3.3.13` 을 더해 16/16 통과(2026-11-28)
- Claude Code 샌드박스 안에서 전체 bats 를 돌리면 55개가 `Read-only file system` 으로 실패한다(`~/.local/share/uv`·`~/.gradle`·`~/.pub-cache` 쓰기가 막힘). 샌드박스 밖에서 돌리면 427/427 통과(2026-11-29). TS 검사 24개는 `TS_TOOLS_DIR` 을 준비해야 돈다

### 주의
- 커밋·push·PR 은 사용자가 요청할 때만
- 원래 저장소 세션의 가드는 다른 저장소 push 를 막는다 — 이 저장소 작업은 이 폴더에서 연 세션에서 한다
