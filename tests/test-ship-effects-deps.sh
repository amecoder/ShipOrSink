#!/usr/bin/env bash
# Backend evidence, task T2: sos_effects.py run puts a dependency graph in the
# effects result. Imports between in-repo modules (Python import/from, TS/JS
# relative import/require, Kotlin/Java package + import) are read at the
# merge-base and at HEAD; only the edges HEAD adds are "new", and only those
# are highlighted in the Mermaid flowchart.
# Usage: test-ship-effects-deps.sh [TC-prefix]   e.g. TC-009 runs every AC-09 case.
# A prefix that matches no case exits 1, so an empty run never reads as a pass.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
# shellcheck source=SCRIPTDIR/_effects_lib.sh
. "$(dirname "$0")/_effects_lib.sh"
CUR=""

KT="src/main/kotlin/app"

# deps_tree [--no-recorder]: base commit (= main) with Python, TS/JS and Kotlin
# modules; the old edge app/orders.py -> app/db.py is already there.
deps_tree() {
  fx_init "$@"
  mkdir -p "$R/app" "$R/server" "$R/lib" "$R/$KT/orders" "$R/$KT/payments"
  : > "$R/app/__init__.py"
  printf 'from app import db\n\n\ndef make():\n    return db.conn()\n' > "$R/app/orders.py"
  printf 'def conn():\n    return 1\n' > "$R/app/db.py"
  printf 'def charge():\n    return 1\n' > "$R/app/payments.py"
  printf 'export const app = 1;\n' > "$R/server/app.ts"
  printf 'export const x = 1;\n' > "$R/server/util.ts"
  printf 'module.exports = { db: 1 };\n' > "$R/lib/db.js"
  printf 'package app.orders\n\nclass Orders\n' > "$R/$KT/orders/Orders.kt"
  printf 'package app.payments\n\nclass Gateway\n' > "$R/$KT/payments/Gateway.kt"
  [ "${1:-}" = "--no-recorder" ] || fx_json '{"list": ["AC-09 x"], "scenarios": {"AC-09 x": {"out": {"response": {"status": 200}, "db_rows": {}, "events": [], "outbound_http": []}}}}'
  git -C "$R" add -A; git -C "$R" commit -q --amend --no-edit
  git -C "$R" branch -qf main HEAD; BASE="$(git -C "$R" rev-parse main)"
}

# HEAD adds `from app import payments` to app/orders.py (and a test file that imports app)
add_py_edge() {
  printf 'from app import db\nfrom app import payments\n\n\ndef make():\n    return db.conn(), payments.charge()\n' > "$R/app/orders.py"
  mkdir -p "$R/tests"; printf 'from app import orders\n' > "$R/tests/test_orders.py"
  fx_commit
}

# graph WHAT: from the result's deps.mermaid, the [from, to] label pairs of
# every edge (WHAT=edges) or of the highlighted ones (WHAT=hl), sorted, as JSON
graph() {
  python3 - "$(fx_result_path)" "$1" <<'EOF'
import json, re, sys
try:
    r = json.load(open(sys.argv[1], encoding="utf-8"))
except (OSError, ValueError):
    sys.exit(3)
text = (r.get("deps") or {}).get("mermaid") or ""
node = r'(\w+)(?:\["([^"]*)"\])?'
labels, edges, hl = {}, [], set()
for ln in text.splitlines():
    m = re.fullmatch(r'\s*' + node + r'\s*', ln)
    if m and m.group(2) is not None:
        labels[m.group(1)] = m.group(2)
        continue
    m = re.fullmatch(r'\s*' + node + r'\s*-->\s*' + node + r'\s*', ln)
    if m:
        for i, lab in ((1, 2), (3, 4)):
            if m.group(lab) is not None:
                labels[m.group(i)] = m.group(lab)
        edges.append((m.group(1), m.group(3)))
        continue
    m = re.match(r'\s*linkStyle\s+([\d,\s]+?)\s+stroke', ln)
    if m:
        hl |= {int(x) for x in m.group(1).split(",") if x.strip()}
pick = range(len(edges)) if sys.argv[2] == "edges" else sorted(hl)
pairs = sorted([labels.get(edges[i][0], edges[i][0]), labels.get(edges[i][1], edges[i][1])]
               for i in pick if i < len(edges))
print(json.dumps(pairs, ensure_ascii=False))
EOF
}
new_is() { is "deps.new" "$1" "$(rq 'r.get("deps", {}).get("new")')"; }
hl_is() { is "highlighted arrows" "$1" "$(graph hl)"; }
is_flowchart() { rq '(r.get("deps") or {}).get("mermaid") or ""' | head -n 1 | grep -q '^flowchart'; }
no_test_node() { ! graph edges | grep -qF test_orders; }
says_none() { rq '__import__("json").dumps(r.get("deps"), ensure_ascii=False)' | grep -qF '새로 생긴 의존 없음'; }
old_drawn() { graph edges | grep -qF '["app/orders.py", "app/db.py"]'; }
old_not_hl() { ! graph hl | grep -qF 'app/db.py'; }
hl_count() { rq 'len(__import__("re").findall(r"linkStyle", (r.get("deps") or {}).get("mermaid") or ""))'; }

