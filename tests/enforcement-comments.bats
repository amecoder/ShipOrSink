#!/usr/bin/env bats
# tests/enforcement-comments.bats — 언어별 린터 템플릿이 작업 표시 주석과 억제 주석을 실제로 막는지 실행 결과로 판정.
# 배포 템플릿을 그대로 복사한 프로젝트에 예시를 하나씩 넣고 진짜 린터를 돌린다.
#   bad  — exit≠0 이고 출력에 그 칸의 규칙 ID 가 있어야 한다 (다른 이유로 실패한 것은 통과로 치지 않는다)
#   good — 같은 프로젝트 모양에서 exit 0 (대상과 사유를 갖춘 억제, 문장 속 소문자 todo)
# 네 칸: 작업 표시 낱말 · 억제 대상 지정 · 억제 사유 · 쓸모없는 억제.
# 린터가 못 하는 칸은 여기 없다 — diff 검사 comment-check.py 의 몫이거나 다루지 않는다
# (표: docs/plans/2026-12-19_사람-PR-검토-줄이기-계획.md 「PR 2. 언어별 린터 설정」).
# 도구가 없으면 로컬에서는 skip, CI(TEMPLATE_TOOLS_REQUIRED=1)에서는 실패.

load helpers

setup() {
    require_tool yq
}

proj() { mktemp -d -p "$BATS_TEST_TMPDIR"; }

# bad LABEL RULE-ID RUNNER… — stdin is the fixture; the runner writes it into a fresh project and lints it.
bad() {
    local label="$1" id="$2" out rc=0; shift 2
    out="$("$@")" || rc=$?
    [ "$rc" -ne 0 ] || { echo "[$label] bad example accepted (exit 0): $out"; return 1; }
    grep -qF -- "$id" <<< "$out" || { echo "[$label] exit $rc without rule id [$id]: $out"; return 1; }
}

good() { # LABEL RUNNER…
    local label="$1" out rc=0; shift
    out="$("$@")" || rc=$?
    [ "$rc" -eq 0 ] || { echo "[$label] good example rejected (exit $rc): $out"; return 1; }
}

# Missing tool that `require_tool` cannot see (a jar, an npm tree): skip locally, fail in CI.
missing() {
    if [ "${TEMPLATE_TOOLS_REQUIRED:-0}" = "1" ]; then echo "required tool missing: $1" >&2; return 1; fi
    skip "$1 not available"
}

# ── Python (ruff) ────────────────────────────────────────────────────────────
PY_TPL="$REPO_ROOT/python/templates"

run_py() {
    local d v
    d="$(proj)"; mkdir "$d/src"
    cp "$PY_TPL/pyproject-quality.toml" "$d/pyproject.toml"
    { echo '"""Fixture."""'; cat; } > "$d/src/fixture.py"
    v=$(yq -r '.repos[] | select(.repo == "https://github.com/astral-sh/ruff-pre-commit") | .rev | sub("^v"; "")' "$PY_TPL/.pre-commit-config.yaml")
    (cd "$d" && uvx --from "ruff==$v" ruff check --no-cache --output-format concise src 2>&1)
}

@test "python: 작업 표시 낱말(FIX001~004)과 억제 주석(PGH003·PGH004·RUF100)을 ruff 가 막는다" {
    require_tool uvx
    bad FIXME FIX001 run_py <<< '# FIXME: later'
    bad TODO FIX002 run_py <<< '# TODO: later'
    bad XXX FIX003 run_py <<< '# XXX: later'
    bad HACK FIX004 run_py <<< '# HACK: later'
    bad noqa-target PGH004 run_py <<< 'import os  # noqa'
    bad type-ignore-target PGH003 run_py <<< 'X: int = "a"  # type: ignore'
    bad unused RUF100 run_py <<< 'X = 1  # noqa: F401  # nothing to silence'
    good word run_py <<< '# Sorts the todo list by date.'
    good noqa run_py <<< 'import os  # noqa: F401  # re-exported for callers'
    good type-ignore run_py <<< 'X: int = "a"  # type: ignore[assignment]  # the stub is wrong'
}

