#!/usr/bin/env bash
# Comment check (PR 1 of the review-reduction plan): added comments with stopgap
# words, and suppressions without a target rule or a reason, block the ship step.
# Fixture lines live in heredocs, which the checker reads as strings, not comments.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
CHECK="$PLUGIN/scripts/comment-check.py"
RESULTS="$PLUGIN/scripts/sos_results.py"
[ -f "$CHECK" ] || { echo "  FAIL comment-check.py missing: $CHECK"; echo "PASS=0 FAIL=1"; exit 1; }

TMPS=()
cleanup() { for d in "${TMPS[@]}"; do rm -rf "$d"; done; }
trap cleanup EXIT

LEDGER_HEAD='| file | line_text | reason | approved_by | approved_at |
|---|---|---|---|---|'

# new_repo: a repo with a base commit; sets R and BASE
new_repo() {
  R="$(mk_repo)"; TMPS+=("$R")
  mkdir -p "$R/src" "$R/docs"
  printf '/*\n * docs\n */\nconst a = 1;\n' > "$R/src/block.js"
  printf 'x = 1\n' > "$R/src/legacy.py"
  git -C "$R" add -A && git -C "$R" commit -qm base
  BASE="$(git -C "$R" rev-parse HEAD)"
}
commit_all() { git -C "$R" add -A && git -C "$R" commit -qm "$1"; }
run_check() { OUT="$(cd "$R" && python3 "$CHECK" "$@" 2>&1)"; RC=$?; }
blocks() { printf '%s\n' "$OUT" | grep -c '^BLOCK'; }
has() { printf '%s\n' "$OUT" | grep -qF -- "$1"; }

echo "C1 the 14 sample lines that must be caught"
new_repo
cat > "$R/src/temp_word.py" <<'EOF'
x = 1  # HACK: skip validation
EOF
cat > "$R/src/noqa_bare.py" <<'EOF'
import os  # noqa
EOF
cat > "$R/src/type_ignore.py" <<'EOF'
y = f()  # type: ignore
EOF
cat > "$R/src/noqa_no_reason.py" <<'EOF'
import sys  # noqa: F401
EOF
cat > "$R/src/eslint_no_reason.js" <<'EOF'
// eslint-disable-next-line no-console
console.log(1);
EOF
cat > "$R/src/ts_ignore.ts" <<'EOF'
// @ts-ignore
const n: number = "s";
EOF
cat > "$R/src/nolint_bare.go" <<'EOF'
package main

func f() { g() //nolint
}
EOF
printf '/*\n * docs\n * workaround for the old parser\n */\nconst a = 1;\n' > "$R/src/block.js"
cat > "$R/src/korean.sh" <<'EOF'
#!/usr/bin/env bash
# 일단 이렇게 둔다
echo hi
EOF
cat > "$R/src/allow.rs" <<'EOF'
#[allow(dead_code)]
fn unused() {}
EOF
cat > "$R/src/Warn.java" <<'EOF'
class Warn {
  @SuppressWarnings("unchecked")
  void f() {}
}
EOF
cat > "$R/src/Pragma.cs" <<'EOF'
class P {
#pragma warning disable CS0168
  void F() { int x; }
}
EOF
cat > "$R/src/cop.rb" <<'EOF'
# rubocop:disable Style/Documentation
class A; end
EOF
cat > "$R/src/legacy.py" <<'EOF'
x = 1
# FIXME: keep for old clients
# FIXME: drop this branch
EOF
printf '%s\n%s\n' "$LEDGER_HEAD" '| src/legacy.py | # FIXME: keep for old clients | old clients still call it | human | 2026-12-19 |' > "$R/docs/COMMENT-LEDGER.md"
commit_all catch
run_check "$BASE"
expect "blocked lines exit 1" 1 "$RC"
expect "14 BLOCK lines" 14 "$(blocks)"
for f in src/temp_word.py:1 src/noqa_bare.py:1 src/type_ignore.py:1 src/noqa_no_reason.py:1 \
  src/eslint_no_reason.js:1 src/ts_ignore.ts:1 src/nolint_bare.go:3 src/block.js:3 src/korean.sh:2 \
  src/allow.rs:1 src/Warn.java:2 src/Pragma.cs:2 src/cop.rb:1 src/legacy.py:3; do
  has "BLOCK $f " && ok "caught $f" || bad "missed $f"
