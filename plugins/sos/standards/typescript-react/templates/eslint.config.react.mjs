// eslint.config.react.mjs — ESLint 9+ Flat Config for TypeScript / React without Next.js
// bootstrap.sh installs it as eslint.config.mjs when package.json has no `next` dependency.
// Same rules as eslint.config.mjs minus eslint-config-next, which needs the `next` package
// ("Cannot find module 'next/dist/compiled/babel/eslint-parser'").
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";

import { defineConfig, globalIgnores } from "eslint/config";
import eslintComments from "@eslint-community/eslint-plugin-eslint-comments";
import js from "@eslint/js";
import prettierConfig from "eslint-config-prettier";
import importX from "eslint-plugin-import-x";
import jsxA11y from "eslint-plugin-jsx-a11y";
import reactHooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

const tsconfigRootDir = dirname(fileURLToPath(import.meta.url));

export default defineConfig([
  // ── Global ignores ──────────────────────────────────────────────────────
  globalIgnores([
    "out/**",
    "build/**",
    "dist/**",
    "coverage/**",
    "node_modules/**",
    "*.config.{js,mjs,cjs,ts,mts,cts}",
    "vitest.config.*",
  ]),

  // ── Base: ESLint recommended ────────────────────────────────────────────
  js.configs.recommended,

  // ── TypeScript: strict type-checked rules ───────────────────────────────
  ...tseslint.configs.strictTypeChecked.map((config) => ({
    ...config,
    files: ["**/*.{ts,tsx,mts,cts}"],
    languageOptions: {
      ...config.languageOptions,
      parserOptions: {
        ...config.languageOptions?.parserOptions,
        projectService: true,
        tsconfigRootDir,
      },
    },
  })),

  // ── React Hooks ─────────────────────────────────────────────────────────
  reactHooks.configs.flat.recommended,

  // ── Accessibility (WCAG 2.1 AA) ────────────────────────────────────────
  // Without eslint-config-next nothing registers the jsx-a11y plugin, so this block does (plugin + full
  // recommended rules). Not on *.cjs: CommonJS config files hold no JSX.
  {
    ...jsxA11y.flatConfigs.recommended,
    files: ["**/*.{js,jsx,mjs,ts,tsx,mts,cts}"],
  },

  // ── CommonJS config files (.dependency-cruiser.cjs …) ───────────────────
  // commonjs gives them module / require / exports, so no-undef does not flag `module.exports`
  { files: ["**/*.cjs"], languageOptions: { sourceType: "commonjs" } },

  // ── Import ordering and validation ─────────────────────────────────────
  {
    plugins: { "import-x": importX },
    rules: {
      "import-x/order": [
        "warn",
        {
          groups: [
            "builtin",
            "external",
            "internal",
            "parent",
            "sibling",
            "index",
            "type",
          ],
          "newlines-between": "always",
          alphabetize: { order: "asc", caseInsensitive: true },
        },
      ],
      "import-x/no-duplicates": "error",
      "import-x/no-unresolved": "off", // TypeScript handles this
    },
  },

  // ── Suppression comments: name the rule, give a reason, remove when unused ─
  // Form: // eslint-disable-next-line <rule> -- <reason>. @ts-expect-error needs a reason too (ban-ts-comment in
  // typescript-eslint strict). Verified by ShipOrSink tests/enforcement-comments.bats.
  {
    linterOptions: { reportUnusedDisableDirectives: "error" },
    plugins: { "@eslint-community/eslint-comments": eslintComments },
    rules: {
      "@eslint-community/eslint-comments/no-unlimited-disable": "error",
      "@eslint-community/eslint-comments/require-description": [
        "error",
        // these declare names or end a suppression — they silence nothing
        { ignore: ["eslint-enable", "exported", "global", "globals"] },
      ],
      // A comment that starts with one of these words — move the work to an issue
      "no-warning-comments": [
        "error",
        {
          terms: ["todo", "fixme", "hack", "xxx"],
          location: "start",
          decoration: ["*"], // JSDoc: the word may follow a leading `*`
        },
      ],
    },
  },

  // ── Project custom rules ───────────────────────────────────────────────
  {
    rules: {
      // Console usage
      "no-console": ["warn", { allow: ["warn", "error"] }],

      // Complexity control — "error", not "warn": `eslint .` exits 0 on warnings, so CI would not block.
      // Numbers come from common/quality-thresholds.yaml; tests/enforcement.bats proves they block.
      complexity: ["error", { max: 15 }],
      "max-lines-per-function": [
        "error",
        { max: 50, skipBlankLines: true, skipComments: true },
      ],
      "max-lines": [
        "error",
        { max: 800, skipBlankLines: true, skipComments: true },
      ],
    },
  },

  // TypeScript-only rules — type-aware ones crash `eslint .` on a plain .js file ("requires type information")
  {
    files: ["**/*.{ts,tsx,mts,cts}"],
    rules: {
      // Unused variables (error, not warn)
      "@typescript-eslint/no-unused-vars": [
        "error",
        {
          argsIgnorePattern: "^_",
          varsIgnorePattern: "^_",
          caughtErrorsIgnorePattern: "^_",
        },
      ],

      // Type safety
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/no-floating-promises": "error",
      "@typescript-eslint/no-misused-promises": "error",
      "@typescript-eslint/consistent-type-imports": [
        "warn",
        { prefer: "type-imports", fixStyle: "inline-type-imports" },
      ],
    },
  },

  // Test files: describe()/it() callbacks are long by nature — same exception as Go (*_test.go has no funlen)
  {
    files: ["**/*.{test,spec}.{ts,tsx}", "tests/**", "e2e/**"],
    rules: { "max-lines-per-function": "off" },
  },

  // ── Disable rules that conflict with Prettier ──────────────────────────
  prettierConfig,
]);
