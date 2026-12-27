#!/usr/bin/env bash
# Backend evidence, task T5: regressions of the first PR review (codex).
# r1_1 a PASS written by hand (no scenario ran) never passes the gate
# r1_2 a script path written as scripts//effects.sh is the same file, and a
#      hand-written 「건너뜀: effects.sh 없음」 SKIP never passes
# r1_3 a whitespace-only change of a value stays visible in the table
# r1_4 a result whose status is not a word: readable refusal, no traceback
# Usage: test-ship-effects-wiring-review.sh [prefix]   e.g. r1_2
# The helpers repeat those of test-ship-effects-wiring.sh, which runs its own
# cases when sourced.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
# shellcheck source=SCRIPTDIR/_evidence_lib.sh
. "$(dirname "$0")/_evidence_lib.sh"
FXS="$PLUGIN/scripts/sos_effects.py"
CUR=""

chk() { local d=$1; shift; if "$@"; then ok "$CUR $d"; else bad "$CUR $d"; fi; }
is() { if [ "$2" = "$3" ]; then ok "$CUR $1"; else bad "$CUR $1 (expected [$2], got [$3])"; fi; }
out_has() { printf '%s\n%s\n' "$OUT" "$ERR" | grep -qF -- "$1"; }
no_traceback() { ! printf '%s\n%s\n' "$OUT" "$ERR" | grep -qF Traceback; }
pr_body() { echo "$FK/pr-body.md"; }

FX_OUT='{"response": {"status": 200}, "db_rows": {}, "events": [], "outbound_http": []}'
fx_recorder() {  # fx_recorder DIR: the fake recorder and an fx.json with one AC-01 scenario in DIR
  mkdir -p "$1"
  cp "$ROOT/tests/fixtures/effects/fx_data.py" "$1/fx_data.py"
  printf '#!/usr/bin/env bash\nexec python3 "$(dirname "$0")/fx_data.py" "$@"\n' > "$1/effects.sh"
  chmod +x "$1/effects.sh"
  printf '{"list": ["AC-01 주문"], "scenarios": {"AC-01 주문": {"out": %s}}}\n' "${2:-$FX_OUT}" > "$1/fx.json"
}
wire_init() {  # wire_init [recorder dir] [AC-01 out]: ev_init's repo with the recorder on main
  # shellcheck disable=SC2119  # ev_init takes E2E titles: these cases need none
  ev_init
  git -C "$R" checkout -q main
  fx_recorder "$R/${1:-.}" "${2:-$FX_OUT}"
  git -C "$R" add -A && git -C "$R" commit -qm recorder
  BASE="$(git -C "$R" rev-parse main)"
  git -C "$R" checkout -q -B feat/x main
}
touch_api() { printf 'def api():\n    return 2\n' > "$R/src/api.py"; }
fx_run() {
  (cd "$R" && env EV_FAKE="$FK" SOS_EVIDENCE_GH="$FK/bin/gh" timeout 20 python3 "$FXS" "$@" >"$FK/out" 2>"$FK/err")
  RC=$?; OUT="$(cat "$FK/out")"; ERR="$(cat "$FK/err")"
}
fx_gate() { fx_run gate main --head "$(git -C "$R" rev-parse HEAD)" --pr 7; }
fx_result_path() { echo "$(dirname "$(ev_result_path)")/effects@$BASE.json"; }
record() {  # record <STATUS> [detail]
  python3 "$PLUGIN/scripts/sos_results.py" --cwd "$R" record effects "$1" --base main --detail "${2:-손으로 씀}" >/dev/null
}
summary_file() { printf '## 요약\n\n바꿨어.\n' > "$FK/summary.md"; }
ev_gh() { (cd "$R" && env PATH="$FK/bin:$FK/tools" EV_FAKE="$FK" gh "$@" >"$FK/gh.out" 2>"$FK/gh.err"); }
hand_pr() {  # hand_pr: a PR body holding the section drawn from the effects result as it is
  python3 - "$PLUGIN/scripts" "$(fx_result_path)" "$(pr_body)" <<'EOF'
import json, sys
sys.path.insert(0, sys.argv[1])
from sos_effects_pr import render_section
from sos_evidence_pr import render_region
r = json.load(open(sys.argv[2], encoding="utf-8"))
open(sys.argv[3], "w", encoding="utf-8").write("요약\n\n" + render_region(r, render_section(r), False) + "\n")
EOF
}
patch_result() {  # patch_result PYTHON: run PYTHON with the effects result bound to r, then save it
  python3 - "$(fx_result_path)" "$1" <<'EOF'
import json, sys
p = sys.argv[1]; r = json.load(open(p, encoding="utf-8"))
exec(sys.argv[2])
json.dump(r, open(p, "w", encoding="utf-8"), ensure_ascii=False)
EOF
}

