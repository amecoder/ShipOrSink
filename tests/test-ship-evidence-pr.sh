#!/usr/bin/env bash
# Ship evidence step, task T3: sos_evidence.py body / update / verify write the
# evidence region of the PR body, swap it whole after a new run, and check what
# GitHub holds against the result; plus the as-is pair from the preview folder.
# gh is faked (tests/fixtures/evidence/fake_gh.py), Playwright too.
# Usage: test-ship-evidence-pr.sh [TC-prefix]   e.g. TC-008 runs only the AC-08 cases,
# R-T3 only the PR review regressions (R-T3B the second review's).
# A prefix that matches no case exits 1, so an empty run never reads as a pass.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
# shellcheck source=SCRIPTDIR/_evidence_lib.sh
. "$(dirname "$0")/_evidence_lib.sh"
TAB="$(printf '\t')"
START="<!-- sos:evidence:start -->"
END="<!-- sos:evidence:end -->"
CUR=""

chk() {  # chk <description> <command...>: ok when the command succeeds
  local d=$1; shift
  if "$@"; then ok "$CUR $d"; else bad "$CUR $d"; fi
}
is() {  # is <description> <expected> <actual>
  if [ "$2" = "$3" ]; then ok "$CUR $1"; else bad "$CUR $1 (expected [$2], got [$3])"; fi
}
out_has() { printf '%s\n%s\n' "$OUT" "$ERR" | grep -qF -- "$1"; }
has() { grep -qF -- "$2" "$1"; }
lacks() { [ -f "$1" ] && ! grep -qF -- "$2" "$1"; }
count() { grep -cF -- "$2" "$1" 2>/dev/null || true; }
pr_body() { echo "$FK/pr-body.md"; }
gh_edits() { grep -E '^pr edit' "$FK/gh.log" 2>/dev/null || true; }
short() { git -C "$R" rev-parse HEAD | cut -c1-12; }
two_pass() { ev_init "AC-01 로그인 버튼이 보인다${TAB}passed" "AC-02 메뉴가 열린다${TAB}passed"; }
touch_tsx() { printf 'export const Login = () => <button>%s</button>;\n' "${1:-sign in}" > "$R/src/Login.tsx"; }
evidence_dir() { echo "$(dirname "$(ev_result_path)")/evidence@$BASE"; }
summary_file() { printf '## 요약\n\n%s\n' "${1:-로그인 버튼을 바꿨어.}" > "$FK/summary.md"; }
file_count() { rq 'sum(len(a["files"]) for a in r["acs"]) + len(r.get("as_is") or [])'; }
region() {  # region <file>: the text between the markers
  python3 - "$1" "$START" "$END" <<'EOF'
import sys
t = open(sys.argv[1], encoding="utf-8").read()
s, e = t.find(sys.argv[2]), t.find(sys.argv[3])
print(t[s:e] if 0 <= s < e else "")
EOF
}
section() {  # section <file> <heading start>: lines under that ### heading up to the next one
  python3 - "$1" "$2" <<'EOF'
import sys
out, on = [], False
for line in open(sys.argv[1], encoding="utf-8"):
    if line.startswith("### "):
        on = line.startswith("### " + sys.argv[2])
        continue
    if line.startswith("<!-- sos:evidence:end"):
        on = False
    if on:
        out.append(line)
print("".join(out), end="")
EOF
}

