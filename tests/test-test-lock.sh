#!/usr/bin/env bash
# H2: the test-lock hook blocks test edits while locked, unless a human-approved ledger row exists.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
HOOK="$PLUGIN/hooks/test-lock.py"
[ -f "$HOOK" ] || { echo "  FAIL $HOOK missing: $HOOK"; echo "PASS=0 FAIL=1"; exit 1; }

R="$(mk_repo)"
mkdir -p "$R/tests" "$R/src" "$R/docs"
echo 'def test_a(): assert 1 == 1' > "$R/tests/test_auth.py"
echo 'x = 1' > "$R/src/app.py"
LEDGER_HEAD='| test_id | file | ac_old | ac_new | action | reason | classification | approved_by | approved_at | commit | replacement |
|---|---|---|---|---|---|---|---|---|---|---|'
printf '%s\n' "$LEDGER_HEAD" > "$R/docs/TEST-LEDGER.md"
git -C "$R" add -A && git -C "$R" commit -qm init

run_hook() {  # run_hook <json> -> exit code
  printf '%s' "$1" | python3 "$HOOK" >/dev/null 2>&1
  echo $?
}
edit_json() {  # edit_json <tool> <abs path>
  printf '{"tool_name":"%s","cwd":"%s","tool_input":{"file_path":"%s","old_string":"1 == 1","new_string":"True"}}' "$1" "$R" "$2"
}
bash_json() { printf '{"tool_name":"Bash","cwd":"%s","tool_input":{"command":"%s"}}' "$R" "$1"; }

echo "T1 no lock -> test edit allowed"
expect "edit allowed without lock" 0 "$(run_hook "$(edit_json Edit "$R/tests/test_auth.py")")"

GITDIR="$(git -C "$R" rev-parse --absolute-git-dir)"
mkdir -p "$GITDIR/sos" && echo 'tests/' > "$GITDIR/sos/test-lock"

echo "T2 locked -> test edit blocked"
expect "Edit on locked test blocked" 2 "$(run_hook "$(edit_json Edit "$R/tests/test_auth.py")")"
expect "Write on locked test blocked" 2 "$(run_hook "$(edit_json Write "$R/tests/test_auth.py")")"
expect "new file under locked dir blocked" 2 "$(run_hook "$(edit_json Write "$R/tests/test_new.py")")"

echo "T3 locked -> source edit allowed"
expect "Edit on source allowed" 0 "$(run_hook "$(edit_json Edit "$R/src/app.py")")"

echo "T4 Bash mutation of locked test blocked, read allowed"
expect "rm locked test blocked" 2 "$(run_hook "$(bash_json "rm tests/test_auth.py")")"
expect "sed -i locked test blocked" 2 "$(run_hook "$(bash_json "sed -i s/1/2/ tests/test_auth.py")")"
expect "redirect into locked test blocked" 2 "$(run_hook "$(bash_json "echo x > tests/test_auth.py")")"
expect "cat locked test allowed" 0 "$(run_hook "$(bash_json "cat tests/test_auth.py")")"
expect "pytest run allowed" 0 "$(run_hook "$(bash_json "pytest -q tests/test_auth.py")")"

echo "T5 model cannot fill approval columns"
NEW_ROW='| TC-001-1 | tests/test_auth.py | AC-001 | AC-004 | rewrite | spec change | INTENDED | me | 2026-11-26 | abc | TC-004-1 |'
WJ="$(python3 -c 'import json,sys; print(json.dumps({"tool_name":"Write","cwd":sys.argv[1],"tool_input":{"file_path":sys.argv[1]+"/docs/TEST-LEDGER.md","content":sys.argv[2]+"\n"+sys.argv[3]+"\n"}}))' "$R" "$LEDGER_HEAD" "$NEW_ROW")"
expect "Write adding approved row blocked" 2 "$(run_hook "$WJ")"
PENDING='| TC-001-1 | tests/test_auth.py | AC-001 | AC-004 | rewrite | spec change | INTENDED |  |  |  | TC-004-1 |'
WJ2="$(python3 -c 'import json,sys; print(json.dumps({"tool_name":"Write","cwd":sys.argv[1],"tool_input":{"file_path":sys.argv[1]+"/docs/TEST-LEDGER.md","content":sys.argv[2]+"\n"+sys.argv[3]+"\n"}}))' "$R" "$LEDGER_HEAD" "$PENDING")"
expect "Write adding pending row allowed" 0 "$(run_hook "$WJ2")"
expect "bash edit of ledger blocked" 2 "$(run_hook "$(bash_json "sed -i s/x/y/ docs/TEST-LEDGER.md")")"

