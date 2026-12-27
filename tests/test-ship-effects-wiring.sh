#!/usr/bin/env bash
# Backend evidence, task T5: the 「## 백엔드 증거」 section in the PR body region
# (sos_evidence.py body / update / verify with sos_effects_pr), the stealth
# merge gate's effects check (sos_effects.py gate, sos_stealth_merge), and the
# ship / cycle skill text with references/backend-evidence.md.
# gh is the screen evidence fake (tests/_evidence_lib.sh), the effects recorder
# the committed fake of tests/fixtures/effects/fx_data.py. No network.
# Usage: test-ship-effects-wiring.sh [TC-prefix]   e.g. TC-012 runs only the AC-12 cases.
# A prefix that matches no case exits 1, so an empty run never reads as a pass.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
# shellcheck source=SCRIPTDIR/_evidence_lib.sh
. "$(dirname "$0")/_evidence_lib.sh"
FXS="$PLUGIN/scripts/sos_effects.py"
SHIP="$PLUGIN/skills/ship/SKILL.md"
CYCLE="$PLUGIN/skills/cycle/SKILL.md"
REF="$PLUGIN/references/backend-evidence.md"
TAB="$(printf '\t')"
START="<!-- sos:evidence:start -->"
END="<!-- sos:evidence:end -->"
HEADING="## 백엔드 증거"
CUR=""

chk() { local d=$1; shift; if "$@"; then ok "$CUR $d"; else bad "$CUR $d"; fi; }
is() { if [ "$2" = "$3" ]; then ok "$CUR $1"; else bad "$CUR $1 (expected [$2], got [$3])"; fi; }
out_has() { printf '%s\n%s\n' "$OUT" "$ERR" | grep -qF -- "$1"; }
out_lacks() { ! printf '%s\n%s\n' "$OUT" "$ERR" | grep -qiF -- "$1"; }
has() { grep -qF -- "$2" "$1"; }
lacks() { [ -f "$1" ] && ! grep -qF -- "$2" "$1"; }
count_lines() { grep -cxF -- "$2" "$1" 2>/dev/null || true; }
pr_body() { echo "$FK/pr-body.md"; }
short() { git -C "$R" rev-parse HEAD | cut -c1-12; }

# --- the repo: ev_init's screen repo plus the fake effects recorder on main ---
BASE_FX='{"list": ["AC-01 주문을 만들면 201", "AC-02 결제를 부른다"], "scenarios": {
 "AC-01 주문을 만들면 201": {"out": {"response": {"status": 200}, "db_rows": {"orders": [{"id": "@UUID", "status": "new", "created_at": "@NOW"}]}, "events": [], "outbound_http": []}},
 "AC-02 결제를 부른다": {"out": {"response": {"status": 200}, "db_rows": {}, "events": [], "outbound_http": []}}}}'
SPANS='[{"service": "api", "name": "POST /pay", "span_id": "a", "parent_id": null, "start": 1},
 {"service": "payments", "name": "charge", "span_id": "b", "parent_id": "a", "start": 2}]'
head_fx() {  # head_fx [AC-01 rc]: the HEAD effects (status 201, paid, an outbound call, spans)
  printf '{"list": ["AC-01 주문을 만들면 201", "AC-02 결제를 부른다"], "scenarios": {
 "AC-01 주문을 만들면 201": {"rc": %s, "out": {"response": {"status": 201}, "db_rows": {"orders": [{"id": "@UUID", "status": "paid", "created_at": "@NOW"}]}, "events": [{"type": "order.paid"}], "outbound_http": []}},
 "AC-02 결제를 부른다": {"spans": %s, "out": {"response": {"status": 200}, "db_rows": {}, "events": [], "outbound_http": [{"method": "POST", "path": "/charge"}]}}}}\n' \
    "${1:-0}" "$SPANS"
}
fx_recorder() {
  cp "$ROOT/tests/fixtures/effects/fx_data.py" "$R/fx_data.py"
  printf '#!/usr/bin/env bash\nexec python3 "$(dirname "$0")/fx_data.py" "$@"\n' > "$R/effects.sh"
  chmod +x "$R/effects.sh"
}
wire_init() {  # wire_init [e2e titles...]: sets R, FK, BASE; feat/x = main
  ev_init "$@"
  git -C "$R" checkout -q main
  fx_recorder; printf '%s\n' "$BASE_FX" > "$R/fx.json"
  git -C "$R" add -A && git -C "$R" commit -qm recorder
  BASE="$(git -C "$R" rev-parse main)"
  git -C "$R" checkout -q -B feat/x main
}
backend_change() {  # backend_change [AC-01 rc]: api.py gets a new in-repo import, HEAD effects change
  printf 'def charge():\n    return 1\n' > "$R/src/pay.py"
  printf 'from src.pay import charge\n\n\ndef api():\n    return charge()\n' > "$R/src/api.py"
  head_fx "${1:-0}" > "$R/fx.json"
}

