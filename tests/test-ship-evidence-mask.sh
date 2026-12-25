#!/usr/bin/env bash
# Ship evidence step, task T2: masking. TC-012 plays Playwright with the fake
# (tests/fixtures/evidence/fake_pw.py) and checks how sos_evidence.py treats
# the evidence fixture's markers. TC-011 runs the real Playwright on the pages
# in tests/fixtures/evidence-app/ and reads the screenshot and video frames
# with tesseract: it needs SOS_EVIDENCE_REAL=1, ffmpeg, tesseract and a
# node_modules holding @playwright/test (SOS_EVIDENCE_PW_MODULES, default
# ~/.cache/sos-test-tools/pw/node_modules) with its Chromium installed.
# Usage: test-ship-evidence-mask.sh [TC-prefix]   e.g. TC-012, or R103 for the PR #103
# review regressions (R103-REAL ones need SOS_EVIDENCE_REAL=1 too).
# A prefix that matches no case exits 1, so an empty run never reads as a pass.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
# shellcheck source=SCRIPTDIR/_evidence_lib.sh
. "$(dirname "$0")/_evidence_lib.sh"
TEMPLATES="$PLUGIN/standards/common/testing-templates"
APP="$ROOT/tests/fixtures/evidence-app"
SECRET="SECRET7Q4X"
TAB="$(printf '\t')"
CUR=""

chk() {  # chk <description> <command...>: ok when the command succeeds
  local d=$1; shift
  if "$@"; then ok "$CUR $d"; else bad "$CUR $d"; fi
}
is() {  # is <description> <expected> <actual>
  if [ "$2" = "$3" ]; then ok "$CUR $1"; else bad "$CUR $1 (expected [$2], got [$3])"; fi
}
last_starts() { case "$LAST" in "$1"*) return 0 ;; *) return 1 ;; esac; }
status_is() { [ "$(rq 'r["status"]')" = "$1" ]; }
ac_files() { rq "[f['kind'] for a in r['acs'] if a['id'] == '$1' for f in a['files']]"; }
ac_notes_have() { rq "'\n'.join(n for a in r['acs'] if a['id'] == '$1' for n in a['notes'])" | grep -qF -- "$2"; }
mask_on() { printf '{ "mask": [".private"] }\n' > "$R/.sos-evidence.json"; }
marker() { printf '%s\n' "$1" > "$FK/marker"; }
screen_change() { printf 'export const Login = () => <button>sign in</button>;\n' > "$R/src/Login.tsx"; }
# shot_is_masked: the one screenshot recorded is the fixture's masked one
shot_is_masked() {
  python3 - "$(ev_result_path)" "$FK/masked.sha" <<'EOF'
import json, sys
r = json.load(open(sys.argv[1], encoding="utf-8"))
want = set(open(sys.argv[2], encoding="utf-8").read().split())
shots = [f["sha256"] for a in r["acs"] for f in a["files"] if f["kind"] == "screenshot"]
assert len(shots) == 1 and shots[0] in want, (shots, want)
EOF
}

tc_012_1() {  # mask list, no marker: nothing kept
  ev_init "AC-01 로그인 버튼이 보인다${TAB}passed"
  mask_on; screen_change; ev_commit
  ev_run run main
  is "exit 0" 0 "$RC"
  is "AC-01 keeps no file" "[]" "$(ac_files AC-01)"
  chk "AC-01 notes say 가림 적용 안 됨" ac_notes_have AC-01 "가림 적용 안 됨"
  chk "status SKIP" status_is SKIP
}

tc_012_2() {  # video masking failed: screenshot kept, video dropped
  ev_init "AC-01 메뉴가 열린다 @video${TAB}passed"
  mask_on; screen_change; ev_commit
  marker '{"screenshot": true, "video": false}'
  ev_run run main
  is "exit 0" 0 "$RC"
  is "AC-01 keeps only a screenshot" '["screenshot"]' "$(ac_files AC-01)"
  chk "the screenshot is the masked sos-evidence one" shot_is_masked
  chk "AC-01 notes say 영상 뺌: 가림 실패" ac_notes_have AC-01 "영상 뺌: 가림 실패"
  chk "status PASS" status_is PASS
}