# ── TypeScript (eslint) ──────────────────────────────────────────────────────
TS_TPL="$REPO_ROOT/typescript-react/templates"

require_eslint() {
    [ -n "${TS_TOOLS_DIR:-}" ] && [ -x "$TS_TOOLS_DIR/node_modules/.bin/eslint" ] || missing "TS_TOOLS_DIR (npm ci tests/enforcement-ts)"
}

run_ts() { # template-config
    local d
    d="$(proj)"; mkdir "$d/src"
    ln -s "$TS_TOOLS_DIR/node_modules" "$d/node_modules"
    cp "$TS_TPL/$1" "$d/eslint.config.mjs"
    printf '{\n  "compilerOptions": {"strict": true, "target": "ES2022", "module": "ESNext", "moduleResolution": "Bundler", "noEmit": true},\n  "include": ["src"]\n}\n' > "$d/tsconfig.json"
    cat > "$d/src/a.ts"
    (cd "$d" && "$TS_TOOLS_DIR/node_modules/.bin/eslint" . 2>&1)
}

ts_cells() { # template-config
    local w c="$1"
    for w in TODO FIXME HACK XXX; do
        bad "$w" no-warning-comments run_ts "$c" <<< "// $w: later
export const a = 1;" || return 1
    done
    bad jsdoc-line no-warning-comments run_ts "$c" <<< '/** TODO: later */
export const a = 1;' || return 1
    bad jsdoc-block no-warning-comments run_ts "$c" <<< '/**
 * TODO: validate the response
 */
export const a = 1;' || return 1
    bad disable-target no-unlimited-disable run_ts "$c" <<< '// eslint-disable-next-line -- the API returns any
export const a: any = 1;' || return 1
    bad ts-ignore ban-ts-comment run_ts "$c" <<< '// @ts-ignore the stub is wrong here
export const a: number = "x";' || return 1
    bad disable-reason require-description run_ts "$c" <<< '// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const a: any = 1;' || return 1
    bad ts-expect-error-reason ban-ts-comment run_ts "$c" <<< '// @ts-expect-error
export const a: number = "x";' || return 1
    bad unused "Unused eslint-disable directive" run_ts "$c" <<< '// eslint-disable-next-line no-console -- nothing to silence
export const a = 1;' || return 1
    good word run_ts "$c" <<< '// Renders the todo list.
export const a = 1;' || return 1
    good global run_ts "$c" <<< '/* global APP_VERSION */
export const a = typeof APP_VERSION === "string";' || return 1
    good disable run_ts "$c" <<< '// eslint-disable-next-line @typescript-eslint/no-explicit-any -- the API returns any
export const a: any = 1;' || return 1
    good disable-enable run_ts "$c" <<< '/* eslint-disable @typescript-eslint/no-explicit-any -- the API returns any */
export const a: any = 1;
/* eslint-enable @typescript-eslint/no-explicit-any */' || return 1
    good ts-expect-error run_ts "$c" <<< '// @ts-expect-error the stub is wrong here
export const a: number = "x";' || return 1
}

@test "ts: Next.js 설정 — 네 칸을 eslint 가 막는다" {
    require_eslint
    ts_cells eslint.config.mjs
}

@test "ts: React 설정 — 네 칸을 eslint 가 막는다" {
    require_eslint
    ts_cells eslint.config.react.mjs
}

# ── Go (golangci-lint) ───────────────────────────────────────────────────────
run_go() {
    local d
    d="$(proj)"
    printf 'module example.com/fixture\n\ngo 1.24\n' > "$d/go.mod"
    cp "$REPO_ROOT/go/templates/.golangci.yml" "$d/"
    { printf '// Package fixture is generated by tests/enforcement-comments.bats.\npackage fixture\n\n'; cat; } > "$d/a.go"
    # uniq-by-line would hide nolintlint behind gocritic's whyNoLint on the same line
    (cd "$d" && GOLANGCI_LINT_CACHE="$d/.cache/lint" GOCACHE="$BATS_FILE_TMPDIR/go" golangci-lint run --uniq-by-line=false ./... 2>&1)
}

