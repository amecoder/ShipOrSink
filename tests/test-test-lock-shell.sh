#!/usr/bin/env bash
# D1 (0.4.3): shell forms the test-lock hook did not read before —
# bash -c / eval, interpreter code, archives, patches, more mutating words,
# whole-directory removal, and targets outside the shell's repository.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
HOOK="$PLUGIN/hooks/test-lock.py"
[ -f "$HOOK" ] || { echo "  FAIL $HOOK missing: $HOOK"; echo "PASS=0 FAIL=1"; exit 1; }

R="$(mk_repo)"
mkdir -p "$R/tests" "$R/src" "$R/docs" "$R/sub/tests" "$R/sub/src"
echo 'def test_a(): assert 1 == 1' > "$R/tests/test_auth.py"
echo 'x = 1' > "$R/src/app.py"
echo 'test("x", () => {})' > "$R/sub/tests/x.test.js"
echo 'module.exports = 1' > "$R/sub/src/m.js"
printf '| test_id | file | approved_by | approved_at | commit |\n|---|---|---|---|---|\n' > "$R/docs/TEST-LEDGER.md"
git -C "$R" add -A && git -C "$R" commit -qm init
GITDIR="$(git -C "$R" rev-parse --absolute-git-dir)"
mkdir -p "$GITDIR/sos" && printf 'tests/\nsub/tests/*.test.js\n' > "$GITDIR/sos/test-lock"
# untracked locked file: the lock still covers it
echo 'test("y", () => {})' > "$R/sub/tests/y.test.js"

# patch files (untracked, outside the locked directories)
printf -- '--- a/tests/test_auth.py\n+++ b/tests/test_auth.py\n@@ -1 +1 @@\n-a\n+b\n' > "$R/p-test.diff"
printf -- '--- a/src/app.py\n+++ b/src/app.py\n@@ -1 +1 @@\n-a\n+b\n' > "$R/p-src.diff"
printf -- 'diff --git a/x.test.js b/x.test.js\n--- a/x.test.js\n+++ b/x.test.js\n' > "$R/p-sub.diff"

O="$(mktemp -d "${TMPDIR:-/tmp}/sos-out.XXXXXX")"   # not a git repository
R2="$(mk_repo)"                                     # a repository without a lock
mkdir -p "$R2/tests" && echo 'x' > "$R2/tests/test_free.py"
git -C "$R2" add -A && git -C "$R2" commit -qm init

run_hook() { printf '%s' "$1" | python3 "$HOOK" >/dev/null 2>&1; echo $?; }
bash_in() { python3 -c 'import json,sys; print(json.dumps({"tool_name":"Bash","cwd":sys.argv[1],"tool_input":{"command":sys.argv[2]}}))' "$1" "$2"; }
edit_in() { python3 -c 'import json,sys; print(json.dumps({"tool_name":sys.argv[2],"cwd":sys.argv[1],"tool_input":{"file_path":sys.argv[3],"old_string":"a","new_string":"b"}}))' "$1" "$2" "$3"; }

# check <expected exit> <cwd> <<'EOF' (one command per line; @R@ @R2@ @O@ expand) EOF
check() {
  local want="$1" where="$2" c
  while IFS= read -r c; do
    [ -n "$c" ] || continue
    c="${c//@R2@/$R2}"; c="${c//@R@/$R}"; c="${c//@O@/$O}"
    expect "$(basename "$where"): $([ "$want" = 2 ] && echo blocked || echo allowed): $c" "$want" "$(run_hook "$(bash_in "$where" "$c")")"
  done
}

echo "T16 removing a directory that holds locked tests"
check 2 "$R" <<'EOF'
rm -rf tests
rm -r tests/
rm -rf sub
rm -rf .
rm -rf ./
rmdir tests
mv tests old-tests
mv sub elsewhere
find . -name '*.pyc' -delete
find tests -name '*.py' -exec rm {} +
find sub -execdir rm {} ;
git rm -r -q tests
git rm -r sub
rm -rf docs
EOF
check 2 "$R/sub" <<'EOF'
rm -rf ..
rm -rf ../tests
rm -rf tests
EOF
check 0 "$R" <<'EOF'
rm -rf src
rm -r sub/src
find src -name '*.pyc' -delete
find tests -name '*.py'
find . -name '*.py' -print
mv src/app.py src/main.py
cp src/app.py .
EOF

echo "T17 bash -c and eval strings are read like the outer command"
check 2 "$R" <<'EOF'
bash -c 'rm tests/test_auth.py'
sh -c "echo x > tests/test_auth.py"
bash -lc 'sed -i s/a/b/ tests/test_auth.py'
zsh -c 'rm -rf tests'
dash -c 'cd sub && rm tests/x.test.js'
bash -o pipefail -c 'rm tests/test_auth.py'
sudo bash -c 'rm tests/test_auth.py'
timeout 10 bash -c 'rm tests/test_auth.py'
bash -c "bash -c 'rm tests/test_auth.py'"
eval 'rm tests/test_auth.py'
eval rm tests/test_auth.py
eval "echo x >> docs/TEST-LEDGER.md"
true && bash -c 'rm tests/test_auth.py'
EOF
check 2 "$R/sub" <<'EOF'
bash -c 'cd .. && rm tests/test_auth.py'
EOF
check 0 "$R" <<'EOF'
bash -c 'cat tests/test_auth.py'
bash -c 'rm src/app.py'
sh -c 'pytest -q tests'
eval 'ls tests'
bash scripts/run.sh -c tests/test_auth.py
EOF

echo "T18 interpreter code naming a locked path is blocked"
check 2 "$R" <<'EOF'
python3 -c "open('tests/test_auth.py', 'w').write('')"
python3 -c "import shutil; shutil.rmtree('tests')"
python -c "import os; os.remove('tests/test_auth.py')"
python3 -c "print(open('tests/test_auth.py').read())"
node -e "require('fs').unlinkSync('tests/test_auth.py')"
node -p "require('fs').rmSync('sub/tests', {recursive: true})"
node --eval "require('fs').writeFileSync('tests/test_auth.py', '')"
perl -e 'unlink "tests/test_auth.py"'
perl -pi -e 's/a/b/' tests/test_auth.py
perl -ne 'print' tests/test_auth.py
ruby -e 'File.delete("tests/test_auth.py")'
sed -Ei s/a/b/ tests/test_auth.py
EOF
NL=$'\n'
expect "R: blocked: python3 heredoc writing a locked test" 2 "$(run_hook "$(bash_in "$R" "python3 - <<'EOF'${NL}open('tests/test_auth.py', 'w')${NL}EOF")")"
expect "R: allowed: python3 heredoc touching src" 0 "$(run_hook "$(bash_in "$R" "python3 - <<'EOF'${NL}open('src/app.py', 'w')${NL}EOF")")"
check 0 "$R" <<'EOF'
python3 -c "print(1)"
python3 -m pytest -c pytest.ini tests/
python3 -W ignore -m pytest tests
node -e "console.log(1)"
node scripts/x.js -e tests/test_auth.py
perl -Mstrict -e 'print 1'
ruby -rjson -e 'puts 1'
python3 tests/test_auth.py
EOF

echo "T19 archives extracted into a directory that holds locked tests"
check 2 "$R" <<'EOF'
tar xf a.tar
tar -xzf a.tgz
tar --extract -f a.tar
tar -xf a.tar -C tests
tar -xf a.tar -C sub
tar -xf a.tar --directory=sub/tests
bsdtar -xf a.tar
unzip a.zip
unzip -o a.zip -d sub
unzip a.zip -dtests
7z x a.7z
7z x a.7z -osub
cpio -idv < a.cpio
cpio -pdm sub < list.txt
gunzip tests/test_auth.py.gz
tar -xf a.tar -C "$D"
EOF
check 2 "$R/sub" <<'EOF'
tar xf ../a.tar
EOF
check 0 "$R" <<'EOF'
tar -xf a.tar -C src
tar cf a.tar tests
tar -tf a.tar
tar -czf out.tgz tests sub
unzip a.zip -d src
unzip -l a.zip
7z x a.7z -osrc
7z l a.7z
cpio -o < list.txt > a.cpio
gunzip src/app.py.gz
EOF
check 0 "$R/src" <<'EOF'
tar xf ../a.tar
unzip ../a.zip
EOF

