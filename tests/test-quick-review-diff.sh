#!/usr/bin/env bash
# The quick-mode Codex review block (references/quick-mode.md 2-B) must hand Codex
# every change: staged, unstaged and new files, and say so when it cuts the diff.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
DOC="$PLUGIN/references/quick-mode.md"
[ -f "$DOC" ] || { echo "  FAIL missing: $DOC"; echo "PASS=0 FAIL=1"; exit 1; }

# The first ```bash block after the 2-B heading is the one the skill runs.
BLOCK="$(awk '/^### 2-B/{s=1} s&&/^```bash/{b=1;next} b&&/^```/{exit} b{print}' "$DOC")"
[ -n "$BLOCK" ] || { echo "  FAIL 2-B bash block not found"; echo "PASS=0 FAIL=1"; exit 1; }

# A fake codex: keeps the prompt, and copies any file the prompt names under the
# review temp dir, so the test sees what Codex could read.
STUB="$(mktemp -d "${TMPDIR:-/tmp}/sos-qr-stub.XXXXXX")"
cat > "$STUB/codex" <<'EOF'
#!/usr/bin/env bash
out=""; prompt=""
while [ $# -gt 0 ]; do
  case "$1" in -o) out="$2"; shift 2 ;; -s) shift 2 ;; exec) shift ;; *) prompt="$1"; shift ;; esac
done
printf '%s' "$prompt" > "$CAPTURE/prompt.txt"
: > "$CAPTURE/files.txt"
for p in $(printf '%s' "$prompt" | grep -oE '/[^ ]*sos-quick-review[^ ]*/[A-Za-z0-9._-]+' | sort -u); do
  [ -f "$p" ] && cat "$p" >> "$CAPTURE/files.txt"
done
[ -n "$out" ] && echo "no findings" > "$out"
exit 0
EOF
chmod +x "$STUB/codex"

# run_block <repo>: run the 2-B block in the repo; stdout goes to $CAPTURE/stdout.txt
run_block() {
  CAPTURE="$(mktemp -d "${TMPDIR:-/tmp}/sos-qr-cap.XXXXXX")"
  export CAPTURE
  (cd "$1" && PATH="$STUB:$PATH" bash -c "$BLOCK") > "$CAPTURE/stdout.txt" 2>/dev/null
}
seen() { grep -qF -- "$1" "$CAPTURE/prompt.txt" "$CAPTURE/files.txt" 2>/dev/null; }
has() { if "$@"; then echo 0; else echo 1; fi; }

setup_repo() {
  R="$(mk_repo)"
  echo 'base = 1' > "$R/app.py"
  git -C "$R" add -A && git -C "$R" commit -qm base
}

echo "Q1 unstaged change reaches Codex"
setup_repo; echo 'UNSTAGED_MARK = 2' >> "$R/app.py"; run_block "$R"
expect "unstaged seen" 0 "$(has seen UNSTAGED_MARK)"; rm -rf "$R" "$CAPTURE"

echo "Q2 staged change reaches Codex"
setup_repo; echo 'STAGED_MARK = 3' >> "$R/app.py"; git -C "$R" add app.py; run_block "$R"
expect "staged seen" 0 "$(has seen STAGED_MARK)"; rm -rf "$R" "$CAPTURE"

echo "Q3 new untracked file reaches Codex"
setup_repo; echo 'NEWFILE_MARK = 4' > "$R/new_mod.py"; run_block "$R"
expect "new file content seen" 0 "$(has seen NEWFILE_MARK)"
expect "new file listed" 0 "$(has grep -qF new_mod.py "$CAPTURE/prompt.txt")"; rm -rf "$R" "$CAPTURE"

echo "Q4 a long diff is cut with a notice, and the full diff stays readable"
setup_repo
for i in $(seq 1 3000); do echo "line_$i = $i  # padding padding"; done >> "$R/app.py"
echo 'TAIL_MARK = 5' >> "$R/app.py"; run_block "$R"
expect "prompt says truncated" 0 "$(has grep -qi truncated "$CAPTURE/prompt.txt")"
expect "stdout says truncated" 0 "$(has grep -qi truncated "$CAPTURE/stdout.txt")"
expect "tail not in prompt" 1 "$(has grep -qF TAIL_MARK "$CAPTURE/prompt.txt")"
expect "tail in full diff file" 0 "$(has grep -qF TAIL_MARK "$CAPTURE/files.txt")"; rm -rf "$R" "$CAPTURE"

echo "Q5 a short diff carries no truncation notice"
setup_repo; echo 'SHORT_MARK = 6' >> "$R/app.py"; run_block "$R"
expect "no notice" 1 "$(has grep -qi truncated "$CAPTURE/prompt.txt")"; rm -rf "$R" "$CAPTURE"

echo "Q6 a long spec is cut with a notice"
setup_repo
for i in $(seq 1 400); do echo "spec line $i about the feature"; done > "$R/spec.md"
git -C "$R" add spec.md && git -C "$R" commit -qm spec
echo 'X = 7' >> "$R/app.py"; run_block "$R"
expect "spec notice" 0 "$(has grep -qiE 'spec.*truncated|truncated.*spec' "$CAPTURE/prompt.txt")"; rm -rf "$R" "$CAPTURE"

rm -rf "$STUB"
summary