echo "T6 pending row does not unlock"
printf '%s\n%s\n' "$LEDGER_HEAD" "$PENDING" > "$R/docs/TEST-LEDGER.md"
expect "pending row keeps lock" 2 "$(run_hook "$(edit_json Edit "$R/tests/test_auth.py")")"

echo "T7 human-approved row with empty commit unlocks that file only"
OPEN_ROW='| TC-001-1 | tests/test_auth.py | AC-001 | AC-004 | rewrite | spec change | INTENDED | me | 2026-11-26 |  | TC-004-1 |'
printf '%s\n%s\n' "$LEDGER_HEAD" "$OPEN_ROW" > "$R/docs/TEST-LEDGER.md"
expect "approved file editable" 0 "$(run_hook "$(edit_json Edit "$R/tests/test_auth.py")")"
expect "other locked file still blocked" 2 "$(run_hook "$(edit_json Write "$R/tests/test_new.py")")"

# ledger_edit_json <old row> <new row> -> Edit JSON on the ledger
ledger_edit_json() {
  python3 -c 'import json,sys; print(json.dumps({"tool_name":"Edit","cwd":sys.argv[1],"tool_input":{"file_path":sys.argv[1]+"/docs/TEST-LEDGER.md","old_string":sys.argv[2],"new_string":sys.argv[3]}}))' "$R" "$1" "$2"
}

echo "T9 agent may fill only the commit cell of an approved row (B5)"
DONE_ROW='| TC-001-1 | tests/test_auth.py | AC-001 | AC-004 | rewrite | spec change | INTENDED | me | 2026-11-26 | abc1234 | TC-004-1 |'
expect "commit cell filled with hash allowed" 0 "$(run_hook "$(ledger_edit_json "$OPEN_ROW" "$DONE_ROW")")"
FORGED='| TC-001-1 | tests/test_auth.py | AC-001 | AC-004 | rewrite | spec change | INTENDED | bot | 2026-11-26 | abc1234 | TC-004-1 |'
expect "commit fill plus approved_by change blocked" 2 "$(run_hook "$(ledger_edit_json "$OPEN_ROW" "$FORGED")")"
NOT_HASH='| TC-001-1 | tests/test_auth.py | AC-001 | AC-004 | rewrite | spec change | INTENDED | me | 2026-11-26 | done | TC-004-1 |'
expect "non-hash commit value blocked" 2 "$(run_hook "$(ledger_edit_json "$OPEN_ROW" "$NOT_HASH")")"

echo "T10 a used approval (commit filled) locks the file again (B3)"
printf '%s\n%s\n' "$LEDGER_HEAD" "$DONE_ROW" > "$R/docs/TEST-LEDGER.md"
expect "Edit after commit filled blocked" 2 "$(run_hook "$(edit_json Edit "$R/tests/test_auth.py")")"
expect "redirect after commit filled blocked" 2 "$(run_hook "$(bash_json "echo x > tests/test_auth.py")")"
printf '%s\n' "$LEDGER_HEAD" > "$R/docs/TEST-LEDGER.md"
expect "no row still blocked" 2 "$(run_hook "$(edit_json Edit "$R/tests/test_auth.py")")"

