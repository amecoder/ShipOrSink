#!/usr/bin/env bats
# tests/ast-grep-rules.bats — 린트 규칙 자리(common/lint-rules)를 apply.sh 로 빈 프로젝트에 깔고 실제 ast-grep 으로 돌린다.
# 계획 docs/plans/2026-12-19_사람-PR-검토-줄이기-계획.md 「가설과 검증 (빈칸 1)」 ①.
# ast-grep 은 0.51.4 이상이 PATH 에 있어야 한다(없거나 낮으면 도구가 필요한 시험만 skip).
# 이 머신: PATH=~/.cache/sos-test-tools/bin:$PATH bats tests/ast-grep-rules.bats

load helpers

LR="$REPO_ROOT/common/lint-rules"
CHECK="$PROJECT_ROOT/plugins/sos/scripts/lint-rules-check.py"
NOTE="Handle the error"
PY="$(python3 -c 'import sys; print(sys.executable)')"

need_ast_grep() {
    command -v ast-grep >/dev/null 2>&1 || skip "ast-grep 없음"
    local v
    v="$(ast-grep --version | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
    [[ "$(printf '%s\n0.51.4\n' "$v" | sort -V | head -1)" == "0.51.4" ]] || skip "ast-grep $v < 0.51.4"
}

# PATH with git and python3 only (no ast-grep), or with a fake ast-grep that prints $1 as its version
tool_path() {
    local d
    d="$(mktemp -d)"
    ln -s "$(command -v git)" "$d/git"
    ln -s "$PY" "$d/python3"
    if [[ -n "${1:-}" ]]; then
        printf '#!/bin/sh\necho "ast-grep %s"\n' "$1" > "$d/ast-grep"
        chmod +x "$d/ast-grep"
    fi
    echo "$d"
}

setup() {
    T="$(make_git_repo)"
    run bash "$REPO_ROOT/apply.sh" --only lint-rules --target "$T"
    [ "$status" -eq 0 ] || { echo "$output"; return 1; }
    git -C "$T" add -A && git -C "$T" commit -q -m "sos lint rules"
    BASE="$(git -C "$T" rev-parse HEAD)"
}

teardown() {
    rm -rf "$T"
}

commit_file() { # rel content
    mkdir -p "$T/$(dirname "$1")"
    printf '%b' "$2" > "$T/$1"
    git -C "$T" add -A && git -C "$T" commit -q -m "add $1"
}

@test "lint-rules: apply.sh 가 sgconfig.yml 과 규칙·규칙 테스트를 깔고 manifest 에 적는다" {
    [ -f "$T/sgconfig.yml" ]
    local n_rules n_tests
    n_rules="$(find "$T/lint-rules/rules" -name '*.yml' | wc -l)"
    n_tests="$(find "$T/lint-rules/rule-tests" -name '*.yml' | wc -l)"
    [ "$n_rules" -eq 8 ]
    [ "$n_tests" -eq "$n_rules" ]
    grep -q '^sgconfig.yml	' "$T/.dev-standards.manifest"
    grep -q '^lint-rules/rules/no-empty-catch-java.yml	' "$T/.dev-standards.manifest"
}

