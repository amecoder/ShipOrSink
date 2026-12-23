# CLAUDE.md

공통 작업 규칙은 [AGENTS.md](AGENTS.md) 에 있다. 이 파일은 ShipOrSink 저장소를 고칠 때 지킬 관리 규칙이다.

## 프로젝트 개요

ShipOrSink 는 Claude Code 플러그인 `sos` 의 저장소다. 기획부터 PR 까지 단계별 스킬(`plugins/sos/skills/`)과, 사용자 프로젝트에 깔아 주는 품질 표준(`plugins/sos/standards/`)을 담는다. 공개 저장소다.

## 구조

```
plugins/sos/
├── skills/        # 단계 스킬 9개 (setup·spec·tc·build·done·regress·ship·ci·cycle) + grill · doctor · help · eval · update · mods · claude-promote(슬래시 전용)
├── hooks/ scripts/  # 테스트 잠금 훅 · ledger · test-diff-check · comment-check · lint-rules-check · 학습 세기(sos_learning) · 검사 결과 기록 · 업데이트 확인(SessionStart) · claude-promote(승격 현황) · sos-doctor(도구 점검)
├── references/    # 스킬이 읽는 참고 문서
└── standards/     # 사용자 프로젝트에 깔리는 표준 — apply.sh · bootstrap.sh · 언어 10개 · common/
    └── common/    # rules 60개(상시 9) · skills 5개 · hooks · lint-rules(ast-grep) · ci/security/github 템플릿 · quality-thresholds.yaml
plugins/sos-board/ plugins/sos-marks/   # 화면 mod 두 개 (작업 현황 패널 · 글자 색칠). /sos:mods 로 설치한다. hooks/text.ts 는 두 폴더에 같은 내용으로 둔다(tests/test-mods.sh)
tests/             # bats(표준 검사) + test-*.sh(스킬·훅 검사) — 플러그인 밖이라 설치본에 안 들어간다
.github/           # 이 저장소의 CI · PR 검사 · 보안 리뷰 · Renovate(꺼짐) · 협업 장치
```

## 개발 규칙

- **고친 뒤 검사**: `bash scripts/install-dev-tools.sh` 로 도구를 깔고, 고치는 동안에는 `python3 scripts/test_changed.py` 로 바뀐 파일과 관련된 테스트만 돌린다(`--list` 는 고른 것만 보여 준다). 전체 검사(`bats --jobs 8 tests/*.bats` 와 `tests/test-*.sh` 전부, 약 6분)는 PR 머지 직전에 한 번만 돌린다 — CI 를 꺼 둔 동안 마지막 안전망이다(2026-12-08 사용자 결정). Gradle·uv 를 쓰는 bats(`enforcement-archunit`·`enforcement-coverage*`)는 `~/.gradle`·`~/.local/share/uv` 에 써야 해서 샌드박스 밖에서 돌린다
- **리뷰는 한 번**: PR 마다 독립 리뷰(codex, 실패하면 agy)는 한 번 받는다. [필수] 가 있을 때만 고친 부분의 diff 로 다시 받고, [제안]·[Nit] 을 반영한 것은 다시 리뷰받지 않는다(2026-12-08 사용자 결정)
- **테스트의 두 루트**: `tests/helpers.bash` 의 `REPO_ROOT` 는 `plugins/sos/standards`(템플릿), `PROJECT_ROOT` 는 저장소 루트(운영 파일)다. 새 테스트는 대상에 맞는 쪽을 쓴다
- **이 저장소에는 sos 설정을 깔지 않는다**: `.claude/`·`.githooks/` 를 루트에 두지 않는다. `.github/` 의 협업 파일은 이 저장소용이라 템플릿(`plugins/sos/standards/common/github-templates/`)과 같게 유지한다 — `tests/templates.bats` 의 dogfooding 테스트가 차이를 잡는다
- **프로그램이 읽는 이름은 유지**: `.dev-standards.manifest`, `dev-standards:issue-gate` 는 이미 표준을 적용한 프로젝트와의 호환을 위해 바꾸지 않는다
- **규칙 파일 프론트매터**: 상시 로드가 필요한 것만 `paths:` 를 생략한다(현재 9개, 350줄 예산 — `tests/templates.bats`). 새 규칙은 디렉터리·확장자 패턴을 단다. `**/*` 는 쓰지 않는다
- **스킬 프론트매터는 Agent Skills 규격**: 유효한 YAML, `name` 은 폴더 이름과 같은 소문자·숫자·하이픈 64자 이하, `description` 1~1024자. AGENTS 템플릿과 이 저장소 `AGENTS.md` 는 각각 32 KiB 이하(Codex `project_doc_max_bytes` 기본값) — `tests/templates.bats`
- **도구 버전 핀**: `*_VERSION` 변수 한 곳에 두고 바로 윗줄에 `# renovate: datasource=<id> depName=<name>` 주석을 단다. 스크립트 본문에 버전을 직접 쓰지 않는다(`tests/pins.bats`). sha256 은 Renovate 가 못 바꾸므로 버전이 오르면 사람이 해시를 확인해 넣는다
- **버전은 최신 정식판**: alpha·beta·RC 는 쓰지 않고, 배포 7일이 지난 버전만 쓴다. JDK 는 최신 LTS. 예외: detekt 는 `2.0.0-alpha.6` — 정식 1.23.8 은 JDK 25 의 Gradle 에서 실패한다. 정식 2.0.0 이 나오면 옮긴다
- **워크플로 `uses:` 는 40자 SHA 핀만**: 갱신은 `gh api repos/<o>/<r>/git/ref/tags/<tag>` 로 커밋을 확인해 바꾼다
- **CI bats 잡은 `ubuntu-24.04` 고정**: `ubuntu-latest`(26.04)에서는 SwiftLint 리눅스 바이너리가 `libxml2.so.2` 를 못 찾는다
- **품질 기준**: 커버리지 ≥80%, 복잡도 ≤15, 함수 ≤50줄, 파일 ≤800줄 — 정본 `plugins/sos/standards/common/quality-thresholds.yaml`. 언어 템플릿 설정을 바꾸면 `tests/enforcement*.bats`(한도는 통과, 한도+1 은 실패를 실제 도구로 확인)가 통과해야 한다
- **새 언어 추가**: `plugins/sos/standards/<lang>/bootstrap.sh` + `templates/` + `README.md`, 그리고 `apply.sh` 의 언어 목록
- **표준을 바꾸면 플러그인 버전을 올린다**: 버전이 그대로면 사용자 설치본이 갱신되지 않는다(`plugins/sos/.claude-plugin/plugin.json`) — 절차는 아래 「릴리스」
- **공개 저장소**: 로컬 경로, 개인 정보, 비공개 저장소 이름을 넣지 않는다