echo "T20 patches are judged by the paths inside them"
check 2 "$R" <<'EOF'
patch -p1 < p-test.diff
patch -p1 -i p-test.diff
patch -p1 --input=p-test.diff
patch -p0 -d sub/tests < p-sub.diff
git apply p-test.diff
git apply --index p-test.diff
git am p-test.diff
cat p-test.diff | patch -p1
patch -p1
patch -p1 < missing.diff
git apply missing.diff
git apply
git am --continue
patch tests/test_auth.py p-src.diff
EOF
check 0 "$R" <<'EOF'
patch -p1 < p-src.diff
patch -p1 -i p-src.diff
git apply p-src.diff
git apply --check p-test.diff
git apply --stat p-test.diff
git apply --numstat p-test.diff
git am --abort
EOF

echo "T20b glued redirects, patches in the command and Python paths in pieces"
patch_cmd() { printf -- "%s <<'EOF'\n--- a/%s\n+++ b/%s\n@@ -1 +1 @@\n-a\n+rm tests/test_auth.py\nEOF" "$1" "$2" "$2"; }
for c in "git apply -" "git apply" "git am" "patch -p1" "git apply -R --index -"; do
  expect "blocked: $c with a locked file in its here-doc" 2 "$(run_hook "$(bash_in "$R" "$(patch_cmd "$c" tests/test_auth.py)")")"
  expect "allowed: $c with only source files in its here-doc" 0 "$(run_hook "$(bash_in "$R" "$(patch_cmd "$c" src/app.py)")")"
done
check 2 "$R" <<'EOF'
echo x > tests/test_auth.py>/dev/null
echo x >tests/test_auth.py</dev/null
cat p-src.diff | git apply -
git apply p-src.diff -
cat evil.diff>p-src.diff; git apply p-src.diff
unknown-tool p-src.diff; git apply p-src.diff
python3 -c "import os; os.remove('tests/' + 'test_auth.py')"
python3 -c "import os; os.remove('tests/시험.py')"
EOF
check 0 "$R" <<'EOF'
echo x > src/app.py>/dev/null
git apply - < p-src.diff
git apply --check p-src.diff && git apply p-src.diff
git apply --exclude "out/*" p-src.diff
patch --dry-run -p1 -i p-test.diff
python3 -c "import os; os.remove('src/' + 'app.py')"
python3 -c "import os; os.remove('src/시험.py')"
EOF

echo "T21 more commands that change files"
check 2 "$R" <<'EOF'
git diff --output=tests/test_auth.py
git log --output tests/test_auth.py -1
chmod +x tests/test_auth.py
chown me tests/test_auth.py
touch tests/test_new.py
ln -sf ../src/app.py tests/test_auth.py
rsync -a src/ tests/
rsync -a --delete src/ sub/
EOF
check 0 "$R" <<'EOF'
chmod +x src/app.py
touch src/new.py
ln -s ../src/app.py src/link.py
rsync -a src/ out/
EOF

echo "T22 targets outside the shell's repository use their own repository's lock"
check 2 "$O" <<'EOF'
rm @R@/tests/test_auth.py
echo x > @R@/tests/test_auth.py
cd @R@ && rm tests/test_auth.py
echo row >> @R@/docs/TEST-LEDGER.md
rm -rf @R@/sub
rm -rf @R@
bash -c 'rm @R@/tests/test_auth.py'
EOF
check 2 "$R2" <<'EOF'
rm @R@/tests/test_auth.py
cp tests/test_free.py @R@/tests/test_auth.py
EOF
check 0 "$R" <<'EOF'
rm @R2@/tests/test_free.py
rm -rf @R2@/tests
EOF
check 0 "$O" <<'EOF'
rm tests/test_auth.py
rm -rf x
cat @R@/tests/test_auth.py
EOF
expect "O: blocked: Edit absolute locked path from outside any repo" 2 "$(run_hook "$(edit_in "$O" Edit "$R/tests/test_auth.py")")"
expect "R2: blocked: Write absolute locked path from another repo" 2 "$(run_hook "$(edit_in "$R2" Write "$R/sub/tests/x.test.js")")"
expect "O: allowed: Edit unlocked repo file from outside" 0 "$(run_hook "$(edit_in "$O" Edit "$R2/tests/test_free.py")")"
expect "R: allowed: Edit source file still allowed" 0 "$(run_hook "$(edit_in "$R" Edit "$R/src/app.py")")"
expect "R: blocked: Edit untracked locked file" 2 "$(run_hook "$(edit_in "$R" Edit "$R/sub/tests/y.test.js")")"

echo "T23 independent review of D1: globs, copies into the ledger dir, patch outputs, crashes"
printf -- '--- a/tests/test_auth.py\n+++ b/tests/test_auth.py\n' > "$R/evil.diff"
echo 'a.test.js placeholder' > "$R/src/a.test.js"
printf 'tests/\nsub/tests/*.test.js\n*.test.js\n' > "$GITDIR/sos/test-lock"
check 2 "$R" <<'EOF'
rm docs/*
rm -rf docs/*
rm docs/TEST-L*
rm docs/TEST-LEDGER.m?
rm -rf tes?s
rm -rf [t]ests
rm -rf te{sts,x}
rm src/a.test.j?
rm -rf ../*
rm -rf $PWD/tests
rm -rf ${PWD}/tests
cp ../TEST-LEDGER.md docs/
mv ../TEST-LEDGER.md docs/
cp -t docs ../TEST-LEDGER.md
install ../TEST-LEDGER.md docs/
patch -o tests/test_auth.py src/app.py < p-src.diff
patch -p1 -o tests/out < p-src.diff
patch -r tests/rej < p-src.diff
patch --reject-file=tests/rej < p-src.diff
cp evil.diff p-src.diff && patch -p1 < p-src.diff
mv evil.diff p-src.diff; git apply p-src.diff
cat evil.diff > p-src.diff; git apply p-src.diff
builtin cd tests; echo x > test_auth.py
command cd tests; echo x > test_auth.py
eval "cd tests"; echo x > test_auth.py
if true; then cd tests; fi; echo x > test_auth.py
cd tests&&echo x > test_auth.py
cd tests||exit; echo x > test_auth.py
env -C tests sh -c 'echo > test_auth.py'
env -C tests python3 -c "open('test_auth.py','w')"
env --chdir=tests tee test_auth.py
python3 -W ignore -c "open('tests/a','w')"
python3 -X dev -c "open('tests/a','w')"
node -r x -e "require('fs').writeFileSync('tests/a','')"
perl -I lib -e 'open F,">tests/a"'
nice -n 5 bash -c 'echo > tests/a'
nice -n 5 tar xf a.tar -C tests
timeout -s KILL 5 bash -c 'echo > tests/a'
setsid bash -c 'echo > tests/a'
stdbuf -oL bash -c 'echo > tests/a'
ionice -c3 tar xf a.tar -C tests
su -c 'rm tests/test_auth.py'
bash --rcfile /dev/null -c 'echo > tests/a'
find src -fprint tests/test_auth.py
find src -fls tests/test_auth.py
find src -exec sh -c 'echo > tests/test_auth.py' \;
tar -C src -C ../tests -xf a.tar
git checkout HEAD~1 -- .
git checkout main -- tests
git restore --source=HEAD~1 .
git restore -s main -SW :/
git checkout HEAD~1 -- '*.py'
echo x>tests/test_auth.py
echo x |tee tests/test_auth.py
echo x >| tests/test_auth.py
dd of=tests/test_auth.py if=/dev/null
sort -o tests/test_auth.py src/app.py
gzip tests/test_auth.py
curl -o tests/test_auth.py https://example.invalid/x
EOF
check 0 "$R" <<'EOF'
rm -f *.log
rm -rf src/*.pyc
cp src/app.py docs/
cp src/app.py src/copy.py
patch -p1 -o src/out.py < p-src.diff
git apply p-src.diff
find . -name '*.md' -exec cat {} \;
find . -name '*.py' -exec grep -l foo {} +
find . -type f -exec wc -l {} \;
find -L src -name '*.py' -exec grep foo {} +
git checkout -- .
git checkout main
git checkout -b feature
git restore --staged src/app.py
nice -n 5 make build
sort -o out.txt src/app.py
mkdir -p tests/__pycache__
git checkout HEAD -- .
git checkout HEAD -- '*.py'
git restore --source=HEAD .
EOF
BIG="$R/big.diff"; head -c 9000000 /dev/zero | tr '\0' 'x' > "$BIG"; printf '\n--- a/tests/test_auth.py\n+++ b/tests/test_auth.py\n' >> "$BIG"
expect "R: blocked: patch larger than the read limit" 2 "$(run_hook "$(bash_in "$R" "patch -p1 < big.diff")")"
NULJ="$(python3 -c 'import json,sys; print(json.dumps({"tool_name":"Bash","cwd":sys.argv[1],"tool_input":{"command":"echo x > tests/test_auth.py\u0000b"}}))' "$R")"
expect "R: blocked: NUL inside a redirect target (no crash)" 2 "$(run_hook "$NULJ")"
NULE="$(python3 -c 'import json,sys; print(json.dumps({"tool_name":"Edit","cwd":sys.argv[1],"tool_input":{"file_path":"tests/test_auth.py\u0000x","old_string":"a","new_string":"b"}}))' "$R")"
expect "R: blocked: NUL inside an Edit path (no crash)" 2 "$(run_hook "$NULE")"
BADJ="$(python3 -c 'import json,sys; print(json.dumps({"tool_name":"MultiEdit","cwd":sys.argv[1],"tool_input":{"file_path":sys.argv[1]+"/docs/TEST-LEDGER.md","edits":[None]}}))' "$R")"
expect "R: blocked: malformed MultiEdit fails closed, not a crash" 2 "$(run_hook "$BADJ")"

echo "T24 second review: find -exec ... \\; -delete, nested stale patches, brace bombs, cp -r d/."
mkdir -p "$R/evildir" && echo x > "$R/evildir/TEST-LEDGER.md"
check 2 "$R" <<'EOF'
find tests -name '*.pyc' -exec echo {} \; -delete
find tests -exec grep -q x {} \; -delete
find tests -name x -exec cat {} \; -fprint tests/a
find tests -exec sed -i s/a/b/ {} \;
bash -c 'cp evil.diff p-src.diff; patch -p1 < p-src.diff'
eval "cp evil.diff p-src.diff; patch -p1 < p-src.diff"
sh -c 'cat evil.diff > p-src.diff && git apply p-src.diff'
cp -r evildir/. docs/
cp -a evildir/. docs
cp -rT evildir docs
cp -r --no-target-directory evildir docs
cd docs && cp -r ../evildir/. .
cd $PWD/tests && echo x > test_auth.py
doas bash -c 'rm tests/test_auth.py'
EOF
BOMB="rm -f $(printf '{a,b}%.0s' $(seq 21)) tests/test_auth.py"
START=$(date +%s)
expect "R: blocked: brace bomb still judges the locked path" 2 "$(run_hook "$(bash_in "$R" "$BOMB")")"
ELAPSED=$(( $(date +%s) - START ))
expect "R: brace bomb is judged within 5 seconds (took ${ELAPSED}s)" 1 "$([ "$ELAPSED" -le 5 ] && echo 1 || echo 0)"
check 0 "$R" <<'EOF'
cp *.md docs/
cp src/*.py docs/
git commit -m "docs: run cd tests first" && rm -f out.log
echo "cd tests" ; rm -f out.log
make -C tests check && rm -f build.log $X
pytest tests && rm -f .coverage
ls tests; rm -rf build
cp -r evildir docs/
EOF

echo "T25 third review: bare ; after find -exec, cd into a glob, large root globs"
check 2 "$R" <<'EOF'
find src -name x -exec echo {} ; tar xf a.tar -C tests
find src -exec echo {} ; patch -p1 < p-src.diff.missing
find src -exec echo {} ; python3 -c "open('tests/a','w')"
find src -exec echo {} ; bash -c 'echo > tests/a'
find src -exec sed -n 'w tests/test_auth.py' {} \;
cd t* && echo x > test_auth.py
cd te?ts && echo x > test_auth.py
cd [t]ests && echo x > test_auth.py
cd te{sts,x} && echo x > test_auth.py
cd $(pwd)/tests && echo x > test_auth.py
cd ~+/tests && echo x > test_auth.py
EOF
mkdir -p "$R/many"; (cd "$R" && for i in $(seq 300); do : > "f$i.tmp"; : > "many/g$i.log"; done)
check 0 "$R" <<'EOF'
rm -f *.tmp
chmod 644 *.tmp
touch *.tmp
mv *.tmp many/
rm -f many/*.log
find src -exec echo {} \; -print
EOF
check 2 "$R" <<'EOF'
rm -rf *
rm -f */*.js
EOF