tc_012_3() {  # both masked: screenshot and video, never the automatic screenshot
  ev_init "AC-01 메뉴가 열린다 @video${TAB}passed"
  mask_on; screen_change; ev_commit
  marker '{"screenshot": true, "video": true}'
  ev_run run main
  is "exit 0" 0 "$RC"
  is "AC-01 keeps a screenshot and a video" '["screenshot", "video"]' "$(ac_files AC-01)"
  chk "the screenshot is the masked sos-evidence one" shot_is_masked
  chk "status PASS" status_is PASS
}

tc_012_4() {  # no mask list: automatic screenshot and video, no marker needed
  local how
  for how in none empty; do
    ev_init "AC-01 메뉴가 열린다 @video${TAB}passed"
    [ "$how" = empty ] && printf '{ "mask": [] }\n' > "$R/.sos-evidence.json"
    screen_change; ev_commit
    ev_run run main
    is "$how: exit 0" 0 "$RC"
    is "$how: AC-01 keeps a screenshot and a video" '["screenshot", "video"]' "$(ac_files AC-01)"
    chk "$how: status PASS" status_is PASS
  done
}

tc_012_5() {  # broken settings: exit 2
  local body
  for body in 'not json' '{ "mask": ".private" }'; do
    ev_init "AC-01 로그인 버튼이 보인다${TAB}passed"
    printf '%s\n' "$body" > "$R/.sos-evidence.json"
    screen_change; ev_commit
    ev_run run main
    is "[$body]: exit 2" 2 "$RC"
    chk "[$body]: last line EVIDENCE ERROR" last_starts "EVIDENCE ERROR"
  done
}

# ---- TC-011: real Playwright, OCR -------------------------------------------

PW_MODULES="${SOS_EVIDENCE_PW_MODULES:-$HOME/.cache/sos-test-tools/pw/node_modules}"

real_ready() {  # every tool the real run needs, or a FAIL naming what is missing
  local miss=""
  command -v ffmpeg >/dev/null || miss="$miss ffmpeg"
  command -v tesseract >/dev/null || miss="$miss tesseract"
  command -v npx >/dev/null || miss="$miss npx"
  [ -x "$PW_MODULES/.bin/playwright" ] || miss="$miss $PW_MODULES/.bin/playwright"
  [ -z "$miss" ] && return 0
  bad "$CUR tools missing:$miss"
  return 1
}

