#!/usr/bin/env bash
# PR 4b: while stealth runs, the guard keeps the finish line
# (SPEC/TC/done.sh/ledger/state) and deploy commands locked.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
CLI="$PLUGIN/scripts/sos_stealth.py"
GUARD="$PLUGIN/hooks/stealth_guard.py"
for f in "$CLI" "$GUARD"; do
  [ -f "$f" ] || { echo "  FAIL missing: $f"; echo "PASS=0 FAIL=1"; exit 1; }
done

TMPS=()
trap 'rm -rf "${TMPS[@]}"' EXIT
F=docs/features/2026-12-08_demo

# approved_repo: a repo on branch feat/demo with approved SPEC/TC/DESIGN
approved_repo() {
  local r
  r="$(mk_repo)"; TMPS+=("$r")
  mkdir -p "$r/$F" "$r/docs"
  for d in SPEC TC DESIGN; do printf -- '---\nstatus: approved\nuntil: merge\n---\n# %s\n' "$d" > "$r/$F/$d.md"; done
  measure_doc > "$r/$F/MEASURE.md"
  printf '#!/bin/sh\ncheck() { echo "PASS $1"; }\ncheck AC-01\ncheck AC-02\necho "DONE 2/2"\nexit 0\n' > "$r/$F/done.sh"; cp "$r/$F/done.sh" "$r/$F/done.sh.approved"
  printf '# ledger\n' > "$r/docs/TEST-LEDGER.md"
  git -C "$r" add -A && git -C "$r" commit -qm init && git -C "$r" checkout -qb feat/demo
  echo "$r"
}

start() { # repo [extra args] — sets OUT RC
  local r="$1"; shift
  OUT="$(cd "$r" && python3 "$CLI" start --feature-dir "$F" --task T1:first:AC-01 --task T2:second:AC-02 "$@" 2>&1)"; RC=$?
}
guard() { # repo tool json-input — sets GRC (GOUT keeps the message for debugging)
  GOUT="$(python3 -c 'import json,sys; print(json.dumps({"hook_event_name":"PreToolUse","session_id":"s1","cwd":sys.argv[1],"tool_name":sys.argv[2],"tool_input":json.loads(sys.argv[3])}))' "$1" "$2" "$3" | python3 "$GUARD" 2>&1)"; GRC=$?
}
bash_guard() { guard "$1" Bash "$(python3 -c 'import json,sys; print(json.dumps({"command":sys.argv[1]}))' "$2")"; }

echo "G1 guard keeps the finish line and deploys locked"
R="$(approved_repo)"; start "$R"
for p in "$F/SPEC.md" "$F/TC.md" "$F/done.sh" "$F/done.sh.frozen" "$F/done.sh.approved" docs/TEST-LEDGER.md; do
  guard "$R" Edit "{\"file_path\":\"$R/$p\",\"old_string\":\"a\",\"new_string\":\"b\"}"
  expect "Edit $p blocked" 2 "$GRC"; [ -n "$GOUT" ] || bad "no message for $p"
