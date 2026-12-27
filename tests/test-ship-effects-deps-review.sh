#!/usr/bin/env bash
# Backend evidence: regression tests of the review findings on the T2 branch
# (sos_effects_deps.py). r1_<n> is the test of [필수] n (review of 2026-12-27).
# Usage: test-ship-effects-deps-review.sh [prefix]   e.g. r1_3 runs only that case.
# shellcheck source=SCRIPTDIR/_lib.sh
. "$(dirname "$0")/_lib.sh"
# shellcheck source=SCRIPTDIR/_effects_lib.sh
. "$(dirname "$0")/_effects_lib.sh"
CUR=""

# base_tree: a repo without effects.sh (a run is a SKIP that still has deps)
# whose base commit (= main) holds the files written by the function in $1
base_tree() {
  fx_init --no-recorder
  "$1"
  git -C "$R" add -A; git -C "$R" commit -q --amend --no-edit
  git -C "$R" branch -qf main HEAD; BASE="$(git -C "$R" rev-parse main)"
}
new_is() { is "deps.new" "$1" "$(rq 'r.get("deps", {}).get("new")')"; }

ts_files() {
  mkdir -p "$R/server" "$R/lib"
  printf 'export const app = 1;\n' > "$R/server/app.ts"
  printf 'export const x = 1;\n' > "$R/server/util.ts"
  printf 'module.exports = { db: 1 };\n' > "$R/lib/db.js"
}
r1_1_js_comments_and_strings() {  # only real import/require statements are edges
  base_tree ts_files
  cat > "$R/server/app.ts" <<'EOF'
// import './util'
/* import { x } from './util'; */
const s = "require('./util')";
const t = `import('./util')`;
const db = require('../lib/db'); // the one real edge
export const app = s + t + db.db;
EOF
  fx_commit; fx_run run main
  is "exit 0" 0 "$RC"
  new_is '[["server/app.ts", "lib/db.js"]]'
}

jvm_ab() {
  mkdir -p "$R/j/a" "$R/j/b"
  printf 'package a;\n\npublic class A {}\n' > "$R/j/a/A.java"
  printf 'package b;\n\npublic class B {}\n' > "$R/j/b/B.java"
}
r1_2_jvm_trailing_comment() {  # a comment after the import still leaves the import
  base_tree jvm_ab
  printf 'package a; /* the package */\n\nimport b.B; // used\n\npublic class A { B b; }\n' > "$R/j/a/A.java"
  fx_commit; fx_run run main
  new_is '[["a", "b"]]'
}

jvm_vendor() {
  mkdir -p "$R/j/a" "$R/j/com/vendor"
  printf 'package a;\n\npublic class A {}\n' > "$R/j/a/A.java"
  printf 'package com.vendor;\n\npublic class V {}\n' > "$R/j/com/vendor/V.java"
}
r1_3_jvm_no_prefix_match() {  # com.vendor.lib.X is outside the repo, not com.vendor
  base_tree jvm_vendor
  printf 'package a;\n\nimport com.vendor.lib.X;\n\npublic class A { X x; }\n' > "$R/j/a/A.java"
  fx_commit; fx_run run main
  new_is '[]'
}

js_index() {
  printf 'module.exports = 1;\n' > "$R/app.js"
  printf 'module.exports = 2;\n' > "$R/index.js"
}
r1_4_js_directory_import() {  # require('./') is the folder's index file
  base_tree js_index
  printf "const i = require('./');\nmodule.exports = i;\n" > "$R/app.js"
  fx_commit; fx_run run main
  new_is '[["app.js", "index.js"]]'
}

py_pair() {
  mkdir -p "$R/app"
  : > "$R/app/__init__.py"
  printf 'def make():\n    return 1\n' > "$R/app/orders.py"
  printf 'def charge():\n    return 1\n' > "$R/app/payments.py"
}
r1_5_python_too_deep() {  # one file ast cannot parse does not stop the run
  base_tree py_pair
  python3 -c 'print("x=" + "1+" * 100000 + "1")' > "$R/app/big.py"
  printf 'from app import payments\n\n\ndef make():\n    return payments.charge()\n' > "$R/app/orders.py"
  fx_commit; FX_LIMIT=60 fx_run run main
  is "exit 0" 0 "$RC"
  chk "EFFECTS SKIP" last_starts "EFFECTS SKIP"
  chk "status SKIP recorded" status_is SKIP
  new_is '[["app/orders.py", "app/payments.py"]]'
}

main() {
  local pat fn n=0
  pat="${1:-}"
  for fn in $(declare -F | awk '{print $3}' | grep -E '^r1_[0-9]' | sort); do
    case "$fn" in "$pat"*) ;; *) continue ;; esac
    n=$((n + 1)); CUR="$fn"; echo "$CUR"; "$fn"
  done
  [ "$n" -gt 0 ] || { echo "  FAIL no case matches '${1:-}'"; echo "PASS=$PASS FAIL=1"; exit 1; }
  summary
}
main "$@"
