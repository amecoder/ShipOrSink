#!/usr/bin/env bash
# Backend evidence: regression tests of the review findings on the T2 branch
# (sos_effects_deps.py). r1_<n> is the test of [필수] n of the first review,
# r2_<n> of the second one, r3_<n> of the third one (all 2026-12-27); r4_1 is
# the TS ESM resolution added after it (DECISIONS.md D9).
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
  is "deps.unread names the file" '["app/big.py"]' "$(rq 'r.get("deps", {}).get("unread")')"
}

# --- second review ----------------------------------------------------------------

# js_case BODY: HEAD's server/app.ts is BODY; its one real edge is ./util
js_case() {
  base_tree ts_files
  printf '%s\n' "$1" > "$R/server/app.ts"
  fx_commit; fx_run run main
  new_is '[["server/app.ts", "server/util.ts"]]'
}
r2_1_js_spread_require() {  # require after a spread operator
  js_case "const obj = {...require('./util')};
export const app = obj;"
}
r2_2_js_template_code() {  # require inside a template literal's ${ … }
  # shellcheck disable=SC2016  # the JS template literal, not a shell expansion
  js_case 'const s = `v${require('"'"'./util'"'"').x}`;
export const app = s;'
}
r2_3_js_regex_literal() {  # a quote inside a regex literal opens no string
  js_case "const re = /'/; const x = require('./util');
export const app = [re, x];"
}

kt_base() {  # the base of kt_case: package a, and package b holding $KT_FILE
  mkdir -p "$R/k/a" "$R/k/b"
  printf 'package a\n\nclass A\n' > "$R/k/a/A.kt"
  printf 'package b\n\n%s\n' "$KT_BODY" > "$R/k/b/$KT_FILE"
}
# kt_case FILE BODY IMPORT: package b has FILE (BODY); HEAD's a/A.kt imports IMPORT
kt_case() {
  KT_FILE=$1 KT_BODY=$2 base_tree kt_base
  printf 'package a\n\nimport %s\n\nclass A\n' "$3" > "$R/k/a/A.kt"
  fx_commit; fx_run run main
  new_is '[["a", "b"]]'
}
r2_4_kotlin_enum_class() {  # enum class Color in Colors.kt: the name is Color
  kt_case Colors.kt 'enum class Color { RED }' b.Color
}
r2_5_kotlin_extension_fun() {  # generic extension function
  kt_case Ext.kt 'fun <T> List<T>.firstOrNullCustom(): T? = firstOrNull()' b.firstOrNullCustom
}

# --- third review -----------------------------------------------------------------

r3_1_js_bom() {  # a byte order mark before the first import
  js_case $'\xef\xbb\xbf'"import './util';
export const app = 1;"
}
r3_2_js_postfix_increment() {  # / after a postfix ++ is a division
  js_case "let i = 1;
const x = i++ / require('./util');
export const app = x;"
}
tsx_files() {
  ts_files
  printf 'export const View = () => null;\n' > "$R/server/view.tsx"
}
r3_3_tsx_element() {  # JSX text (an apostrophe too) and closing tags are no code
  base_tree tsx_files
  cat > "$R/server/view.tsx" <<'EOF'
const name = 'x';
const a = <p className="it's">it's {name}<br/></p>;
const b = <div></div>; const util = require('./util');
export const View = () => [a, b, util];
EOF
  touch_api  # view.tsx is a screen file: a backend file must change for a run
  fx_commit; fx_run run main
  new_is '[["server/view.tsx", "server/util.ts"]]'
}
r3_4_kotlin_property_getter() {  # a property with a getter: the name is before get()
  kt_case Props.kt 'val answer get() = 42' b.answer
}

# --- TS ESM specifiers -------------------------------------------------------------

esm_files() {
  ts_files
  printf 'export const e = 1;\n' > "$R/server/esm.mts"
}
r4_1_ts_esm_js_specifier() {  # './util.js' with only util.ts there means util.ts
  base_tree esm_files
  printf "import { x } from './util.js';\nimport { e } from './esm.mjs';\nexport const app = x + e;\n" > "$R/server/app.ts"
  fx_commit; fx_run run main
  new_is '[["server/app.ts", "server/esm.mts"], ["server/app.ts", "server/util.ts"]]'
}

main() {
  local pat fn n=0
  pat="${1:-}"
  for fn in $(declare -F | awk '{print $3}' | grep -E '^r[1-4]_[0-9]' | sort); do
    case "$fn" in "$pat"*) ;; *) continue ;; esac
    n=$((n + 1)); CUR="$fn"; echo "$CUR"; "$fn"
  done
  [ "$n" -gt 0 ] || { echo "  FAIL no case matches '${1:-}'"; echo "PASS=$PASS FAIL=1"; exit 1; }
  summary
}
main "$@"
