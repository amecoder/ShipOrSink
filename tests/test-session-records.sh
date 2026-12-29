#!/usr/bin/env bash
# The records hooks write into the work tree when a session ends (HANDOFF.md's open-tasks block,
# .claude/sessions/) do not count as uncommitted changes for ship's evidence checks and the merge gate.
# Anything else the user changed, in HANDOFF.md too, still does.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
# every temp repo lives under one folder: a list kept inside $(mk_project) would be lost with its subshell
TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/sos-records.XXXXXX")" || exit 99
trap 'rm -rf "$TMP_ROOT"' EXIT
export TMPDIR="$TMP_ROOT"

# mk_project: a repo with one commit on main and a second one (a non-screen, non-backend file) on a branch
mk_project() {
  local r
  r="$(mk_repo)"
  echo base > "$r/notes.txt"
  git -C "$r" add -A && git -C "$r" commit -qm init && git -C "$r" checkout -qb feat/demo
  echo more >> "$r/notes.txt"
  git -C "$r" commit -qam change
  echo "$r"
}

# save_tasks <repo> <session>: run the real SessionEnd hook, which writes HANDOFF.md
save_tasks() {
  local r="$1" t
  t="$(mktemp "$TMPDIR/transcript.XXXXXX")"
  python3 - "$t" <<'PYEOF'
import json, sys
text = "끝.\n\n---\n\n열린 작업 (이 세션)\n  1. 지금 — 데모 이어 하기 (진행 중)\n"
row = {"type": "assistant", "timestamp": "2026-12-29T00:00:00Z",
       "message": {"id": "m1", "content": [{"type": "text", "text": text}]}}
open(sys.argv[1], "w", encoding="utf-8").write(json.dumps(row, ensure_ascii=False) + "\n")
PYEOF
  printf '{"session_id":"%s","transcript_path":"%s","cwd":"%s","reason":"clear"}' "$2" "$t" "$r" |
    CLAUDE_PROJECT_DIR="$r" CLAUDE_PLUGIN_DATA="$r/.git/plugin-data" python3 "$PLUGIN/hooks/resume_save.py"
}
session_dir() {
  mkdir -p "$1/.claude/sessions/raw"
  printf 'raw/\n' > "$1/.claude/sessions/.gitignore"
  echo '{}' > "$1/.claude/sessions/raw/a.jsonl"
  echo '# summary' > "$1/.claude/sessions/2026-12-29.md"
}

# the three checks that refuse a dirty tree; each prints "clean" or "dirty"
evidence() { case "$(cd "$1" && python3 "$PLUGIN/scripts/sos_evidence.py" run main 2>&1)" in *"커밋하지 않은"*) echo dirty ;; *"EVIDENCE N/A"*) echo clean ;; *) echo other ;; esac; }
effects() { case "$(cd "$1" && python3 "$PLUGIN/scripts/sos_effects.py" run main 2>&1)" in *"커밋하지 않은"*) echo dirty ;; *) echo clean ;; esac; }
gate() {
  PYTHONPATH="$PLUGIN/scripts" python3 - "$1" <<'PYEOF'
import sys
from pathlib import Path
from sos_stealth_merge import tree_problems
print("dirty" if tree_problems(Path(sys.argv[1])) else "clean")
PYEOF
}
expect_tree() { # <repo> <clean|dirty> <label>
  local name got
  for name in evidence effects gate; do
    got="$("$name" "$1")"
    [ "$got" = "$2" ] && ok "$3 ($name: $2)" || bad "$3 ($name: got $got, expected $2)"
  done
}

echo "R1 records a hook wrote do not stop the checks"
R="$(mk_project)"; expect_tree "$R" clean "a clean tree"
save_tasks "$R" aaaa1111
[ -f "$R/HANDOFF.md" ] && ok "the save hook wrote HANDOFF.md" || bad "no HANDOFF.md"
expect_tree "$R" clean "a new HANDOFF.md the hook wrote"
session_dir "$R"; expect_tree "$R" clean "with .claude/sessions/ too"

R="$(mk_project)"
printf '# HANDOFF\n\nmy notes\n\n## Next\n\n- a\n' > "$R/HANDOFF.md"
git -C "$R" add HANDOFF.md && git -C "$R" commit -qm handoff
save_tasks "$R" bbbb2222
git -C "$R" diff --quiet -- HANDOFF.md && bad "the hook did not change the tracked HANDOFF.md" || ok "the hook changed the tracked HANDOFF.md"
expect_tree "$R" clean "a saved list added to a committed HANDOFF.md"
git -C "$R" commit -qam saved; save_tasks "$R" cccc3333
expect_tree "$R" clean "a saved list added to a committed list"

# a run that clears more than once saves again before anything is committed
N="$(mk_project)"; save_tasks "$N" 78787878; save_tasks "$N" 79797979; save_tasks "$N" 80808080
expect_tree "$N" clean "a new HANDOFF.md saved three times"
N="$(mk_project)"; printf 'intro\n' > "$N/HANDOFF.md"
git -C "$N" add HANDOFF.md && git -C "$N" commit -qm handoff
save_tasks "$N" 81818181; save_tasks "$N" 82828282
expect_tree "$N" clean "a list appended to a committed file and saved again"