@test "go: 작업 표시 낱말(godox)과 nolint 의 대상·사유·쓸모(nolintlint)를 golangci-lint 가 막는다" {
    require_tool golangci-lint
    require_tool go
    local w fail='func fail() error { return nil }'
    for w in TODO FIXME HACK XXX; do bad "$w" "(godox)" run_go <<< "// $w: later"; done
    bad target "should mention specific linter" run_go <<< "$fail

// A runs.
func A() {
	fail() //nolint // best effort cleanup
}"
    bad reason "should provide explanation" run_go <<< "$fail

// A runs.
func A() {
	fail() //nolint:errcheck
}"
    bad unused "is unused for linter" run_go <<< '// A adds.
func A(x int) int {
	return x + 1 //nolint:errcheck // nothing to silence
}'
    good word run_go <<< '// Sorts the todo list by date.'
    good nolint run_go <<< "$fail

// A runs.
func A() {
	fail() //nolint:errcheck // best effort cleanup
}"
}

# ── Rust (clippy, through the template pre-commit hook) ──────────────────────
run_rs() {
    local d
    d="$(proj)"; mkdir "$d/src"
    printf '[package]\nname = "fixture"\nversion = "0.1.0"\nedition = "2024"\n' > "$d/Cargo.toml"
    cp "$REPO_ROOT/rust/templates/clippy.toml" "$d/"
    { echo '//! Fixture.'; cat; } > "$d/src/lib.rs"
    git -C "$d" init -q
    yq '{"repos": [{"repo": "local", "hooks": [.repos[].hooks[] | select(.id == "cargo-clippy")]}]}' \
        "$REPO_ROOT/rust/templates/.pre-commit-config.yaml" > "$d/.pre-commit-config.yaml"
    (cd "$d" && git add -A && CARGO_TARGET_DIR="$d/target" PRE_COMMIT_HOME="$d/.cache/pre-commit" \
        pre-commit run cargo-clippy --all-files 2>&1)
}

@test "rust: #[allow] 와 사유 없는 #[expect], 쓸모없는 #[expect] 를 clippy 훅이 막는다" {
    require_tool cargo
    require_tool pre-commit
    cargo clippy --version >/dev/null 2>&1 || require_tool cargo-clippy
    # with a reason: only allow_attributes can reject it, not allow_attributes_without_reason
    bad target "#[allow] attribute found" run_rs <<< '#[allow(dead_code, reason = "the next module calls it")]
fn f() {}'
    bad reason allow-attributes-without-reason run_rs <<< '#[expect(dead_code)]
fn f() {}'
    bad unused unfulfilled-lint-expectations run_rs <<< '#[expect(dead_code, reason = "nothing to silence")]
pub fn f() {}'
    good test-only run_rs <<< '#[cfg_attr(not(test), expect(dead_code, reason = "only the tests call it"))]
fn helper() {}

#[test]
fn calls() {
    helper();
}'
    good expect run_rs <<< '#[expect(dead_code, reason = "the next module calls it")]
fn f() {}'
}

# ── Kotlin (detekt) ──────────────────────────────────────────────────────────
KT_TPL="$REPO_ROOT/kotlin-spring/templates"

detekt_jar() {
    local v
    v=$(sed -nE 's/^detekt[[:space:]]*=[[:space:]]*"([^"]+)"$/\1/p' "$KT_TPL/libs-quality.versions.toml")
    echo "${DETEKT_JAR:-$HOME/.cache/dev-standards-tools/detekt-cli-$v-all.jar}"
}

run_kt() {
    local d
    d="$(proj)"; mkdir -p "$d/src/main/kotlin/fx"
    { printf 'package fx\n\n'; cat; printf '\nfun a(x: Int): Int = x + 1\n'; } > "$d/src/main/kotlin/fx/Fixture.kt"
    (cd "$d" && "${DETEKT_JAVA:-java}" -jar "$(detekt_jar)" --config "$KT_TPL/detekt.yml" --input src/main/kotlin 2>&1)
}

