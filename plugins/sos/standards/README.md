# sos 표준 — 사용 설명서

이 폴더는 sos 플러그인이 프로젝트에 깔아 주는 품질 표준이다. 언어별 린터·포매터·테스트 설정, Claude Code 규칙과 훅, 보안·CI·GitHub 협업 템플릿, 가이드 문서가 들어 있다.
적용은 `apply.sh` 가 하고, Claude Code 안에서는 `/sos:setup` 이 같은 스크립트를 대화로 불러 준다.

## 설치

sos 플러그인을 설치하면 이 폴더도 함께 받아진다.

```bash
claude plugin marketplace add amecoder/ShipOrSink
claude plugin install sos@shiporsink
```

Claude Code 에서 `/sos:setup` 을 부르면 된다. 무엇을 깔지 하나씩 설명하고 미리보기를 보여 준 뒤, 승인한 것만 쓴다.

셸에서 직접 `apply.sh` 를 돌리려면 이 폴더 경로를 `SOS_STANDARDS` 에 넣는다. 이 설명서와 언어별 README 의 명령은 모두 이 변수를 쓴다.

```bash
# 플러그인 설치본을 쓸 때 (경로에 버전 번호가 들어가서 가장 높은 버전을 고른다)
# CLAUDE_CONFIG_DIR 로 설정 폴더를 바꿨으면 그 폴더를 쓴다
SOS_STANDARDS="$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/shiporsink/sos/*/standards | sort -V | tail -1)"

# 또는 저장소를 직접 받아 쓸 때
git clone https://github.com/amecoder/ShipOrSink ~/.shiporsink
SOS_STANDARDS=~/.shiporsink/plugins/sos/standards
```

필요한 것: `git`, `bash`, `python3`, `jq`(Claude Code 훅이 쓴다). 언어 설정을 검사하려면 그 언어의 도구(ruff, eslint 등)도 있어야 한다.

## 적용 수준 4단계

팀 규모에 맞는 레벨을 고른다. 위 레벨은 아래 레벨을 모두 포함하기 때문에, 혼자 쓰는 저장소라면 slim 으로 시작했다가 팀이 커질 때 `--upgrade` 로 올리면 된다.

| 레벨 | 팀 규모 | 더해지는 것 |
|---|---|---|
| slim | 1~3명 | 언어 린터·포매터, pre-commit, Claude 규칙(PRD·SPEC·TDD·보안·언어), 자동 포맷·위험 명령 차단 훅, 팀 공유 권한 설정, `.gitignore` |
| standard | 4~10명 | PRD·Feature Spec·AI 작업 명세 템플릿, AGENTS·CLAUDE·HANDOFF 템플릿, 코드 리뷰 체크리스트, Git 컨벤션, 보안 자동화, 이슈 폼·라벨·브랜치 ruleset 같은 GitHub 협업 파일 |
| full | 11~30명 | Design Doc, DDD·계층 체크리스트, API·이벤트 계약, SLO·배포 전략·인시던트 관리, CODEOWNERS, 런북 |
| enterprise | 30명 이상 | MSA·이벤트 드리븐·분산 트랜잭션, Contract·Load Testing, Chaos Engineering, 위협 모델링, 온보딩 프로그램 |

정확한 목록은 `bash "$SOS_STANDARDS/apply.sh" --help` 가 보여 준다.

```bash
cd /path/to/my-project
bash "$SOS_STANDARDS/apply.sh" --dry-run --level slim   # 쓰일 파일만 보여 주고 아무것도 쓰지 않는다
bash "$SOS_STANDARDS/apply.sh" --level slim             # 실제 적용 (덮어쓰기 전에 묻는다)
bash "$SOS_STANDARDS/apply.sh" --level standard --upgrade   # slim 에서 standard 의 추가분만
```

## 필요한 것만 골라 적용

`--only` 로 컴포넌트 하나를, `--pick` 으로 그 안의 항목 몇 개를 고른다. 고를 수 있는 컴포넌트 이름은 `--help` 의 「컴포넌트 설명」 절에 설명과 함께 나온다.

```bash
bash "$SOS_STANDARDS/apply.sh" --only hooks                                  # 자동 포맷 + 위험 명령 차단 훅만
bash "$SOS_STANDARDS/apply.sh" --only rules --pick "docker,kubernetes"       # 특정 Claude 규칙만
bash "$SOS_STANDARDS/apply.sh" --only guides --pick "rest-api-design"        # 가이드 문서 하나만
bash "$SOS_STANDARDS/apply.sh" --only github                                 # 이슈 폼·라벨·ruleset·PR 검사
bash "$SOS_STANDARDS/apply.sh" --only lint-rules                             # ast-grep 린트 규칙 자리
```

