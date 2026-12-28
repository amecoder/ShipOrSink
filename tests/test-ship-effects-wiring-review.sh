#!/usr/bin/env bash
# Backend evidence, task T5: regressions of the first PR review (codex).
# r1_1 a PASS written by hand (no scenario ran) never passes the gate
# r1_2 a script path written as scripts//effects.sh is the same file, and a
#      hand-written 「건너뜀: effects.sh 없음」 SKIP never passes
# r1_3 a whitespace-only change of a value stays visible in the table
# r1_4 a result whose status is not a word: readable refusal, no traceback
# r2_1 a lone surrogate never crashes run, body or the gate
# r2_2 escapes are unambiguous (U+E0001 vs U+E000 + "1", a literal backslash)
# r2_3 the scripts//effects.sh case with a validly marked result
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

# --- second review (codex) ---
mark_result() {  # mark_result: give the stored result the recorder mark run would write (a forged but valid mark)
  python3 - "$PLUGIN/scripts" "$(fx_result_path)" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[1])
from sos_effects_pr import recorder_mark
p = sys.argv[2]; r = json.load(open(p, encoding="utf-8"))
r["recorder"] = recorder_mark(r)
json.dump(r, open(p, "w", encoding="utf-8"), ensure_ascii=True)
PY
}
r2_1_lone_surrogate() {  # a lone surrogate: refused or drawn, never a traceback; run writes it
  wire_init; touch_api; ev_commit; ev_run run main; fx_run run main
  python3 - "$(fx_result_path)" <<'PY'
import json, sys
p = sys.argv[1]; r = json.load(open(p, encoding="utf-8"))
r["acs"][0]["scenario"] = "AC-01 \ud800"
json.dump(r, open(p, "w", encoding="utf-8"), ensure_ascii=True)
PY
  hand_pr 2>/dev/null; fx_gate
  is "stale mark: gate exit 1" 1 "$RC"
  chk "stale mark: no traceback" no_traceback
  mark_result
  summary_file; ev_run body main --summary-file "$FK/summary.md"
  chk "valid mark: body ends cleanly (0 or 1)" test "$RC" -le 1
  chk "valid mark: body no traceback" no_traceback
  fx_gate
  chk "valid mark: gate ends cleanly (0 or 1)" test "$RC" -le 1
  chk "valid mark: gate no traceback" no_traceback
  wire_init; touch_api
  printf '{"list": ["AC-01 주문"], "scenarios": {"AC-01 주문": {"raw": "{\\"response\\": {\\"note\\": \\"\\\\ud800\\"}, \\"db_rows\\": {}, \\"events\\": [], \\"outbound_http\\": []}"}}}\n' > "$R/fx.json"
  ev_commit; fx_run run main
  chk "run: no traceback" no_traceback
  is "run: exit 0 or 1, not a crash" yes "$([ "$RC" -le 1 ] && echo yes)"
  chk "run: a finished result (not the start ERROR)" grep -qE '"status": "(PASS|FAIL)"' "$(fx_result_path)"
}
r2_2_unambiguous_escape() {  # U+E0001 and U+E000 then "1"; a real U+E000 key and a literal \ue000 key
  wire_init . '{"response": {"v": "\ue0001"}, "db_rows": {}, "events": [], "outbound_http": []}'
  printf '{"list": ["AC-01 주문"], "scenarios": {"AC-01 주문": {"out": {"response": {"v": "\\udb40\\udc01", "k\\ue000": 1, "k\\\\ue000": 2}, "db_rows": {}, "events": [], "outbound_http": []}}}}\n' > "$R/fx.json"
  touch_api; ev_commit; ev_run run main; fx_run run main
  summary_file; ev_run body main --summary-file "$FK/summary.md"
  is "body exit 0" 0 "$RC"
  local bf row before after k1 k2
  bf="$(printf '%s\n' "$OUT" | sed -n 1p)"
  row="$(grep -F '| response | v |' "$bf")"
  before="$(printf '%s' "$row" | awk -F' [|] ' '{print $3}')"; after="$(printf '%s' "$row" | awk -F' [|] ' '{print $4}')"
  chk "the v row is there" test -n "$row"
  chk "U+E0001 and U+E000 1 differ ($before / $after)" test "$before" != "${after% |}"
  k1="$(grep -c '^| response | k' "$bf")"
  is "two k rows" 2 "$k1"
  k2="$(grep '^| response | k' "$bf" | awk -F' [|] ' '{print $2}' | sort -u | wc -l)"
  is "the two k paths draw differently" 2 "$k2"
}
r2_3_script_path_marked() {  # [제안] 3: the scripts//effects.sh case with a result that carries a valid mark
  wire_init scripts
  printf '{"effects": {"script": "scripts//effects.sh"}}\n' > "$R/.sos-evidence.json"
  touch_api; ev_commit; ev_run run main
  fx_run run main
  chk "run records the script normalised" grep -qF '"script": "scripts/effects.sh"' "$(fx_result_path)"
  # no run can write 「effects.sh 없음」 while the script is there: forge one, with the script as written, and a valid mark
  patch_result 'r.update(status="SKIP", details=["건너뜀: effects.sh 없음"], acs=[], script="scripts//effects.sh")'
  mark_result; hand_pr; fx_gate
  is "gate refuses the marked SKIP (scripts//effects.sh is there)" 1 "$RC"
  chk "names the recorder that is there" out_has "효과 기록 스크립트가 HEAD 에 있는데"
}

main() {
  local pat fn n=0
  pat="${1:-r}"
  for fn in $(declare -F | awk '{print $3}' | grep -E '^r[12]_' | sort); do
    case "$fn" in "$pat"*) ;; *) continue ;; esac
    n=$((n + 1)); CUR="$fn"; echo "$CUR"; "$fn"
  done
  [ "$n" -gt 0 ] || { echo "  FAIL no case matches '${1:-}'"; echo "PASS=$PASS FAIL=1"; exit 1; }
  summary
}
main "$@"
