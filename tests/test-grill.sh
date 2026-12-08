#!/usr/bin/env bash
# G: sos:grill interviews until no decision is assumed, and the user picks how questions arrive
# (batch, one at a time, or a document) — option grill_mode, overridable per run.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
SKILL="$PLUGIN/skills/grill/SKILL.md"
[ -f "$SKILL" ] || { echo "  FAIL skill missing: $SKILL"; echo "PASS=0 FAIL=1"; exit 1; }

echo "G1 the three modes each have a section"
for mode in batch one doc; do
  grep -q "^### \`$mode\`" "$SKILL" && ok "section $mode" || bad "no '### \`$mode\`' section"
done

echo "G2 the saved option reaches the skill, and a run can override it (inside the mode section)"
MODES="$(awk '/^## 질문 받는 방식/{f=1; next} /^### /{f=0} f' "$SKILL")"
printf '%s\n' "$MODES" | grep -qF '${user_config.grill_mode}' && ok "reads \${user_config.grill_mode}" || bad "option not referenced"
for word in '하나씩' '문서로' '한 번에'; do
  printf '%s\n' "$MODES" | grep -q "「$word」" && ok "override word '$word'" || bad "override word '$word' missing"
done
printf '%s\n' "$MODES" | grep -q '알 수 없는 값' && ok "unknown value falls back to batch" || bad "no fallback for an unknown value"
printf '%s\n' "$MODES" | grep -q '가장 나중' && ok "latest word wins" || bad "no rule for several words"
printf '%s\n' "$MODES" | grep -q '비대화형' && ok "non-interactive runs use batch" || bad "no non-interactive rule"

echo "G3 one-at-a-time and document modes use the decision-block shape"
for lead in '고를 수 있는 건' '내 추천은' '다른 걸 고르면'; do
  grep -q "$lead" "$SKILL" && ok "has '$lead'" || bad "missing '$lead'"
done
grep -q '답:' "$SKILL" && ok "document mode has an answer line" || bad "no '답:' line for document mode"
grep -q '질문서.md' "$SKILL" && ok "document file name" || bad "document file name missing"

echo "G4 attribution kept, public, no AskUserQuestion"
grep -q 'mattpocock/skills' "$SKILL" && grep -q 'MIT' "$SKILL" && ok "MIT attribution" || bad "attribution missing"
hits="$(grep -n -E '자기야|f1rsthuman|rules/workflow\.md|~/\.claude' "$SKILL")"
[ -z "$hits" ] && ok "no personal traces" || bad "personal traces: $hits"
grep -q 'AskUserQuestion' "$SKILL" && grep -q 'AskUserQuestion.*쓰지 않는다' "$SKILL" && ok "AskUserQuestion is ruled out" || bad "AskUserQuestion not ruled out"

echo "G5 plugin option grill_mode defaults to batch"
out="$(python3 - "$PLUGIN/.claude-plugin/plugin.json" <<'PY'
import json, sys
o = json.load(open(sys.argv[1])).get("userConfig", {}).get("grill_mode", {})
print("ok" if o.get("type") == "string" and o.get("default") == "batch" and o.get("title") and o.get("description") else o)
PY
)"
[ "$out" = "ok" ] && ok "userConfig.grill_mode" || bad "userConfig.grill_mode: $out"

echo "G7 the question shapes are what the restate gate and the decision-shape check read"
out="$(python3 - "$SKILL" "$PLUGIN/hooks" <<'PY2'
import re, sys
sys.path.insert(0, sys.argv[2])
import decision_shape, restate_gate
t = open(sys.argv[1]).read()
blocks = re.findall(r"^### `(\w+)`\n(.*?)(?=^### |^## |\Z)", t, re.S | re.M)
shape = {name: re.search(r"```\n(.*?)```", body, re.S).group(1) for name, body in blocks if "```" in body}
doc = dict(blocks)["doc"]
batch = "질문 두 개를 정해 줘.\n" + shape["batch"]
problems = []
if not restate_gate.asks_approval(shape["batch"]): problems.append("batch-not-approval")
if decision_shape.decision_shape(batch): problems.append("batch-flagged-as-missing-block")
if not restate_gate.asks_approval(shape["one"]): problems.append("one-not-approval")
if decision_shape.decision_shape("하나 정해 줘.\n" + shape["one"]): problems.append("one-flagged")
if not restate_gate.asks_approval(doc): problems.append("doc-not-approval")
words = [w for w in ("진행해",) if w not in doc]
if words: problems.append("doc-no-approval-word")
print(",".join(problems) or "ok")
PY2
)"
[ "$out" = "ok" ] && ok "batch, one and doc replies are read as approval requests" || bad "hook mismatch: $out"

echo "G6 sos:spec asks through sos:grill"
grep -q 'sos:grill' "$PLUGIN/skills/spec/SKILL.md" && ok "spec calls sos:grill" || bad "spec does not call sos:grill"

summary