@test "kotlin: 작업 표시 낱말을 detekt ForbiddenComment 가 막는다 (콜론이 없어도)" {
    require_tool "${DETEKT_JAVA:-java}"
    [ -f "$(detekt_jar)" ] || missing "$(detekt_jar)"
    local w
    for w in "TODO: later" "FIXME: later" "HACK: later" "XXX later" "HACK later"; do
        bad "$w" ForbiddenComment run_kt <<< "// $w"
    done
    good word run_kt <<< '// Sorts the todo list by date.'
}

# ── Java (checkstyle) ────────────────────────────────────────────────────────
checkstyle_jar() {
    local v
    v=$(sed -n '/^checkstyle {/,/^}/p' "$REPO_ROOT/java-spring/templates/quality.gradle.kts" | sed -nE 's/^[[:space:]]*toolVersion = "([0-9.]+)"$/\1/p')
    echo "${CHECKSTYLE_JAR:-$HOME/.cache/dev-standards-tools/checkstyle-$v-all.jar}"
}

run_java() {
    local d
    d="$(proj)"
    { printf 'package fx;\n\n/** Fixture. */\npublic final class Fixture {\n  private Fixture() {}\n\n'; sed 's/^/  /'; printf '}\n'; } > "$d/Fixture.java"
    (cd "$d" && java -jar "$(checkstyle_jar)" -c "$REPO_ROOT/java-spring/templates/checkstyle.xml" Fixture.java 2>&1)
}

@test "java: 작업 표시 낱말을 checkstyle TodoComment 가 막는다" {
    require_tool java
    [ -f "$(checkstyle_jar)" ] || missing "$(checkstyle_jar)"
    local w
    for w in "TODO: later" "FIXME: later" "HACK: later" "XXX later"; do
        bad "$w" "[TodoComment]" run_java <<< "// $w"
    done
    good word run_java <<< '// Sorts the todo list by date.'
}

# Runs one template hook on a test source, with fakes for the tool it calls: they log their arguments to `ran`
# and exit with the number in `rc`.
java_hook() { # dir hook-id tool-exit-code
    H="$2" yq '{"repos": [{"repo": "local", "hooks": [.repos[].hooks[] | select(.id == strenv(H))]}]}' \
        "$REPO_ROOT/java-spring/templates/.pre-commit-config.yaml" > "$1/.pre-commit-config.yaml"
    rm -f "$1/ran"; echo "$3" > "$1/rc"
    (cd "$1" && git add -A && PATH="$1/bin:$PATH" PRE_COMMIT_HOME="$1/.cache/pre-commit" \
        pre-commit run "$2" --all-files --hook-stage "${4:-pre-commit}" 2>&1)
}

@test "java: 로컬 훅 3종이 도구를 정확한 인자로 부르고, 실패를 그대로 전하고, 도구가 없으면 건너뛴다" {
    require_tool pre-commit
    local d f id want stage
    d="$(proj)"; git -C "$d" init -q; mkdir -p "$d/src/test/java" "$d/bin"
    printf '.cache/\nran\nrc\n' > "$d/.gitignore"
    echo 'class A {}' > "$d/src/test/java/A.java"
    while IFS='|' read -r id stage want; do
        for f in gradlew bin/google-java-format; do
            printf '#!/usr/bin/env bash\necho "$@" > ran\nexit "$(cat rc)"\n' > "$d/$f"; chmod +x "$d/$f"
        done
        run java_hook "$d" "$id" 0 "$stage"
        [ "$status" -eq 0 ] || { echo "[$id] $output"; return 1; }
        [ "$(cat "$d/ran")" = "$want" ] || { echo "[$id] ran: $(cat "$d/ran")"; return 1; }
        run java_hook "$d" "$id" 1 "$stage"
        [ "$status" -ne 0 ] && [ -f "$d/ran" ] || { echo "[$id] tool failure swallowed: $output"; return 1; }
        rm "$d/gradlew" "$d/bin/google-java-format"
        command -v google-java-format >/dev/null 2>&1 && [ "$id" = google-java-format ] && continue
        run java_hook "$d" "$id" 1 "$stage"
        [ "$status" -eq 0 ] || { echo "[$id] missing tool did not skip: $output"; return 1; }
    done <<'EOF'
checkstyle|pre-commit|checkstyleMain checkstyleTest --daemon -q
google-java-format|pre-commit|--replace --aosp src/test/java/A.java
spotbugs|pre-push|spotbugsMain --daemon -q
EOF
}