echo "T11 fd redirects are not writes; real write targets still blocked (B4)"
expect "cat locked 2>&1 allowed" 0 "$(run_hook "$(bash_json "cat tests/test_auth.py 2>&1")")"
expect "wc locked 2>&1 | tail allowed" 0 "$(run_hook "$(bash_json "wc -l tests/test_auth.py 2>&1 | tail -1")")"
expect "ls ledger 2>&1 allowed" 0 "$(run_hook "$(bash_json "ls docs/TEST-LEDGER.md 2>&1")")"
expect "pytest locked 2>/dev/null allowed" 0 "$(run_hook "$(bash_json "pytest tests/test_auth.py 2>/dev/null")")"
expect "echo > locked blocked" 2 "$(run_hook "$(bash_json "echo x > tests/test_auth.py")")"
expect "cat a > locked 2>&1 blocked" 2 "$(run_hook "$(bash_json "cat src/app.py > tests/test_auth.py 2>&1")")"
expect "attached redirect >locked blocked" 2 "$(run_hook "$(bash_json "echo x >tests/test_auth.py")")"
expect "sed -i locked blocked" 2 "$(run_hook "$(bash_json "sed -i s/a/b/ tests/test_auth.py")")"

echo "T12 relative paths resolve against the shell cwd, not the repo root (0.4.2 bug 1)"
mkdir -p "$R/sub/tests" "$R/sub/docs"
echo 'test("x", () => {})' > "$R/sub/tests/x.test.js"
printf '%s\n' "$LEDGER_HEAD" > "$R/sub/docs/TEST-LEDGER.md"
printf 'tests/\nsub/tests/*.test.js\n' > "$GITDIR/sos/test-lock"
S="$R/sub"
# bash_in <cwd> <command> / edit_in <cwd> <tool> <path> -> hook JSON
bash_in() { python3 -c 'import json,sys; print(json.dumps({"tool_name":"Bash","cwd":sys.argv[1],"tool_input":{"command":sys.argv[2]}}))' "$1" "$2"; }
edit_in() { python3 -c 'import json,sys; print(json.dumps({"tool_name":sys.argv[2],"cwd":sys.argv[1],"tool_input":{"file_path":sys.argv[3],"old_string":"a","new_string":"b"}}))' "$1" "$2" "$3"; }
expect "sub: append to sub ledger is not the sos ledger" 0 "$(run_hook "$(bash_in "$S" "echo row >> docs/TEST-LEDGER.md")")"
expect "sub: sed -i locked sub test blocked" 2 "$(run_hook "$(bash_in "$S" "sed -i s/a/b/ tests/x.test.js")")"
expect "sub: redirect into locked sub test blocked" 2 "$(run_hook "$(bash_in "$S" "echo x > tests/x.test.js")")"
expect "sub: Edit with relative path to locked sub test blocked" 2 "$(run_hook "$(edit_in "$S" Edit "tests/x.test.js")")"
expect "sub: rm ../tests (root locked) blocked" 2 "$(run_hook "$(bash_in "$S" "rm ../tests/test_auth.py")")"
expect "sub: cat ../tests allowed" 0 "$(run_hook "$(bash_in "$S" "cat ../tests/test_auth.py")")"
expect "sub: absolute path still blocked" 2 "$(run_hook "$(bash_in "$S" "rm $R/tests/test_auth.py")")"
(cd "$R" && printf '{"tool_name":"Bash","tool_input":{"command":"rm tests/test_auth.py"}}' | python3 "$HOOK" >/dev/null 2>&1)
expect "root: no cwd field falls back to the process cwd" 2 "$?"

