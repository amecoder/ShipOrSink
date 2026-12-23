// Reading a reply's text, shared by sos-board and sos-marks. Each mod is installed into its own folder and cannot
// import the other's files, so both hold this file; tests/test-mods.sh fails when the two copies differ.

// Which lines sit inside a ``` or ~~~ fence (fence lines included); marks there are example text.
export function fenced(lines: string[]): boolean[] {
  let open: string | null = null
  return lines.map(l => {
    const m = l.trim().match(/^(`{3,}|~{3,})/)
    if (m) {
      if (open === null) open = m[1][0]
      else if (m[1][0] === open) open = null
      return true
    }
    return open !== null
  })
}

export type RunKind = 'plain' | 'bold' | 'code' | 'concept' | 'good' | 'bad' | 'core' | 'rule'
export type Run = { kind: RunKind; text: string }

// Math marks, the one form the terminal, the desktop app (KaTeX) and the mobile app all take, e.g. $\color{green}{\textbf{..}}$:
// green (good), red (bad), purple (concept) and a gold \colorbox for the one core line of a reply.
// $..$ with no size command is the form the rules teach. The mobile app shows \(..\), $$..$$ and \footnotesize as
// raw symbols; it draws the color of a single dollar pair and leaves \textsf, \textbf and the gold background
// without effect. The desktop app takes $..$ as math only when the body is at most 60 characters and what follows
// is a space, Hangul or closing punctuation (its guard), so the rules cap the phrase. The core mark uses \text
// alone, which leaves it the longest phrase.
// \(..\), \footnotesize, \textsf and mediumpurple are still read here, for sessions started under older rules.
// Retired forms (==..==, {+..+}, {-..-}, \underline, orange words) are left as written.
// The text holds no braces, dollars or backslashes but escapes like \%. Each wrapper is optional when parsing.
const MATH_TEXT = String.raw`((?:[^{}$\\\n]|\\[%&#_])+)`
const SIZE = String.raw`(?:\\footnotesize\s*)?`
const WRAP_OPEN = String.raw`\{(?:\\text(?:sf|bf)?\{)+`
const WRAP_CLOSE = String.raw`\}+`
const DELIMITERS = [
  [String.raw`\\\(`, String.raw`\\\)`],
  [String.raw`\$`, String.raw`\$`],
] as const
const HEADS = [
  String.raw`\\color\{green\}`,
  String.raw`\\color\{red\}`,
  String.raw`\\color\{(?:medium)?purple\}`,
  String.raw`\\colorbox\{gold\}`,
]
const MARK_KINDS: RunKind[] = ['good', 'bad', 'concept', 'core']
// One capture group per delimiter and head, in that order.
export const MATH = DELIMITERS.flatMap(([open, close]) => HEADS.map(head => open + SIZE + head + WRAP_OPEN + MATH_TEXT + WRAP_CLOSE + close)).join('|')
export const MATH_GROUPS = DELIMITERS.length * HEADS.length
export const unescape = (t: string) => t.replace(/\\([%&#_])/g, '$1')

// The line above the open tasks list: a row of box characters in orange, the whole of one $..$ pair.
// The desktop app draws --- in its own gray and takes no color for it, and a mod cannot draw there for a
// session opened in a terminal, so the line is written in the math form every screen reads.
const RULE = String.raw`\$\\color\{orange\}\{\\text\{(━{3,})\}\}\$`

// Bold and inline code keep their look beside the math marks.
const INLINE = new RegExp(String.raw`\*\*(.+?)\*\*|` + '`([^`]+)`|' + MATH + '|' + RULE, 'g')
const PLAIN_KINDS: RunKind[] = ['bold', 'code']
const KINDS: RunKind[] = [...PLAIN_KINDS, ...DELIMITERS.flatMap(() => MARK_KINDS), 'rule']

export function runs(text: string): Run[] {
  const out: Run[] = []
  let last = 0
  for (const m of text.matchAll(INLINE)) {
    const at = m.index ?? 0
    if (at > last) out.push({ kind: 'plain', text: text.slice(last, at) })
    const g = Math.max(0, KINDS.findIndex((_, n) => m[n + 1] !== undefined))
    out.push({ kind: KINDS[g], text: g >= PLAIN_KINDS.length ? unescape(m[g + 1]) : m[g + 1] })
    last = at + m[0].length
  }
  if (last < text.length) out.push({ kind: 'plain', text: text.slice(last) })
  return out
}

export type OpenTasks = { body: string; heading: string; items: string[] }

// The output style ends a work reply with an "열린 작업 (이 세션)" heading and indented items.
// The last such list outside a fence is split off so it can be folded; a one-line "열린 작업: 없음"
// or a heading with no items stays in the body.
const TASKS_HEADING = /^열린 작업(\s*\(이 세션\))?\s*$/
export function splitOpenTasks(text: string): OpenTasks | null {
  const lines = text.split('\n')
  const inFence = fenced(lines)
  let found: { at: number; end: number } | null = null
  lines.forEach((l, i) => {
    if (inFence[i] || !TASKS_HEADING.test(l)) return
    let end = i + 1
    const isItem = (n: number) => {
      const next = lines[n]
      return next !== undefined && !inFence[n] && next.trim() !== '' && /^\s/.test(next)
    }
    while (isItem(end)) end++
    if (end > i + 1) found = { at: i, end }
  })
  if (found === null) return null
  const { at, end } = found as { at: number; end: number }
  // Only the blank lines around the list go: those inside the body may be code.
  const unpadded = (part: string[]) => part.join('\n').replace(/^(?:[ \t]*\n)+/, '').trimEnd()
  const above = unpadded(lines.slice(0, at))
  const below = unpadded(lines.slice(end))
  const body = [above, below].filter(part => part !== '').join('\n\n')
  return { body, heading: (lines[at] ?? '').trim(), items: lines.slice(at + 1, end) }
}

// The list as it stood in the reply, heading and items, for the plugin beneath to draw.
export const tasksText = (tasks: OpenTasks) => [tasks.heading, ...tasks.items].join('\n')
