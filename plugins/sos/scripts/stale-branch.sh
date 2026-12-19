#!/usr/bin/env bash
# stale-branch.sh — did the base change a file this branch also changed, after the branch point?
#
# Why: a branch that started before other PRs were merged can carry old copies of files those PRs changed.
# Merged late, it puts the old lines back and the newer changes disappear without a conflict, and the tests
# can still pass because the lost lines may have no test. New files survive, so it is easy to miss.
#
# The check reads only git history, never file contents: the files changed on the base since the merge-base,
# intersected with the files this branch changed (deletions included; a rename counts as delete + add, so
# the old path overlaps). sos:ship runs it right before pushing.
#
# Usage:
#   stale-branch.sh                    current repo and HEAD against origin/HEAD, else origin/main, origin/master,
#                                      main, master
#   stale-branch.sh --base <ref>       compare with <ref>
#   stale-branch.sh --repo <dir>       check another repository
#
# exit 0: no overlap, or the check cannot run (fail-open: this check must not stop other work; the reason for
#         a skipped check goes to stderr so a skip is not read as "no overlap")
# exit 1: overlap; the files and the base commits that changed them go to stderr
# exit 2: unknown argument or an option without its value
#
# Every outcome is also recorded per commit (sos_results.py): PASS, FAIL, or SKIP when the check could not run.
# A SKIP keeps the exit 0 above, but it does not satisfy the stealth merge gate.
set -uo pipefail

usage() { echo "usage: stale-branch.sh [--repo <dir>] [--base <ref>]"; }
REPO="$PWD" BASE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --repo | --base)
      [ $# -ge 2 ] && [ -n "$2" ] || { echo "stale-branch.sh: $1 needs a value" >&2; usage >&2; exit 2; }
      if [ "$1" = --repo ]; then REPO="$2"; else BASE="$2"; fi
      shift 2 ;;
    -h | --help) usage; exit 0 ;;
    *) echo "stale-branch.sh: unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

RESULTS="$(dirname "${BASH_SOURCE[0]}")/sos_results.py"
# record <STATUS> [detail]: keep the outcome for this commit; a failure to record never changes the exit
record() {
  local args=(--cwd "$REPO" record stale-branch "$1")
  [ -n "${BASE_SHA:-}" ] && args+=(--base "$BASE_SHA")
  [ -n "${2:-}" ] && args+=(--detail "$2")
  python3 "$RESULTS" "${args[@]}" >/dev/null 2>&1 || true
}
pass() { record PASS; exit 0; }
skip() { record SKIP "$1"; echo "[sos 겹침 검사] 건너뜀: $1 — 겹침 여부를 확인하지 못했다(통과로 처리)" >&2; exit 0; }
# quotePath=false keeps non-ASCII names as they are, so they match the pathspec given to git log below
g() { git -C "$REPO" -c core.quotePath=false "$@" 2>/dev/null; }

[ -d "$REPO" ] || skip "폴더가 없다: $REPO"
g rev-parse --git-dir >/dev/null || skip "git 저장소가 아니다: $REPO"

if [ -z "$BASE" ]; then
  BASE="$(g symbolic-ref --quiet --short refs/remotes/origin/HEAD)" || BASE=""
  # a stale origin/HEAD (its branch pruned) must not hide the fallbacks below
  [ -n "$BASE" ] && ! g rev-parse --verify --quiet "$BASE^{commit}" >/dev/null && BASE=""
  if [ -z "$BASE" ]; then
    for b in origin/main origin/master main master; do
      g rev-parse --verify --quiet "$b" >/dev/null && { BASE="$b"; break; }
    done
  fi
fi
[ -n "$BASE" ] || skip "기준 브랜치를 찾지 못했다 (--base 로 지정)"
BASE_SHA="$(g rev-parse --verify --quiet "$BASE^{commit}")" || skip "기준 '$BASE' 이 없다 (git fetch 했는지 확인)"
HEAD_SHA="$(g rev-parse HEAD)" || skip "HEAD 를 읽지 못했다"
[ "$HEAD_SHA" = "$BASE_SHA" ] && pass

MB="$(g merge-base HEAD "$BASE_SHA")" || skip "'$BASE' 와 갈라진 지점을 찾지 못했다 (얕은 clone 이면 git fetch --unshallow)"
[ -n "$MB" ] || skip "'$BASE' 와 갈라진 지점을 찾지 못했다"
[ "$MB" = "$BASE_SHA" ] && pass # nothing new on the base since the branch point

BRANCH_FILES="$(g diff --name-only --no-renames "$MB" HEAD)"
[ -n "$BRANCH_FILES" ] || pass
BASE_FILES="$(g diff --name-only --no-renames "$MB" "$BASE_SHA")"
[ -n "$BASE_FILES" ] || pass
OVERLAP="$(comm -12 <(printf '%s\n' "$BRANCH_FILES" | sort -u) <(printf '%s\n' "$BASE_FILES" | sort -u))"
[ -n "$OVERLAP" ] || pass

CUR="$(g rev-parse --abbrev-ref HEAD)"
record FAIL "겹친 파일: $(printf '%s' "$OVERLAP" | tr '\n' ' ')"
{
  echo "[sos 겹침 검사] '$CUR' 이 '$BASE' 에서 갈라진 뒤, '$BASE' 에서도 같은 파일이 바뀌었다."
  echo "이대로 머지하면 '$BASE' 쪽 변경이 조용히 사라질 수 있다."
  echo ""
  printf '%s\n' "$OVERLAP" | while IFS= read -r f; do
    [ -n "$f" ] || continue
    echo "  $f"
    g log -n 3 --no-renames --format='%h %s' "$MB..$BASE_SHA" -- "$f" | sed 's/^/      base: /'
  done
  echo ""
  echo "해결: git rebase $BASE 로 다시 얹고, 겹친 파일의 diff 를 직접 확인한 뒤 검증을 다시 돌린다."
  echo "시험 통과만으로는 부족하다. 사라진 줄은 시험이 없는 곳일 수 있다."
} >&2
exit 1