done
has "src/legacy.py:2 " && bad "the approved line was blocked" || ok "the approved line passes"

echo "C2 the 10 sample lines that must pass"
new_repo
cat > "$R/src/plain.py" <<'EOF'
# compute the total
total = 1
EOF
cat > "$R/src/doc.py" <<'EOF'
DOC = """
# HACK is a word users type
"""
EOF
cat > "$R/src/escaped.js" <<'EOF'
const s = "a \" // HACK";
EOF
cat > "$R/src/noqa_ok.py" <<'EOF'
import os  # noqa: F401  # re-exported for plugins
EOF
cat > "$R/src/eslint_ok.js" <<'EOF'
// eslint-disable-next-line no-console -- CLI output is the product
console.log(1);
EOF
cat > "$R/src/nolint_ok.go" <<'EOF'
package main

func f() { g() //nolint:errcheck // close error is irrelevant on read
}
EOF
cat > "$R/src/expect.rs" <<'EOF'
#[expect(dead_code, reason = "used by the macro")]
fn unused() {}
EOF
cat > "$R/src/Ok.java" <<'EOF'
class Ok {
  @SuppressWarnings("unchecked") // generic array from varargs
  void f() {}
}
EOF
cat > "$R/src/legacy.py" <<'EOF'
x = 1
# FIXME: keep for old clients
EOF
printf '%s\n%s\n' "$LEDGER_HEAD" '| src/legacy.py | # FIXME: keep for old clients | old clients still call it | human | 2026-12-19 |' > "$R/docs/COMMENT-LEDGER.md"
cat > "$R/src/gen.sh" <<'EOF'
cat <<'TXT'
# HACK in generated text
TXT
EOF
commit_all pass
run_check "$BASE"
expect "clean lines exit 0" 0 "$RC"
expect "0 BLOCK lines" 0 "$(blocks)"
[ "$RC" = 0 ] || printf '%s\n' "$OUT" | sed 's/^/      /'

echo "C3 lines that were already there are not judged"
new_repo
printf 'x = 1  # HACK old\n' > "$R/src/legacy.py"; commit_all old
B2="$(git -C "$R" rev-parse HEAD)"
printf 'x = 1  # HACK old\ny = 2\n' > "$R/src/legacy.py"; commit_all new
run_check "$B2"
expect "only the new line is read" 0 "$RC"

echo "C4 docs, generated files and unknown file types"
new_repo
printf '# HACK in docs\n' > "$R/docs/notes.md"
printf 'gen.py linguist-generated\n' > "$R/.gitattributes"
printf 'x = 1  # HACK generated\n' > "$R/gen.py"
printf '{"a": 1}\n' > "$R/data.json"
commit_all misc
run_check "$BASE"
expect "md, generated and json pass" 0 "$RC"
has "SKIP data.json" && ok "unknown type listed as SKIP" || bad "no SKIP line: $OUT"

