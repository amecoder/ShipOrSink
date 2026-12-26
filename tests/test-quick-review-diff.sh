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
# A private TMPDIR: the block writes a fixed sos-quick-codex.txt there.
TMPDIR="$(mktemp -d "${TMPDIR:-/tmp}/sos-qr-tmp.XXXXXX")"; export TMPDIR
STUB="$(mktemp -d "$TMPDIR/sos-qr-stub.XXXXXX")"
cat > "$STUB/codex" <<'EOF'
#!/usr/bin/env bash
out=""; prompt=""
while [ $# -gt 0 ]; do
  case "$1" in -o) out="$2"; shift 2 ;; -s) shift 2 ;; exec) shift ;; *) prompt="$1"; shift ;; esac
done
[ "${STUB_FAIL:-0}" = 1 ] && exit 3
[ "$prompt" = "-" ] && prompt="$(cat)" && echo stdin > "$CAPTURE/via.txt"
printf '%s' "$prompt" > "$CAPTURE/prompt.txt"
: > "$CAPTURE/files.txt"
for p in $(printf '%s' "$prompt" | grep -oE '/[^ ]*sos-quick-review[^ ]*/[A-Za-z0-9._-]+' | sort -u); do
  [ -f "$p" ] && cat "$p" >> "$CAPTURE/files.txt"
done
[ -n "$out" ] && echo "no findings" > "$out"
exit 0
EOF
chmod +x "$STUB/codex"