# real_init MASK(yes|no|<JSON list>) [PAGE...]: a repo whose e2e scenario opens each page
# of tests/fixtures/evidence-app/ in turn (default: one two)
real_init() {
  local mask=$1 pages name
  shift
  pages="${*:-one two}"
  R="$(mk_repo)"; EV_TMPS+=("$R")
  mkdir -p "$R/src" "$R/e2e" "$R/public"
  cp "$APP"/*.html "$R/public/"
  printf 'export const Login = () => <button>login</button>;\n' > "$R/src/Login.tsx"
  printf '{\n  "name": "app",\n  "private": true,\n  "devDependencies": { "@playwright/test": "1.58.1" }\n}\n' > "$R/package.json"
  printf 'node_modules\n' > "$R/.gitignore"
  ln -s "$PW_MODULES" "$R/node_modules"
  cp "$TEMPLATES/evidence-fixture.ts" "$R/e2e/evidence-fixture.ts" 2>/dev/null
  {
    printf '%s\n' 'import * as path from "node:path";' 'import { test, expect } from "./evidence-fixture";' ''
    printf '%s\n' 'const page_of = (name: string) => "file://" + path.resolve(__dirname, "..", "public", name);' ''
    printf '%s\n' 'test("AC-11 비밀 글자가 가려진다 @video", async ({ page }) => {'
    for name in $pages; do
      printf '  await page.goto(page_of("%s.html"));\n' "$name"
      printf '  await expect(page.locator("h1")).toHaveText("PAGE %s");\n' "$(printf '%s' "$name" | tr '[:lower:]' '[:upper:]')"
      printf '  await page.waitForTimeout(1200);\n'
    done
    printf '%s\n' '});'
  } > "$R/e2e/mask.spec.ts"
  case "$mask" in
    yes) printf '{ "mask": [".private"] }\n' > "$R/.sos-evidence.json" ;;
    "["*) printf '{ "mask": %s }\n' "$mask" > "$R/.sos-evidence.json" ;;
  esac
  git -C "$R" add -A && git -C "$R" commit -qm base
  BASE="$(git -C "$R" rev-parse main)"
  git -C "$R" checkout -qb feat/x
  printf 'export const Login = () => <button>sign in</button>;\n' > "$R/src/Login.tsx"
  git -C "$R" add -A && git -C "$R" commit -qm change
}

real_run() {
  (cd "$R" && env SOS_EVIDENCE_TIMEOUT=240 perl -e 'alarm shift; exec @ARGV' 280 \
    python3 "$EV" run main >"$R.out" 2>"$R.err")
  RC=$?
  OUT="$(cat "$R.out")"; ERR="$(cat "$R.err")"
  LAST="$(printf '%s\n' "$OUT" | sed '/^[[:space:]]*$/d' | tail -n 1)"
  [ "$RC" = 0 ] || printf '    (run: %s)\n' "$(printf '%s %s' "$OUT" "$ERR" | tail -c 600)"
  RESULT_DIR="$(dirname "$(ev_result_path)")"
}

ocr_one() {  # ocr_one KIND IMAGE: "<kind><TAB><letters and digits read, upper case>", or an error line
  local text
  if ! text="$(tesseract "$2" - 2>/dev/null)"; then
    printf 'error\ttesseract failed on %s\n' "$2"
    return
  fi
  printf '%s\t%s\n' "$1" "$(printf '%s' "$text" | tr -cd 'A-Za-z0-9' | tr '[:lower:]' '[:upper:]')"
}

# ocr_texts: sets OCR, one line per image: the screenshot, then every distinct
# frame of the recording, "error<TAB>..." when a tool fails. mpdecimate with
# zero thresholds drops only frames identical to the one before, so a frame
# that shows anything new
# (a secret painted for a moment) is kept; tesseract runs on them in parallel.
ocr_texts() {
  local f kind path frames n
  frames="$(mktemp -d "${TMPDIR:-/tmp}/sos-frames.XXXXXX")"; EV_TMPS+=("$frames")
  OCR=""
  while IFS="$TAB" read -r kind path; do
    [ -n "$path" ] || continue
    f="$RESULT_DIR/$path"
    if [ "$kind" = screenshot ]; then
      OCR+="$(ocr_one screenshot "$f")"$'\n'
      continue
    fi
    rm -f "$frames"/f*.png
    if ! ffmpeg -nostdin -loglevel error -i "$f" -vf mpdecimate=hi=0:lo=0:frac=0 -fps_mode vfr "$frames/f%05d.png"; then
      OCR+="error${TAB}ffmpeg failed on $f"$'\n'
      continue
    fi
    n="$(find "$frames" -name 'f*.png' | wc -l | tr -d ' ')"
    if [ "$n" -eq 0 ]; then
      OCR+="error${TAB}no frame in $f"$'\n'
      continue
    fi
    export -f ocr_one
    OCR+="$(find "$frames" -name 'f*.png' -print0 | xargs -0 -P "$(nproc 2>/dev/null || echo 4)" -I{} bash -c 'ocr_one frame "$1"' _ {})"$'\n'
  done < <(rq '"\n".join(f["kind"] + "\t" + f["path"] for a in r["acs"] for f in a["files"])')
}

ocr_clean() { ! grep -q "^error" <<<"$OCR"; }
ocr_reads() { grep -q "^$1${TAB}.*$2" <<<"$OCR"; }
ocr_never() { ! grep -qF -- "$1" <<<"$OCR"; }

# masked_run: the masked run of one.html then two.html, done once per script
# run and shared by TC-011-1 and TC-011-3 (same input, same scenario)
MASKED_DONE=""
masked_run() {
  if [ -z "$MASKED_DONE" ]; then
    real_init yes; real_run; ocr_texts
    MASKED_DONE="$RC"; MASKED_OCR="$OCR"; MASKED_R="$R"; MASKED_BASE="$BASE"; MASKED_DIR="$RESULT_DIR"
  fi
  RC="$MASKED_DONE"; OCR="$MASKED_OCR"; R="$MASKED_R"; BASE="$MASKED_BASE"; RESULT_DIR="$MASKED_DIR"
}

tc_011_1() {  # masked: the secret is read nowhere, and there is a video
  real_ready || return
  masked_run
  is "exit 0" 0 "$RC"
  chk "status PASS" status_is PASS
  is "AC-11 keeps a screenshot and a video" '["screenshot", "video"]' "$(ac_files AC-11)"
  chk "every tool ran" ocr_clean
  chk "frames read the open text (OCR works on them)" ocr_reads frame PAGEONE
  chk "the secret is read in no image" ocr_never "$SECRET"
}

tc_011_2() {  # control: without a mask list the secret is read
  real_ready || return
  real_init no; real_run
  is "exit 0" 0 "$RC"
  ocr_texts
  chk "every tool ran" ocr_clean
  chk "the screenshot reads the secret" ocr_reads screenshot "$SECRET"
  chk "a video frame reads the secret" ocr_reads frame "$SECRET"
}

tc_011_3() {  # after moving to the second page the secret stays hidden
  real_ready || return
  masked_run
  chk "every tool ran" ocr_clean
  chk "frames show the second page" ocr_reads frame PAGETWO
  chk "no second-page frame reads the secret" eval '! grep "PAGETWO" <<<"$OCR" | grep -qF "$SECRET"'
}

r103_real_1_descendant_override() {  # a child with visibility: visible !important stays hidden
  real_ready || return
  real_init yes three; real_run
  is "exit 0" 0 "$RC"
  ocr_texts
  chk "every tool ran" ocr_clean
  chk "frames show the third page" ocr_reads frame PAGETHREE
  chk "the secret is read in no image" ocr_never "$SECRET"
}

r103_real_2_control_descendant() {  # control for the case above: unmasked, it is read
  real_ready || return
  real_init no three; real_run
  ocr_texts
  chk "the screenshot reads the secret" ocr_reads screenshot "$SECRET"
}

# ---- PR #103 review regressions (fake Playwright) ---------------------------

masked_video_case() {  # masked_video_case MARKER [MODE]: one @video test, mask on
  ev_init "AC-01 메뉴가 열린다 @video${TAB}passed"
  mask_on; screen_change; ev_commit
  marker "$1"
  [ -n "${2:-}" ] && printf '%s\n' "$2" > "$FK/marker-mode"
  ev_run run main
}

r103_1_two_markers() {  # a lying marker before the real one: no marker at all
  masked_video_case '{"screenshot": true, "video": false}' dup
  is "AC-01 keeps no file" "[]" "$(ac_files AC-01)"
  chk "notes say 가림 적용 안 됨" ac_notes_have AC-01 "가림 적용 안 됨"
  chk "status SKIP" status_is SKIP
}

r103_2_plain_marker() {  # a marker that is not application/json
  masked_video_case '{"screenshot": true, "video": true}' plain
  is "AC-01 keeps no file" "[]" "$(ac_files AC-01)"
  chk "status SKIP" status_is SKIP
}

r103_3_pathless_video() {  # a video attachment that is no file excuses nothing
  masked_video_case '{"screenshot": true, "video": false}' pathlessvideo
  is "AC-01 keeps only a screenshot" '["screenshot"]' "$(ac_files AC-01)"
  chk "the marker's failure is still noted (영상 뺌: 가림 실패)" ac_notes_have AC-01 "영상 뺌: 가림 실패"
  chk "status SKIP (the recording is missing)" status_is SKIP
}

r103b_1_extra_recording() {  # a recording beyond the fixture's pages: no recording kept
  masked_video_case '{"screenshot": true, "video": true}' extravideo
  is "AC-01 keeps only a screenshot" '["screenshot"]' "$(ac_files AC-01)"
  chk "notes say 영상 뺌: 가림 실패" ac_notes_have AC-01 "영상 뺌: 가림 실패"
}

r103b_2_video_without_pages() {  # a marker that trusts video but names no page count
  masked_video_case '{"screenshot": true, "video": true, "pages": 0}'
  is "AC-01 keeps no file" "[]" "$(ac_files AC-01)"
  chk "status SKIP" status_is SKIP
}

r103c_1_no_shot_no_video() {  # a marker that says neither held: both notes stay
  masked_video_case '{"screenshot": false, "video": false, "sha256": null}'
  is "AC-01 keeps no file" "[]" "$(ac_files AC-01)"
  chk "notes say 가림 적용 안 됨" ac_notes_have AC-01 "가림 적용 안 됨"
  chk "notes say 영상 뺌: 가림 실패" ac_notes_have AC-01 "영상 뺌: 가림 실패"
  chk "status SKIP" status_is SKIP
}

r103d_real_1_transition() {  # an element that fades and turns private while on screen
  real_ready || return
  real_init yes five; real_run
  is "exit 0" 0 "$RC"
  ocr_texts
  chk "every tool ran" ocr_clean
  chk "frames show the fifth page" ocr_reads frame PAGEFIVE
  chk "the secret is read in no image" ocr_never "$SECRET"
}

r103d_real_2_control_transition() {  # control: unmasked, the faded-in secret is read in frames
  real_ready || return
  real_init no five; real_run
  ocr_texts
  chk "a video frame reads the secret" ocr_reads frame "$SECRET"
}

r103e_real_1_shadow_dom() {  # the secret arrives inside a web component's open shadow root
  real_ready || return
  real_init yes six; real_run
  is "exit 0" 0 "$RC"
  ocr_texts
  chk "every tool ran" ocr_clean
  chk "frames show the sixth page" ocr_reads frame PAGESIX
  chk "the secret is read in no image" ocr_never "$SECRET"
}

r103e_real_2_control_shadow_dom() {  # control: unmasked, it is read
  real_ready || return
  real_init no six; real_run
  ocr_texts
  chk "the screenshot reads the secret" ocr_reads screenshot "$SECRET"
  chk "a video frame reads the secret" ocr_reads frame "$SECRET"
}

r103f_real_1_structural_selector() {  # .private:last-child keeps matching once masking is in
  real_ready || return
  real_init '[".private:last-child"]' six; real_run
  is "exit 0" 0 "$RC"
  ocr_texts
  chk "every tool ran" ocr_clean
  chk "frames show the sixth page" ocr_reads frame PAGESIX
  chk "the secret is read in no image" ocr_never "$SECRET"
}

r103g_real_1_theme_swap() {  # a theme replaces adoptedStyleSheets, then a field fills in
  real_ready || return
  real_init '["input:not(:placeholder-shown)"]' seven; real_run
  is "exit 0" 0 "$RC"
  ocr_texts
  chk "every tool ran" ocr_clean
  chk "frames show the seventh page" ocr_reads frame PAGESEVEN
  chk "the secret is read in no image" ocr_never "$SECRET"
}

r103g_real_2_control_theme_swap() {  # control: unmasked, the field is read
  real_ready || return
  real_init no seven; real_run
  ocr_texts
  chk "a video frame reads the secret" ocr_reads frame "$SECRET"
}

r103h_real_1_sheets_edited_in_place() {  # a shadow root's sheets are spliced, then a field fills in
  real_ready || return
  real_init '["input:not(:placeholder-shown)"]' eight; real_run
  is "exit 0" 0 "$RC"
  is "the lost masking dropped the recording" '["screenshot"]' "$(ac_files AC-11)"
  chk "notes say 영상 뺌: 가림 실패" ac_notes_have AC-11 "영상 뺌: 가림 실패"
  ocr_texts
  chk "every tool ran" ocr_clean
  chk "the secret is read in no image" ocr_never "$SECRET"
}

r103h_real_2_control_sheets_edited_in_place() {  # control: unmasked, the field is read
  real_ready || return
  real_init no eight; real_run
  ocr_texts
  chk "a video frame reads the secret" ocr_reads frame "$SECRET"
}

r103i_real_1_same_frame() {  # theme swap and field fill in one frame callback, repaired later
  real_ready || return
  real_init '["input:not(:placeholder-shown)"]' nine; real_run
  is "exit 0" 0 "$RC"
  is "the lost sheet dropped the recording" '["screenshot"]' "$(ac_files AC-11)"
  chk "notes say 영상 뺌: 가림 실패" ac_notes_have AC-11 "영상 뺌: 가림 실패"
  ocr_texts
  chk "the secret is read in no image" ocr_never "$SECRET"
}

r103b_real_1_display_contents() {  # a match with display: contents and a child that insists on showing
  real_ready || return
  real_init yes four; real_run
  is "exit 0" 0 "$RC"
  ocr_texts
  chk "every tool ran" ocr_clean
  chk "frames show the fourth page" ocr_reads frame PAGEFOUR
  chk "the secret is read in no image" ocr_never "$SECRET"
}

r103b_real_2_control_display_contents() {  # control: unmasked, it is read
  real_ready || return
  real_init no four; real_run
  ocr_texts
  chk "the screenshot reads the secret" ocr_reads screenshot "$SECRET"
}

r103_4_foreign_shot() {  # an unmasked PNG attached as sos-evidence too: no screenshot
  masked_video_case '{"screenshot": true, "video": true}' foreignshot
  is "AC-01 keeps no screenshot" "[]" "$(rq "[f['kind'] for a in r['acs'] for f in a['files'] if f['kind'] == 'screenshot']")"
  chk "status SKIP" status_is SKIP
}

r103_5_foreign_video() {  # the recording of another test folder is not kept
  masked_video_case '{"screenshot": true, "video": true}' foreignvideo
  is "AC-01 keeps only a screenshot" '["screenshot"]' "$(ac_files AC-01)"
  chk "status SKIP (the recording is missing)" status_is SKIP
}

r103_6_one_test_unmarked() {  # two tests of one AC, one without marker: the AC keeps nothing
  ev_init "AC-01 메뉴가 열린다${TAB}passed" "AC-01 메뉴가 닫힌다${TAB}passed"
  mask_on; screen_change; ev_commit
  marker '{"screenshot": true, "video": true}'
  printf '닫힌다\n' > "$FK/nomarker"
  ev_run run main
  is "AC-01 keeps no file" "[]" "$(ac_files AC-01)"
  chk "notes say 가림 적용 안 됨" ac_notes_have AC-01 "가림 적용 안 됨"
  chk "status SKIP" status_is SKIP
}

r103_7_wrong_sha() {  # the marker names another screenshot
  masked_video_case '{"screenshot": true, "video": true, "sha256": "0000000000000000000000000000000000000000000000000000000000000000"}'
  is "AC-01 keeps no screenshot" "[]" "$(rq "[f['kind'] for a in r['acs'] for f in a['files'] if f['kind'] == 'screenshot']")"
  chk "status SKIP" status_is SKIP
}

main() {
  local pat fn n=0
  pat="$(printf '%s' "${1:-}" | tr 'A-Z-' 'a-z_')"
  for fn in $(declare -F | awk '{print $3}' | grep -E '^(tc_[0-9]|r103_|r103b_|r103c_|r103d_|r103e_|r103f_|r103g_|r103h_|r103i_)' | sort); do
    case "$fn" in "$pat"*) ;; *) continue ;; esac
    case "$fn" in
      tc_011_*|r103_real_*|r103b_real_*|r103d_real_*|r103e_real_*|r103f_real_*|r103g_real_*|r103h_real_*|r103i_real_*) [ "${SOS_EVIDENCE_REAL:-}" = 1 ] || { echo "SKIP $fn (SOS_EVIDENCE_REAL=1 needed)"; continue; } ;;
    esac
    n=$((n + 1))
    CUR="$(printf '%s' "$fn" | tr 'a-z_' 'A-Z-')"
    echo "$CUR"
    "$fn"
  done
  [ "$n" -gt 0 ] || { echo "  FAIL no case matches '${1:-}'"; echo "PASS=$PASS FAIL=1"; exit 1; }
  summary
}
main "$@"
