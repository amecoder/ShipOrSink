#!/usr/bin/env bash
# L: the hooks read plugin options from the user's settings.json each time they run, so a change made in
# one window reaches the windows already open. Claude Code gives a hook its options as environment
# variables, and an open window keeps the ones it started with (measured on 2.1.353).
#   order: settings.json (pluginConfigs["sos@shiporsink"].options) > environment > the hook's default
#   a settings file that is missing, broken or silent on the option leaves the environment's value
#   an organization's managed settings may own an option: then only the environment is read
#   a run can write settings.json, so the file alone never loosens a guard: danger_guard goes off only when the
#   window was told so too (a window that opened with it off has no such cover), and the stealth options are read from the environment alone
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
H="$PLUGIN/hooks"
W="$(mktemp -d "${TMPDIR:-/tmp}/sos-liveopt.XXXXXX")" || exit 99
trap 'rm -rf "$W"' EXIT
export CLAUDE_CONFIG_DIR="$W/config" CLAUDE_PLUGIN_DATA="$W/data" CLAUDE_CODE_ENTRYPOINT=cli
mkdir -p "$CLAUDE_CONFIG_DIR" "$CLAUDE_PLUGIN_DATA" "$W/empty"
SETTINGS="$CLAUDE_CONFIG_DIR/settings.json"

# saved <options json>: the user's settings.json holds these sos options
saved() { printf '{"pluginConfigs":{"sos@shiporsink":{"options":%s}}}' "$1" >"$SETTINGS"; }
# is <name> <want> <got>
is() { [ "$2" = "$3" ] && ok "$1" || bad "$1 (want '$2', got '$3')"; }

sh_opt() { bash -c '. "$1"; sos_option "$2" "$3"' _ "$H/option.sh" "$1" "$2"; }
py_opt() { env "CLAUDE_PLUGIN_OPTION_$(printf '%s' "$1" | tr '[:lower:]' '[:upper:]')=$2" python3 -c \
  'import sys; sys.path.insert(0, sys.argv[1]); from sos_option import option; print(option(sys.argv[2]))' "$PLUGIN/scripts" "$1"; }
# both <name> <want> <option> <environment value>: the shell and the Python reader agree
both() {
  is "$1 (sh)" "$2" "$(sh_opt "$3" "$4")"
  is "$1 (py)" "$2" "$(py_opt "$3" "$4")"
}

echo "L1 the file wins over the environment; what it does not say is the environment's"
saved '{"restate_gate":false,"context_guard_pct":55,"decision_mode":"batch","approval_words":""}'
both "false"          false restate_gate      true
both "a number"       55    context_guard_pct 40
both "a word"         batch decision_mode     one
both "an empty word"  ""    approval_words    "옛 말"
both "not in the file" off  danger_guard      off
saved '{"restate_gate":null}'
both "null is not said" true restate_gate true

echo "L2 a file that cannot be read leaves the environment"
rm -f "$SETTINGS"
both "missing" 40 context_guard_pct 40
printf '{"pluginConfigs":' >"$SETTINGS"
both "broken" 40 context_guard_pct 40
for shape in '[]' '{"pluginConfigs":[]}' '{"pluginConfigs":{"sos@shiporsink":3}}' '{"pluginConfigs":{"sos@shiporsink":{"options":[]}}}'; do
  printf '%s' "$shape" >"$SETTINGS"
  both "shape $shape" 40 context_guard_pct 40
done

echo "L2b a value that is no word, number or switch is not taken"
saved '{"context_guard_pct":{},"decision_mode":["batch"]}'
both "an object" 40 context_guard_pct 40
both "a list" one decision_mode one

echo "L2c without jq both readers keep the window's value, so two hooks never disagree"
mkdir -p "$W/nojq"
for c in bash python3 env; do ln -sf "$(python3 -c 'import shutil, sys; print(sys.executable if sys.argv[1] == "python3" else shutil.which(sys.argv[1]))' "$c")" "$W/nojq/$c"; done
saved '{"decision_mode":"batch"}'
is "no jq (sh)" one "$(PATH="$W/nojq" sh_opt decision_mode one)"
is "no jq (py)" one "$(CLAUDE_PLUGIN_OPTION_DECISION_MODE=one PATH="$W/nojq" python3 -c \
  'import sys; sys.path.insert(0, sys.argv[1]); from sos_option import option; print(option("decision_mode"))' "$PLUGIN/scripts")"