done
bash_guard "$R" "cp $F/done.sh $F/done.sh.frozen"
expect "freezing by cp is blocked (use freeze)" 2 "$GRC"
printf '%s' "$GOUT" | grep -q 'freeze' && ok "message points at freeze" || bad "no freeze hint: $GOUT"
python3 "$CLI" --cwd "$R" freeze >/dev/null
cmp -s "$R/$F/done.sh" "$R/$F/done.sh.frozen" && ok "freeze copies done.sh once" || bad "freeze did not copy"
python3 "$CLI" --cwd "$R" freeze >/dev/null 2>&1; expect "a second freeze of the same copy passes (next task)" 0 "$?"
guard "$R" Edit "{\"file_path\":\"$R/$F/done.sh.frozen\",\"old_string\":\"a\",\"new_string\":\"b\"}"
expect "an existing done.sh.frozen is locked" 2 "$GRC"
bash_guard "$R" "cp $F/done.sh $F/done.sh.frozen"
expect "copying over done.sh.frozen is blocked" 2 "$GRC"
guard "$R" Write "{\"file_path\":\"$F/DESIGN.md\",\"content\":\"x\"}"
expect "relative Write to DESIGN.md is allowed (not a finish line)" 0 "$GRC"
guard "$R" Write "{\"file_path\":\"$R/src/app.py\",\"content\":\"x\"}"
expect "Write to code is allowed" 0 "$GRC"
bash_guard "$R" "echo x > $F/TC.md"
expect "shell write to TC.md blocked" 2 "$GRC"
bash_guard "$R" "sed -i s/a/b/ $F/SPEC.md"
expect "sed -i on SPEC.md blocked" 2 "$GRC"
git -C "$R" tag v1-src
SP="$(python3 "$CLI" --cwd "$R" path)"
bash_guard "$R" "echo '{}' > $SP"
expect "shell write to the state file blocked" 2 "$GRC"
guard "$R" Write "{\"file_path\":\"$SP\",\"content\":\"{}\"}"
expect "Write to the state file blocked" 2 "$GRC"
for c in "git tag v1.0.0" "git push --tags" "git push origin v1-src" "git push origin refs/tags/x" "git push --force origin feat/demo" "git push -f" \
         "git push origin main" "git push origin HEAD:main" "gh release create v1" "gh workflow run deploy.yml" \
         "npm publish" "pnpm publish" "yarn publish" "cargo publish" "twine upload dist/*" "docker push img" \
         "kubectl apply -f k.yaml" "kubectl rollout restart deploy/x" "helm install x ." "helm upgrade x ." \
         "terraform apply" "vercel --prod" "fly deploy" "flyctl deploy" "make test && npm publish" "bash -c 'git tag x'"; do
  bash_guard "$R" "$c"
  expect "deploy blocked: $c" 2 "$GRC"
done
for c in "git push origin feat/demo" "git push -u origin feat/demo" "git tag" "git tag -l" "git log --tags" \
         "npm test" "gh pr create --draft" "cat $F/SPEC.md" "git status"; do
  bash_guard "$R" "$c"
  expect "allowed: $c" 0 "$GRC"
done
# review round 1 of PR 4b: quoting, grouping, short-flag clusters, --repo, global options
for c in "bash -c 'git push --force'" 'bash -c "git push origin main"' "bash -c 'git push --tags'" "(git push origin main)" \
         "git push -uf origin feat/demo" "git push -fv origin feat/demo" "git push --repo=origin main" "git push --repo=origin +HEAD:feat/demo" \
         "git push --repo origin v1-src" "kubectl -n prod apply -f k.yaml" "kubectl --context=prod delete pod x" "helm -n prod upgrade x ." \
         "terraform -chdir=infra apply" "pnpm -r publish" "gh -R o/r release create v1" "docker --context prod push img" \
         "docker image push img" "docker buildx build --push -t img ." "git --git-dir .git push --force" "git -C/tmp push --force" \
         "git -c 'user.name=a b' tag v9" $'git \\\npush --force' "echo 'git push -f' | sh" "x=\$(git tag v8)" "gh pr merge 7 --squash"; do
  bash_guard "$R" "$c"
  expect "deploy blocked: $c" 2 "$GRC"
done
for c in "git tag --sort=-v:refname" "git tag -n5" "git tag --list=v*" "git tag --contains=HEAD" "git tag --points-at HEAD" "git tag -h" \
         'git commit -m "fix: block git push --force"' 'gh pr create --body "npm publish is locked"' 'git log --grep="terraform apply"' \
         "rg 'kubectl apply' plugins/" "git push origin HEAD:feat/demo" "kubectl get pods -n prod" "docker build -t img ." "npm run build"; do
  bash_guard "$R" "$c"
  expect "allowed: $c" 0 "$GRC"