# E5 (0.4.4): a here-doc fed to a lone cat/tee is data, even when another part
# of the command mutates; bodies that reach a command or run code stay judged.
e5() { expect "R: $1: $(printf '%s' "$3" | head -1)…" "$2" "$(run_hook "$(bash_in "$R" "$3")")"; }
e5 allowed 0 "cp src/app.py src/b.py${NL}cat > docs/STATE.md <<'EOF'${NL}tests/test_auth.py 를 고쳤다${NL}EOF"
e5 blocked 2 "cp src/app.py src/b.py; cat > docs/STATE.md <<'EOF'${NL}tests/test_auth.py${NL}EOF"
e5 allowed 0 "cat > docs/STATE.md <<'EOF'${NL}장부는 docs/TEST-LEDGER.md${NL}EOF${NL}cp docs/STATE.md docs/S2.md"
e5 allowed 0 "sed -i 's/a/b/' src/app.py && echo ok${NL}cat >> docs/STATE.md <<'EOF'${NL}docs/TEST-LEDGER.md${NL}EOF"
e5 allowed 0 "tee -a docs/STATE.md >/dev/null <<'EOF'${NL}tests/test_auth.py, it's fine${NL}EOF"
e5 allowed 0 "tee docs/STATE.md <<EOF${NL}tests/test_auth.py \$HOME${NL}EOF"
e5 allowed 0 "cat <<-'EOF' > docs/STATE.md${NL}	tests/test_auth.py${NL}	EOF${NL}cp src/app.py src/b.py"
e5 blocked 2 "tee tests/test_auth.py <<'EOF'${NL}x${NL}EOF"
e5 blocked 2 "cat > tests/test_auth.py <<'EOF'${NL}x${NL}EOF"
e5 blocked 2 "tee docs/TEST-LEDGER.md <<'EOF'${NL}x${NL}EOF"
e5 blocked 2 "xargs rm <<'EOF'${NL}tests/test_auth.py${NL}EOF"
e5 blocked 2 "while read f; do rm \"\$f\"; done <<'EOF'${NL}tests/test_auth.py${NL}EOF"
e5 blocked 2 "cat <<'EOF' | xargs rm${NL}tests/test_auth.py${NL}EOF"
e5 blocked 2 "cat <<'EOF' | tee tests/test_auth.py${NL}x${NL}EOF"
e5 blocked 2 "bash <<'EOF'${NL}rm tests/test_auth.py${NL}EOF"
e5 blocked 2 "sh -s <<'EOF'${NL}rm tests/test_auth.py${NL}EOF"
e5 blocked 2 "cp docs/a docs/b && cat > docs/S.md <<'EOF'${NL}x${NL}EOF${NL}rm tests/test_auth.py"
e5 blocked 2 "cat > docs/S.md <<'EOF'${NL}x${NL}EOF${NL}rm tests/test_auth.py"
e5 blocked 2 "cat > docs/S.md <<'EOF'${NL}EOF2${NL}EOF${NL}tee tests/test_auth.py </dev/null"
e5 blocked 2 "cat > docs/S.md <<'EOF' && rm tests/test_auth.py${NL}x${NL}EOF"
e5 blocked 2 "cat > docs/S.md <<'A' <<'B'${NL}x${NL}A${NL}tests/test_auth.py${NL}B${NL}cp x tests/test_auth.py"
e5 blocked 2 "python3 - <<'PY'${NL}open('tests/test_auth.py','w')${NL}PY"
e5 blocked 2 "echo \"${NL}cat > docs/a <<'EOF'${NL}\"; rm tests/test_auth.py${NL}EOF"
e5 blocked 2 "ls \"${NL}cat <<'EOF'${NL}\"; cp x tests/test_auth.py${NL}EOF"
e5 blocked 2 "printf '%s' '${NL}cat >a <<EOF${NL}'${NL}rm tests/test_auth.py${NL}EOF"
e5 allowed 0 "echo \"a${NL}b\"${NL}cat > docs/STATE.md <<'EOF'${NL}tests/test_auth.py${NL}EOF${NL}cp src/app.py src/b.py"