# body_args: split OUT of `body` into BF (the body file) and ATTACH (the rest)
body_args() {
  BF="$(printf '%s\n' "$OUT" | sed -n 1p)"
  ATTACH=()
  local line
  while IFS= read -r line; do [ -n "$line" ] && ATTACH+=("$line"); done < <(printf '%s\n' "$OUT" | sed 1d)
}
ev_gh() {  # ev_gh ARGS...: the fake gh in $R, as ship would call it; sets GRC
  (cd "$R" && env PATH="$FK/bin:$FK/tools" EV_FAKE="$FK" gh "$@" >"$FK/gh.out" 2>"$FK/gh.err")
  GRC=$?
}
pass_run() {  # a PASS result for HEAD (two ACs)
  two_pass; touch_tsx; ev_commit
  ev_run run main
}
make_pr() {  # PASS at commit A, PR 7 created from `body`; A's asset URLs kept
  pass_run; summary_file
  ev_run body main --summary-file "$FK/summary.md"
  body_args
  ev_gh pr create --title t --body-file "$BF" "${ATTACH[@]}"
  A_URLS="$(grep -oE 'https://github.com/user-attachments/assets/[0-9]+' "$(pr_body)" | sort -u)"
}
next_commit() { touch_tsx "${1:-log in}"; ev_commit; }
no_old_urls() {
  local u
  for u in $A_URLS; do grep -qF -- "$u" "$(pr_body)" && return 1; done
  return 0
}
edit_body() {  # edit_body <python expression over t>: rewrite the stored PR body
  python3 - "$(pr_body)" "$1" <<'EOF'
import re, sys
p = sys.argv[1]
t = open(p, encoding="utf-8").read()
t = eval(sys.argv[2], {"t": t, "re": re})
open(p, "w", encoding="utf-8").write(t)
EOF
}
png() {  # png <file> <width>: a small valid PNG of that width
  python3 - "$1" "$2" <<'EOF'
import struct, sys, zlib
w, h = int(sys.argv[2]), 4
raw = b"".join(b"\0" + b"\xff\xff\xff" * w for _ in range(h))
def chunk(k, d):
    return struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d) & 0xffffffff)
data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) \
    + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
open(sys.argv[1], "wb").write(data)
EOF
}
PREVIEW="docs/features/2026-12-24_x/preview"
preview_run() {  # preview_run <as-is file name>...: commit those as-is shots, run with --preview-dir
  two_pass; touch_tsx; mkdir -p "$R/$PREVIEW"
  printf '# 시안\n' > "$R/$PREVIEW/PREVIEW.md"
  local n
  for n in "$@"; do png "$R/$PREVIEW/$n" 1024; done
  ev_commit
  ev_run run main --preview-dir "$PREVIEW"
  summary_file
  ev_run body main --summary-file "$FK/summary.md"
  body_args
}
attach_has() {
  local a
  for a in "${ATTACH[@]}"; do case "$a" in *"$1") return 0 ;; esac; done
  return 1
}

tc_007_1() {
  pass_run; summary_file
  ev_run body main --summary-file "$FK/summary.md"
  body_args
  is "exit 0" 0 "$RC"
  chk "body file exists" test -f "$BF"
  is "body starts with the summary" "$(cat "$FK/summary.md")" "$(head -n 3 "$BF")"
  is "one start marker" 1 "$(count "$BF" "$START")"
  is "one end marker" 1 "$(count "$BF" "$END")"
  chk "### AC-01 heading" has "$BF" "### AC-01"
  chk "### AC-02 heading" has "$BF" "### AC-02"
  chk "HEAD's 12 characters" has "$BF" "$(short)"
}
tc_007_2() {  # the printed arguments go straight to gh pr create
  make_pr
  is "gh pr create exit 0" 0 "$GRC"
  is "--attach per file" "$(file_count)" "$(grep -E '^pr create' "$FK/gh.log" | grep -oE -- '--attach' | wc -l | tr -d ' ')"
  local reg; reg="$(region "$(pr_body)")"
  chk "region has asset URLs" grep -qF "https://github.com/user-attachments/assets/" <<<"$reg"
  chk "region has no ./ reference" bash -c '! grep -qE "\]\(\./|^\./" <<<"$1"' _ "$reg"
}
tc_007_3() {  # N/A and SKIP: the summary alone
  two_pass; printf 'def api():\n    return 2\n' > "$R/src/api.py"; ev_commit
  ev_run run main; summary_file
  ev_run body main --summary-file "$FK/summary.md"
  body_args
  is "N/A: exit 0" 0 "$RC"
  chk "N/A: body equals the summary" cmp -s "$BF" "$FK/summary.md"
  chk "N/A: no marker" lacks "$BF" "$START"
  is "N/A: no --attach" 0 "${#ATTACH[@]}"
  two_pass; touch_tsx; ev_commit; echo "2.45.0" > "$FK/gh-version"
  ev_run run main; summary_file
  ev_run body main --summary-file "$FK/summary.md"
  body_args
  is "SKIP: exit 0" 0 "$RC"
  chk "SKIP: body equals the summary" cmp -s "$BF" "$FK/summary.md"
  is "SKIP: no --attach" 0 "${#ATTACH[@]}"
}
tc_007_4() {  # a summary that already holds a region keeps one region
  pass_run
  printf '## 요약\n\n%s\n옛 증거\n%s\n' "$START" "$END" > "$FK/summary.md"
  ev_run body main --summary-file "$FK/summary.md"
  body_args
  is "exit 0" 0 "$RC"
  is "one start marker" 1 "$(count "$BF" "$START")"
  chk "old region gone" lacks "$BF" "옛 증거"
}
tc_007_5() {  # FAIL: no body file
  ev_init "AC-01 로그인 버튼이 보인다${TAB}passed" "AC-02 메뉴가 열린다${TAB}failed"
  touch_tsx; ev_commit
  ev_run run main; summary_file
  ev_run body main --summary-file "$FK/summary.md"
  is "exit 1" 1 "$RC"
  chk "no body file" test ! -e "$(evidence_dir)/pr-body.md"
}
tc_007_6() {  # the result belongs to an earlier commit
  pass_run; next_commit; summary_file
  ev_run body main --summary-file "$FK/summary.md"
  is "exit 1" 1 "$RC"
  chk "says this commit has no evidence" out_has "이 커밋의 증거가 없어"
}