echo "T13 cd and git -C inside the command move the base"
expect "root: cd sub && append to sub ledger allowed" 0 "$(run_hook "$(bash_in "$R" "cd sub && echo row >> docs/TEST-LEDGER.md")")"
expect "root: cd sub && sed -i sub test blocked" 2 "$(run_hook "$(bash_in "$R" "cd sub && sed -i s/a/b/ tests/x.test.js")")"
expect "sub: cd .. && rm tests/test_auth.py blocked" 2 "$(run_hook "$(bash_in "$S" "cd .. && rm tests/test_auth.py")")"
expect "root: subshell cd does not leak" 2 "$(run_hook "$(bash_in "$R" "(cd sub && true); rm tests/test_auth.py")")"
expect "sub: unknown cd target checks every base" 2 "$(run_hook "$(bash_in "$S" "cd \"\$D\" && rm tests/x.test.js")")"
expect "sub: unknown cd target still sees cwd-relative lock" 2 "$(run_hook "$(bash_in "$R" "cd \"\$D\" && rm tests/test_auth.py")")"
expect "root: git -C sub checkout sub test blocked" 2 "$(run_hook "$(bash_in "$R" "git -C sub checkout -- tests/x.test.js")")"
expect "sub: git -C .. checkout root test blocked" 2 "$(run_hook "$(bash_in "$S" "git -C .. checkout -- tests/test_auth.py")")"
expect "root: git -C sub checkout sub ledger is not the sos ledger" 0 "$(run_hook "$(bash_in "$R" "git -C sub checkout -- docs/TEST-LEDGER.md")")"

echo "T15 directory changes the parser cannot follow keep the repo root as a candidate (review of C1)"
NL=$'\n'
while IFS= read -r c; do
  [ -n "$c" ] || continue
  c="${c//@NL@/$NL}"
  expect "sub: blocked: ${c//$NL/\\n}" 2 "$(run_hook "$(bash_in "$S" "$c")")"
done <<'EOF'
cd ..@NL@rm tests/test_auth.py
cd ..@NL@  echo x > tests/test_auth.py
pushd .. >/dev/null@NL@rm tests/test_auth.py
cd .. # c@NL@rm tests/test_auth.py
cd -- .. && rm tests/test_auth.py
cd -P .. && rm tests/test_auth.py
cd -L .. && rm tests/test_auth.py
( cd .. ; rm tests/test_auth.py )
{ cd ..; rm tests/test_auth.py; }
if true; then cd ..; rm tests/test_auth.py; fi
builtin cd .. && rm tests/test_auth.py
command cd .. && rm tests/test_auth.py
time cd .. ; rm tests/test_auth.py
! cd .. ; rm tests/test_auth.py
echo $(cd ..; rm tests/test_auth.py)
x=$(cd ..; pwd); rm tests/test_auth.py
echo `cd ..; rm tests/test_auth.py`
(true);cd .. ; rm tests/test_auth.py
git -c x=y -C .. checkout -- tests/test_auth.py
git -C.. checkout -- tests/test_auth.py
git --work-tree=.. checkout -- tests/test_auth.py
git --git-dir=../.git --work-tree=.. rm tests/test_auth.py
env -C .. rm tests/test_auth.py
env --chdir=.. rm tests/test_auth.py
eval 'c'd ..; rm tests/test_auth.py
eval "c""d .."; rm tests/test_auth.py
a=c b=d; ${a}${b} ..; rm tests/test_auth.py
x="c"; ${x}d ..; rm tests/test_auth.py
$'\x63d' ..; rm tests/test_auth.py
`echo c`d ..; rm tests/test_auth.py
env -u X -C .. rm tests/test_auth.py
env -S 'cd ..' rm tests/test_auth.py
git --namespace x -C .. rm tests/test_auth.py
EOF
expect "root: git -C sub -C .. composes to the root" 2 "$(run_hook "$(bash_in "$R" "git -C sub -C .. rm tests/test_auth.py")")"
expect "root: git -C sub -C ../ checkout composes" 2 "$(run_hook "$(bash_in "$R" "git -C sub -C ../ checkout -- tests/x.test.js")")"
expect "root: glued cd sub||true; rm sub test blocked" 2 "$(run_hook "$(bash_in "$R" "cd sub||true; rm tests/x.test.js")")"