# fx_run ARGS...: sos_effects.py in $R (fake gh for gate); sets RC, OUT, ERR, LAST
fx_run() {
  if [ ! -f "$FXS" ]; then RC=127; OUT=""; ERR="sos_effects.py missing"; LAST=""; echo "    ($ERR)"; return; fi
  (cd "$R" && env EV_FAKE="$FK" SOS_EVIDENCE_GH="$FK/bin/gh" perl -e '
    my $t = shift; my $pid = fork; exit 127 unless defined $pid;
    if (!$pid) { setpgrp(0, 0); exec { $ARGV[0] } @ARGV or exit 127 }
    $SIG{ALRM} = sub { kill "TERM", -$pid; sleep 1; kill "KILL", -$pid; exit 142 };
    alarm $t; waitpid $pid, 0; exit($? & 127 ? 128 + ($? & 127) : $? >> 8);' \
    20 python3 "$FXS" "$@" >"$FK/out" 2>"$FK/err")
  RC=$?
  OUT="$(cat "$FK/out")"; ERR="$(cat "$FK/err")"
  LAST="$(printf '%s\n' "$OUT" | sed '/^[[:space:]]*$/d' | tail -n 1)"
}
fx_gate() { fx_run gate main --head "$(git -C "$R" rev-parse HEAD)" --pr 7; }
fx_result_path() { echo "$(dirname "$(ev_result_path)")/effects@$BASE.json"; }
fx_status() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["status"])' "$(fx_result_path)" 2>/dev/null; }
record() {  # record <STATUS> [detail]: an effects result written by hand for HEAD
  python3 "$PLUGIN/scripts/sos_results.py" --cwd "$R" record effects "$1" --base main --detail "${2:-손으로 씀}" >/dev/null
}
summary_file() { printf '## 요약\n\n주문 API 를 바꿨어.\n' > "$FK/summary.md"; }
body_args() {
  BF="$(printf '%s\n' "$OUT" | sed -n 1p)"
  ATTACH=()
  local line
  while IFS= read -r line; do [ -n "$line" ] && ATTACH+=("$line"); done < <(printf '%s\n' "$OUT" | sed 1d)
}
ev_gh() { (cd "$R" && env PATH="$FK/bin:$FK/tools" EV_FAKE="$FK" gh "$@" >"$FK/gh.out" 2>"$FK/gh.err"); }
body_of() { summary_file; ev_run body main --summary-file "$FK/summary.md"; body_args; }
pass_both() { wire_init; backend_change; ev_commit; ev_run run main; fx_run run main; }
make_pr() { pass_both; body_of; ev_gh pr create --title t --body-file "$BF" "${ATTACH[@]}"; }
region() {  # region <file>: the text between the markers
  python3 - "$1" "$START" "$END" <<'EOF'
import sys
t = open(sys.argv[1], encoding="utf-8").read()
s, e = t.find(sys.argv[2]), t.find(sys.argv[3])
print(t[s:e] if 0 <= s < e else "")
EOF
}
in_region() { region "$1" | grep -qF -- "$2"; }
not_in_region() { ! in_region "$@"; }
region_count() { region "$1" | grep -cxF -- "$2" || true; }
fences_paired() {  # every ``` line is a ```mermaid opener or a bare closer, in pairs
  python3 - "$1" <<'EOF'
import sys
fence = [ln for ln in open(sys.argv[1], encoding="utf-8").read().split("\n") if ln.lstrip().startswith(("```", "~~~"))]
ok = all(f in ("```mermaid", "```") for f in fence) and fence[0::2] == ["```mermaid"] * len(fence[0::2]) \
    and fence[1::2] == ["```"] * len(fence[1::2]) and len(fence) % 2 == 0 and fence
sys.exit(0 if ok else 1)
EOF
}
edit_cell() {  # edit_cell: one table cell of the PR body changed
  python3 - "$(pr_body)" <<'EOF'
import sys
p = sys.argv[1]; t = open(p, encoding="utf-8").read()
assert "| 200 | 201 |" in t
open(p, "w", encoding="utf-8").write(t.replace("| 200 | 201 |", "| 200 | 202 |", 1))
EOF
}