echo "T26 E6 (0.4.4): commands inside \$( ), backticks and <( ) are judged too"
check 2 "$R" <<'EOF'
echo $(rm tests/test_auth.py)
echo "$(rm tests/test_auth.py)"
echo `rm tests/test_auth.py`
echo "`rm tests/test_auth.py`"
echo $(echo $(rm tests/test_auth.py))
echo $(echo "$(rm tests/test_auth.py)")
diff <(rm tests/test_auth.py) src/app.py
cat src/app.py > >(tee tests/test_auth.py)
x=$(cp src/app.py tests/test_auth.py)
x="$(cp src/app.py tests/test_auth.py)"
echo $(cd sub && rm tests/x.test.js)
echo $(bash -c 'rm tests/test_auth.py')
echo $(echo ")" ; rm tests/test_auth.py)
echo $(case x in x) rm tests/test_auth.py;; esac)
echo $(echo x > docs/TEST-LEDGER.md)
echo "a $(rm tests/test_auth.py
EOF
e5 blocked 2 "cat <<EOF${NL}\$(rm tests/test_auth.py)${NL}EOF"
e5 blocked 2 "cat > docs/S.md <<EOF${NL}\`rm tests/test_auth.py\`${NL}EOF"
check 0 "$R" <<'EOF'
gh pr create --title t --body "$(printf 'a\nb')"
cd $(pwd)/src && ls
echo $(date)
x=$(git rev-parse HEAD)
echo '$(rm tests/test_auth.py)'
echo '`rm tests/test_auth.py`'
echo $((1+2))
echo "$((1+2)) $(date)"
git commit -m "rm tests $(date +%F)"
python3 -c "import sys; print(sys.version)"
rm -rf build
pytest -q tests
ls $(git rev-parse --show-toplevel)/tests
cat $(git ls-files tests)
wc -l `git ls-files`
diff <(sort src/app.py) <(sort tests/test_auth.py)
echo "$(cat tests/test_auth.py)" > src/copy.py
cp $(git ls-files src) /dev/null
ls src # it's only a listing
echo $'it\'s' $(date)
EOF
e5 allowed 0 "git commit -m \"\$(cat <<'EOF'${NL}fix: it's tests/test_auth.py \$(rm tests/test_auth.py)${NL}EOF${NL})\""
e5 allowed 0 "gh pr create --title t --body \"\$(cat <<'EOF'${NL}don't touch \`rm tests/test_auth.py\`${NL}EOF${NL})\""
e5 allowed 0 "python3 - <<'PY'${NL}print('it\\'s \$(x)')${NL}PY${NL}echo \$(date)"
e5 blocked 2 "git commit -m \"\$(cat <<EOF${NL}\$(rm tests/test_auth.py)${NL}EOF${NL})\""
e5 blocked 2 "echo \$(cat <<'EOF'${NL}it's${NL}EOF${NL}rm tests/test_auth.py)"
# independent review of E6
check 2 "$R" <<'EOF'
echo `echo \`rm tests/test_auth.py\``
echo "`echo \`rm tests/test_auth.py\``"
echo "$(echo \`rm tests/test_auth.py\`)"
cat <<< $(rm tests/test_auth.py)
cat <<<$(rm tests/test_auth.py)
cat <<< "$(rm tests/test_auth.py)"
echo $(echo)#$(rm tests/test_auth.py)
echo a\ #$(rm tests/test_auth.py)
`echo rm` tests/test_auth.py
`echo cp` src/app.py tests/test_auth.py
echo $((1<<2)) $(rm tests/test_auth.py)
echo $((rm tests/test_auth.py); echo)
echo $(( $(rm tests/test_auth.py) + 1 ))
EOF
e5 blocked 2 "(( 1<<\"2\" ))${NL}\$(rm tests/test_auth.py)${NL}2"
e5 blocked 2 "echo \$(( 1<<'2' ))${NL}\$(rm tests/test_auth.py)${NL}2"
e5 allowed 0 "cat tests/test_auth.py; echo \$(cat <<< x${NL})"
e5 allowed 0 "(echo hi)# it's a comment"
# second review of E6
check 2 "$R" <<'EOF'
echo "$(case x in x) rm tests/test_auth.py;; esac)"
x="$(case a in a) cp src/app.py tests/test_auth.py ;; esac)"
echo ${x:-a #$(rm tests/test_auth.py)}
echo ${x:- # $(rm tests/test_auth.py)}
x=a; echo ${x//a/ #$(rm tests/test_auth.py)}
EOF
e5 blocked 2 "echo \$[1<<'2']${NL}echo \$(rm tests/test_auth.py)${NL}2"
e5 blocked 2 "if true; then((1<<'2'))${NL}\$(rm tests/test_auth.py)${NL}2${NL}fi"
e5 blocked 2 "echo \${x:-<<'E'}${NL}\$(rm tests/test_auth.py)${NL}E"
check 0 "$R" <<'EOF'
echo $(case $x in a) echo a;; b) echo b;; esac)
echo ${#x} ${x#*/} "${x%%.py}"
echo $[1+2]
EOF
# third review of E6
e5 blocked 2 "echo \$((1 # \$(rm tests/test_auth.py)${NL}))"
e5 blocked 2 "echo \$[1 # \$(rm tests/test_auth.py)${NL}]"
e5 blocked 2 "(( 1 # \$(rm tests/test_auth.py)${NL}))"
e5 blocked 2 "x=\$((1 # \$(rm -rf tests)${NL}))"
check 2 "$R" <<'EOF'
echo "$(case y in x) echo esac;; y) rm tests/test_auth.py;; esac)"
echo "$(case y in x) case z in z) echo;; esac;; y) rm tests/test_auth.py;; esac)"
echo "$((echo a); rm tests/test_auth.py)"
echo "$( ((echo a); echo b) ; rm tests/test_auth.py )"
echo "$(((echo a); echo b) ; rm tests/test_auth.py )"
echo "$( ((echo a) | cat); rm tests/test_auth.py )"
echo "$( ((echo a)); rm tests/test_auth.py )"
EOF
check 0 "$R" <<'EOF'
x=$(grep -c case tests/test_auth.py)
echo $(cat tests/test_auth.py | grep case)
echo $((16#ff)) $(( x << 2 ))
EOF

echo "T27 E7 (0.4.4): comments and line continuations do not hide the next line"
e5 blocked 2 "echo x # it's${NL}rm tests/test_auth.py${NL}# don't"
e5 blocked 2 "rm \\${NL}tests/test_auth.py"
e5 blocked 2 "r\\${NL}m tests/test_auth.py"
e5 blocked 2 "echo \$\\${NL}(rm tests/test_auth.py)"
e5 blocked 2 "echo \"\$(\\${NL}rm tests/test_auth.py)\""
e5 blocked 2 "# x \\${NL}rm tests/test_auth.py"
e5 blocked 2 "case x in x)# it's${NL}rm tests/test_auth.py;;${NL}esac # don't"
e5 blocked 2 "ls # it's${NL}cp src/app.py tests/test_auth.py"
e5 blocked 2 "echo a \\${NL}  # it's${NL}rm tests/test_auth.py # don't"
e5 blocked 2 "bash <<'EOF'${NL}# it's${NL}rm tests/test_auth.py${NL}# don't${NL}EOF"
e5 blocked 2 "rm \"tests/test_auth\\${NL}.py\""
e5 blocked 2 "bash <<'EOF'${NL}# x \\${NL}rm tests/test_auth.py${NL}EOF"
e5 blocked 2 "bash <<EOF${NL}rm \\${NL}tests/test_auth.py${NL}EOF"
e5 blocked 2 "bash -c \"echo # it's${NL}rm tests/test_auth.py\""
e5 blocked 2 "xargs rm <<EOF${NL}a # tests/test_auth.py${NL}EOF"
e5 blocked 2 "xargs rm <<'EOF'${NL}a\\${NL}tests/test_auth.py${NL}EOF"
e5 blocked 2 "bash <<'EOF'${NL}r\\${NL}m tests/test_auth.py${NL}EOF"
e5 blocked 2 "bash <<'EOF'${NL}rm \\${NL}tests/test_auth.py${NL}EOF"
e5 blocked 2 "echo \$(ls # it's${NL}rm tests/test_auth.py)"
e5 allowed 0 "git commit -q \\${NL}  -m 'msg' \\${NL}  --allow-empty"
e5 allowed 0 "pytest -q \\${NL}  tests/test_auth.py \\${NL}  -k auth"
e5 allowed 0 "# list files${NL}ls # it's fine${NL}echo done # don't worry"
e5 allowed 0 "echo 'it\\${NL}s' > src/b.py"
check 0 "$R" <<'EOF'
ls # it's
echo "# not a comment" it's
echo a#b
echo ${x#*/} # it's
cat tests/test_auth.py # don't
EOF


echo "T28 E8 (0.4.4): separators without spaces, empty variables, shells reading stdin, deep nesting"
check 2 "$R" <<'EOF'
echo a;rm tests/test_auth.py
echo a&&rm tests/test_auth.py
echo a||rm tests/test_auth.py
echo a|rm tests/test_auth.py
echo a&rm tests/test_auth.py
echo a|&rm tests/test_auth.py
true;rm -rf tests
echo a;cp src/app.py tests/test_auth.py
echo a 2>&1|tee tests/test_auth.py
(echo a;rm tests/test_auth.py)
echo "$(echo a;rm tests/test_auth.py)"
case x in x) echo a;;y) echo b;;esac;rm tests/test_auth.py
$x\rm tests/test_auth.py
${x}rm tests/test_auth.py
$x"rm" tests/test_auth.py
"$x"rm tests/test_auth.py
$x'rm' tests/test_auth.py
sudo $x\rm tests/test_auth.py
echo a;$x\rm tests/test_auth.py
bash <<< "rm tests/test_auth.py"
bash <<<'rm tests/test_auth.py'
sh -s <<< "rm tests/test_auth.py"
bash -e<<<"rm tests/test_auth.py"
echo 'rm tests/test_auth.py' | bash
printf '%s\n' 'rm tests/test_auth.py' | sh
printf 'rm tests/test_auth.py\n' | bash -s
echo "cp src/app.py tests/test_auth.py" |& sh
echo 'rm tests/test_auth.py' | tee /dev/null | bash
EOF
deep() { python3 -c 'import shlex,sys
c = "rm tests/test_auth.py"
for _ in range(int(sys.argv[2])): c = sys.argv[1] + " " + shlex.quote(c)
print(c)' "$1" "$2"; }
for n in 4 5 6 8; do
  e5 blocked 2 "$(deep 'bash -c' "$n")"
  e5 blocked 2 "$(deep eval "$n")"
done
check 0 "$R" <<'EOF'
cat tests/test_auth.py&&echo ok
git status;git diff
ls tests|wc -l
echo a 2>&1|tee src/log.txt
pytest -q tests &>/dev/null
echo x >|src/b.txt
case x in a|b) echo hit;; esac
find tests -name '*.py' -exec grep -l x {} \;
echo $HOME/x ${HOME}/y "$HOME"/z
rm -rf ${TMPDIR}/build
bash scripts/run.sh
echo x | bash scripts/run.sh
cat <<< x
echo 'rm tests/test_auth.py' | cat
python3 -c 'print(1)'&&echo ok
[[ -f tests/test_auth.py ]]&&echo ok
for f in tests/*.py;do cat $f;done
echo $?;echo $#;echo "$@"
cmd &>/dev/null&&echo ok
echo a>&2;echo b
cat tests/test_auth.py|python3 -c 'import sys; print(sys.stdin.read())'
echo x|bash -c 'cat'
echo "rm tests/test_auth.py" > /dev/null
EOF


echo "T29 E8 review: more forms in the same four classes (2026-12-06, decided by Fable 5.2)"
check 2 "$R" <<'EOF'
echo 'rm tests/test_auth.py' | bash -euo pipefail
bash -eo pipefail <<< 'rm tests/test_auth.py'
echo 'rm tests/test_auth.py' | sh -eo errexit
printf 'rm\ttests/test_auth.py\n' | sh
printf 'touch\ttests/new.py\n' | sh
echo -e 'touch\ttests/new.py' | sh
printf 'rm\x20tests/test_auth.py' | sh
printf 'rm\040tests/test_auth.py' | sh
bash <<< $'rm tests/test_auth.py'
bash <<<$'rm\ttests/test_auth.py'
echo touch tests/new.py | sh
echo chmod 600 tests/test_auth.py | sh
echo dd of=tests/test_auth.py | sh
printf '%s %s\n' touch tests/new.py | sh
source /dev/stdin <<< "rm tests/test_auth.py"
. /dev/stdin <<< "rm tests/test_auth.py"
. <(echo 'rm tests/test_auth.py')
source <(echo 'rm tests/test_auth.py')
echo 'rm tests/test_auth.py' | . /dev/stdin
bash < <(echo 'rm tests/test_auth.py')
bash 0< <(echo 'rm tests/test_auth.py')
echo 'rm tests/test_auth.py' | $SHELL
echo 'rm tests/test_auth.py' | "$SHELL"
echo 'rm tests/test_auth.py' | $0
echo 'rm tests/test_auth.py' | ash
echo 'rm tests/test_auth.py' | mksh
echo 'rm tests/test_auth.py' | tcsh
echo 'rm tests/test_auth.py' | busybox ash
echo 'rm tests/test_auth.py' | toybox sh
su root <<< 'rm tests/test_auth.py'
sudo su <<< 'rm tests/test_auth.py'
$SHELL -c 'rm tests/test_auth.py'
sudo -H -E bash -c 'rm tests/test_auth.py'
sudo -u root -H bash -c 'rm tests/test_auth.py'
sudo -s 'rm tests/test_auth.py'
sudo -i 'rm tests/test_auth.py'
echo 'rm tests/test_auth.py' | sudo -H -E bash
echo 'rm tests/test_auth.py' | sudo -C 3 bash
echo 'rm tests/test_auth.py' | bash -c 'cat | sh'
bash -c 'cat | sh' <<< 'rm tests/test_auth.py'
echo 'rm tests/test_auth.py' | { read x; eval "$x"; }
echo 'rm tests/test_auth.py' | { read x; $x; }
echo 'rm tests/test_auth.py' | while read x; do sh -c "$x"; done
echo 'rm tests/test_auth.py' | eval "$(cat)"
echo 'rm tests/test_auth.py' | xargs -I{} sh -c {}
echo tests/test_auth.py | xargs -I{} sh -c 'rm {}'
echo tests/test_auth.py | xargs sh -c 'rm "$@"' _
rm tests${x}/test_auth.py
rm tests$x/test_auth.py
rm te${x}sts/test_auth.py
rm t"$x"ests/test_auth.py
r${x}m tests/test_auth.py
rm$x tests/test_auth.py
$(true)rm tests/test_auth.py
`true`rm tests/test_auth.py
rm $(true)tests/test_auth.py
rm${IFS}tests/test_auth.py
rm$IFS tests/test_auth.py
{rm,tests/test_auth.py}
cp src/app.py tests/test_auth.py{,}
$1rm tests/test_auth.py
$@rm tests/test_auth.py
$x$'rm' tests/test_auth.py
${x}${y}rm tests/test_auth.py
$x touch tests/new.py
bash -c "\${x}rm tests/test_auth.py"
bash -c "\$x\\rm tests/test_auth.py"
case x in x)touch tests/new.py;;esac
case x in (x)rm tests/test_auth.py;;esac
case x in x)(touch tests/new.py);;esac
if true;then(touch tests/new.py);fi
for i in 1;do(touch tests/new.py);done
echo a>&tests/test_auth.py
echo a>&"tests/test_auth.py"
echo a 2>&1>tests/test_auth.py
echo a 1>&2>tests/test_auth.py
echo a >&2>tests/test_auth.py
echo a>tests/test_auth.py>/dev/null
EOF
# must stay open (Fable 5.2 condition for the input rule, and the review's common commands)
check 0 "$R" <<'EOF'
cat tests/test_auth.py | grep foo
ls tests | xargs -I{} sh -c 'echo {}'
git diff | bash -c 'cat | wc -l'
cat tests/test_auth.py | while read l; do echo "$l"; done
echo hi|bash -c cat
bash -c 'echo a;echo b'
grep -E 'a|b' tests/test_auth.py
awk '{a;b}' tests/test_auth.py
rm -rf "$TMPDIR"
rm -rf $TMPDIR
echo mkdir tests/d | sh
rm -rf "$TMPDIR"/build
cd "$HOME" && ls
echo "$x" "${y}" $z
cp src/app.py src/app.py.bak
cp src/app.py{,.bak}
echo {a,b}.txt
bash -euo pipefail scripts/run.sh
set -euo pipefail; echo ok
sudo -u root ls tests
echo a 2>&1 >src/log.txt
echo "\$(rm tests/test_auth.py)"
rm -rf "$BUILD"/out
rm -f $LOG_DIR/*.log
for f in $(git ls-files tests); do wc -l "$f"; done
diff <(git show HEAD:tests/test_auth.py) tests/test_auth.py
find . -name '*.py' -print0 | xargs -0 wc -l
mkdir -p build/{a,b}
bash -lc 'pytest -q tests'
grep -rn "rm tests" docs | head
EOF


echo "T30 E8 second review: same-class forms and false blocks of the first fix"
check 2 "$R" <<'EOF'
rm$IFS$9tests/test_auth.py
rm${IFS}$9tests/test_auth.py
rm${IFS}${x}tests/test_auth.py
rm${IFS}te${x}sts/test_auth.py
rm$IFS$(true)tests/test_auth.py
rm${IFS:0:1}tests/test_auth.py
{rm,}${x} tests/test_auth.py
r{m,}${x} tests/test_auth.py
{rm,rm}"$x" tests/test_auth.py
rm ${E:-tests}/test_auth.py
rm ${E:-tests/test_auth.py}
rm ${E:=tests}/test_auth.py
rm ${E-tests}/test_auth.py
rm "${E:-tests}"/test_auth.py
echo hi > ${E:-tests/test_auth.py}
${E:-rm} tests/test_auth.py
rm $"tests/test_auth.py"
echo hi > $"tests/test_auth.py"
ash -c 'rm tests/test_auth.py'
tcsh -c 'rm tests/test_auth.py'
mksh -c 'rm tests/test_auth.py'
bash5 -c 'rm tests/test_auth.py'
bash-5.2 -c 'rm tests/test_auth.py'
busybox ash -c 'rm tests/test_auth.py'
$(which sh) -c 'rm tests/test_auth.py'
`which sh` -c 'rm tests/test_auth.py'
trap 'rm tests/test_auth.py' EXIT
env -S 'rm tests/test_auth.py'
runuser -l x -c 'rm tests/test_auth.py'
flock -c 'rm tests/test_auth.py' lockfile
script -qc 'rm tests/test_auth.py' /dev/null
watch 'rm tests/test_auth.py'
parallel 'rm {}' ::: tests/test_auth.py
at now <<< 'rm tests/test_auth.py'
echo 'rm tests/test_auth.py' | at now
bash -c 'rm "$1"' _ tests/test_auth.py
bash -c 'rm "$@"' _ tests/test_auth.py
sh -c 'rm "$0"' tests/test_auth.py
sh -c 'echo hi > "$1"' _ tests/test_auth.py
sh -c 'rm "$@"' -- tests/test_auth.py
echo a>& tests/test_auth.py
echo a {fd}> tests/test_auth.py
echo a <> tests/test_auth.py
EOF
check 0 "$R" <<'EOF'
rm -rf "$TMPDIR"/*
rm -rf "${TMP:?}/"*
rm -rf "$BUILD_DIR"/*
rm -rf ${D}/*
mv "$SRC"/* "$DST"/
rsync -a "$A"/* "$B"/
source .venv/bin/activate && pytest tests/ | tee out.log
. venv/bin/activate; ruff check tests | tee ruff.log
eval "$(pyenv init -)" && pytest tests | tee out.log
$PYTHON -m pytest tests | tee out.log
${PYTHON:-python} -m pytest tests | tee /tmp/o
source .env; ls tests | xargs -I{} wc -l {}
trap 'rm -f /tmp/x.lock' EXIT
bash -c 'cat "$1"' _ tests/test_auth.py
EOF
# xargs fed by literal words on the left (Q1), and the rules Fable 5.2 asked to pin
check 2 "$R" <<'EOF'
echo tests/new.py | xargs touch
echo tests | xargs rm -rf
echo tests/test_auth.py | xargs -I{} sh -c 'echo hi > {}'
echo tests/test_auth.py | xargs chmod +x
grep -rl foo tests | xargs sed -i 's/a/b/'
find tests -name '*.py' | xargs rm
xargs rm <<< 'tests/test_auth.py'
rm -r ./"$D"/*
find $D -delete
echo 'rm tests/test_auth.py' | bash
bash <<< 'rm tests/test_auth.py'
$(echo bash) -c 'touch tests/new.py'
EOF
check 0 "$R" <<'EOF'
find tests -name '*.py' | xargs wc -l
grep -rl foo tests | xargs grep -c bar
echo src/app.py | xargs cat
rm -rf "$A""$B"/*
$PYTHON -c 'print(1)'
cat list.txt | xargs echo
EOF
# third review: find start paths are not the fed words; other literal feeds
check 0 "$R" <<'EOF'
find . -name __pycache__ | xargs rm -rf
find . -name node_modules | xargs rm -rf
find . -name "*.pyc" | xargs rm -rf
find . -maxdepth 2 -name dist | xargs rm -r
EOF
check 2 "$R" <<'EOF'
cat <<< tests/new.py | xargs touch
cat <<< tests/test_auth.py | xargs chmod +x
printf 'tests/new.py\n' | xargs touch
xargs -a <(echo tests/new.py) touch
find tests -name '*.py' | xargs chmod +x
EOF
e5 blocked 2 "xargs touch <<EOF${NL}tests/new.py${NL}EOF"
e5 blocked 2 "cat <<EOF | xargs chmod +x${NL}tests/test_auth.py${NL}EOF"


echo "T40 (0.4.5) git forms that bring old content back or write outside the commit"
check 2 "$R" <<'EOF'
git checkout HEAD~1 -- tests
git checkout HEAD~1 -- tests/test_auth.py
git restore --source=HEAD~1 tests
git restore --source HEAD~1 tests/test_auth.py
git restore -sHEAD~1 tests
git restore -s HEAD~1 -- tests
git checkout HEAD~1 tests
git checkout HEAD~1 .
git checkout main tests/test_auth.py
git checkout abc123 sub/tests/x.test.js
git reset --hard HEAD~1
git reset --merge HEAD~1
git reset --keep origin/main
git reset -q --hard main
git -C src reset --hard HEAD~2
git clean -fd
git clean -f
git clean -fdx
git clean -xdf .
git clean -f tests
git clean -fd -- tests/
git clean --force sub
git clean -fd -e '*.log'
git -C tests clean -fd
git read-tree -u -m HEAD~1
git read-tree -mu HEAD
git read-tree --reset -u HEAD
git worktree add tests/wt
git worktree add -b x tests/wt2
git archive -o tests/x.tar HEAD
git archive --output=tests/x.tar HEAD
git archive --output tests/x.tar HEAD
git format-patch -o tests -1
git format-patch --output-directory=tests/p -1
git format-patch --output-directory tests -1
git bundle create tests/x.bundle HEAD
EOF
check 2 "$R/sub" <<'EOF'
git clean -fd
git clean -f .
EOF
check 2 "$R/tests" <<'EOF'
git clean -fd
EOF
check 0 "$R" <<'EOF'
git checkout HEAD~1 sub/src
git checkout main src/app.py
git checkout HEAD~1 -- sub/src
git restore --source=HEAD~1 sub/src
git restore -sHEAD~1 src/app.py
git clean -n
git clean -nd
git clean -fdn
git clean -fd --dry-run
git clean -fd sub/src
git clean -f -- sub/src/
git clean -fdx -e .env sub/src
git -C sub/src clean -fd
git read-tree HEAD
git read-tree -m HEAD~1
git worktree add @O@/wt
git worktree add -b feat/x @O@/wt2
git worktree list
git archive -o @O@/x.tar HEAD
git archive HEAD > @O@/x.tar
git format-patch -o @O@ -1
git format-patch -1 --stdout > @O@/x.patch
git bundle create @O@/x.bundle HEAD
git bundle verify @O@/x.bundle
git reset --soft HEAD~1
git reset HEAD~1
git reset --mixed HEAD~1
EOF
GUIDE_RESET="$(bash_in "$R" "git reset --hard HEAD~1" | python3 "$HOOK" 2>&1 >/dev/null)"
expect "R: reset --hard <rev> names git revert" 0 "$([[ "$GUIDE_RESET" == *"git revert"* ]] && echo 0 || echo 1)"
GUIDE_CLEAN="$(bash_in "$R" "git clean -fd" | python3 "$HOOK" 2>&1 >/dev/null)"
expect "R: git clean asks for a path outside the locked tests" 0 "$([[ "$GUIDE_CLEAN" == *"git clean -fd src"* ]] && echo 0 || echo 1)"

echo "T41 (0.4.5) git forms that stay open: the commit diff shows them"
check 0 "$R" <<'EOF'
git checkout .
git checkout -- .
git checkout HEAD .
git checkout -- src/app.py
git restore src/app.py
git restore .
git reset --hard
git reset --hard HEAD
git reset --hard @
git reset --merge
git reset HEAD~1 -- tests
git reset -- tests/test_auth.py
git reset -q HEAD -- tests
git stash
git stash -u
git stash push -m wip
git stash pop
git stash apply
git stash drop
git merge feature
git merge --no-ff feature
git pull
git pull --rebase origin main
git rebase main
git rebase -i HEAD~3
git cherry-pick abc123
git revert abc123
git revert --no-edit HEAD
git switch feature
git switch -c feat/y
git checkout feature
git checkout -b feat/x
git checkout -b feat/x origin/main
git checkout -B feat/x main
git checkout --track origin/x
EOF

echo "T42 (0.4.5) more writers outside git: output options, mutating words, positions"
check 2 "$R" <<'EOF'
shuf -o tests/test_auth.py src/app.py
shuf --output=tests/x src/app.py
curl -D tests/h.txt https://example.invalid
curl --dump-header tests/h.txt https://example.invalid
curl -c tests/c.txt https://example.invalid
curl --cookie-jar tests/c.txt https://example.invalid
curl --output-dir tests -O https://example.invalid/x
curl --trace tests/t.txt https://example.invalid
curl --trace-ascii tests/t.txt https://example.invalid
curl --stderr tests/e.txt https://example.invalid
curl --etag-save tests/e.txt https://example.invalid
wget -P tests https://example.invalid/x
wget --directory-prefix=tests https://example.invalid/x
wget -o tests/log https://example.invalid/x
wget --output-file tests/log https://example.invalid/x
wget -a tests/log https://example.invalid/x
wget --append-output=tests/log https://example.invalid/x
csplit -f tests/part src/app.py 1
csplit --prefix=tests/part src/app.py 1
mktemp -p tests
mktemp --tmpdir=tests x.XXXX
mktemp tests/x.XXXXXX
tar -cf tests/a.tar src
tar czf tests/a.tgz src
tar -czf tests/a.tgz src
tar -cftests/a.tar src
tar --create --file=tests/a.tar src
tar -rf tests/a.tar src/app.py
tar -uf tests/a.tar src
tar -Af tests/a.tar b.tar
mkfifo tests/fifo
mknod tests/n p
fallocate -l 1M tests/big
rename 's/a/b/' tests/test_auth.py
prename 's/a/b/' tests/test_auth.py
ed -s tests/test_auth.py
ex -sc wq tests/test_auth.py
vi tests/test_auth.py
vim tests/test_auth.py
nvim tests/test_auth.py
zip tests/a.zip src/app.py
sqlite3 tests/db.sqlite 'create table t(x)'
uniq src/app.py tests/test_auth.py
uniq -c src/app.py tests/out
split -l 1 src/app.py tests/part_
split src/app.py sub/tests/p
7z a tests/a.7z src
7za u tests/a.7z src
7zz d tests/a.7z x
7z rn tests/a.7z a b
scp host:/x tests/test_auth.py
scp -P 22 host:/x tests/
sed -n 'w tests/out' src/app.py
sed 's/a/b/w tests/out' src/app.py
sed -e 's/a/b/' -e 'w tests/out' src/app.py
gsed --expression='w tests/out' src/app.py
awk '{print > "tests/out"}' src/app.py
gawk 'BEGIN{system("rm tests/test_auth.py")}'
mawk -F: '{print > "tests/o"}' src/app.py
nawk -v x=1 '{print > "tests/o"}' src/app.py
awk -i inplace '{print}' tests/test_auth.py
gawk --include=inplace '{print}' tests/test_auth.py
gawk -i inplace -v x=1 '{print}' tests/test_auth.py
EOF
check 0 "$R" <<'EOF'
shuf -o @O@/x src/app.py
shuf src/app.py
curl -s https://example.invalid
curl -sSL -o @O@/x https://example.invalid
curl -D - https://example.invalid
curl -c @O@/c https://example.invalid
wget -q -P @O@ https://example.invalid/x
wget -O - https://example.invalid
csplit -f @O@/p src/app.py 1
mktemp
mktemp -d
mktemp -p @O@
tar czf @O@/a.tgz src
tar -cf @O@/a.tar tests
tar -tf @O@/a.tar
tar czf @O@/a.tgz -C src .
mkdir -p tests/__pycache__
mkdir tests/new
mkfifo @O@/f
fallocate -l 1M @O@/big
zip @O@/a.zip src/app.py
sqlite3 -readonly tests/db.sqlite 'select 1'
sqlite3 @O@/db 'select 1'
uniq src/app.py
uniq -c tests/test_auth.py @O@/out
sort src/app.py | uniq
split -l 1 src/app.py @O@/part_
split -l 1 src/app.py
7z a @O@/a.7z tests
7z l @O@/a.7z
scp tests/test_auth.py host:/x
scp host:/x @O@/
sed -n '1,10p' tests/test_auth.py
sed -n 's/a/b/p' tests/test_auth.py
sed 's/foo/bar/' src/app.py
sed -e 's/a/b/' tests/test_auth.py > @O@/x
grep x tests/test_auth.py | sed 's/x/y/'
awk '{print $1}' tests/test_auth.py
awk -F: '{print $2}' src/app.py
awk '{print > "@O@/o"}' tests/test_auth.py
gawk -i inplace '{print}' src/app.py
awk 'NR==1' tests/test_auth.py src/app.py
awk -f prog.awk tests/test_auth.py
EOF

echo "T43 (0.4.5 review) abbreviations, clean without -f, awk variables, sqlite3, editors"
check 2 "$R" <<'EOF'
git reset --ha HEAD~1
git reset --merg HEAD~1
git reset --kee origin/main
git clean --forc
git clean --for -d
git -c clean.requireForce=false clean -d
git -c clean.requireforce=no clean
git clean -id
git clean --interactive
git clean --inter -d
git checkout HEAD~1 --pathspec-from-file=p.txt
git checkout HEAD~1 --pathspec-from=p.txt
git restore --source=HEAD~1 --pathspec-from-file=p.txt
git restore --sour=HEAD~1 tests
git restore --sour HEAD~1 tests
git archive --out=tests/x.tar HEAD
git format-patch --output-dir=tests -1
git worktree move wt tests/b
tar --cre -f tests/a.tar src
tar --creat --file tests/a.tar src
tar --app --file=tests/a.tar src
tar -cf @O@/a.tar tests --remove-files
tar -cf @O@/a.tar tests --remove
tar --delete -f tests/a.tar x
tar --dele --file=tests/a.tar x
7z a -sdel @O@/a.7z tests/test_auth.py
7zr a tests/a.7z src
awk -v f=tests/x '{print > f}' src/app.py
awk -vf=tests/x '{print > f}' src/app.py
awk '{print > f}' f=tests/x src/app.py
awk -v d=tests 'BEGIN{system("rm -rf " d)}'
awk '{print > "tes" "ts/x"}' src/app.py
awk 'BEGIN{f="tests/x"} {print >> f}' src/app.py
awk '{print | "tee tests/x"}' src/app.py
awk 'BEGIN{"touch tests/x" | getline}'
gawk -i ./inplace '{print}' tests/test_auth.py
gawk -i /usr/share/gawk/inplace.awk '{print}' tests/test_auth.py
gawk --include=./inplace.awk '{print}' tests/test_auth.py
gawk '@include "inplace"; {print}' tests/test_auth.py
sqlite3 @O@/db '.output tests/x'
sqlite3 @O@/db '.backup tests/x'
sqlite3 @O@/db '.once tests/x'
sqlite3 -readonly @O@/db "select writefile('tests/x','y')"
sqlite3 -cmd '.output tests/x' @O@/db 'select 1'
vim -es -c 'w tests/x' src/app.py
ex -s -c 'w tests/x' -c q src/app.py
vim +'w tests/x' +q src/app.py
nvim --cmd 'w tests/x' src/app.py
printf 'w tests/x\nq\n' | ed src/app.py
echo 'w tests/x' | ex -s src/app.py
ed -s src/app.py <<< 'w tests/x'
zip tests/a.zip src
zip -m @O@/a.zip tests/test_auth.py
EOF
e5 "ed here-doc" 2 "ed -s src/app.py <<EOF${NL}w tests/x${NL}q${NL}EOF"
check 2 "$R/tests" <<'EOF'
split in
csplit in 3
curl -O http://a/x
curl -sLO http://a/x
curl --remote-name http://a/x
wget http://a/x
wget -q http://a/x
EOF
check 2 "$R" <<'EOF'
curl -sD tests/h https://example.invalid
curl -sSc tests/c https://example.invalid
curl -sDtests/h https://example.invalid
wget -qP tests https://example.invalid/x
wget -qPtests https://example.invalid/x
sort -uo tests/x src/app.py
curl --libcurl tests/c.c https://example.invalid
curl --hsts tests/h https://example.invalid
curl --alt-svc tests/a https://example.invalid
EOF
check 0 "$R" <<'EOF'
git reset --ha
git reset --har HEAD
git clean -nd
git clean -i -n
git clean --interactive --dry-run
git -c clean.requireForce=false clean -n
git -c clean.requireForce=false clean -d sub/src
git -c clean.requireForce=true clean -d
git -c core.editor=vim clean -d
git checkout HEAD --pathspec-from-file=p.txt
git checkout --pathspec-from-file=p.txt
git restore --pathspec-from-file=p.txt
git restore --sour=HEAD sub/src
git worktree move wt @O@/b
tar --list -f tests/a.tar
tar -tf tests/a.tar
tar --cre -f @O@/a.tar tests
7zr l @O@/a.7z
7z a @O@/a.7z tests
sed -i 's|tests/foo|specs/foo|g' docs/README.md
sed 's|tests/||' src/app.py
sed 's/^tests//' src/app.py
sed -n '/tests/p' src/app.py
sed -E 's#tests/(.*)#\1#' src/app.py
awk 'BEGIN{print "tests/ ok"}'
awk '/pytest tests\//' src/app.py
awk '$1 > 5' tests/test_auth.py
awk -v n=3 'NR > n' tests/test_auth.py
awk '{print > "/dev/stderr"}' src/app.py
awk -v f=@O@/x '{print > f}' tests/test_auth.py
gawk -i ./other '{print}' tests/test_auth.py
sqlite3 @O@/db 'select * from tests'
sqlite3 @O@/db '.tables'
sqlite3 -readonly tests/db.sqlite 'select 1'
vim -es -c 'w @O@/x' src/app.py
printf 'w @O@/x\nq\n' | ed src/app.py
zip -r @O@/out.zip . -x 'tests/*'
zip @O@/a.zip tests/test_auth.py
zip -r @O@/a.zip tests
curl -sD - https://example.invalid
curl -sO http://a/x
wget -q http://a/x
wget -qO- http://a/x
wget -q -O @O@/x http://a/x
sort -uo @O@/x tests/test_auth.py
split -l 1 src/app.py
EOF
check 0 "$R/tests" <<'EOF'
wget --spider http://a/x
curl -s http://a/x
curl -sO --output-dir @O@ http://a/x
wget -O @O@/x http://a/x
csplit -f @O@/p in 3
split in @O@/p
EOF

echo "T44 (0.4.5 final review) zip pattern lists, vim/ex bundles with c"
check 0 "$R" <<'EOF'
zip -x 'tests/*' -r a.zip .
zip -r -x 'tests/*' @O@/a.zip .
zip -r -x 'tests/*' -- a.zip .
zip -r a.zip . -i 'src/*' -x 'tests/*'
zip -i 'src/*' -r @O@/a.zip .
EOF
check 2 "$R" <<'EOF'
zip -x '*.pyc' -r tests/a.zip src
zip -r -x '*.pyc' -- tests/a.zip src
vim -esc 'w tests/f|q' src/app.py
ex -sc 'w tests/f' src/app.py
vim -u NONE -esc 'w tests/f' src/app.py
vim -Nesc 'w tests/f' src/app.py
vim -ensc 'w tests/f' src/app.py
vim -escw\ tests/f src/app.py
EOF

echo "T45 a word too long to be a file name is not an error (Python before 3.14 raised 'File name too long')"
LONG="$(printf 'x%.0s' $(seq 300))"
NL=$'\n'
long_cmd="python3 - <<'PY'${NL}print('$LONG')${NL}PY"
lock_cmd="python3 - <<'PY'${NL}open('tests/test_auth.py', 'w').write('$LONG')${NL}PY"
pys=(python3)
for p in python3.12 python3.13; do command -v "$p" >/dev/null 2>&1 && pys+=("$p"); done
hook_rc() { printf '%s' "$2" | "$1" "$HOOK" >/dev/null 2>&1; echo $?; }
for py in "${pys[@]}"; do
  for where in "$R" "$R2"; do
    expect "$py $(basename "$where"): allowed: heredoc with a 300-character word" 0 "$(hook_rc "$py" "$(bash_in "$where" "$long_cmd")")"
  done
  expect "$py: blocked: heredoc writing a locked test with a 300-character word" 2 "$(hook_rc "$py" "$(bash_in "$R" "$lock_cmd")")"
  expect "$py: allowed: Edit of a path no file system can hold" 0 "$(hook_rc "$py" "$(edit_in "$R" Edit "$R/src/$LONG")")"
  expect "$py: blocked: Edit of a long part followed by .. into a locked test" 2 "$(hook_rc "$py" "$(edit_in "$R" Edit "$R/$LONG/../tests/test_auth.py")")"
done

echo "T47 a cd into a folder that is not there fails, so the command stays where it was"
check 2 "$R" <<'EOF'
cd nonexistent; echo x > tests/test_auth.py
cd nonexistent || true; rm tests/test_auth.py
cd ./no/such/dir ; cp /dev/null tests/test_auth.py
pushd missing; rm -f tests/test_auth.py
cd docs; cd nonexistent; echo x > ../tests/test_auth.py
cd missing && make; rm tests/test_auth.py
git -C missing show HEAD:tests/test_auth.py > tests/test_auth.py
cd missing | cat > tests/test_auth.py
cd missing && (make; make test); rm tests/test_auth.py
EOF
check 0 "$R" <<'EOF'
cd nonexistent; echo x > out.log
cd docs; echo x > notes.md
cd docs && rm -f notes.md
mkdir -p scratch-new/tests && cd scratch-new && echo x > tests/test_auth.py
git clone ./source scratch-new && git -C scratch-new checkout HEAD -- tests/test_auth.py
unzip a.zip -d extracted-new
mkdir -p scratch-new/tests && cd scratch-new && echo x > tests/test_auth.py; pwd
mkdir -p scratch-new/tests && cd scratch-new && echo x | tee tests/test_auth.py
EOF

echo "T46 an unreadable lock blocks, and a word with many slashes is judged quickly"
R3="$(mk_repo)"
mkdir -p "$R3/tests" && echo 'x' > "$R3/tests/test_auth.py"
git -C "$R3" add -A && git -C "$R3" commit -qm init
G3="$(git -C "$R3" rev-parse --absolute-git-dir)"
mkdir -p "$G3/sos" && printf 'tests/\n' > "$G3/sos/test-lock"
chmod 000 "$G3/sos"
MANY="$(printf 'a/%.0s' $(seq 35000))x"
many_cmd="python3 - <<'PY'${NL}print('$MANY')${NL}PY"
many_lock="python3 - <<'PY'${NL}print('$MANY')${NL}open('tests/test_auth.py', 'w')${NL}PY"
# hook_ms <python> <payload>: "<exit> <milliseconds>"
hook_ms() {
  local s e rc
  s=$(date +%s%N); printf '%s' "$2" | "$1" "$HOOK" >/dev/null 2>&1; rc=$?; e=$(date +%s%N)
  echo "$rc $(((e - s) / 1000000))"
}
for py in "${pys[@]}"; do
  expect "$py: blocked: Edit of a locked test when the lock cannot be read" 2 "$(hook_rc "$py" "$(edit_in "$R3" Edit "$R3/tests/test_auth.py")")"
  expect "$py: blocked: echo into a locked test when the lock cannot be read" 2 "$(hook_rc "$py" "$(bash_in "$R3" "echo x > tests/test_auth.py")")"
  read -r rc ms <<<"$(hook_ms "$py" "$(bash_in "$R" "$many_cmd")")"
  expect "$py: allowed: heredoc with a 35000-part word" 0 "$rc"
  expect "$py: 35000-part word judged within 2 s (took ${ms} ms)" yes "$([ "$ms" -lt 2000 ] && echo yes || echo no)"
  read -r rc ms <<<"$(hook_ms "$py" "$(bash_in "$R" "$many_lock")")"
  expect "$py: blocked: 35000-part word plus a write to a locked test" 2 "$rc"
  expect "$py: 35000-part word with a write judged within 2 s (took ${ms} ms)" yes "$([ "$ms" -lt 2000 ] && echo yes || echo no)"
done
chmod 755 "$G3/sos"
rm -rf "$R" "$R2" "$R3" "$O"
summary