echo "T14 redirects alone do not make a command a write (0.4.2 bug 2 regression)"
expect "git add locked 2>&1 | tail allowed" 0 "$(run_hook "$(bash_in "$R" "git add tests/test_auth.py 2>&1 | tail -1")")"
expect "sub: git add locked 2>&1 | tail allowed" 0 "$(run_hook "$(bash_in "$S" "git add tests/x.test.js 2>&1 | tail -1")")"
printf 'tests/\n' > "$GITDIR/sos/test-lock"

echo "T18 COMMENT-LEDGER approvals are a human's, with or without a test lock"
for locked in yes no; do
  CR="$(mk_repo)"; mkdir -p "$CR/docs"
  CL_HEAD='| file | line_text | reason | approved_by | approved_at |
|---|---|---|---|---|'
  printf '%s\n' "$CL_HEAD" > "$CR/docs/COMMENT-LEDGER.md"
  git -C "$CR" add -A && git -C "$CR" commit -qm init
  if [ "$locked" = yes ]; then mkdir -p "$(git -C "$CR" rev-parse --absolute-git-dir)/sos" && echo 'tests/' > "$(git -C "$CR" rev-parse --absolute-git-dir)/sos/test-lock"; fi
  cl_write() {  # cl_write <row> -> Write JSON replacing the ledger with header + row
    python3 -c 'import json,sys; print(json.dumps({"tool_name":"Write","cwd":sys.argv[1],"tool_input":{"file_path":sys.argv[1]+"/docs/COMMENT-LEDGER.md","content":sys.argv[2]+"\n"+sys.argv[3]+"\n"}}))' "$CR" "$CL_HEAD" "$1"
  }
  cl_edit() {  # cl_edit <new row> -> Edit JSON appending a row after the separator
    python3 -c 'import json,sys; print(json.dumps({"tool_name":"Edit","cwd":sys.argv[1],"tool_input":{"file_path":sys.argv[1]+"/docs/COMMENT-LEDGER.md","old_string":"|---|---|---|---|---|","new_string":"|---|---|---|---|---|\n"+sys.argv[2]}}))' "$CR" "$1"
  }
  cl_bash() { python3 -c 'import json,sys; print(json.dumps({"tool_name":"Bash","cwd":sys.argv[1],"tool_input":{"command":sys.argv[2]}}))' "$CR" "$1"; }
  expect "lock=$locked: Write adding an approved row blocked" 2 "$(run_hook "$(cl_write '| a.py | x = 1  # HACK | why | me | 2026-12-19 |')")"
  expect "lock=$locked: Edit adding an approved row blocked" 2 "$(run_hook "$(cl_edit '| a.py | x = 1  # HACK | why | me | 2026-12-19 |')")"
  expect "lock=$locked: a pending row is allowed" 0 "$(run_hook "$(cl_edit '| a.py | x = 1  # HACK | why |  |  |')")"
  expect "lock=$locked: shell write to the ledger blocked" 2 "$(run_hook "$(cl_bash "echo '| a.py | x | y | me | 2026-12-19 |' >> docs/COMMENT-LEDGER.md")")"
  expect "lock=$locked: reading the ledger allowed" 0 "$(run_hook "$(cl_bash "cat docs/COMMENT-LEDGER.md")")"
  expect "lock=$locked: extracting into the ledger's folder blocked" 2 "$(run_hook "$(cl_bash "tar -xf /tmp/docs.tar -C docs")")"
  expect "lock=$locked: removing the ledger's folder blocked" 2 "$(run_hook "$(cl_bash "rm -rf docs")")"
  expect "lock=$locked: a patch from stdin blocked while a ledger exists" 2 "$(run_hook "$(cl_bash "patch -p1 < /tmp/x.patch")")"
  expect "lock=$locked: extracting elsewhere allowed" 0 "$(run_hook "$(cl_bash "mkdir -p out && tar -xf /tmp/a.tar -C out")")"
  rm -rf "$CR"
done

echo "T8 malformed input"
printf 'not json' | python3 "$HOOK" >/dev/null 2>&1
expect "garbage stdin passes (no repo to check)" 0 "$?"

rm -rf "$R"
summary