tc_008_1() {  # a new commit without a new run: update refuses
  make_pr; next_commit; : > "$FK/gh.log"
  ev_run update main --pr 7
  is "exit 1" 1 "$RC"
  is "no pr edit" "" "$(gh_edits)"
}
tc_008_2() {
  make_pr; next_commit
  ev_run run main
  ev_run update main --pr 7
  is "exit 0" 0 "$RC"
  chk "pr edit 7 --body-file" grep -qE '^pr edit 7 .*--body-file' "$FK/gh.log"
  chk "region names B" has "$(pr_body)" "$(short)"
  chk "region has new asset URLs" grep -qF "https://github.com/user-attachments/assets/" <<<"$(region "$(pr_body)")"
  chk "no URL from A is left" no_old_urls
}
tc_008_3() {  # text around the region is kept byte for byte
  make_pr
  printf '\n## 리뷰 메모\n뒤 글은 그대로다.\n' >> "$(pr_body)"
  local before_pre before_post
  before_pre="$(python3 -c 'import sys; t=open(sys.argv[1]).read(); print(t[:t.find(sys.argv[2])], end="")' "$(pr_body)" "$START")"
  before_post="$(python3 -c 'import sys; t=open(sys.argv[1]).read(); e=t.find(sys.argv[2]); print(t[e+len(sys.argv[2]):], end="")' "$(pr_body)" "$END")"
  next_commit; ev_run run main
  ev_run update main --pr 7
  is "exit 0" 0 "$RC"
  is "text before the region" "$before_pre" "$(python3 -c 'import sys; t=open(sys.argv[1]).read(); print(t[:t.find(sys.argv[2])], end="")' "$(pr_body)" "$START")"
  is "text after the region" "$before_post" "$(python3 -c 'import sys; t=open(sys.argv[1]).read(); e=t.find(sys.argv[2]); print(t[e+len(sys.argv[2]):], end="")' "$(pr_body)" "$END")"
}
tc_008_4() {  # the PR was opened without a region
  pass_run
  printf '요약만 있다.\n' > "$(pr_body)"
  ev_run update main --pr 7
  is "exit 0" 0 "$RC"
  is "summary kept first" "요약만 있다." "$(head -n 1 "$(pr_body)")"
  is "region added once" 1 "$(count "$(pr_body)" "$START")"
  chk "region at the end" python3 -c 'import sys; t=open(sys.argv[1]).read(); assert t.index(sys.argv[2]) > t.index("요약만")' "$(pr_body)" "$START"
}
tc_008_5() {  # the new result has nothing to attach
  make_pr; next_commit; echo fail > "$FK/pw-version"
  ev_run run main
  ev_run update main --pr 7
  is "exit 0" 0 "$RC"
  chk "region says no evidence" grep -qF "이 커밋의 증거 없음" <<<"$(region "$(pr_body)")"
  chk "region names the reason" grep -qF "playwright 없음" <<<"$(region "$(pr_body)")"
  chk "region names B" has "$(pr_body)" "$(short)"
  chk "no URL from A is left" no_old_urls
}
tc_008_6() {  # a start marker without its end
  make_pr
  edit_body 't.replace("<!-- sos:evidence:end -->", "")'
  next_commit; ev_run run main; : > "$FK/gh.log"
  ev_run update main --pr 7
  is "exit 1" 1 "$RC"
  is "no pr edit" "" "$(gh_edits)"
}

