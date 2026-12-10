#!/usr/bin/env bash
# stale-branch.sh — did the base change a file this branch also changed, after the branch point?
#
# Why: a branch that started before other PRs were merged can carry old copies of files those PRs changed.
# Merged late, it puts the old lines back and the newer changes disappear without a conflict, and the tests
# can still pass because the lost lines may have no test. New files survive, so it is easy to miss.
#
# The check reads only git history, never file contents: the files changed on the base since the merge-base,
# intersected with the files this branch changed (deletions included). sos:ship runs it right before pushing.
#
# Usage:
#   stale-branch.sh                    current repo and HEAD against origin/main, else origin/master, main, master
#   stale-branch.sh --base <ref>       compare with <ref>
#   stale-branch.sh --repo <dir>       check another repository
#
# exit 0: no overlap, or the check cannot run (fail-open: this check must not stop other work)
# exit 1: overlap; the files and the base commits that changed them go to stderr
# exit 2: unknown argument
set -uo pipefail

REPO="$PWD" BASE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --repo) REPO="${2:-}"; shift 2 ;;
    --base) BASE="${2:-}"; shift 2 ;;
    -h | --help) echo "usage: stale-branch.sh [--repo <dir>] [--base <ref>]"; exit 0 ;;
    *) echo "stale-branch.sh: unknown argument: $1" >&2; exit 2 ;;
  esac
done

pass() { exit 0; }
g() { git -C "$REPO" "$@" 2>/dev/null; }

[ -d "$REPO" ] || pass
g rev-parse --git-dir >/dev/null || pass

if [ -z "$BASE" ]; then
  for b in origin/main origin/master main master; do
    g rev-parse --verify --quiet "$b" >/dev/null && { BASE="$b"; break; }
  done
fi
[ -n "$BASE" ] || pass
BASE_SHA="$(g rev-parse --verify --quiet "$BASE^{commit}")" || pass
HEAD_SHA="$(g rev-parse HEAD)" || pass
[ "$HEAD_SHA" = "$BASE_SHA" ] && pass

MB="$(g merge-base HEAD "$BASE_SHA")" || pass
[ -n "$MB" ] || pass
[ "$MB" = "$BASE_SHA" ] && pass # nothing new on the base since the branch point

BRANCH_FILES="$(g diff --name-only "$MB" HEAD)"
[ -n "$BRANCH_FILES" ] || pass
BASE_FILES="$(g diff --name-only "$MB" "$BASE_SHA")"
[ -n "$BASE_FILES" ] || pass
OVERLAP="$(comm -12 <(printf '%s\n' "$BRANCH_FILES" | sort -u) <(printf '%s\n' "$BASE_FILES" | sort -u))"
[ -n "$OVERLAP" ] || pass

CUR="$(g rev-parse --abbrev-ref HEAD)"
{
  echo "[sos 겹침 검사] '$CUR' 이 '$BASE' 에서 갈라진 뒤, '$BASE' 에서도 같은 파일이 바뀌었다."
  echo "이대로 머지하면 '$BASE' 쪽 변경이 조용히 사라질 수 있다."
  echo ""
  printf '%s\n' "$OVERLAP" | while IFS= read -r f; do
    [ -n "$f" ] || continue
    echo "  $f"
    g log --format='%h %s' "$MB..$BASE_SHA" -- "$f" | head -3 | sed 's/^/      base: /'
  done
  echo ""
  echo "해결: git rebase $BASE 로 다시 얹고, 겹친 파일의 diff 를 직접 확인한 뒤 검증을 다시 돌린다."
  echo "시험 통과만으로는 부족하다. 사라진 줄은 시험이 없는 곳일 수 있다."
} >&2
exit 1