echo "L3 managed settings: the file does not override what the organization set"
saved '{"danger_guard":false}'
REMOTE="$CLAUDE_CONFIG_DIR/remote-settings.json"
printf '{"model":"x"}' >"$REMOTE"; both "managed" true danger_guard true
# Claude Code leaves an empty object there for an account with no organization policy (2.1.353).
printf '{}' >"$REMOTE";   both "an empty remote file is no policy" false danger_guard true
printf '{ }\n' >"$REMOTE"; both "an empty remote file, spaced" false danger_guard true
for shape in '' '{' '[]' 'null' '3'; do
  printf '%s' "$shape" >"$REMOTE"; both "a remote file that cannot be judged ('$shape')" true danger_guard true
done
printf '{}{"model":"x"' >"$REMOTE"; both "an empty object and more" true danger_guard true
printf '\357\273\277{}' >"$REMOTE"; both "an empty object after a byte order mark" true danger_guard true
printf '{}\000' >"$REMOTE"; both "an empty object and a NUL" true danger_guard true
rm -f "$REMOTE"
# The system paths cannot be written here, so only that both readers know the same ones.
for p in managed-settings.json managed-settings.d 'Library/Managed Preferences' com.anthropic.claudecode.plist; do
  grep -qF "$p" "$H/option.sh" && grep -qF "$p" "$PLUGIN/scripts/sos_option.py" && ok "both look for $p" || bad "both look for $p"
done
both "not managed" false danger_guard true

# A person's own profile is found by account name, also where USER is not set.
name="$(id -un)"
got="$(env -u USER LOGNAME=someone-else python3 -c '
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import sos_option
seen = []
Path.exists = lambda self, **_: bool(seen.append(str(self)))
sos_option.saved("danger_guard")
print(any(f"/{sys.argv[2]}/" in p for p in seen if "Managed Preferences" in p))' "$PLUGIN/scripts" "$name")"
is "own profile without USER (py)" True "$got"
got="$(env -u USER bash -xc '. "$1"; sos_option danger_guard true' _ "$H/option.sh" 2>&1 | grep -c "Managed Preferences/$name/")"
is "own profile without USER (sh)" 1 "$got"

echo "L4 danger guard: on unless a readable value says off"
danger() {
  jq -nc '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:"rm -rf /"}}' \
    | env -u CLAUDE_PLUGIN_OPTION_DANGER_GUARD ${1:+CLAUDE_PLUGIN_OPTION_DANGER_GUARD="$1"} bash "$H/danger-guard.sh" 2>/dev/null \
    | jq -r '.hookSpecificOutput.permissionDecision // empty' 2>/dev/null
}
saved '{"danger_guard":false}'; is "saved off, window says on" deny "$(danger true)"
saved '{"danger_guard":false}'; is "saved off, window says nothing" deny "$(danger '')"
saved '{"danger_guard":false}'; is "saved off, window says off" "" "$(danger false)"
saved '{}';                     is "not saved, window says off" "" "$(danger false)"
saved '{"danger_guard":true}';  is "saved on, window says off" deny "$(danger false)"
saved '{}';                     is "not saved" deny "$(danger '')"
printf '{' >"$SETTINGS";        is "broken file" deny "$(danger '')"
rm -f "$SETTINGS";              is "no file" deny "$(danger '')"
mkdir -p "$W/noopt/hooks" "$W/noopt/standards/common"
cp "$H/danger-guard.sh" "$H/danger_guard.py" "$W/noopt/hooks/"
cp -R "$PLUGIN/standards/common/hooks" "$W/noopt/standards/common/"
got="$(jq -nc '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:"rm -rf /"}}' \
  | bash "$W/noopt/hooks/danger-guard.sh" 2>/dev/null | jq -r '.hookSpecificOutput.permissionDecision // empty')"
is "option.sh missing" deny "$got"

echo "L5 every hook follows the file while its window still holds the old value"
mode() { printf '{"hook_event_name":"UserPromptSubmit","prompt":"x"}' | CLAUDE_PLUGIN_OPTION_DECISION_MODE="$1" bash "$H/decision-mode.sh" | grep -o 'decision_mode=[a-z]*'; }
saved '{"decision_mode":"batch"}'; is "decision_mode" "decision_mode=batch" "$(mode one)"
saved '{"decision_mode":"one"}';   is "decision_mode back" "decision_mode=one" "$(mode batch)"

# gate <window value>: what the restate gate answers to a new prompt
gate() { jq -nc '{hook_event_name:"UserPromptSubmit",session_id:"g",prompt:"README 고쳐 줘",transcript_path:"/nonexistent"}' \
  | CLAUDE_PLUGIN_OPTION_RESTATE_GATE="$1" bash "$H/restate-gate.sh" prompt 2>/dev/null; }