tc_009_1() {
  make_pr
  ev_run verify main --pr 7
  is "exit 0" 0 "$RC"
}
tc_009_2() {  # AC-02 lost its URL
  make_pr
  edit_body 're.sub(r"(### AC-02[^\n]*\n(?:(?!### )[^\n]*\n)*?)[^\n]*https://[^\n]*\n", r"\1", t, count=1)'
  ev_run verify main --pr 7
  is "exit 1" 1 "$RC"
  chk "names AC-02" out_has "AC-02"
}
tc_009_3() {  # the PR head is another commit
  make_pr
  echo "0123456789abcdef0123456789abcdef01234567" > "$FK/pr-head"
  ev_run verify main --pr 7
  is "exit 1" 1 "$RC"
  chk "says the PR head differs" out_has "PR 머리"
}
tc_009_4() {  # an upload that never happened
  make_pr
  edit_body 're.sub(r"https://github.com/user-attachments/assets/[0-9]+", "./AC-01-1.png", t, count=1)'
  ev_run verify main --pr 7
  is "exit 1" 1 "$RC"
  chk "names the local file" out_has "AC-01-1.png"
}
tc_009_5() {  # an old URL left under AC-01
  make_pr
  edit_body 're.sub(r"(### AC-01[^\n]*\n)", r"\1\n![AC-01 old](https://github.com/user-attachments/assets/9999)\n", t, count=1)'
  ev_run verify main --pr 7
  is "exit 1" 1 "$RC"
  chk "names AC-01" out_has "AC-01"
}
tc_009_6() {  # an AC the result does not have
  make_pr
  edit_body 't.replace("<!-- sos:evidence:end -->", "### AC-03 — 없는 것\n\n<!-- sos:evidence:end -->")'
  ev_run verify main --pr 7
  is "exit 1" 1 "$RC"
  chk "names AC-03" out_has "AC-03"
}
tc_009_7() {  # gh pr view fails
  make_pr; echo view > "$FK/gh-fail"
  ev_run verify main --pr 7
  is "exit 2" 2 "$RC"
}

tc_010_1() {
  preview_run as-is.png
  is "run PASS" PASS "$(rq 'r["status"]')"
  chk "viewport width 1024 reaches Playwright" grep -qx 'SOS_EVIDENCE_VIEWPORT_WIDTH=1024' "$FK/npx-env.log"
  chk "region has 바꾸기 전 (as-is)" has "$BF" "### 바꾸기 전 (as-is)"
  chk "as-is referenced" grep -qF "./as-is.png" <<<"$(section "$BF" "바꾸기 전")"
  chk "as-is attached" attach_has "/as-is.png"
}
tc_010_2() {  # no as-is: a new screen
  preview_run
  chk "region has 바꾸기 전 (as-is)" has "$BF" "### 바꾸기 전 (as-is)"
  chk "says 새 화면" grep -qF "새 화면" <<<"$(section "$BF" "바꾸기 전")"
  chk "no as-is attached" bash -c '! printf "%s\n" "$@" | grep -q "as-is"' _ "${ATTACH[@]}"
}
tc_010_3() {  # an as-is named for one AC
  preview_run as-is.AC-02.png
  chk "under ### AC-02" grep -qF "./as-is.AC-02.png" <<<"$(section "$BF" "AC-02")"
  chk "not under ### AC-01" bash -c '! grep -qF "as-is" <<<"$1"' _ "$(section "$BF" "AC-01")"
  chk "attached" attach_has "/as-is.AC-02.png"
}