# --- AC-12 the section in body / update / verify ---
tc_012_1() {  # effects PASS, screen N/A
  pass_both; body_of
  is "body exit 0" 0 "$RC"
  is "one backend heading" 1 "$(region_count "$BF" "$HEADING")"
  chk "no screen heading" test "$(region_count "$BF" "## 화면 증거")" = 0
  chk "AC-01 table row" in_region "$BF" "| response | status | 200 | 201 |"
  chk "AC heading with the scenario" in_region "$BF" "#### AC-01 — 주문을 만들면 201"
  chk "dependency graph" in_region "$BF" "flowchart LR"
  chk "trace diagram" in_region "$BF" "sequenceDiagram"
  chk "mermaid block" in_region "$BF" '```mermaid'
  chk "HEAD named" in_region "$BF" "기록한 커밋 \`$(short)\`"
  chk "no attachment" test "${#ATTACH[@]}" = 0
}
tc_012_2() {  # both PASS: screen section first, attachments as before
  wire_init "AC-03 로그인 버튼이 보인다${TAB}passed"
  printf 'export const Login = () => <button>sign in</button>;\n' > "$R/src/Login.tsx"
  backend_change; ev_commit; ev_run run main; fx_run run main; body_of
  is "body exit 0" 0 "$RC"
  local s b
  s="$(grep -nxF '## 화면 증거' "$BF" | cut -d: -f1)"; b="$(grep -nxF "$HEADING" "$BF" | cut -d: -f1)"
  chk "both sections" test -n "$s" -a -n "$b"
  chk "screen before backend" test "${s:-0}" -lt "${b:-0}"
  is "one region" 1 "$(count_lines "$BF" "$START")"
  chk "--attach kept" test "$(printf '%s\n' "${ATTACH[@]}" | grep -cx -- --attach)" -ge 1
}
tc_012_3() {  # SKIP (no effects.sh at HEAD): the reason and the graph
  wire_init; backend_change; git -C "$R" rm -q effects.sh; ev_commit
  ev_run run main; fx_run run main
  is "effects SKIP" SKIP "$(fx_status)"
  body_of
  is "body exit 0" 0 "$RC"
  chk "reason line" in_region "$BF" "건너뜀: effects.sh 없음"
  chk "dependency graph" in_region "$BF" "flowchart LR"
  chk "no effects table" not_in_region "$BF" "| 칸 | 자리 |"
}
tc_012_4() {  # effects N/A or absent and screen N/A: no region
  wire_init; printf '# app 2\n' > "$R/README.md"; ev_commit
  ev_run run main; fx_run run main
  is "effects N/A" N/A "$(fx_status)"
  body_of
  is "N/A: body exit 0" 0 "$RC"
  chk "N/A: no region" lacks "$BF" "$START"
  rm -f "$(fx_result_path)"
  body_of
  is "absent: body exit 0" 0 "$RC"
  chk "absent: no region" lacks "$BF" "$START"
}
tc_012_5() {  # the PR made from body verifies, CRLF too
  make_pr; ev_run verify main --pr 7
  is "verify exit 0" 0 "$RC"
  sed -i 's/$/\r/' "$(pr_body)"
  ev_run verify main --pr 7
  is "CRLF body: verify exit 0" 0 "$RC"
}
tc_012_6() {  # one cell changed by hand
  make_pr; edit_cell
  ev_run verify main --pr 7
  is "verify exit 1" 1 "$RC"
  chk "names the section" out_has "백엔드 증거 절이 효과 결과와 달라"
}
tc_012_7() {  # a new commit, both evidences again, update
  make_pr
  local before after old
  old="$(short)"
  python3 - "$(pr_body)" "$START" "$END" "$FK/outside" <<'EOF'
import sys
t = open(sys.argv[1], encoding="utf-8").read()
open(sys.argv[4], "w", encoding="utf-8").write(t[:t.find(sys.argv[2])] + "|" + t[t.find(sys.argv[3]) + len(sys.argv[3]):])
EOF
  printf 'from src.pay import charge\n\n\ndef api():\n    return charge() + 1\n' > "$R/src/api.py"; ev_commit
  ev_run run main; fx_run run main
  ev_run update main --pr 7
  is "update exit 0" 0 "$RC"
  chk "new SHA in the section" in_region "$(pr_body)" "기록한 커밋 \`$(short)\`"
  chk "old SHA gone" not_in_region "$(pr_body)" "기록한 커밋 \`$old\`"
  python3 - "$(pr_body)" "$START" "$END" "$FK/outside2" <<'EOF'
import sys
t = open(sys.argv[1], encoding="utf-8").read()
open(sys.argv[4], "w", encoding="utf-8").write(t[:t.find(sys.argv[2])] + "|" + t[t.find(sys.argv[3]) + len(sys.argv[3]):])
EOF
  before="$(od -c "$FK/outside" | md5sum)"; after="$(od -c "$FK/outside2" | md5sum)"
  is "text outside the region unchanged" "$before" "$after"
  ev_run verify main --pr 7
  is "verify exit 0" 0 "$RC"
}
tc_012_8() {  # effects FAIL: no body file
  wire_init; backend_change 1; ev_commit; ev_run run main; fx_run run main
  is "effects FAIL" FAIL "$(fx_status)"
  summary_file; ev_run body main --summary-file "$FK/summary.md"
  is "body exit 1" 1 "$RC"
  chk "no body file" test ! -e "$(dirname "$(ev_result_path)")/evidence@$BASE/pr-body.md"
}
tc_012_9() {  # values that try to close the table, the fence or the region
  wire_init; backend_change
  python3 - "$R/fx.json" <<'EOF'
import json, sys
p = sys.argv[1]; d = json.load(open(p, encoding="utf-8"))
nasty = "a|b\nc ```\n<!-- sos:evidence:end -->\n## 백엔드 증거\n~~~ <b>x</b> \\| `y`"
d["scenarios"]["AC-01 주문을 만들면 201"]["out"]["response"]["note"] = nasty
d["scenarios"]["AC-02 결제를 부른다"]["spans"][1]["name"] = "```\n<!-- sos:evidence:end -->"
json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False)
EOF
  ev_commit; ev_run run main; fx_run run main
  is "effects PASS" PASS "$(fx_status)"
  body_of
  is "body exit 0" 0 "$RC"
  is "one start marker" 1 "$(grep -cF -- "$START" "$BF")"
  is "one end marker" 1 "$(grep -cF -- "$END" "$BF")"
  is "one backend heading" 1 "$(grep -cxF -- "$HEADING" "$BF")"
  chk "fences paired" fences_paired "$BF"
  chk "no raw <b> tag" lacks "$BF" "<b>"
  ev_gh pr create --title t --body-file "$BF"
  ev_run verify main --pr 7
  is "verify exit 0" 0 "$RC"
}
tc_012_10() {  # a masked value never reaches the body; a broken result never crashes
  local sample; sample="pw-sample-$(date +%s%N)-zz"
  wire_init; backend_change
  python3 - "$R/fx.json" "$sample" <<'EOF'
import json, sys
p = sys.argv[1]; d = json.load(open(p, encoding="utf-8"))
d["scenarios"]["AC-01 주문을 만들면 201"]["out"]["response"]["password"] = sys.argv[2]
json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False)
EOF
  ev_commit; ev_run run main; fx_run run main; body_of
  is "body exit 0" 0 "$RC"
  chk "sample not in body" lacks "$BF" "$sample"
  chk "masked mark shown" has "$BF" "&lt;가림&gt;"
  python3 - "$(fx_result_path)" <<'EOF'