saved '{"restate_gate":false}'; is "restate_gate off" "" "$(gate true)"
saved '{"restate_gate":true}';  case "$(gate false | jq -r '.hookSpecificOutput.additionalContext')" in *'되짚기 장치'*) ok "restate_gate on" ;; *) bad "restate_gate on" ;; esac

python3 - "$W/t.jsonl" <<'EOF'
import json, sys
usage = {"input_tokens": 2, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 98998}
row = {"type": "assistant", "isSidechain": False, "message": {"model": "m", "usage": usage, "content": []}}
open(sys.argv[1], "w").write(json.dumps(row) + "\n")
EOF
# guard <window pct>: 100K tokens are 50% of a 200K window, 10% of a 1M one
guard() { jq -nc --arg t "$W/t.jsonl" --arg c "$W/empty" '{hook_event_name:"UserPromptSubmit",session_id:"c",cwd:$c,transcript_path:$t}' \
  | env -u ANTHROPIC_MODEL -u CLAUDE_PROJECT_DIR CLAUDE_PLUGIN_OPTION_CONTEXT_GUARD_PCT="$1" CLAUDE_PLUGIN_OPTION_CONTEXT_WINDOW=200k bash "$H/context-guard.sh" | grep -o '컨텍스트 가드'; }
saved '{"context_guard_pct":60}'; is "context_guard_pct raised" "" "$(guard 40)"
saved '{"context_guard_pct":45}'; is "context_guard_pct lowered" "컨텍스트 가드" "$(guard 60)"
saved '{"context_guard_pct":0}';  is "context_guard_pct off" "" "$(guard 40)"
saved '{"context_guard_pct":45,"context_window":"1m"}'; is "context_window" "" "$(guard 40)"

# chat <hook> <option> <prompt>: the hook's output while the window says the option is on
chat() { jq -nc --arg c "$W/empty" --arg p "$3" --arg s "s$RANDOM$RANDOM" '{hook_event_name:"UserPromptSubmit",session_id:$s,cwd:$c,prompt:$p}' \
  | env "CLAUDE_PLUGIN_OPTION_$2=true" python3 "$H/$1"; }
saved '{"confusion_watch":false,"cycle_suggest":false}'
is "confusion_watch off" "" "$(chat confusion_watch.py CONFUSION_WATCH '이해가 안 돼')"
is "cycle_suggest off" "" "$(chat cycle_suggest.py CYCLE_SUGGEST '로그인 기능 만들어 줘')"
saved '{"confusion_words":"꼬였어"}'
[ -n "$(chat confusion_watch.py CONFUSION_WATCH '꼬였어')" ] && ok "confusion_words" || bad "confusion_words"
[ -n "$(chat cycle_suggest.py CYCLE_SUGGEST '로그인 기능 만들어 줘')" ] && ok "cycle_suggest on" || bad "cycle_suggest on"

echo "L5b stealth options: what a run writes to the file does not loosen its own guard"
saved '{"stealth_wait_ci":true,"stealth_deny":""}'
stealth() { env CLAUDE_PLUGIN_OPTION_STEALTH_WAIT_CI=false CLAUDE_PLUGIN_OPTION_STEALTH_DENY='make deploy' \
  python3 -c 'import sys; sys.path[:0] = sys.argv[1:3]; import sos_stealth_cmds, stealth_guard; print(eval(sys.argv[3]))' "$PLUGIN/scripts" "$H" "$1"; }
is "stealth_wait_ci" False "$(stealth 'sos_stealth_cmds.wait_ci_on()')"
is "stealth_deny" True "$(stealth 'stealth_guard.extra_problem("make deploy") is not None')"

echo "L6 no hook or script reads an option from the environment by itself"
# context_guard.py takes the threshold context-guard.sh resolved; the wrappers hand theirs to sos_option.
left="$(grep -rnE 'environ.*CLAUDE_PLUGIN_OPTION_' "$PLUGIN/hooks" "$PLUGIN/scripts" --include='*.py' | grep -v 'sos_option.py' | grep -vE 'CONTEXT_GUARD_PCT|OPTION_STEALTH_|OPTION_ORCH_PUBLIC_KEY')"
is "python" "" "$left"
for f in danger-guard decision-mode decision-shape restate-gate context-guard; do
  grep -q 'sos_option ' "$H/$f.sh" && ok "$f.sh" || bad "$f.sh does not use sos_option"
done

summary