# --- AC-09: dependency graph ----------------------------------------------------

tc_009_1() {
  deps_tree; add_py_edge
  fx_run run main
  is "exit 0" 0 "$RC"
  chk "EFFECTS PASS" last_starts "EFFECTS PASS"
  chk "summary says 새 의존 1" last_has "새 의존 1"
  new_is '[["app/orders.py", "app/payments.py"]]'
  hl_is '[["app/orders.py", "app/payments.py"]]'
  is "one linkStyle line" 1 "$(hl_count)"
  chk "flowchart" is_flowchart
  chk "the test file is no node" no_test_node
}
tc_009_2() {
  deps_tree
  printf "import { x } from './util';\nconst db = require('../lib/db');\nexport const app = x + db.db;\n" > "$R/server/app.ts"
  fx_commit
  fx_run run main
  new_is '[["server/app.ts", "lib/db.js"], ["server/app.ts", "server/util.ts"]]'
  hl_is '[["server/app.ts", "lib/db.js"], ["server/app.ts", "server/util.ts"]]'
}
tc_009_3() {
  deps_tree
  printf 'package app.orders\n\nimport app.payments.Gateway\nimport kotlinx.coroutines.flow.Flow\n\nclass Orders(val g: Gateway)\n' > "$R/$KT/orders/Orders.kt"
  fx_commit
  fx_run run main
  new_is '[["app.orders", "app.payments"]]'
  hl_is '[["app.orders", "app.payments"]]'
}
tc_009_4() {
  deps_tree
  printf 'import os\nfrom app import db\n\n\ndef make():\n    return os.sep, db.conn()\n' > "$R/app/orders.py"
  printf "import express from 'express';\nexport const app = express;\n" > "$R/server/app.ts"
  fx_commit
  fx_run run main
  is "exit 0" 0 "$RC"
  new_is '[]'
  is "no picture" "null" "$(rq '(r.get("deps") or {}).get("mermaid")')"
  chk "says 새로 생긴 의존 없음" says_none
  is "no arrows" '[]' "$(graph edges)"
}
tc_009_5() {
  deps_tree; add_py_edge
  fx_run run main
  chk "old arrow orders -> db is drawn" old_drawn
  chk "old arrow is not highlighted" old_not_hl
  is "old arrow is not new" '[["app/orders.py", "app/payments.py"]]' "$(rq 'r["deps"]["new"]')"
}
tc_009_6() {
  deps_tree --no-recorder; add_py_edge
  fx_run run main
  is "exit 0" 0 "$RC"
  chk "SKIP effects.sh 없음" last_has "건너뜀: effects.sh 없음"
  chk "status SKIP" status_is SKIP
  new_is '[["app/orders.py", "app/payments.py"]]'
  hl_is '[["app/orders.py", "app/payments.py"]]'
}

fx_main "$@"
