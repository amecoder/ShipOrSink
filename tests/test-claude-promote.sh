#!/usr/bin/env bash
# P: claude-promote.py reads only the remote main of the settings repo (SOS_PROMOTE_REPO), never the
# local clone, and reports per feature which pieces changed since the commit last promoted into sos.
# No network: the "remote" is a local bare repo; the cache lives in a temp dir.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
TOOL="$PLUGIN/scripts/claude-promote.py"
[ -f "$TOOL" ] || { echo "  FAIL $TOOL missing"; echo "PASS=0 FAIL=1"; exit 1; }

W="$(mktemp -d "${TMPDIR:-/tmp}/sos-promote.XXXXXX")" || exit 99
trap 'rm -rf "$W"' EXIT
REMOTE="$W/remote.git"
git init -q --bare -b main "$REMOTE"
A="$(mk_repo)"                       # the clone where the "user" commits and pushes
git -C "$A" remote add origin "$REMOTE"

mkdir -p "$A/config/hooks/lib" "$A/config/skills/demo"
printf 'a = 1\n' > "$A/config/hooks/a.py"
printf 'shared = 1\n' > "$A/config/hooks/lib/shared.py"
printf 'skill\n' > "$A/config/skills/demo/SKILL.md"
cat > "$A/config/CLAUDE.md" <<'EOF'
# 지침
## 절 가 (2026-11-27)
가 본문
### 가 하위
가 하위 본문
## 절 나
나 본문
EOF
cat > "$A/config/settings.json" <<'EOF'
{"env": {"X": "1"}, "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
  {"type": "command", "command": "bash a.sh"},
  {"type": "command", "command": "bash other.sh"}]}]}}
EOF
git -C "$A" add -A && git -C "$A" commit -qm base
BASE="$(git -C "$A" rev-parse HEAD)"
cat > "$A/sos-promote.toml" <<EOF
[meta]
roots = ["config/hooks", "config/skills"]

[[feature]]
id = "fa"
name = "기능 A"
state = "승격됨"
sos = "plugins/sos/hooks/"
synced = "$BASE"
pieces = ["config/hooks/a.py", "config/settings.json::hooks~a.sh"]

[[feature]]
id = "x"
name = "공용 부품을 쓰는 X"
state = "승격됨"
synced = "$BASE"
pieces = ["config/hooks/lib/shared.py"]

[[feature]]
id = "y"
name = "공용 부품을 쓰는 Y"
state = "승격됨"
synced = "$BASE"
pieces = ["config/hooks/lib/shared.py", "config/skills/demo/"]

[[feature]]
id = "sec"
name = "절 가"
state = "승격됨"
synced = "$BASE"
pieces = ["config/CLAUDE.md#절 가"]

[[feature]]
id = "env"
name = "환경 변수 X"
state = "실험 중"
pieces = ["config/settings.json::key=env.X"]
EOF
git -C "$A" add -A && git -C "$A" commit -qm catalog && git -C "$A" push -q origin main

# A stale local clone that is never pulled, with an uncommitted file. The tool runs from inside it.
S="$W/stale"
git clone -q "$REMOTE" "$S"
printf 'local only\n' > "$S/config/hooks/local-only.py"
STALE_HEAD="$(git -C "$S" rev-parse HEAD)"

# push <message>: commit everything in A and push to the remote
push() { git -C "$A" add -A && git -C "$A" commit -qm "$1" && git -C "$A" push -q origin main; }
# run <args...>: run the tool from the stale clone; output in OUT, exit code in RC
run() {
  OUT="$(cd "$S" && SOS_PROMOTE_REPO="${REPO:-$REMOTE}" SOS_PROMOTE_CACHE="$W/cache" python3 "$TOOL" "$@" 2>&1)"
  RC=$?
}
row() { run status; grep -F "| $1 |" <<<"$OUT"; }

echo "status"
run status
expect "S0 status exit 0" 0 "$RC"
grep -q "main @ $(git -C "$A" rev-parse --short HEAD)" <<<"$OUT" && ok "S1 first line names the remote main commit it read" \
  || bad "S1 header: $(head -1 <<<"$OUT")"
row fa | grep -q '| 최신 |' && ok "S2 unchanged feature is latest" || bad "S2 $(row fa)"
row env | grep -q '| — |' && ok "S3 never promoted feature shows —" || bad "S3 $(row env)"

echo "remote only"
sed -i.bak 's/a = 1/a = 2/' "$A/config/hooks/a.py" && rm -f "$A/config/hooks/a.py.bak"; push "a 고침"
row fa | grep -q '| 1커밋 |' && ok "R1 a change pushed to the remote counts though the local clone was not pulled" \
  || bad "R1 $(row fa)"