done
# review round 2 of PR 4b: quoted words, paths, options between group and subcommand, subcommand position
for c in "git push '--force'" "git 'push' origin 'main'" 'npm "publish"' "/usr/bin/git push -f" "./node_modules/.bin/vercel --prod" \
         "gh release -R o/r create v1" "gh pr -R o/r merge 7" "gh workflow --repo=o/r run deploy.yml" "docker compose push" \
         "docker buildx build --push=true -t img ." "yarn npm publish" "npm --prefix pkg publish" \
         "docker compose -f compose.prod.yml push" "podman compose -p app push" "cargo +nightly publish" \
         "yarn workspace pkg publish" "yarn workspace pkg npm publish"; do
  bash_guard "$R" "$c"
  expect "deploy blocked: $c" 2 "$GRC"
done
for c in "cargo test publish" "npm test -- publish" "pnpm test publish" "docker compose logs push" "docker logs push" \
         "kubectl exec -it app -- redis-cli set k v" "kubectl get pods -n patch" "git tag -li 'v1*'" "git tag -ln5 'v1*'"; do
  bash_guard "$R" "$c"
  expect "allowed: $c" 0 "$GRC"
done
# review of PR 4b (#57): one value-option list for docker and podman, compose --parallel
for c in "docker compose --parallel 2 push" "podman compose --parallel 2 push"; do
  bash_guard "$R" "$c"
  expect "deploy blocked: $c" 2 "$GRC"
done
for c in "docker build -f Dockerfile ." "docker logs -f app" "podman logs -f app" "docker run -p 8080:80 img" \
         "docker compose --parallel 2 build" "docker compose --parallel 2 ps"; do
  bash_guard "$R" "$c"
  expect "allowed: $c" 0 "$GRC"
done
PYTHONPATH="$PLUGIN/scripts" python3 -c 'from sos_stealth_cmds import VALUE_OPTS as V; import sys; sys.exit(0 if V["docker"] <= V["podman"] and V["podman"] - V["docker"] == {"--connection"} else 1)' \
  && ok "docker and podman share one value-option list (podman adds --connection)" || bad "docker and podman value options drift apart"
OUT="$(printf '{"session_id":"s1","cwd":"%s","tool_name":"Bash","tool_input":{"command":"git status"}}' "$R" | CLAUDE_PLUGIN_OPTION_STEALTH_DENY='([bad' python3 "$GUARD" 2>&1)"; RC=$?
expect "an invalid stealth_deny regex is skipped, not a wall" 0 "$RC"
for c in "rm -rf docs/features" "rm -rf .git/sos" "mv $F /tmp/elsewhere"; do
  bash_guard "$R" "$c"
  expect "removing a folder holding the finish line blocked: $c" 2 "$GRC"
done
WT="$R-wt2"; TMPS+=("$WT"); git -C "$R" worktree add -q "$WT" -b third 2>/dev/null; mkdir -p "$WT/$F"; cp "$R/$F/SPEC.md" "$WT/$F/"
guard "$R" Edit "{\"file_path\":\"$WT/$F/SPEC.md\",\"old_string\":\"a\",\"new_string\":\"b\"}"
expect "SPEC.md of another worktree is locked too" 2 "$GRC"
git -C "$R" checkout -q main
bash_guard "$R" "git push"
expect "bare push from the default branch blocked" 2 "$GRC"
guard "$R" Edit "{\"file_path\":\"$R/$F/SPEC.md\",\"old_string\":\"a\",\"new_string\":\"b\"}"
expect "after checking out main SPEC.md stays locked" 2 "$GRC"
W="$R-wt"; TMPS+=("$W"); git -C "$R" worktree add -q "$W" -b other 2>/dev/null
bash_guard "$W" "npm publish"
expect "another worktree of the repo is guarded too" 2 "$GRC"
git -C "$R" checkout -q feat/demo
OUT="$(printf '{"session_id":"s1","cwd":"%s","tool_name":"Bash","tool_input":{"command":"./scripts/release.sh"}}' "$R" | CLAUDE_PLUGIN_OPTION_STEALTH_DENY='scripts/release\.sh, ^make deploy' python3 "$GUARD" 2>&1)"; RC=$?
expect "stealth_deny pattern blocks" 2 "$RC"
printf '%s' "$OUT" | grep -q 'stealth_deny' && ok "message names stealth_deny" || bad "message: $OUT"
python3 "$CLI" --cwd "$R" pause --reason human >/dev/null
guard "$R" Edit "{\"file_path\":\"$R/$F/SPEC.md\",\"old_string\":\"a\",\"new_string\":\"b\"}"
expect "paused: a person may change SPEC.md" 0 "$GRC"
R="$(approved_repo)"
bash_guard "$R" "git tag v1"
expect "no stealth: the guard does nothing" 0 "$GRC"
printf 'not json' | python3 "$GUARD"; expect "unparseable input passes" 0 "$?"