## 릴리스

`plugins/sos/` 아래(스킬·훅·표준)가 바뀐 머지가 쌓이면 릴리스한다. 문서·테스트·CI 만 바뀐 머지는 다음 릴리스에 묶는다.

1. **매 머지**: 머지 직후 main 에서 `CHANGELOG.md` 의 `## 다음 릴리스` 맨 위에 PR 한 줄을 더하고 `HANDOFF.md` 를 갱신한다
2. **버전 정하기**: `X.Y.Z` 정식판만 쓴다. 고치기만 했으면 Z, 표준·스킬을 더하거나 동작을 바꿨으면 Y 를 올린다. 사용자 프로젝트가 고쳐야 하는 변경(프로그램이 읽는 이름 바꾸기 등)은 1.0 전에는 Y, 1.0 부터는 X 를 올리고 CHANGELOG 에 옮기는 법을 쓴다
3. **릴리스 PR**: `plugin.json` 의 `version` 을 올리고, `## 다음 릴리스` 를 `## X.Y.Z (YYYY-MM-DD)` 로 바꾼 뒤 위에 빈 `## 다음 릴리스` 를 둔다. `tests/release.bats` 가 두 값이 맞는지 본다
4. **태그**: 릴리스 PR 을 머지한 뒤 그 커밋에 `vX.Y.Z` 태그와 GitHub 릴리스를 만든다 — 본문은 CHANGELOG 의 그 버전 절이다. 밖으로 나가는 일이라 사람이 승인한 뒤에 한다

## 주요 커맨드

```bash
python3 scripts/test_changed.py                 # 바뀐 파일과 관련된 테스트만 (고치는 동안)
bats --jobs 8 tests/*.bats                      # 표준 검사 전체 (머지 직전)
for t in tests/test-*.sh; do bash "$t"; done    # 스킬·훅 검사
bash scripts/install-dev-tools.sh --check       # 검증 도구 현황
bash scripts/local-ci.sh . "$TMPDIR/ci-logs"    # ci.yml 잡을 로컬에서
bash plugins/sos/standards/apply.sh --dry-run --level slim --target /tmp/x   # 적용 미리보기
bash .github/scripts/apply-github-settings.sh --dry-run   # 라벨·ruleset 을 GitHub 에 반영 (dry-run 먼저)
```
