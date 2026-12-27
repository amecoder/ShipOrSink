#!/usr/bin/env bash
# Shared helpers for ShipOrSink shell tests.
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck disable=SC2034  # read by the test scripts that source this file
PLUGIN="$ROOT/plugins/sos"
# The hooks read options from the user's settings.json: a test must not meet the developer's own.
export CLAUDE_CONFIG_DIR="/nonexistent/sos-test-config"
PASS=0
FAIL=0

ok()   { PASS=$((PASS + 1)); echo "  ok   $1"; }
bad()  { FAIL=$((FAIL + 1)); echo "  FAIL $1"; }

# expect <name> <expected-exit> <actual-exit>
expect() {
  if [ "$2" = "$3" ]; then ok "$1"; else bad "$1 (expected exit $2, got $3)"; fi
}

# mk_repo: create an isolated git repo under a fresh temp dir and print its path
mk_repo() {
  local d
  d="$(mktemp -d "${TMPDIR:-/tmp}/sos-test.XXXXXX")" || { echo "mktemp failed" >&2; exit 99; }
  [ -n "$d" ] && [ -d "$d" ] || { echo "empty temp dir" >&2; exit 99; }
  git -C "$d" init -q -b main
  git -C "$d" config user.email t@example.com
  git -C "$d" config user.name tester
  git -C "$d" config commit.gpgsign false
  echo "$d"
}

summary() {
  echo "PASS=$PASS FAIL=$FAIL"
  [ "$FAIL" -eq 0 ]
}

# measure_doc [result|design] [criteria body|none]: a complete MEASURE.md (plugins/sos/references/measure.md)
# on stdout. design leaves the result section to its placeholder: the design check passes, the result check
# does not. The 「완료 기준요건」 section holds one row that passes in any git repo; a second argument replaces
# its body, and none leaves the section out (a document written before that section existed).
# shellcheck disable=SC2120  # both arguments are optional; most callers pass none
measure_doc() {
  local result='- `bash tests/x.sh` → FAIL=0
판정: 채택'
  [ "${1:-result}" = design ] && result='<ship 전에 같은 명령으로 다시 재서 적는다>'
  local crit='| # | 기준요건 | 확인 명령 | 통과 기준 |
|---|---|---|---|
| K1 (AC-01) | 저장소를 읽을 수 있다 | `git status --short` | exit 0 |'
  [ -n "${2:-}" ] && crit="$2"
  local section="## 완료 기준요건

$crit
"
  [ "${2:-}" = none ] && section=""
  cat <<DOC
---
type: measure
status: approved
---

# 데모 — 측정 문서

## 가설

검사를 넣으면 빠진 입력이 막힌다. 지금은 아무 말 없이 통과한다.

## 기준선

- \`bash tests/x.sh\` → FAIL=3

## 판정 기준

- 채택: FAIL=0
- 기각: 빠진 입력 하나라도 통과하면

## 측정 방법

- AC-01: \`bash tests/x.sh\`

$section
## 결과

$result
DOC
}