# --- PR review regressions (codex, T3 first review) ---
r_t3_1_update_other_pr_head() {  # PR still on the old commit: update must not touch the body
  make_pr; local a; a="$(git -C "$R" rev-parse HEAD)"
  next_commit; ev_run run main
  echo "$a" > "$FK/pr-head"; : > "$FK/gh.log"
  local before; before="$(cat "$(pr_body)")"
  ev_run update main --pr 7
  is "exit 1" 1 "$RC"
  is "no pr edit" "" "$(gh_edits)"
  is "body untouched" "$before" "$(cat "$(pr_body)")"
}
r_t3_2a_foreign_url() {  # same count, a URL that is not a GitHub asset
  make_pr
  edit_body 're.sub(r"https://github.com/user-attachments/assets/[0-9]+", "https://example.org/a.png", t, count=1)'
  ev_run verify main --pr 7
  is "exit 1" 1 "$RC"
}
r_t3_2b_swapped_after_pin() {  # verified once, then one asset swapped for another
  make_pr
  ev_run verify main --pr 7
  is "first verify exit 0" 0 "$RC"
  edit_body 're.sub(r"https://github.com/user-attachments/assets/[0-9]+", "https://github.com/user-attachments/assets/9999", t, count=1)'
  ev_run verify main --pr 7
  is "second verify exit 1" 1 "$RC"
}
r_t3_2c_old_commit_url() {  # after update, one URL from commit A put back
  make_pr
  ev_run verify main --pr 7
  local old; old="$(printf '%s\n' "$A_URLS" | head -n 1)"
  next_commit; ev_run run main
  ev_run update main --pr 7
  rm -f "$(dirname "$(ev_result_path)")"/evidence-pins/pr-7@"$BASE".json
  edit_body "re.sub(r\"https://github.com/user-attachments/assets/[0-9]+\", \"$old\", t, count=1)"
  ev_run verify main --pr 7
  is "verify exit 1" 1 "$RC"
  chk "names the old URL" out_has "$old"
}
r_t3_3_two_regions() {  # a second region from another commit appended
  make_pr
  edit_body 't + "\n" + t[t.find("<!-- sos:evidence:start -->"):t.find("<!-- sos:evidence:end -->") + len("<!-- sos:evidence:end -->")].replace("assets/", "assets/8") + "\n"'
  ev_run verify main --pr 7
  is "exit 1" 1 "$RC"
}
r_t3_4_skip_with_broken_old_region() {  # SKIP now, the old region lost its end marker
  make_pr; next_commit; echo fail > "$FK/pw-version"
  ev_run run main
  edit_body 't.replace("<!-- sos:evidence:end -->", "")'
  ev_run verify main --pr 7
  is "exit 1" 1 "$RC"
}
r_t3_5_as_is_for_absent_ac() {  # as-is for AC-02 while the run took only AC-01
  ev_init "AC-01 로그인 버튼이 보인다${TAB}passed"; touch_tsx; mkdir -p "$R/$PREVIEW"
  printf '# 시안\n' > "$R/$PREVIEW/PREVIEW.md"; png "$R/$PREVIEW/as-is.AC-02.png" 1024; ev_commit
  ev_run run main --preview-dir "$PREVIEW"; summary_file
  ev_run body main --summary-file "$FK/summary.md"; body_args
  is "exit 0" 0 "$RC"
  is "as-is of AC-02 not kept" 0 "$(rq 'len(r.get("as_is") or [])')"
  chk "as-is of AC-02 not attached" bash -c '! printf "%s\n" "$@" | grep -q "as-is"' _ "${ATTACH[@]}"
}
r_t3_6_second_url_on_a_line() {  # an old image put on the same line as a good one
  make_pr
  edit_body 're.sub(r"(!\[AC-01 1\]\(https://[^)]+\))", r"\1 ![old](https://github.com/user-attachments/assets/9999)", t, count=1)'
  ev_run verify main --pr 7
  is "exit 1" 1 "$RC"
}
r_t3_7_bytes_before_region_kept() {  # [제안]: trailing blank lines of a body without a region
  chk "trailing newlines kept" python3 - "$PLUGIN/scripts" <<'EOF'
import sys
sys.path.insert(0, sys.argv[1])
from sos_evidence_pr import replace_region
for body in ("x\n\n\n", "x", "x\n", "  \n"):
    out = replace_region(body, "R")
    assert out.startswith(body), (body, out)
    assert out.endswith("R\n"), out
EOF
}