[ "$(git -C "$S" rev-parse HEAD)" = "$STALE_HEAD" ] && ok "R2 the local clone was left untouched" || bad "R2 local clone moved"

echo "pieces"
printf 'shared = 2\n' > "$A/config/hooks/lib/shared.py"; push "공용 부품 고침"
{ row x | grep -q '| 1커밋 |' && row y | grep -q '| 1커밋 |'; } && ok "C1 a shared file flags both features" \
  || bad "C1 $(row x) / $(row y)"
sed -i.bak 's/other.sh/other2.sh/' "$A/config/settings.json" && rm -f "$A/config/settings.json.bak"; push "다른 훅 고침"
row fa | grep -q '| 1커밋 |' && ok "C2 another hook entry in settings.json does not count for fa" || bad "C2 $(row fa)"
sed -i.bak 's/나 본문/나 본문 고침/' "$A/config/CLAUDE.md" && rm -f "$A/config/CLAUDE.md.bak"; push "절 나 고침"
row sec | grep -q '| 최신 |' && ok "C3 another section of CLAUDE.md does not count" || bad "C3 $(row sec)"
sed -i.bak 's/가 하위 본문/가 하위 본문 고침/' "$A/config/CLAUDE.md" && rm -f "$A/config/CLAUDE.md.bak"; push "절 가 하위 고침"
row sec | grep -q '| 1커밋 |' && ok "C4 a subsection counts for its parent section" || bad "C4 $(row sec)"

echo "unowned"
printf 'new\n' > "$A/config/hooks/new.py"; push "새 훅"
run unowned
{ [ "$RC" = 0 ] && grep -q '미분류: config/hooks/new.py' <<<"$OUT" && grep -q '미분류 1개' <<<"$OUT"; } \
  && ok "U1 a new file on the remote is unowned, plain run exits 0" || bad "U1 $OUT"
grep -q 'local-only.py' <<<"$OUT" && bad "U2 an uncommitted local file was listed" || ok "U2 uncommitted local files are not read"
run unowned --strict
expect "U3 --strict exits 1 when something is unowned" 1 "$RC"
git -C "$A" rm -q config/hooks/new.py && git -C "$A" commit -qm "새 훅 지움" && git -C "$A" push -q origin main
run unowned --strict
expect "U4 --strict exits 0 when nothing is unowned" 0 "$RC"

echo "catalog errors"
cp "$A/sos-promote.toml" "$W/good.toml"
sed -i.bak 's/#절 가"/#없는 절"/' "$A/sos-promote.toml" && rm -f "$A/sos-promote.toml.bak"; push "깨진 절"
run status
{ [ "$RC" = 2 ] && grep -q '없는 조각' <<<"$OUT"; } && ok "E1 a missing section stops with exit 2" || bad "E1 rc=$RC $OUT"
cp "$W/good.toml" "$A/sos-promote.toml"
sed -i.bak 's/state = "실험 중"/state = "몰라"/' "$A/sos-promote.toml" && rm -f "$A/sos-promote.toml.bak"; push "깨진 상태"
run status
expect "E2 an unknown state stops with exit 2" 2 "$RC"
cp "$W/good.toml" "$A/sos-promote.toml"
sed -i.bak 's/hooks~a.sh/hooks~renamed.sh/' "$A/sos-promote.toml" && rm -f "$A/sos-promote.toml.bak"; push "깨진 훅"
run status
{ [ "$RC" = 2 ] && grep -q 'hooks~renamed.sh' <<<"$OUT"; } && ok "E3 a hook selector matching nothing stops with exit 2" \
  || bad "E3 rc=$RC $OUT"
cp "$W/good.toml" "$A/sos-promote.toml"; push "목록 복구"

echo "setup and network"
OUT="$(cd "$S" && env -u SOS_PROMOTE_REPO SOS_PROMOTE_CACHE="$W/cache" python3 "$TOOL" status 2>&1)"; RC=$?
{ [ "$RC" = 2 ] && grep -q 'SOS_PROMOTE_REPO' <<<"$OUT"; } && ok "N1 no SOS_PROMOTE_REPO: exit 2 and says what to set" \
  || bad "N1 rc=$RC $OUT"
mv "$REMOTE" "$REMOTE.off"               # the cache from earlier runs is still there
run status
mv "$REMOTE.off" "$REMOTE"
{ [ "$RC" = 3 ] && ! grep -q '^| ' <<<"$OUT"; } && ok "N2 an unreachable remote: exit 3 and no table from the old cache" \
  || bad "N2 rc=$RC $OUT"
summary
