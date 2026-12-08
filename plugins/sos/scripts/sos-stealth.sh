#!/usr/bin/env bash
# Start (or resume) a sos:cycle stealth session with auto-compaction at stealth_compact_pct.
#
#   bash sos-stealth.sh [--pct N] [--dry-run] [-- <claude args>...]
#
# For this one session only: turns auto-compaction on (`claude --settings`, the
# user's settings files are not changed), unsets DISABLE_AUTO_COMPACT and sets
# CLAUDE_AUTOCOMPACT_PCT_OVERRIDE=N. Then sends `/sos:cycle --stealth --resume`
# as the first prompt. N comes from --pct, else the plugin option
# stealth_compact_pct (pluginConfigs."sos@<marketplace>".options in the user
# settings.json under CLAUDE_CONFIG_DIR or ~/.claude), else 60; an integer 1..95.
# On native 1M models the override measures against 1M (60% = about 600K tokens).
# --dry-run prints the command instead of starting Claude Code.
set -euo pipefail

usage() { sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; }

pct=""
given=0
dry=0
extra=()
while [ $# -gt 0 ]; do
  case "$1" in
    --pct) [ $# -ge 2 ] || { echo "[sos-stealth] --pct 에 값이 없어." >&2; exit 2; }; pct="$2"; given=1; shift 2 ;;
    --pct=*) pct="${1#*=}"; given=1; shift ;;
    --dry-run) dry=1; shift ;;
    -h | --help) usage; exit 0 ;;
    --) shift; extra=("$@"); break ;;
    *) echo "[sos-stealth] 모르는 인자: $1 (claude 에 넘길 것은 -- 뒤에)" >&2; exit 2 ;;
  esac
done

settings="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/settings.json"
if [ "$given" = 0 ]; then
  pct="$(python3 - "$settings" <<'EOF' 2>/dev/null || true
import json, sys
try:
    cfg = json.load(open(sys.argv[1], encoding="utf-8")).get("pluginConfigs") or {}
except (OSError, ValueError):
    cfg = {}
for key, val in cfg.items():
    if key.startswith("sos@") and isinstance(val, dict):
        v = (val.get("options") or {}).get("stealth_compact_pct")
        if v is not None and not isinstance(v, bool):
            print(int(v) if isinstance(v, float) and v.is_integer() else v)
            break
EOF
)"
fi
[ "$given" = 1 ] || pct="${pct:-60}"
case "$pct" in
  '' | *[!0-9]*) echo "[sos-stealth] 압축 기준은 1~95 의 정수야: $pct" >&2; exit 2 ;;
esac
if [ "${#pct}" -gt 3 ] || [ "$((10#$pct))" -lt 1 ] || [ "$((10#$pct))" -gt 95 ]; then
  echo "[sos-stealth] 압축 기준은 1~95 의 정수야: $pct" >&2
  exit 2
fi
pct="$((10#$pct))"

if python3 -c 'import json,sys; sys.exit(0 if "DISABLE_AUTO_COMPACT" in (json.load(open(sys.argv[1], encoding="utf-8")).get("env") or {}) else 1)' "$settings" 2>/dev/null; then
  echo "[sos-stealth] 주의: $settings 의 env 에 DISABLE_AUTO_COMPACT 가 있어. 그 값이 자동 압축을 끄면 이 세션에서도 꺼진다." >&2
fi

unset DISABLE_AUTO_COMPACT
cmd=(claude --settings '{"autoCompactEnabled":true}' ${extra[@]+"${extra[@]}"} "/sos:cycle --stealth --resume")
if [ "$dry" = 1 ]; then
  printf 'env -u DISABLE_AUTO_COMPACT CLAUDE_AUTOCOMPACT_PCT_OVERRIDE=%s' "$pct"
  printf ' %q' "${cmd[@]}"
  printf '\n'
  exit 0
fi
command -v claude >/dev/null 2>&1 || { echo "[sos-stealth] claude 명령이 없어." >&2; exit 127; }
CLAUDE_AUTOCOMPACT_PCT_OVERRIDE="$pct" exec "${cmd[@]}"