@test "lint-rules: 규칙 파일마다 message 와 note(고치는 법)가 있고, 규칙마다 테스트 파일이 있다" {
    local f id
    for f in "$LR"/rules/*.yml; do
        grep -qE '^message: .+' "$f" || { echo "no message: $f"; return 1; }
        grep -qE '^note: ' "$f" || { echo "no note: $f"; return 1; }
        id="$(sed -n 's/^id: //p' "$f")"
        [ "$id.yml" = "$(basename "$f")" ] || { echo "id $id != file $f"; return 1; }
        grep -q "^id: $id\$" "$LR/rule-tests/$id.yml" || { echo "no test for $id"; return 1; }
    done
}

@test "lint-rules: 다시 적용해도 파일이 바뀌지 않는다" {
    local before after
    before="$(cd "$T" && find sgconfig.yml lint-rules .dev-standards.manifest -type f -exec sha256sum {} + | grep -v manifest | sort)"
    run bash "$REPO_ROOT/apply.sh" --only lint-rules --target "$T"
    [ "$status" -eq 0 ]
    after="$(cd "$T" && find sgconfig.yml lint-rules .dev-standards.manifest -type f -exec sha256sum {} + | grep -v manifest | sort)"
    [ "$before" = "$after" ]
    [ -z "$(git -C "$T" status --porcelain -- sgconfig.yml lint-rules)" ]
}

@test "lint-rules: --dry-run 은 깔 파일을 보여 주고 아무것도 쓰지 않는다" {
    local D
    D="$(mktemp -d)"
    run bash "$REPO_ROOT/apply.sh" --only lint-rules --dry-run --target "$D"
    [ "$status" -eq 0 ]
    [[ "$output" == *"[dry-run] 생성: sgconfig.yml"* ]]
    [[ "$output" == *"[dry-run] 생성: no-bare-except-pass.yml"* ]]
    [ -z "$(ls -A "$D")" ]
    rm -rf "$D"
}

@test "lint-rules: ast-grep test 가 깔린 규칙 테스트를 모두 통과한다" {
    need_ast_grep
    run bash -c "cd '$T' && ast-grep test --skip-snapshot-tests"
    [ "$status" -eq 0 ] || { echo "$output"; return 1; }
    [[ "$output" == *"8 passed; 0 failed"* ]]
}

@test "lint-rules: 언어마다 빈 catch·except: pass 를 넣으면 scan --error 가 exit 1 과 note, 지우면 exit 0" {
    need_ast_grep
    local cases=(
        "src/a.js|try { run(); } catch (e) {}\n"
        "src/b.ts|try { run(); } catch (e: unknown) {}\n"
        "src/c.tsx|const A = () => { try { run(); } catch (e) {} return <div />; };\n"
        "src/D.java|class D { void f() { try { run(); } catch (Exception e) {} } }\n"
        "src/E.kt|fun f() { try { run() } catch (e: Exception) {} }\n"
        "src/F.cs|class F { void G() { try { Run(); } catch (Exception e) {} } }\n"
        "lib/g.dart|void f() { try { run(); } catch (e) {} }\n"
        "app/h.py|try:\n    run()\nexcept ValueError:\n    pass\n"
    )
    local c rel
    for c in "${cases[@]}"; do
        rel="${c%%|*}"
        mkdir -p "$T/$(dirname "$rel")"
        printf '%b' "${c#*|}" > "$T/$rel"
        run bash -c "cd '$T' && ast-grep scan --error"
        [ "$status" -eq 1 ] || { echo "$rel: exit $status"; echo "$output"; return 1; }
        [[ "$output" == *"$NOTE"* ]] || { echo "$rel: no note"; echo "$output"; return 1; }
        [[ "$output" == *"$rel"* ]] || { echo "$rel: not named"; echo "$output"; return 1; }
        rm "$T/$rel"
        run bash -c "cd '$T' && ast-grep scan --error"
        [ "$status" -eq 0 ] || { echo "$rel removed: exit $status"; echo "$output"; return 1; }
    done
}

@test "lint-rules-check: 규칙이 다 통과하면 PASS 를 이 커밋과 기준에 기록한다" {
    need_ast_grep
    commit_file "src/ok.py" "try:\n    run()\nexcept ValueError:\n    log(1)\n"
    run bash -c "cd '$T' && python3 '$CHECK' '$BASE'"
    [ "$status" -eq 0 ] || { echo "$output"; return 1; }
    local f
    f="$(python3 "$PROJECT_ROOT/plugins/sos/scripts/sos_results.py" --cwd "$T" path lint-rules --base "$BASE")"
    grep -q '"status": "PASS"' "$f"
}

@test "lint-rules-check: 커밋에 위반이 있으면 FAIL(exit 1)이고, 작업 트리만 고친 것은 그 커밋을 살리지 못한다" {
    need_ast_grep
    commit_file "src/bad.ts" "try { run(); } catch (e) {}\n"
    printf 'try { run(); } catch (e) { report(e); }\n' > "$T/src/bad.ts"
    run bash -c "cd '$T' && python3 '$CHECK' '$BASE'"
    [ "$status" -eq 1 ] || { echo "$output"; return 1; }
    [[ "$output" == *"no-empty-catch-typescript"* ]]
    local f
    f="$(python3 "$PROJECT_ROOT/plugins/sos/scripts/sos_results.py" --cwd "$T" path lint-rules --base "$BASE")"
    grep -q '"status": "FAIL"' "$f"
}

@test "lint-rules-check: 리뷰 — 숨김 폴더와 export-ignore 경로의 위반도 잡는다" {
    need_ast_grep
    commit_file ".github/scripts/a.py" "try:\n    run()\nexcept ValueError:\n    pass\n"
    run bash -c "cd '$T' && python3 '$CHECK' '$BASE'"
    [ "$status" -eq 1 ] || { echo "hidden: $output"; return 1; }
    [[ "$output" == *".github/scripts/a.py"* ]]
    git -C "$T" rm -q .github/scripts/a.py
    printf 'vendor/** export-ignore\n' > "$T/.gitattributes"
    commit_file "vendor/b.py" "try:\n    run()\nexcept ValueError:\n    pass;\n"
    run bash -c "cd '$T' && python3 '$CHECK' '$BASE'"
    [ "$status" -eq 1 ] || { echo "export-ignore: $output"; return 1; }
    [[ "$output" == *"vendor/b.py"* ]]
}

@test "lint-rules-check: 리뷰 — 읽지 못하는 ruleDirs 는 N/A 가 아니라 ERROR(exit 2)" {
    printf 'ruleDirs: [\n  lint-rules/rules,\n]\n' > "$T/sgconfig.yml"
    git -C "$T" commit -qam "flow list over lines"
    run bash -c "cd '$T' && python3 '$CHECK' '$BASE'"
    [ "$status" -eq 2 ] || { echo "$output"; return 1; }
    local f
    f="$(python3 "$PROJECT_ROOT/plugins/sos/scripts/sos_results.py" --cwd "$T" path lint-rules --base "$BASE")"
    grep -q '"status": "ERROR"' "$f"
}

@test "lint-rules-check: 2차 리뷰 — 빈 ruleDirs 는 N/A, 링크 sgconfig.yml 은 ERROR, 임시 파일을 남기지 않는다" {
    printf 'ruleDirs: []\n' > "$T/sgconfig.yml"
    git -C "$T" commit -qam "empty list"
    local TD
    TD="$(mktemp -d)"
    run bash -c "cd '$T' && TMPDIR='$TD' python3 '$CHECK' '$BASE'"
    [ "$status" -eq 0 ] || { echo "$output"; return 1; }
    [[ "$output" == *"N/A"* ]]
    [ -z "$(ls -A "$TD")" ] || { echo "left: $(ls -A "$TD")"; return 1; }
    rm -rf "$TD"
    printf 'ruleDirs: [missing,\n  lint-rules/rules]\n' > "$T/sgconfig.yml"
    git -C "$T" commit -qam "flow list over lines"
    run bash -c "cd '$T' && python3 '$CHECK' '$BASE'"
    [ "$status" -eq 2 ] || { echo "multi-line flow: $output"; return 1; }
    printf 'ruleDirs:\n  - nowhere\n' > "$T/other.yml"
    rm "$T/sgconfig.yml" && ln -s other.yml "$T/sgconfig.yml"
    git -C "$T" add -A && git -C "$T" commit -qm "link"
    run bash -c "cd '$T' && python3 '$CHECK' '$BASE'"
    [ "$status" -eq 2 ] || { echo "link: $output"; return 1; }
    [[ "$output" == *"링크"* ]]
}

@test "lint-rules: 리뷰 — 기존 sgconfig.yml 에 lint-rules/rules 가 없으면 경고한다" {
    local D
    D="$(mktemp -d)"
    printf 'ruleDirs:\n  - my-rules\n' > "$D/sgconfig.yml"
    run bash "$REPO_ROOT/apply.sh" --only lint-rules --yes --target "$D"
    [ "$status" -eq 0 ]
    [[ "$output" == *"lint-rules/rules 가 없다"* ]]
    rm -rf "$D"
}

@test "lint-rules-check: 규칙 파일을 다 지운 프로젝트는 N/A(exit 0)이고 ast-grep 이 없어도 된다" {
    git -C "$T" rm -q -r lint-rules/rules && git -C "$T" commit -q -m "no rules"
    local P
    P="$(tool_path)"
    run bash -c "cd '$T' && PATH='$P' '$PY' '$CHECK' '$BASE'"
    [ "$status" -eq 0 ] || { echo "$output"; return 1; }
    [[ "$output" == *"N/A"* ]]
    rm -rf "$P"
}

@test "lint-rules-check: 규칙은 있는데 ast-grep 이 없거나 낮은 버전이면 FAIL 과 설치 명령" {
    local P
    P="$(tool_path)"
    run bash -c "cd '$T' && PATH='$P' '$PY' '$CHECK' '$BASE'"
    [ "$status" -eq 1 ]
    [[ "$output" == *"ast-grep 이 없어"* ]]
    [[ "$output" == *"npm install -g @ast-grep/cli"* ]]
    rm -rf "$P"
    P="$(tool_path 0.41.1)"
    run bash -c "cd '$T' && PATH='$P' '$PY' '$CHECK' '$BASE'"
    [ "$status" -eq 1 ]
    [[ "$output" == *"0.41.1"* && "$output" == *"0.51.4"* ]]
    rm -rf "$P"
}

@test "lint-rules-check: 기준이나 커밋을 모르면 exit 2" {
    run bash -c "cd '$T' && python3 '$CHECK' nope"
    [ "$status" -eq 2 ]
    run bash -c "cd '$T' && python3 '$CHECK' '$BASE' --head nope"
    [ "$status" -eq 2 ]
    run bash -c "cd '$T' && python3 '$CHECK' --head HEAD"
    [ "$status" -eq 2 ]
}

@test "lint-rules: CI 템플릿이 AST_GREP_VERSION 을 쓰고 로컬 검사와 같은 두 명령을 돌린다" {
    local ci="$REPO_ROOT/common/ci-templates/ci-lint-rules.yml"
    grep -q 'pip install "ast-grep-cli==${{ env.AST_GREP_VERSION }}"' "$ci"
    grep -q 'ast-grep test --skip-snapshot-tests' "$ci"
    grep -q 'ast-grep scan --error --no-ignore hidden --no-ignore dot --no-ignore exclude --no-ignore global --no-ignore vcs' "$ci"
    grep -q '"test", "--skip-snapshot-tests"' "$CHECK"
    grep -q '"scan", "--error", \*SCAN_ALL' "$CHECK"
    grep -q 'for k in ("hidden", "dot", "exclude", "global", "vcs")' "$CHECK"
    local pinned
    pinned="$(sed -n 's/^  AST_GREP_VERSION: "\(.*\)"/\1/p' "$ci")"
    grep -q "AST_GREP_MIN = (${pinned//./, })" "$CHECK"
}