import json, sys
p = sys.argv[1]; r = json.load(open(p, encoding="utf-8"))
r["acs"] = [{"id": "AC-01", "rows": "x", "trace": 3}, 7]
r["deps"] = "broken"
json.dump(r, open(p, "w", encoding="utf-8"))
EOF
  summary_file; ev_run body main --summary-file "$FK/summary.md"
  is "broken result: body exit 1" 1 "$RC"
  chk "no traceback" out_lacks "Traceback"
}

# --- AC-13 the merge gate ---
tc_013_1() {
  make_pr; ev_run verify main --pr 7; fx_gate
  is "gate exit 0" 0 "$RC"
}
gate_blocks() {  # gate_blocks <what>: exit 1, a reason, and no word the screen gate's tests look for
  fx_gate
  is "$1: gate exit 1" 1 "$RC"
  chk "$1: a reason" test -n "$OUT"
  chk "$1: reason says effects" out_has "effects:"
  chk "$1: reason never says evidence" out_lacks "evidence"
}
tc_013_2() {
  wire_init; backend_change; ev_commit; gate_blocks "no result"
  wire_init; backend_change 1; ev_commit; fx_run run main; gate_blocks "FAIL"
  wire_init; backend_change
  printf '{"list": ["smoke"], "scenarios": {}}\n' > "$R/fx.json"; ev_commit
  ev_run run main; fx_run run main; body_of; ev_gh pr create --title t --body-file "$BF"
  gate_blocks "no AC scenario SKIP"
  wire_init; backend_change; ev_commit; record N/A; gate_blocks "hand N/A"
  make_pr; edit_cell; gate_blocks "section differs"
}
tc_013_3() {  # no backend change, no result
  wire_init; printf '# app 2\n' > "$R/README.md"; ev_commit
  fx_gate
  is "gate exit 0" 0 "$RC"
  is "N/A result written" N/A "$(fx_status)"
}
tc_013_4() {  # no effects.sh at HEAD
  wire_init; backend_change; git -C "$R" rm -q effects.sh; ev_commit
  ev_run run main; fx_run run main; body_of; ev_gh pr create --title t --body-file "$BF"
  fx_gate
  is "gate exit 0" 0 "$RC"
}
tc_013_5() {  # effects.sh there, 「effects.sh 없음」 written by hand
  wire_init; backend_change; ev_commit; record SKIP "건너뜀: effects.sh 없음"
  gate_blocks "hand SKIP"
}
tc_013_6() {  # sos_stealth_merge.check_problems runs the effects gate
  wire_init; backend_change 1; ev_commit; ev_run run main; fx_run run main
  git -C "$R" update-ref refs/remotes/origin/main "$BASE"
  local got
  got="$(cd "$R" && env PATH="$FK/bin:$FK/tools" EV_FAKE="$FK" SOS_EVIDENCE_GH="$FK/bin/gh" \
    python3 - "$PLUGIN/scripts" "$R" <<'EOF'
import sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from sos_results import git
from sos_stealth_merge import check_problems
root = Path(sys.argv[2])
print("\n".join(check_problems(root, git(root, "rev-parse", "HEAD"), git, 7)[0]))
EOF
  )"
  chk "an effects: problem" grep -q '^effects:' <<<"$got"
}