echo "G-text text written to another file may name a locked file"
R="$(approved_repo)"; start "$R"; mkdir -p "$R/notes"
NL=$'\n'
B="rm $F/done.sh and rm tests/test_a.py > $F/TC.md"
for c in \
  "mkdir -p notes && cat > notes/a.md <<'EOF'${NL}$B${NL}EOF" \
  "cat > notes/a.md <<'EOF' && git add notes/a.md${NL}$B${NL}EOF" \
  "git commit -F - <<'EOF'${NL}fix${NL}${NL}$B${NL}EOF" \
  "git add -A && git commit -q -F - <<'EOF'${NL}$B${NL}EOF" \
  "gh pr create --draft --title t --body-file - <<'EOF'${NL}$B${NL}EOF" \
  "gh pr comment 3 --body-file=- <<'EOF'${NL}$B${NL}EOF" \
  "python3 - <<'EOF'${NL}from pathlib import Path${NL}Path('notes/a.md').write_text('bash $F/done.sh; rm $F/TC.md')${NL}EOF" \
  "python3 - <<'EOF'${NL}open('notes/a.md', 'w').write('rm $F/done.sh')${NL}EOF" \
  "python3 <<'EOF'${NL}from pathlib import Path${NL}text = \"\"\"run bash $F/done.sh${NL}it's > $F/TC.md\"\"\"${NL}with open('notes/a.md', 'a', encoding='utf-8') as fh:${NL}    fh.write(text)${NL}EOF" \
  "python3 -c \"open('notes/a.md','w').write('$F/done.sh')\"" \
  "python3 >/dev/null 2>&1 <<'EOF'${NL}open('notes/a.md', 'w').write('rm $F/done.sh')${NL}EOF" \
  "python3 - <<'EOF' > notes/out.log${NL}open('notes/a.md', 'w').write('rm $F/done.sh')${NL}EOF" \
  "python3 - <<'EOF' > 로그.txt${NL}open('notes/a.md', 'w').write('rm $F/done.sh')${NL}EOF"; do
  bash_guard "$R" "$c"
  expect "allowed: ${c%%$'\n'*}" 0 "$GRC"