# --- PR review regressions (codex, T3 second review) ---
r_t3b_1_update_twice_same_commit() {  # verified, then updated again at the same commit
  make_pr
  ev_run verify main --pr 7
  ev_run update main --pr 7
  is "second update exit 0" 0 "$RC"
}
r_t3b_2_rerun_keeps_pin() {  # a new run at the same HEAD must not drop the pin
  make_pr
  ev_run verify main --pr 7
  ev_run run main
  edit_body 're.sub(r"https://github.com/user-attachments/assets/[0-9]+", "https://github.com/user-attachments/assets/9999", t, count=1)'
  ev_run verify main --pr 7
  is "verify after rerun and swap exit 1" 1 "$RC"
}
r_t3b_3_image_hidden_in_comment() {  # the picture line turned into an HTML comment
  make_pr
  edit_body 're.sub(r"!\[AC-01 1\]\((https://[^)]+)\)", r"<!-- \1 -->", t, count=1)'
  ev_run verify main --pr 7
  is "exit 1" 1 "$RC"
}
r_t3b_4_image_on_heading_line() {  # an old image put on the AC heading line
  make_pr
  edit_body 're.sub(r"(### AC-01[^\n]*)", r"\1 ![old](https://github.com/user-attachments/assets/9999)", t, count=1)'
  ev_run verify main --pr 7
  is "exit 1" 1 "$RC"
}

# --- PR review regressions (codex, T3 third review) ---
r_t3c_1_failed_edit_keeps_pin() {  # pinned, URL swapped, then an update whose upload fails
  make_pr
  ev_run verify main --pr 7
  edit_body 're.sub(r"https://github.com/user-attachments/assets/[0-9]+", "https://github.com/user-attachments/assets/9999", t, count=1)'
  echo edit > "$FK/gh-fail"
  ev_run update main --pr 7
  is "failed update exit 2" 2 "$RC"
  rm -f "$FK/gh-fail"
  ev_run verify main --pr 7
  is "verify after the failed update exit 1" 1 "$RC"
}
r_t3c_2_image_inside_multiline_comment() {  # <!-- and --> on their own lines around a picture
  make_pr
  edit_body 're.sub(r"(!\[AC-01 1\]\([^)]+\))", "<!--\n" + r"\1" + "\n-->", t, count=1)'
  ev_run verify main --pr 7
  is "exit 1" 1 "$RC"
}
r_t3c_3_url_in_e2e_title() {  # a title that holds a URL is not a stray reference
  ev_init "AC-01 https://example.org 차단 화면이 보인다${TAB}passed"; touch_tsx; ev_commit
  ev_run run main; summary_file
  ev_run body main --summary-file "$FK/summary.md"; body_args
  ev_gh pr create --title t --body-file "$BF" "${ATTACH[@]}"
  ev_run verify main --pr 7
  is "verify exit 0" 0 "$RC"
}

r_t3c_4_comment_marker_in_title() {  # [제안]: a title holding <!-- must not hide the files
  ev_init "AC-01 에디터에서 <!-- 를 입력한다${TAB}passed"; touch_tsx; ev_commit
  ev_run run main; summary_file
  ev_run body main --summary-file "$FK/summary.md"; body_args
  ev_gh pr create --title t --body-file "$BF" "${ATTACH[@]}"
  ev_run verify main --pr 7
  is "verify exit 0" 0 "$RC"
}

main() {
  local pat fn n=0
  pat="$(printf '%s' "${1:-}" | tr 'A-Z-' 'a-z_')"
  for fn in $(declare -F | awk '{print $3}' | grep -E '^(tc_[0-9]|r_t3_|r_t3b_|r_t3c_)' | sort); do
    case "$fn" in "$pat"*) ;; *) continue ;; esac
    n=$((n + 1))
    CUR="$(printf '%s' "$fn" | tr 'a-z_' 'A-Z-')"
    echo "$CUR"
    "$fn"
  done
  [ "$n" -gt 0 ] || { echo "  FAIL no case matches '${1:-}'"; echo "PASS=$PASS FAIL=1"; exit 1; }
  summary
}
# run only when called directly: test-ship-evidence-wiring.sh sources this file for its helpers
if [ "${BASH_SOURCE[0]}" = "$0" ]; then main "$@"; fi