# ── C# (Sonar · StyleCop analyzers in dotnet build) ──────────────────────────
CS_TPL="$REPO_ROOT/csharp-dotnet/templates"

run_cs() {
    local d f
    d="$(proj)"; mkdir "$d/Fx"
    for f in Directory.Build.props .editorconfig stylecop.json global.json SonarLint.xml; do cp "$CS_TPL/$f" "$d/"; done
    cp "$PROJECT_ROOT/tests/enforcement-csharp/Fx.csproj" "$d/Fx/"
    { printf 'namespace Fx;\n\n/// <summary>Fixture.</summary>\npublic static class Small\n{\n    /// <summary>Adds.</summary>\n    /// <param name="x">Input.</param>\n    /// <returns>Result.</returns>\n'
      sed 's/^/    /'; printf '    public static int Add(int x) => x + 1;\n}\n'; } > "$d/Fx/Small.cs"
    (cd "$d" && dotnet build Fx/Fx.csproj 2>&1)
}

@test "csharp: TODO(S1135)·FIXME(S1134)와 사유 없는 SuppressMessage(SA1404)를 빌드가 막는다" {
    require_tool dotnet
    dotnet --list-sdks 2>/dev/null | grep -Eq '^8\.0\.([4-9][0-9]{2})' || missing ".NET SDK 8.0.4xx"
    # same build-server switches as tests/enforcement-csharp.bats: a lingering server keeps the stdout pipe open
    export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1 NuGetAudit=false
    export MSBUILDDISABLENODEREUSE=1 DOTNET_CLI_USE_MSBUILD_SERVER=0 UseSharedCompilation=false
    bad TODO S1135 run_cs <<< '// TODO: later'
    bad FIXME S1134 run_cs <<< '// FIXME: later'
    bad reason SA1404 run_cs <<< '[System.Diagnostics.CodeAnalysis.SuppressMessage("Style", "IDE0060")]'
    good word run_cs <<< '// Sorts the to-do list by date.'
    good suppress run_cs <<< '[System.Diagnostics.CodeAnalysis.SuppressMessage("Style", "IDE0060", Justification = "The interface fixes the signature")]'
    # `dotnet build` passing on the good ones proves little if the severities were only Sonar defaults
    grep -qx 'dotnet_diagnostic.S1134.severity = warning.*' "$CS_TPL/.editorconfig"
    grep -qx 'dotnet_diagnostic.S1135.severity = warning.*' "$CS_TPL/.editorconfig"
    grep -qx 'dotnet_diagnostic.SA1404.severity = warning.*' "$CS_TPL/.editorconfig"
}

# ── Ruby (rubocop) ───────────────────────────────────────────────────────────
run_rb() {
    local d
    d="$(proj)"; mkdir -p "$d/app/models"
    cp "$REPO_ROOT/ruby-rails/templates/.rubocop.yml" "$d/"
    { printf '# frozen_string_literal: true\n\n'; cat; } > "$d/app/models/fixture.rb"
    (cd "$d" && bundle exec rubocop --cache false 2>&1)
}

@test "ruby: 대상 없는(CopDirectiveSyntax)·사유 없는(DisableCops…)·쓸모없는(RedundantCop…) rubocop:disable 을 막는다" {
    [ -z "${RUBY_BIN:-}" ] || { PATH="$RUBY_BIN:$PATH"; export PATH; }
    require_tool ruby
    require_tool bundle
    export BUNDLE_GEMFILE="$PROJECT_ROOT/tests/enforcement-ruby/Gemfile" BUNDLE_FROZEN=true
    bundle check >/dev/null 2>&1 || bundle install --quiet >/dev/null 2>&1 || { echo "bundle install failed"; return 1; }
    bad target Lint/CopDirectiveSyntax run_rb <<< 'puts "x" # rubocop:disable'
    bad reason Style/DisableCopsWithinSourceCodeDirective run_rb <<< 'puts "x" # rubocop:disable Rails/Output'
    bad unused Lint/RedundantCopDisableDirective run_rb <<< 'X = 1 # rubocop:disable Rails/Output -- nothing to silence'
    good disable run_rb <<< 'puts "x" # rubocop:disable Rails/Output -- command line tool'
}