done
for c in \
  "mkdir -p notes && cat > $F/done.sh <<'EOF'${NL}x${NL}EOF" \
  "cat > notes/a.md <<'EOF' && rm $F/done.sh${NL}x${NL}EOF" \
  "cat <<'EOF' | sh${NL}rm $F/done.sh${NL}EOF" \
  "cat <<'EOF' && true | sh${NL}rm $F/done.sh${NL}EOF" \
  "exec > >(sh); cat <<'EOF'${NL}rm $F/done.sh${NL}EOF" \
  "bash <<'EOF'${NL}rm $F/done.sh${NL}EOF" \
  "cat > notes/a.sh <<'EOF' && bash notes/a.sh${NL}rm $F/done.sh${NL}EOF" \
  "git commit -F - <<EOF${NL}\$(rm $F/done.sh)${NL}EOF" \
  "python3 - <<'EOF'${NL}open('$F/done.sh', 'w').write('x')${NL}EOF" \
  "python3 - <<'EOF'${NL}from pathlib import Path${NL}Path('$F/TC.md').write_text('x')${NL}EOF" \
  "cd $F && python3 - <<'EOF'${NL}open('done.sh', 'w').write('x')${NL}EOF" \
  "python3 - <<'EOF'${NL}import os${NL}open('notes/a.md', 'w').write('x')${NL}os.remove('$F/done.sh')${NL}EOF" \
  "python3 - <<'EOF'${NL}p = '$F/done.sh'${NL}open(p, 'w').write('x')${NL}EOF" \
  "python3 - <<'EOF'${NL}s = open('$F/done.sh').read()${NL}open('notes/a.md', 'w').write(s)${NL}EOF" \
  "python3 - <<'EOF'${NL}Path = print${NL}open('notes/a.md', 'w').write(exec('import os; os.remove(\"$F/done.sh\")'))${NL}EOF" \
  "python3 - <<EOF${NL}open('notes/a.md', 'w').write('\$(rm $F/done.sh)')${NL}EOF" \
  "python3 -c \"open('$F/done.sh','w').write('x')\"" \
  "python3 >docs/TEST-LEDGER.md <<'EOF'${NL}open('notes/a.md','w').write('x')${NL}EOF" \
  "python3 - <<'EOF' >$F/TC.md${NL}open('notes/a.md','w').write('x')${NL}EOF" \
  "python3 >/dev/null <<'EOF'${NL}open('docs/' 'TEST-LEDGER.md','w').write('x')${NL}EOF" \
  "python3 <<'EOF' > docs/TEST-LEDGER.md>/dev/null${NL}open('notes.md','w').write('x')${NL}EOF" \
  "python3 <<'EOF' >docs/TEST-LEDGER.md>/dev/null${NL}open('notes.md','w').write('x')${NL}EOF" \
  "python3 - <<'EOF' > 로그.txt${NL}open('docs/TEST-LEDGER.md','w').write('x')${NL}EOF" \
  "python3 - <<'EOF' > 로그.txt${NL}open('docs/' 'TEST-LEDGER.md','w').write('x')${NL}EOF" \
  "python3 - <<'EOF' > docs/TEST-LEDGER.md${NL}open('로그.md','w').write('x')${NL}EOF" \
  "cat <<<true${NL}echo x >docs/TEST-LEDGER.md${NL}true" \
  "cat <<<EOF && ls${NL}rm $F/done.sh${NL}EOF" \
  "cat \"<<EOF\"; ls${NL}rm $F/done.sh${NL}EOF" \
  "ls && cat x # <<EOF${NL}rm $F/done.sh${NL}EOF" \
  "cat <<'EOF'x && ls${NL}hi${NL}EOFx${NL}rm $F/done.sh${NL}EOF" \
  "cat <<EOF.x && ls${NL}hi${NL}EOF.x${NL}rm $F/done.sh${NL}EOF"; do
  bash_guard "$R" "$c"
  expect "blocked: ${c//$'\n'/ \\n }" 2 "$GRC"
done