# run_block <repo> [shell]: run the 2-B block in the repo; stdout goes to $CAPTURE/stdout.txt
run_block() {
  CAPTURE="$(mktemp -d "${TMPDIR:-/tmp}/sos-qr-cap.XXXXXX")"
  export CAPTURE
  (cd "$1" && PATH="$STUB:$PATH" "${2:-bash}" ${3:+"$3"} -c "$BLOCK") > "$CAPTURE/stdout.txt" 2> "$CAPTURE/stderr.txt"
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

echo "Q7 related files are searched for every changed file"
if command -v rg >/dev/null; then
  setup_repo
  printf 'alpha = 1\n' > "$R/alpha.py"; printf 'beta = 1\n' > "$R/beta.py"
  printf 'import alpha\n' > "$R/use_alpha.py"; printf 'import beta\n' > "$R/use_beta.py"
  git -C "$R" add -A && git -C "$R" commit -qm mods
  echo 'alpha = 2' > "$R/alpha.py"; echo 'beta = 2' > "$R/beta.py"; run_block "$R"
  expect "caller of first file" 0 "$(has grep -qF use_alpha.py "$CAPTURE/prompt.txt")"
  expect "caller of second file" 0 "$(has grep -qF use_beta.py "$CAPTURE/prompt.txt")"; rm -rf "$R" "$CAPTURE"
else
  ok "rg missing, skipped"
fi

echo "Q8 Korean and spaced file names are listed as they are"
setup_repo; echo 'K = 1' > "$R/한글 파일.py"; run_block "$R"
expect "plain name listed" 0 "$(has grep -qF '한글 파일.py' "$CAPTURE/prompt.txt")"
expect "no quoted octal" 1 "$(has grep -qF '\355' "$CAPTURE/prompt.txt")"; rm -rf "$R" "$CAPTURE"

echo "Q9 a repo with no commit yet still sends staged files"
R="$(mk_repo)"; echo 'FIRST_MARK = 1' > "$R/first.py"; git -C "$R" add first.py; run_block "$R"
expect "staged in empty repo seen" 0 "$(has seen FIRST_MARK)"; rm -rf "$R" "$CAPTURE"

echo "Q10 no change: Codex is not called"
setup_repo; run_block "$R"
expect "codex not called" 1 "$(has test -f "$CAPTURE/prompt.txt")"
expect "says no change" 0 "$(has grep -qF '변경 없음' "$CAPTURE/stdout.txt")"; rm -rf "$R" "$CAPTURE"

echo "Q11 the block runs under zsh with no docs/specs folder"
if command -v zsh >/dev/null; then
  setup_repo; echo 'ZSH_MARK = 1' >> "$R/app.py"; run_block "$R" zsh
  expect "zsh run reaches codex" 0 "$(has seen ZSH_MARK)"; rm -rf "$R" "$CAPTURE"
else
  ok "zsh missing, skipped"
fi

echo "Q12 a failed Codex run is reported, not an old result"
setup_repo; echo 'Y = 1' >> "$R/app.py"
echo "stale old review" > "${TMPDIR:-/tmp}/sos-quick-codex.txt"
STUB_FAIL=1 run_block "$R"
expect "failure reported" 0 "$(has grep -qF 'Codex 리뷰 실패' "$CAPTURE/stdout.txt")"
expect "stale result gone" 1 "$(has test -f "${TMPDIR:-/tmp}/sos-quick-codex.txt")"; rm -rf "$R" "$CAPTURE"

echo "Q13 a large untracked file is listed but its content is not sent"
setup_repo; head -c 300000 /dev/zero | tr '\0' 'x' > "$R/big.txt"; echo 'Z = 1' >> "$R/app.py"; run_block "$R"
expect "big file listed" 0 "$(has grep -qF big.txt "$CAPTURE/prompt.txt")"
expect "big file skipped notice" 0 "$(has grep -qiE 'skipped.*big.txt|big.txt.*skipped' "$CAPTURE/prompt.txt")"
expect "full diff stays small" 0 "$(has test "$(wc -c < "$CAPTURE/files.txt")" -lt 100000)"; rm -rf "$R" "$CAPTURE"

echo "Q14 broken links and nested repos among new files do not break the block"
setup_repo; ln -s /nonexistent/target "$R/dangling"; mkdir -p "$R/inner" && git -C "$R/inner" init -q
echo 'LINK_MARK = 1' > "$R/real.py"; run_block "$R"
expect "other new file still seen" 0 "$(has seen LINK_MARK)"
expect "no shell error text" 1 "$(has grep -qiE 'integer expression|unary operator|no such file' "$CAPTURE/stdout.txt" "$CAPTURE/stderr.txt")"; rm -rf "$R" "$CAPTURE"

echo "Q15 a related file with a space in its path stays whole"
if command -v rg >/dev/null; then
  setup_repo; printf 'gamma = 1\n' > "$R/gamma.py"; mkdir -p "$R/my dir"; printf 'import gamma\n' > "$R/my dir/use_gamma.py"
  git -C "$R" add -A && git -C "$R" commit -qm g; echo 'gamma = 2' > "$R/gamma.py"; run_block "$R"
  expect "spaced related path whole" 0 "$(has grep -qF 'my dir/use_gamma.py' "$CAPTURE/prompt.txt")"; rm -rf "$R" "$CAPTURE"
else
  ok "rg missing, skipped"
fi

echo "Q16 a file name with a quote or backslash is listed and sent"
setup_repo; echo 'QUOTE_MARK = 1' > "$R/a\"b\\c.py"; run_block "$R"
expect "quoted name content seen" 0 "$(has seen QUOTE_MARK)"; rm -rf "$R" "$CAPTURE"

echo "Q17 run from a subfolder, untracked files at the root are still sent"
setup_repo; mkdir -p "$R/sub"; echo 'ROOT_NEW_MARK = 1' > "$R/root_new.py"; echo 'S = 1' > "$R/sub/s.py"
git -C "$R" add sub && git -C "$R" commit -qm sub; echo 'S = 2' > "$R/sub/s.py"; run_block "$R/sub"
expect "root untracked seen from sub" 0 "$(has seen ROOT_NEW_MARK)"; rm -rf "$R" "$CAPTURE"

echo "Q18 the block survives errexit (bash -e and zsh -e)"
setup_repo; echo 'ERREXIT_MARK = 1' > "$R/new_e.py"; run_block "$R" bash -e
expect "bash -e reaches codex" 0 "$(has seen ERREXIT_MARK)"; rm -rf "$CAPTURE"
if command -v zsh >/dev/null; then run_block "$R" zsh -e; expect "zsh -e reaches codex" 0 "$(has seen ERREXIT_MARK)"; rm -rf "$CAPTURE"; fi
rm -rf "$R"

echo "Q19 the prompt goes through stdin, and a long file list is cut with a notice"
setup_repo; mkdir -p "$R/many"; for i in $(seq 1 600); do : > "$R/many/f_$i.txt"; done; run_block "$R"
expect "prompt via stdin" 0 "$(has test -f "$CAPTURE/via.txt")"
expect "list notice" 0 "$(has grep -qiE 'file list truncated' "$CAPTURE/prompt.txt")"; rm -rf "$R" "$CAPTURE"

echo "Q20 a file name with a newline counts as one file"
setup_repo; printf 'NL_MARK = 1\n' > "$R/$(printf 'two\nlines.py')"; run_block "$R"
expect "one changed file" 0 "$(has grep -qF '변경 파일 1개' "$CAPTURE/stdout.txt")"
expect "newline name content seen" 0 "$(has seen NL_MARK)"; rm -rf "$R" "$CAPTURE"

rm -rf "$STUB" "$TMPDIR"
summary