echo "C5 the result file is bound to the checked commit"
new_repo
printf 'x = 1  # HACK\n' > "$R/src/legacy.py"; commit_all bad
HEAD_BAD="$(git -C "$R" rev-parse HEAD)"
run_check "$BASE"
RF="$(python3 "$RESULTS" --cwd "$R" path comment-check --base "$BASE")"
# macOS: the temp dir is under /var, a link to /private/var, and the script prints the real path
case "$RF" in "$(cd "$R" && pwd -P)"/.git/sos/results/"$HEAD_BAD"/comment-check@"$BASE".json) ok "result path holds the HEAD and the base";; *) bad "result path: $RF";; esac
grep -q '"status": "FAIL"' "$RF" && ok "FAIL recorded" || bad "result: $(cat "$RF" 2>/dev/null)"
printf 'x = 2\n' > "$R/src/legacy.py"; commit_all fix
run_check "$BASE"
grep -q '"status": "PASS"' "$(python3 "$RESULTS" --cwd "$R" path comment-check --base "$BASE")" && ok "PASS recorded for the new HEAD" || bad "no PASS"
HEAD_FIX="$(git -C "$R" rev-parse HEAD)"
run_check HEAD~1
PYTHONPATH="$PLUGIN/scripts" python3 -c 'import sys; from pathlib import Path; from sos_results import result_problem; sys.exit(0 if result_problem(Path(sys.argv[1]), "comment-check", sys.argv[2], sys.argv[3]) is None else 1)' "$R/.git/sos" "$HEAD_FIX" "$BASE"
expect "a run against a nearer base keeps the result for the PR base" 0 "$?"
printf 'x = 3  # HACK\n' > "$R/src/legacy.py"; commit_all again
run_check HEAD~1
PYTHONPATH="$PLUGIN/scripts" python3 -c 'import sys; from pathlib import Path; from sos_results import result_problem; sys.exit(0 if result_problem(Path(sys.argv[1]), "comment-check", sys.argv[2], sys.argv[3]) is None else 1)' "$R/.git/sos" "$(git -C "$R" rev-parse HEAD)" "$BASE"
expect "no result for the PR base until the check runs against it" 1 "$?"
git -C "$R" reset -q --hard "$HEAD_FIX"
run_check "$BASE" --head "$HEAD_BAD"
expect "--head checks an older commit" 1 "$RC"
git -C "$R" checkout -q -b empty "$BASE"
run_check "$BASE"
expect "nothing changed exits 0" 0 "$RC"
grep -q '"status": "N/A"' "$(python3 "$RESULTS" --cwd "$R" path comment-check --base "$BASE")" && ok "N/A when no file applies" || bad "not N/A"

echo "C6 errors exit 2"
new_repo
run_check no-such-ref
expect "unknown base" 2 "$RC"
run_check "$BASE" --head no-such-ref
expect "unknown head" 2 "$RC"
run_check
expect "missing base" 2 "$RC"

echo "C7 suppression forms across languages"
new_repo
cat > "$R/src/forms.py" <<'EOF'
a = 1  # type: ignore[assignment]  # stub is wrong upstream
b = 2  # pylint: disable=invalid-name
c = 3  # pragma: no cover
EOF
cat > "$R/src/forms.ts" <<'EOF'
// @ts-expect-error the fixture is typed loosely
const n: number = "s";
// @ts-expect-error
const m: number = "s";
/* eslint-disable */
EOF
cat > "$R/src/forms.sh" <<'EOF'
#!/bin/sh
# shellcheck disable=SC2034  # read by the caller
# shellcheck disable=SC2086
echo "# HACK in a string" # ok
EOF
cat > "$R/src/Forms.cs" <<'EOF'
class F {
  [SuppressMessage("Style", "IDE0060", Justification = "public API shape")]
  void A(int x) {}
  [SuppressMessage("Style", "IDE0060")]
  void B(int x) {}
}
EOF
cat > "$R/src/forms.rs" <<'EOF'
#[allow(
    dead_code,
    reason = "kept for the FFI table"
)]
fn a() {}
fn b<'a>(s: &'a str) -> &'a str { s } // lifetime quotes are not strings
#[allow(unused)]
fn c() {}
EOF
cat > "$R/src/forms.yml" <<'EOF'
key: don't stop # plain comment
run: |
  # HACK inside a block scalar is text
EOF
commit_all forms
run_check "$BASE"
for f in src/forms.py:2 src/forms.py:3 src/forms.ts:3 src/forms.ts:5 src/forms.sh:3 src/Forms.cs:4 src/forms.rs:7; do
  has "BLOCK $f " && ok "caught $f" || bad "missed $f"
done
for f in src/forms.py:1 src/forms.ts:1 src/forms.sh:2 src/forms.sh:4 src/Forms.cs:2 src/forms.rs:1 src/forms.rs:6 src/forms.yml; do
  has "BLOCK $f" && bad "false block $f" || ok "passes $f"
done

echo "C8 the stopgap word list matches words, not substrings"
new_repo
cat > "$R/src/words.py" <<'EOF'
# the hackathon team owns this
# shackle the input
# xxx_count is lower case
EOF
commit_all words
run_check "$BASE"
expect "word boundaries hold" 0 "$RC"