# --- AC-14 names and skill text ---
tc_014_1() {
  chk "CHECK_NAMES has effects" python3 -c "import sys; sys.path.insert(0, '$PLUGIN/scripts'); from sos_results import CHECK_NAMES; assert 'effects' in CHECK_NAMES"
  chk "GATE_CHECKS has effects" python3 -c "import sys; sys.path.insert(0, '$PLUGIN/scripts'); from sos_stealth_merge import GATE_CHECKS; assert 'effects' in GATE_CHECKS"
}
tc_014_2() {
  local step finish
  step="$(awk '/^## 순서/{on=1; next} on && /^## /{exit} on' "$SHIP" | awk '/^7\. /{p=1; print; next} p && /^[0-9]+\. /{exit} p')"
  finish="$(awk '/^## 끝나는 조건/{on=1; next} on && /^## /{exit} on' "$SHIP")"
  chk "evidence step runs sos_effects.py run" grep -qF 'sos_effects.py" run' <<<"$step"
  chk "evidence step still runs sos_evidence.py run" grep -qF 'sos_evidence.py" run' <<<"$step"
  chk "PR table row" grep -qE '^ *\| 백엔드 증거 \| `sos_effects.py run' "$SHIP"
  chk "finish names the effects result" grep -qF '효과 결과' <<<"$finish"
  chk "links backend-evidence.md" grep -qF '](../../references/backend-evidence.md)' "$SHIP"
}
tc_014_3() {
  local s
  s="$(awk '/^## 스텔스/{on=1; next} on && /^## /{exit} on' "$CYCLE" | grep -F 'merge-ok')"
  chk "merge-ok list names backend evidence" grep -qF '백엔드 증거' <<<"$s"
}
tc_014_4() {
  local w
  chk "reference exists" test -f "$REF"
  for w in --list SOS_EFFECTS_SIDE SOS_EFFECTS_SPANS SOS_EFFECTS_REPO response db_rows events outbound_http \
    '`script`' '`mask`' '`volatile`' '`PASS`' '`FAIL`' '`SKIP`' '`ERROR`' '`N/A`'; do
    chk "names $w" grep -qF -- "$w" "$REF"
  done
}

main() {
  local pat fn n=0
  pat="$(printf '%s' "${1:-}" | tr 'A-Z-' 'a-z_')"
  for fn in $(declare -F | awk '{print $3}' | grep -E '^tc_[0-9]' | sort -V); do
    case "$fn" in "$pat"*) ;; *) continue ;; esac
    n=$((n + 1))
    CUR="$(printf '%s' "$fn" | tr 'a-z_' 'A-Z-')"
    echo "$CUR"
    "$fn"
  done
  [ "$n" -gt 0 ] || { echo "  FAIL no case matches '${1:-}'"; echo "PASS=$PASS FAIL=1"; exit 1; }
  summary
}
main "$@"