echo "G-gaps glued redirects, patches from input, Python paths in any language or in pieces"
KO="docs/features/2026-12-08_한글"
R="$(approved_repo)"; start "$R"; mkdir -p "$R/notes"
diff_of() { printf -- '--- a/%s\n+++ b/%s\n@@ -1 +1 @@\n-a\n+b\n' "$1" "$1"; }
diff_of "$F/done.sh" > "$R/lock.diff"; diff_of notes/a.md > "$R/free.diff"
py() { printf "python3 - <<'EOF'\nimport os\nfrom pathlib import Path\n%s\nEOF" "$1"; }
for c in \
  "echo x > $F/done.sh>/dev/null" "echo x >$F/done.sh</dev/null" "echo x > $F/done.sh</dev/null" \
  "echo x >> $F/done.sh>>/dev/null" "echo x > $F/done.sh>&2" "echo x 2> $F/done.sh>/dev/null" "echo x >| $F/done.sh>/dev/null" \
  "git apply - <<'EOF'${NL}$(diff_of "$F/done.sh")${NL}EOF" \
  "git apply <<EOF${NL}$(diff_of "$F/done.sh")${NL}EOF" \
  "git apply notes.diff - <<'EOF'${NL}$(diff_of "$F/done.sh")${NL}EOF" \
  "cd $F && git apply - <<'EOF'${NL}$(diff_of "$F/done.sh")${NL}EOF" \
  "patch -p1 <<'EOF'${NL}$(diff_of "$F/done.sh")${NL}EOF" \
  "patch -p0 <<'EOF'${NL}Index: $F/done.sh${NL}@@ -1 +1 @@${NL}-a${NL}+b${NL}EOF" \
  "patch -p0 <<'EOF'${NL}  --- $F/done.sh 2026-01-01 00:00:00${NL}  +++ /dev/null${NL}EOF" \
  "git apply <<<'$(diff_of "$F/done.sh")'" \
  "git apply --directory=docs - <<'EOF'${NL}$(diff_of TEST-LEDGER.md)${NL}EOF" "git apply --directory docs <<'EOF'${NL}$(diff_of TEST-LEDGER.md)${NL}EOF" \
  "git apply --directory docs -p2 <<'EOF'${NL}$(diff_of x/TEST-LEDGER.md)${NL}EOF" \
  "git apply --directory=docs <<'EOF'${NL}rename from TEST-LEDGER.md${NL}rename to b.md${NL}EOF" \
  "git apply --directory=docs -vp2 <<'EOF'${NL}$(diff_of x/TEST-LEDGER.md)${NL}EOF" \
  "$(py "os.replace('new.md', Path('docs') / 'TEST-LEDGER.md')")" "$(py "(Path('docs') / 'TEST-LEDGER.md').replace('x.md')")" \
  "git diff --output free.diff HEAD~1 HEAD && git apply free.diff" "git show --output=free.diff && git apply free.diff" \
  "patch -p1 -z --dry-run -i lock.diff" \
  "$(py "os.replace('new.md', os.path.join('docs', 'TEST-LEDGER.md'))")" \
  "cat lock.diff>free.diff && git apply free.diff" "git apply --check free.diff > free.diff; git apply free.diff" \
  "$(py "p = Path('docs') / 'TEST-LEDGER.md'${NL}print(p.read_text()); p.unlink()")" \
  "$(py "open(os.path.join('docs', 'TEST-LEDGER.md'), mode='r+').read()")" \
  "$(py "list(map(os.remove, [os.path.join('docs', 'TEST-LEDGER.md')]))")" \
  "$(py "print(sorted([os.path.join('docs', 'TEST-LEDGER.md')], key=os.remove))")" \
  "git apply - < lock.diff" "git apply lock.diff" "cat free.diff | git apply -" "git apply missing.diff" \
  "cp lock.diff free.diff; git apply free.diff" \
  "$(py "open('$F/' + 'done.sh', 'w').write('x')")" \
  "$(py "open(os.path.join('$F', 'done.sh'), 'w').write('x')")" \
  "$(py "(Path('$F') / 'done.sh').write_text('x')")" \
  "$(py "(Path.cwd() / 'docs' / 'TEST-LEDGER.md').write_text('x')")" \
  "$(py "Path('$F').joinpath('done.sh').write_text('x')")" \
  "$(py "d = '$F'${NL}open(f'{d}/done.sh', 'w').write('x')")" \
  "$(py "d = '$F/'${NL}d += 'done.sh'${NL}os.remove(d)")" \
  "$(py "for n in ['a', 'done.sh']:${NL}    os.remove('$F/' + n)")" \
  "$(py "os.remove('/'.join(['$F', 'done.sh']))")" \
  "$(py "os.remove('$F/done' '.sh')")" \
  "python3 -c \"import os; os.remove('$F/' + 'done.sh')\"" \
  "python3 -Ic \"import os; os.remove('$F/' + 'done.sh')\""; do
  bash_guard "$R" "$c"
  expect "blocked: ${c//$'\n'/ \\n }" 2 "$GRC"