echo "C10 review A: shifts, JS regex and template code, multi-line blocks, YAML quoted lines"
new_repo
cat > "$R/src/shift.sh" <<'EOF'
count=$((1 << bits))
# HACK after a shift
EOF
cat > "$R/src/shift.rb" <<'EOF'
items <<value
# HACK after a push
EOF
cat > "$R/src/regex.js" <<'EOF'
const re = /["']/; // HACK after a regex
const half = total / 2; // plain note after a division
const t = `text // kludge inside template text ${(() => { // HACK inside template code
  return 1;
})()} end`;
/*
 eslint-disable no-console
*/
/*
 * eslint-disable no-alert --
 * the dialog is the product
 */
EOF
cat > "$R/src/quoted.yml" <<'EOF'
message: "hello
  # HACK inside a quoted value
  world"
other: 'it''s # fine'
EOF
commit_all review-a
run_check "$BASE"
for f in src/shift.sh:2 src/shift.rb:2 src/regex.js:1 src/regex.js:3 src/regex.js:6; do
  has "BLOCK $f " && ok "caught $f" || bad "missed $f"
done
for f in src/regex.js:2 src/regex.js:9 src/regex.js:10 src/regex.js:11 src/quoted.yml; do
  has "BLOCK $f" && bad "false block $f" || ok "passes $f"
done
expect "only those five lines" 5 "$(blocks)"

echo "C11 review A round 2: a division after a postfix ++, a regex opening a template hole"
new_repo
cat > "$R/src/postfix.js" <<'EOF'
const n = count++ / 2; // HACK after a postfix division
const t = `${/["']/.test(value) /* HACK in a hole */}`;
EOF
commit_all review-a2
run_check "$BASE"
for f in src/postfix.js:1 src/postfix.js:2; do
  has "BLOCK $f " && ok "caught $f" || bad "missed $f"
done
has "「kludge」" && bad "template text was read as a comment" || ok "template text is not a comment"

echo "C9 every row of the form table: the written form passes, the form without its reason blocks"
OUT="$(PYTHONPATH="$PLUGIN/scripts" python3 - <<'PY'
from sos_comment_lex import Scan
from sos_comment_rules import ATTRIBUTES, DIRECTIVES, attribute_findings, judge_comment

WHY = "kept for the legacy caller"
for d in DIRECTIVES:
    lang = sorted(d.langs)[0] if d.langs else "python"
    form, _, above = d.form.partition(" — 윗줄에 ")
    has_above = bool(above)
    ok_text = form.replace("<사유>", WHY)
    ok_above = ["// " + WHY] if has_above else []
    bare = form.replace("<사유>", "").replace(" -- ", " ").rstrip(" #/-:")
    good = [f for f in judge_comment(ok_text, ok_above, lang) if f.startswith("suppress")]
    bad = [f for f in judge_comment(bare, [], lang) if f.startswith("suppress")]
    if d.banned:
        for sample in ("// @ts-ignore " + WHY, "// @ts-nocheck " + WHY):
            hit = [f for f in judge_comment(sample, [], lang) if f.startswith("suppress " + d.id)]
            print(("ok" if hit else "FAIL"), d.id, "is never accepted:", sample.split()[1])
        continue
    print(("ok" if not good else "FAIL"), d.id, "form passes", good)
    print(("ok" if bad else "FAIL"), d.id, "form without its reason blocks")
for a in ATTRIBUTES:
    lang = sorted(a.langs)[0]
    text = a.form.replace("<사유>", WHY)
    code, _, comment = text.partition(" // ")
    sc = Scan(code={1: code.replace(f'"{WHY}"', '"S"')}, comments={1: ["// " + comment]} if comment else {})
    good = attribute_findings(lang, sc, {1})
    bare = Scan(code={1: code.replace(f'"{WHY}"', '""')})
    bad = attribute_findings(lang, bare, {1})
    print(("ok" if not good else "FAIL"), a.id, "form passes", good)
    print(("ok" if bad else "FAIL"), a.id, "form without its reason blocks")
PY
)"
while IFS= read -r line; do
  case "$line" in ok\ *) ok "${line#ok }";; *) bad "$line";; esac
done <<<"$OUT"

summary