## 언어별 설정

언어는 프로젝트 파일(`pyproject.toml`, `package.json`, `go.mod` 등)로 자동 감지되고, `--lang` 으로 직접 정할 수도 있다. 언어별로 들어가는 도구와 수동 적용 방법은 각 폴더 README 에 있다.

| `--lang` 값 | 핵심 도구 | 설명서 |
|---|---|---|
| `python` | Ruff, mypy strict, pre-commit | [python/README.md](python/README.md) |
| `typescript-react` | ESLint 9 Flat, Prettier, Vitest | [typescript-react/README.md](typescript-react/README.md) |
| `go` | golangci-lint v2, gofumpt, gosec, govulncheck | [go/README.md](go/README.md) |
| `rust` | Clippy, rustfmt, cargo-audit, cargo-deny | [rust/README.md](rust/README.md) |
| `kotlin-spring` | detekt, ktlint, JaCoCo, ArchUnit | [kotlin-spring/README.md](kotlin-spring/README.md) |
| `java-spring` | Checkstyle, SpotBugs, JaCoCo | [java-spring/README.md](java-spring/README.md) |
| `flutter-dart` | very_good_analysis, dart format | [flutter-dart/README.md](flutter-dart/README.md) |
| `swift` | SwiftLint, SwiftFormat, Periphery | [swift/README.md](swift/README.md) |
| `csharp-dotnet` | Roslyn Analyzers, SonarAnalyzer, StyleCop, Coverlet | [csharp-dotnet/README.md](csharp-dotnet/README.md) |
| `ruby-rails` | RuboCop, Brakeman, bundler-audit, SimpleCov | [ruby-rails/README.md](ruby-rails/README.md) |

## 품질 기준

모든 언어가 같은 숫자를 쓴다. 정본은 [common/quality-thresholds.yaml](common/quality-thresholds.yaml) 이고, 언어마다 이 숫자를 어떤 도구 설정으로 강제하는지도 그 파일에 적혀 있다.

| 항목 | 기준 |
|---|---|
| 커버리지 | ≥ 80% (바뀐 줄 기준 검사 + 전체가 기준선 아래로 내려가지 않기) |
| 복잡도 | ≤ 15 (함수 하나의 순환 복잡도) |
| 함수 길이 | ≤ 50줄 |
| 파일 길이 | ≤ 800줄 |

Rust 의 함수 길이는 예외로 더 길게 허용한다. 그 숫자와 이유는 위 파일의 `rust` 항목에 있다.

### 주석 기준

`TODO`·`FIXME` 같은 임시방편 주석은 이슈로 옮기고, 린터를 끄는 주석에는 대상 규칙과 사유를 함께 쓴다. 언어별 린터가 아래 칸을 막는다. `—` 는 그 린터에 해당 기능이 없는 칸이다. 그 가운데 사유와 대상, `HACK`·`XXX` 는 PR 을 만들 때 `sos:ship` 의 주석 검사가 본다.

| 언어 | 임시방편 주석 | 대상 없는 억제 | 사유 없는 억제 | 쓸모없는 억제 | 통과하는 형식 |
|---|---|---|---|---|---|
| Python | `FIX001`~`FIX004` | `PGH003`, `PGH004` | — | `RUF100` | `# noqa: F401  # <사유>` |
| TypeScript | `no-warning-comments` | `no-unlimited-disable`, `ban-ts-comment` | `require-description`, `ban-ts-comment` | `reportUnusedDisableDirectives` | `// eslint-disable-next-line @typescript-eslint/no-explicit-any -- <사유>` |
| Go | `godox` | `nolintlint` | `nolintlint` | `nolintlint` | `//nolint:errcheck // <사유>` |
| Rust | — | `allow_attributes` | `allow_attributes_without_reason` | `unfulfilled_lint_expectations` | `#[expect(dead_code, reason = "<사유>")]` |
| Kotlin | `ForbiddenComment` | — | — | — | `@Suppress("X") // <사유>` |
| Java | `TodoComment` | — | — | — | `@SuppressWarnings("x") // <사유>` |
| C# | `S1134`(FIXME), `S1135`(TODO) | — | `SA1404`(`SuppressMessage` 만) | — | `Justification = "<사유>"` |
| Ruby | — | `Lint/CopDirectiveSyntax` | `Style/DisableCopsWithinSourceCodeDirective` | `Lint/RedundantCopDisableDirective` | `# rubocop:disable Rails/Output -- <사유>` |
| Swift | `todo`(TODO, FIXME) | `invalid_swiftlint_command`, `blanket_disable_command` | — | `superfluous_disable_command` | `// swiftlint:disable:this rule - <사유>` |
| Dart | `todo`, `fixme`, `hack` | — | `document_ignores` | `unnecessary_ignore` | 윗줄에 `// <사유>`, 다음 줄에 `// ignore: rule` |