echo "R2 the user's own changes still stop the checks"
echo "- my edit" >> "$R/HANDOFF.md"; expect_tree "$R" dirty "a user line in HANDOFF.md outside the list"
git -C "$R" checkout -q -- HANDOFF.md
sed -i.bak 's/my notes/my new notes/' "$R/HANDOFF.md" && rm "$R/HANDOFF.md.bak"
save_tasks "$R" dddd4444; expect_tree "$R" dirty "a user edit next to a saved list"
git -C "$R" checkout -q -- HANDOFF.md
save_tasks "$R" eeee5555; git -C "$R" add HANDOFF.md; expect_tree "$R" dirty "a staged HANDOFF.md"
git -C "$R" reset -q && git -C "$R" checkout -q -- HANDOFF.md
rm "$R/HANDOFF.md"; expect_tree "$R" dirty "a deleted HANDOFF.md"
git -C "$R" checkout -q -- HANDOFF.md

R="$(mk_project)"; printf '# HANDOFF\n\nwritten by hand\n' > "$R/HANDOFF.md"
expect_tree "$R" dirty "a new HANDOFF.md the user wrote"
save_tasks "$R" ffff6666; expect_tree "$R" dirty "a user's new HANDOFF.md with a saved list in it"

R="$(mk_project)"; echo x >> "$R/notes.txt"; session_dir "$R"; expect_tree "$R" dirty "a changed file next to records"
R="$(mk_project)"; mkdir -p "$R/.claude"; echo '{}' > "$R/.claude/settings.json"; expect_tree "$R" dirty "another file under .claude/"
R="$(mk_project)"; mkdir -p "$R/.claude/sessions"; echo x > "$R/.claude/sessions/tool.py"; expect_tree "$R" dirty "code under .claude/sessions/"
R="$(mk_project)"; mkdir -p "$R/.claude/sessions/raw"; echo x > "$R/.claude/sessions/raw/tool.py"; expect_tree "$R" dirty "code under .claude/sessions/raw/"
R="$(mk_project)"
printf '# HANDOFF\n\nfirst paragraph\n\nsecond paragraph\n' > "$R/HANDOFF.md"
git -C "$R" add HANDOFF.md && git -C "$R" commit -qm handoff
save_tasks "$R" abab1212; git -C "$R" commit -qam saved
python3 - "$R/HANDOFF.md" <<'PYEOF'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
open(p, "w", encoding="utf-8").write(s.replace("first paragraph\n\nsecond", "first paragraph\nsecond"))
PYEOF
git -C "$R" diff --quiet -- HANDOFF.md && bad "the blank line was not removed" || ok "removed a blank line between paragraphs"
expect_tree "$R" dirty "a removed blank line between the user's paragraphs"
R="$(mk_project)"
printf '# HANDOFF\nintro\n## Next\n- a\n' > "$R/HANDOFF.md"
git -C "$R" add HANDOFF.md && git -C "$R" commit -qm handoff
save_tasks "$R" cdcd3434; expect_tree "$R" clean "a list inserted before a heading with no blank line above it"
R="$(mk_project)"
printf '# HANDOFF\n<!-- open-tasks:start -->\n<!-- open-tasks:end -->\nright after the list\n' > "$R/HANDOFF.md"
git -C "$R" add HANDOFF.md && git -C "$R" commit -qm handoff
save_tasks "$R" efef5656; expect_tree "$R" clean "text right under a committed list, after a save"
R="$(mk_project)"
printf '# HANDOFF\nintro\n<!-- open-tasks:start -->\n<!-- open-tasks:end -->\nnext\n' > "$R/HANDOFF.md"
git -C "$R" add HANDOFF.md && git -C "$R" commit -qm handoff
save_tasks "$R" 12121212; expect_tree "$R" clean "a list saved between two lines"
python3 - "$R/HANDOFF.md" <<'PYEOF'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
open(p, "w", encoding="utf-8").write(s.replace("intro\n<!-- open-tasks:start", "intro\n\n<!-- open-tasks:start"))
PYEOF
expect_tree "$R" dirty "a blank line the user added right before the list"
git -C "$R" checkout -q -- HANDOFF.md; save_tasks "$R" 34343434; git -C "$R" commit -qam saved
python3 - "$R/HANDOFF.md" <<'PYEOF'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
open(p, "w", encoding="utf-8").write(s.replace("open-tasks:end -->\n\nnext", "open-tasks:end -->\nnext"))
PYEOF
git -C "$R" diff --quiet -- HANDOFF.md && bad "the blank line was not removed" || ok "removed the blank line after the list"
expect_tree "$R" dirty "a blank line the user removed right after the list"
R="$(mk_project)"; printf '# HANDOFF\r\n' > "$R/HANDOFF.md"
git -C "$R" add HANDOFF.md && git -C "$R" commit -qm handoff
save_tasks "$R" 56565656; expect_tree "$R" clean "a list saved into a CRLF file"
R="$(mk_project)"; mkdir -p "$R/docs"; printf '# HANDOFF\n' > "$R/docs/HANDOFF.md"; expect_tree "$R" dirty "a HANDOFF.md elsewhere"
R="$(mk_project)"; session_dir "$R"; git -C "$R" add -f .claude && git -C "$R" commit -qm s; echo y >> "$R/.claude/sessions/2026-12-29.md"
expect_tree "$R" dirty "a committed session summary that changed"

summary