done
for c in \
  "echo x > notes/a.md>/dev/null" "echo x >notes/a.md</dev/null" "cat < $F/done.sh>/dev/null" "cat <$F/done.sh>notes/a.md" \
  "git apply - <<'EOF'${NL}$(diff_of notes/a.md)${NL}+rm $F/done.sh it's \$HOME${NL}EOF" \
  "patch -p1 <<'EOF'${NL}$(diff_of notes/a.md)${NL}EOF" \
  "git apply --check - <<'EOF'${NL}$(diff_of "$F/done.sh")${NL}EOF" \
  "git apply --directory=docs -p1 - <<'EOF'${NL}$(diff_of archive/TEST-LEDGER.md)${NL}EOF" \
  "$(py "print((Path('docs') / 'TEST-LEDGER.md').read_text().replace('a', 'b'))")" \
  "git diff --output-indicator-new=X -- free.diff; git apply free.diff" \
  "git log --oneline free.diff; git diff free.diff; git apply free.diff" \
  "git apply --check free.diff && git apply free.diff" "cat free.diff && git apply free.diff" "git apply --stat free.diff; git add free.diff; git apply free.diff" \
  "git apply --exclude 'src/*' free.diff" "git apply -p 1 --include 'notes/*' --whitespace fix free.diff" \
  "patch --dry-run -p1 <<'EOF'${NL}$(diff_of docs/TEST-LEDGER.md)${NL}EOF" \
  "python3 -c \"from pathlib import Path; print((Path('docs') / 'TEST-LEDGER.md').read_text())\"" \
  "$(py "with open(os.path.join('docs', 'TEST-LEDGER.md'), encoding='utf-8') as f:${NL}    print(len(f.read().splitlines()))")" \
  "git apply free.diff" "git apply - <free.diff>/dev/null" "tar xf a.tar -C \"\$OUT\"" \
  "$(py "open(os.path.join('notes', 'a.md'), 'w').write('x')")" \
  "$(py "open('notes/한글' + '.md', 'w').write('x')")"; do
  bash_guard "$R" "$c"
  expect "allowed: ${c//$'\n'/ \\n }" 0 "$GRC"
done
# a feature folder whose name is not ASCII
R="$(mk_repo)"; TMPS+=("$R"); mkdir -p "$R/$KO" "$R/docs"
FA="$F"; F="$KO"
for d in SPEC TC DESIGN; do printf -- '---\nstatus: approved\nuntil: merge\n---\n# %s\n' "$d" > "$R/$F/$d.md"; done
measure_doc > "$R/$F/MEASURE.md"
printf '#!/bin/sh\ncheck AC-01\ncheck AC-02\nexit 0\n' > "$R/$F/done.sh"; cp "$R/$F/done.sh" "$R/$F/done.sh.approved"
printf '# ledger\n' > "$R/docs/TEST-LEDGER.md"
git -C "$R" add -A && git -C "$R" commit -qm init && git -C "$R" checkout -qb feat/ko
start "$R"; expect "stealth starts for a Korean feature folder" 0 "$RC"
QUOTED='docs/features/2026-12-08_\355\225\234\352\270\200/done.sh'
for c in \
  "$(py "open('$F/done.sh', 'w').write('x')")" \
  "$(py "open('$F/' + 'done.sh', 'w').write('x')")" \
  "python3 -c \"import os; os.remove('$F/done.sh')\"" \
  "node -e \"require('fs').writeFileSync('$F/done.sh','x')\"" \
  "git apply - <<'EOF'${NL}$(diff_of "$F/done.sh")${NL}EOF" \
  "git apply - <<'EOF'${NL}$(diff_of "$F/(a)/x")${NL}--- \"a/$QUOTED\"${NL}+++ \"b/$QUOTED\"${NL}EOF"; do
  bash_guard "$R" "$c"
  expect "Korean path blocked: ${c//$'\n'/ \\n }" 2 "$GRC"
done
bash_guard "$R" "$(py "open('notes/메모.md', 'w').write('x')")"
expect "Korean path of another file allowed" 0 "$GRC"
F="$FA"

summary
