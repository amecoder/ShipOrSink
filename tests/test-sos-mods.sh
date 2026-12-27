#!/usr/bin/env bash
# /sos:mods: sos_mods.py lists the two mods and turns them on and off through the claude CLI, nothing else.
# A fake `claude` on PATH records each call and answers `plugin list --json` from $FAKE_LIST.
# shellcheck source=tests/_lib.sh
. "$(dirname "$0")/_lib.sh"
SCRIPT="$PLUGIN/scripts/sos_mods.py"
work="$(mktemp -d "${TMPDIR:-/tmp}/sos-mods.XXXXXX")"
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/bin"
cat > "$work/bin/claude" <<'EOF'
#!/usr/bin/env bash
echo "$*" >> "$FAKE_CALLS"
if [ "$1 $2" = "plugin list" ]; then cat "$FAKE_LIST"; exit 0; fi
[ -n "${FAKE_FAIL:-}" ] && { echo "boom" >&2; exit 3; }
exit 0
EOF
chmod +x "$work/bin/claude"
export PATH="$work/bin:$PATH" FAKE_CALLS="$work/calls" FAKE_LIST="$work/list.json"
run() { : > "$FAKE_CALLS"; out="$(python3 "$SCRIPT" "$@" 2>&1)"; rc=$?; }

echo "== list"
printf '[{"id":"sos@shiporsink","enabled":true},{"id":"sos-board@shiporsink","enabled":true},{"id":"sos-marks@shiporsink","enabled":false}]' > "$FAKE_LIST"
run
expect "list exits 0" 0 "$rc"
case "$out" in *"board  켜짐"*"marks  꺼짐"*) ok "list shows board on and marks off" ;; *) bad "list states: $out" ;; esac
printf '[{"id":"sos@shiporsink","enabled":true}]' > "$FAKE_LIST"
run list
case "$out" in *"board  설치 안 됨"*"marks  설치 안 됨"*) ok "list shows mods not installed" ;; *) bad "not installed: $out" ;; esac
case "$out" in *"continue  설치 안 됨"*) ok "list shows the continue mod" ;; *) bad "continue missing: $out" ;; esac
run install continue
expect "install continue runs claude plugin install" "plugin install sos-continue@shiporsink" "$(cat "$FAKE_CALLS")"
for order in '{"scope":"user","enabled":true},{"scope":"project","enabled":false}' '{"scope":"project","enabled":false},{"scope":"user","enabled":true}'; do
  printf '[%s]' "${order//\"scope\"/\"id\":\"sos-board@shiporsink\",\"scope\"}" > "$FAKE_LIST"
  run list
  case "$out" in *"board  켜짐"*) ok "the user scope's state is shown in either order" ;; *) bad "scope: $out" ;; esac
done
printf 'not json' > "$FAKE_LIST"
run
expect "an unreadable list exits 1" 1 "$rc"
printf '[null]' > "$FAKE_LIST"
run
expect "a list of another shape exits 1" 1 "$rc"
case "$out" in *Traceback*) bad "a list of another shape: $out" ;; *) ok "a list of another shape is reported" ;; esac

echo "== install, on, off call only the claude CLI"
for pair in "install:install" "on:enable" "off:disable"; do
  action="${pair%%:*}"; verb="${pair#*:}"
  run "$action" board
  expect "$action board exits 0" 0 "$rc"
  expect "$action board runs claude plugin $verb" "plugin $verb sos-board@shiporsink" "$(cat "$FAKE_CALLS")"
done
run on marks
case "$out" in *"/clear"*) ok "marks asks for /clear after the reload" ;; *) bad "marks note: $out" ;; esac
run off board
case "$out" in *"기록은 남아"*) ok "off says the record stays" ;; *) bad "off note: $out" ;; esac

echo "== refusals"
run on colors
expect "an unknown mod exits 2" 2 "$rc"
expect "an unknown mod runs nothing" "" "$(cat "$FAKE_CALLS")"
run remove board
expect "an unknown action exits 2" 2 "$rc"
FAKE_FAIL=1 run on board
expect "a failed claude command exits 1" 1 "$rc"
case "$out" in *"실패했어"*"boom"*) ok "the failure is reported with its output" ;; *) bad "failure: $out" ;; esac

echo "== the skill runs only when typed"
grep -q '^disable-model-invocation: true$' "$PLUGIN/skills/mods/SKILL.md" && ok "mods is slash-only" || bad "mods can be invoked by the model"
if grep -nE 'settings\.json|installed_plugins' "$SCRIPT" >/dev/null; then bad "the script names a settings file"; else ok "the script names no settings file"; fi

summary