# ── Swift (swiftlint) ────────────────────────────────────────────────────────
run_sw() {
    local d
    d="$(proj)"; mkdir -p "$d/Sources/Fx"
    cp "$REPO_ROOT/swift/templates/.swiftlint.yml" "$d/"
    { printf '/// Fixture.\npublic enum Fixture {\n'; sed 's/^/    /'; printf '}\n'; } > "$d/Sources/Fx/Fixture.swift"
    (cd "$d" && "${SWIFTLINT:-swiftlint}" lint --strict --no-cache --config .swiftlint.yml 2>&1)
}

@test "swift: TODO·FIXME(todo)와 억제의 대상(invalid·blanket)·쓸모(superfluous)를 swiftlint 가 막는다" {
    require_tool "${SWIFTLINT:-swiftlint}"
    if [ "$(uname -s)" = "Linux" ] && [ -z "${LINUX_SOURCEKIT_LIB_PATH:-}" ]; then
        command -v swift >/dev/null 2>&1 || missing "swift (SourceKit)"
        LINUX_SOURCEKIT_LIB_PATH="$(dirname "$(readlink -f "$(command -v swift)")")/../lib"
        export LINUX_SOURCEKIT_LIB_PATH
    fi
    local add='/// Adds.
public static func add(_ value: Int) -> Int { value + 1 }'
    local doc='/// Parses.'
    local parse='public static func parse(_ text: String) -> Int { Int(text)! }'
    bad TODO "(todo)" run_sw <<< "// TODO: later
$add"
    bad FIXME "(todo)" run_sw <<< "// FIXME: later
$add"
    bad target "(invalid_swiftlint_command)" run_sw <<< "$doc
// swiftlint:disable:next
$parse"
    bad all "(blanket_disable_command)" run_sw <<< "// swiftlint:disable all
$doc
$parse"
    bad unused "(superfluous_disable_command)" run_sw <<< "$doc
// swiftlint:disable:next force_cast
public static func add(_ value: Int) -> Int { value + 1 }"
    good word run_sw <<< "// Sorts the todo list by date.
$add"
    good disable run_sw <<< "$doc
$parse // swiftlint:disable:this force_unwrapping - the caller checks the text"
}

# ── Dart (dart analyze, flags of the template pre-commit hook) ───────────────
run_dart() {
    local d
    d="$(proj)"; mkdir "$d/lib"
    printf 'name: fixture\nenvironment:\n  sdk: ^3.10.0\n' > "$d/pubspec.yaml"
    # The included package and the custom_lint plugin need a download; every rule under test is in the file itself.
    yq 'del(.include) | del(.analyzer.plugins)' \
        "$REPO_ROOT/flutter-dart/templates/analysis_options.yaml" > "$d/analysis_options.yaml"
    cat > "$d/lib/fixture.dart"
    (cd "$d" && "${DART:-dart}" pub get --offline >/dev/null 2>&1; "${DART:-dart}" analyze --fatal-infos --fatal-warnings 2>&1)
}

@test "dart: TODO·FIXME·HACK 과 사유 없는(document_ignores)·쓸모없는(unnecessary_ignore) ignore 를 dart analyze 가 막는다" {
    require_tool "${DART:-dart}"
    bad TODO " - todo" run_dart <<< '// TODO: later'
    bad FIXME " - fixme" run_dart <<< '// FIXME: later'
    bad HACK " - hack" run_dart <<< '// HACK: later'
    bad reason document_ignores run_dart <<< 'void main() {
  // ignore: avoid_print
  print(1);
}'
    bad unused unnecessary_ignore run_dart <<< '/// Adds.
// Nothing to silence.
// ignore: avoid_print
int add(int value) => value + 1;'
    good word run_dart <<< '// Sorts the todo list by date.'
    good ignore run_dart <<< 'void main() {
  // A command line tool prints.
  // ignore: avoid_print
  print(1);
}'
}
