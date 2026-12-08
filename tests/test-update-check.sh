#!/usr/bin/env bash
# U: the SessionStart update check tells Claude about a newer stable release and stays silent otherwise.
# No network: the "remote" is a local git repo with tags (SOS_UPDATE_REMOTE).
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
CHECK="$PLUGIN/scripts/update-check.py"
[ -f "$CHECK" ] || { echo "  FAIL $CHECK missing: $CHECK"; echo "PASS=0 FAIL=1"; exit 1; }

# setup <installed-version> <tag>...: fake plugin root, empty data dir, remote repo with the given tags
setup() {
  W="$(mktemp -d "${TMPDIR:-/tmp}/sos-upd.XXXXXX")" || exit 99
  mkdir -p "$W/root/.claude-plugin" "$W/data"
  printf '{"name": "sos", "version": "%s"}\n' "$1" > "$W/root/.claude-plugin/plugin.json"
  shift
  R="$(mk_repo)"
  git -C "$R" commit -q --allow-empty -m base
  local t
  for t in "$@"; do git -C "$R" tag "$t"; done
}
# run_check [remote]: prints stdout; exit code in $RC
run_check() {
  OUT="$(CLAUDE_PLUGIN_ROOT="$W/root" CLAUDE_PLUGIN_DATA="$W/data" SOS_UPDATE_REMOTE="${1:-$R}" \
    python3 "$CHECK" 2>/dev/null)"
  RC=$?
}
has() { case "$OUT" in *"$1"*) return 0 ;; *) return 1 ;; esac; }
cleanup() { rm -rf "$W" "$R"; }

echo "U0 hooks.json runs the check on SessionStart startup only"
reg="$(jq -r '.hooks.SessionStart[]? | select(.matcher == "startup") | .hooks[].command' "$PLUGIN/hooks/hooks.json" 2>/dev/null)"
case "$reg" in *'${CLAUDE_PLUGIN_ROOT}/scripts/update-check.py'*) ok "startup hook registered" ;; *) bad "startup hook missing: '$reg'" ;; esac
other="$(jq -r '[.hooks.SessionStart[]? | select(.matcher != "startup") | .hooks[].command | select(test("update-check"))] | length' "$PLUGIN/hooks/hooks.json" 2>/dev/null)"
[ "$other" = "0" ] && ok "no other SessionStart matcher runs the check" || bad "update check on other SessionStart matchers: $other"

echo "U1 newer stable tag on the remote is announced"
setup 0.2.2 v0.2.1 v0.2.2 v0.3.0
run_check
expect "exit 0" 0 "$RC"
if has '"additionalContext"' && has '0.3.0' && has '0.2.2' && has '/sos:update'; then ok "notice names both versions and /sos:update"; else bad "notice missing: $OUT"; fi
# N1: no particle right after a version number ("0.2.2 다" reads wrong)
if has '새 버전 0.3.0 이 나왔다(설치된 버전: 0.2.2).'; then ok "notice sentence reads naturally"; else bad "notice sentence: $OUT"; fi
cleanup

echo "U2 same version is silent"
setup 0.3.0 v0.2.2 v0.3.0
run_check
expect "exit 0" 0 "$RC"
if [ -z "$OUT" ]; then ok "no output"; else bad "unexpected output: $OUT"; fi
cleanup

echo "U3 a newer pre-release alone is ignored"
setup 0.3.0 v0.3.0 v0.4.0-rc1 v0.4.0-beta
run_check
if [ -z "$OUT" ]; then ok "pre-release ignored"; else bad "pre-release announced: $OUT"; fi
cleanup

echo "U4 unreachable remote fails open and is remembered"
setup 0.2.2
run_check "$W/no-such-remote"
expect "exit 0" 0 "$RC"
if [ -z "$OUT" ]; then ok "no output"; else bad "unexpected output: $OUT"; fi
if [ -f "$W/data/update-check.json" ] && grep -q checked_at "$W/data/update-check.json"; then ok "checked_at cached"; else bad "no cache after failure"; fi
cleanup

echo "U5 a fresh cache is used without calling the remote"
setup 0.2.2
printf '{"checked_at": %s, "latest": "0.9.0"}\n' "$(date +%s)" > "$W/data/update-check.json"
run_check "$W/no-such-remote"
if has '0.9.0'; then ok "announced from cache"; else bad "cache not used: $OUT"; fi
cleanup

echo "U6 SOS_UPDATE_CHECK=off does nothing"
setup 0.2.2 v0.3.0
OUT="$(SOS_UPDATE_CHECK=off CLAUDE_PLUGIN_ROOT="$W/root" CLAUDE_PLUGIN_DATA="$W/data" SOS_UPDATE_REMOTE="$R" python3 "$CHECK" 2>/dev/null)"
expect "exit 0" 0 "$?"
if [ -z "$OUT" ]; then ok "no output"; else bad "unexpected output: $OUT"; fi
if [ ! -e "$W/data/update-check.json" ]; then ok "no cache written"; else bad "cache written while off"; fi
cleanup

echo "U7 a corrupt cache is ignored and the remote is read again"
setup 0.2.2 v0.3.0
echo '{not json' > "$W/data/update-check.json"
run_check
if has '0.3.0'; then ok "remote read after corrupt cache"; else bad "corrupt cache broke the check: $OUT"; fi
cleanup

echo "U8 /sos:update skips the update commands when already latest"
SKILL="$PLUGIN/skills/update/SKILL.md"
if grep -q '이미 최신이면' "$SKILL" && grep -q '3단계를 건너뛰고' "$SKILL"; then ok "skill skips step 3 when latest"; else bad "skill has no skip-when-latest step"; fi

summary