사유를 써도, 그 줄에서 실제로 나는 경고가 아니면 쓸모없는 억제로 걸린다. Rust 에서 테스트만 부르는 함수는 일반 빌드에서만 `dead_code` 가 나므로 조건을 붙인다.

```rust
#[cfg_attr(not(test), expect(dead_code, reason = "<사유>"))]
fn helper() {}
```

이미 있던 주석도 걸린다. 처음 적용한 프로젝트에서 한꺼번에 고치기 어려우면 그 규칙만 잠시 끄고, 끈 이유를 설정 파일에 적는다. RuboCop 은 1.92 이상이어야 사유가 있는 억제를 통과시킨다.

### 린트 규칙 자리

반복되는 실수를 기계 검사로 옮기는 자리다. 언어를 가리지 않는 구조 검색 도구 [ast-grep](https://ast-grep.github.io/) 로 10개 언어에 한 벌을 쓴다. 모든 레벨에서 프로젝트 루트에 `sgconfig.yml`, `lint-rules/rules/`, `lint-rules/rule-tests/` 가 깔린다.

| 규칙 | 언어 | 막는 것 |
|---|---|---|
| `no-empty-catch-<언어>` | JavaScript, TypeScript, TSX, Java, Kotlin, C#, Dart | 빈 `catch` 블록. 안에 이유를 적은 주석이 있으면 통과한다 |
| `no-bare-except-pass` | Python | 본문이 `pass` 뿐인 `except`. `pass  # <이유>` 는 통과한다 |

둘 다 `rules/coding-convention.md` 의 「Never swallow errors silently」를 옮긴 것이다. 규칙마다 `message`(무엇이 틀렸나)와 `note`(어떻게 고치나)를 쓴다. `sos:ship` 1단계와 스텔스 관문이 `lint-rules-check.py` 로, CI 는 `common/ci-templates/ci-lint-rules.yml` 로 같은 두 명령을 돌린다. ast-grep 은 0.51.4 이상이 필요하다(그보다 낮으면 Dart 규칙을 읽지 못한다).

```bash
ast-grep test --skip-snapshot-tests   # 규칙 테스트: valid 는 통과, invalid 는 잡혀야 한다
ast-grep scan --error --no-ignore hidden   # 위반이 하나라도 있으면 exit 1
```

`--no-ignore hidden` 이 없으면 `.github/` 처럼 점으로 시작하는 폴더를 건너뛴다. sos 의 검사는 커밋에 든 파일을 꺼내 무시 설정 없이 모두 본다.

같은 학습이 두 PR 에서 나오면 `sos:ship` 이 규칙 후보로 알린다(`docs/solutions/LINT-CANDIDATES.md`). 규칙은 사람이 승인한 뒤 별도 PR 에서 만든다.

## 상태 확인과 업데이트

적용하면 대상 프로젝트에 `.dev-standards.manifest` 가 생긴다. 어떤 파일을 어느 원본에서 깔았는지와 그때의 해시를 적은 적용 기록이다. 이 이름은 sos 이전부터 쓰던 것이라, 이미 적용한 프로젝트와 호환되도록 그대로 둔다.

```bash
bash "$SOS_STANDARDS/apply.sh" --check   # OK / OUTDATED / MODIFIED / MISSING 보고, 낡았거나 빠졌으면 exit 1
bash "$SOS_STANDARDS/apply.sh" --diff    # 바뀐 파일의 diff 까지 (파일은 쓰지 않는다)
```

표준 자체를 새 버전으로 받으려면 아래처럼 플러그인을 갱신한다. 갱신한 뒤 `--check` 로 차이를 보고 다시 적용하면 되고, 로컬에서 고친 파일은 덮어쓰지 않는다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
```