r1_1_hand_pass() {
  wire_init; touch_api; ev_commit; ev_run run main
  record PASS "AC 0개"
  summary_file; ev_run body main --summary-file "$FK/summary.md"
  is "body refuses a hand PASS" 1 "$RC"
  hand_pr; fx_gate
  is "gate refuses a hand PASS (no AC)" 1 "$RC"
  chk "names the recorder" out_has "sos_effects.py run"
  fx_run run main
  is "a real run: PASS" 0 "$RC"
  patch_result 'r["acs"][0]["rows"] = [{"section": "response", "path": None}]'
  hand_pr; fx_gate
  is "gate refuses an edited PASS" 1 "$RC"
  patch_result 'r.pop("recorder", None)'
  hand_pr; fx_gate
  is "gate refuses a PASS without provenance" 1 "$RC"
}
r1_2_script_path() {
  wire_init scripts
  printf '{"effects": {"script": "scripts//effects.sh"}}\n' > "$R/.sos-evidence.json"
  touch_api; ev_commit; ev_run run main
  record SKIP "건너뜀: effects.sh 없음"
  hand_pr; fx_gate
  is "gate refuses the hand SKIP (scripts//effects.sh is there)" 1 "$RC"
  fx_run run main
  is "run finds scripts//effects.sh" 0 "$RC"
  chk "run recorded PASS" grep -qF '"status": "PASS"' "$(fx_result_path)"
  wire_init; git -C "$R" rm -q effects.sh; touch_api; ev_commit; ev_run run main
  record SKIP "건너뜀: effects.sh 없음"
  hand_pr; fx_gate
  is "gate refuses a hand SKIP even without a script" 1 "$RC"
  fx_run run main; hand_pr; fx_gate
  is "the SKIP run wrote passes" 0 "$RC"
}
r1_3_whitespace() {
  wire_init . '{"response": {"note": "a  b"}, "db_rows": {}, "events": [], "outbound_http": []}'
  printf '{"list": ["AC-01 주문"], "scenarios": {"AC-01 주문": {"out": {"response": {"note": "a b"}, "db_rows": {}, "events": [], "outbound_http": []}}}}\n' > "$R/fx.json"
  touch_api; ev_commit; ev_run run main; fx_run run main
  summary_file; ev_run body main --summary-file "$FK/summary.md"
  is "body exit 0" 0 "$RC"
  local row before after
  row="$(grep -F '| response | note |' "$(printf '%s\n' "$OUT" | sed -n 1p)")"
  before="$(printf '%s' "$row" | awk -F' [|] ' '{print $3}')"; after="$(printf '%s' "$row" | awk -F' [|] ' '{print $4}')"
  chk "the row is there" test -n "$row"
  chk "before and after differ as text ($before / $after)" test "$before" != "${after% |}"
}
r1_4_status_shape() {
  wire_init; touch_api; ev_commit; ev_run run main; fx_run run main
  summary_file; ev_run body main --summary-file "$FK/summary.md"
  ev_gh pr create --title t --body-file "$(printf '%s\n' "$OUT" | sed -n 1p)"
  patch_result 'r["status"] = []'
  ev_run body main --summary-file "$FK/summary.md"
  is "body exit 1" 1 "$RC"
  chk "body: no traceback" no_traceback
  chk "body: readable" out_has "효과 결과 형식이 맞지 않아"
  ev_run verify main --pr 7
  is "verify exit 1" 1 "$RC"
  chk "verify: no traceback" no_traceback
  chk "verify: readable" out_has "효과 결과 형식이 맞지 않아"
  fx_gate
  is "gate exit 1" 1 "$RC"
  chk "gate: no traceback" no_traceback
}

main() {
  local pat fn n=0
  pat="${1:-r1_}"
  for fn in $(declare -F | awk '{print $3}' | grep -E '^r1_' | sort); do
    case "$fn" in "$pat"*) ;; *) continue ;; esac
    n=$((n + 1)); CUR="$fn"; echo "$CUR"; "$fn"
  done
  [ "$n" -gt 0 ] || { echo "  FAIL no case matches '${1:-}'"; echo "PASS=$PASS FAIL=1"; exit 1; }
  summary
}
main "$@"
