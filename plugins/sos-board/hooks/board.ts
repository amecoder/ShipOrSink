// What the work board pane shows, read from replies and plan calls. Pure functions: no model is called, because
// the context line and the open tasks list already have a fixed form (docs/specs/2026-12-19_작업-현황-패널.md).
import type { Board, Context, Step, Task } from '../types'
import { fieldsOf, groupItems, plain } from './keys'
import { fenced, splitOpenTasks } from './text'

export const EMPTY_BOARD: Board = { context: null, earlier: [], steps: [], finished: [], tasks: [], dropped: [], asks: [], answered: false }
const EARLIER_KEPT = 3
const LIST_KEPT = 30

export { plain }

const CONTEXT = /^▶\s*\[([^\]]+)\]\s*작업:\s*(.+)$/
const NEXT = /\s*\(남은 것:\s*(.+)\)\s*$/

export function parseContext(reply: string): Context | null {
  const lines = reply.split('\n')
  const inFence = fenced(lines)
  const m = lines.find((l, i) => !inFence[i] && CONTEXT.test(l))?.match(CONTEXT)
  if (!m) return null
  const [, place = '', body = ''] = m
  const next = body.match(NEXT)
  const rest = next ? body.slice(0, next.index) : body
  const dash = rest.indexOf(' — ')
  return {
    place: place.trim(),
    task: plain(dash < 0 ? rest : rest.slice(0, dash)),
    now: dash < 0 ? '' : plain(rest.slice(dash + 3)),
    next: plain(next?.[1] ?? ''),
  }
}

const NUMBERED = /^\s*\d+[.)]\s+(.*)$/
const STATES = ['결정 대기', '사용자', '진행 중', '미확인', '예정', '보류']
const MINE = ['결정 대기', '사용자']

// Words a person writes in place of 「사용자」, read as their turn too: the `person_words` option, comma separated.
// The engine hands options to `register` and loads the module again when they change, so one module-wide value
// set there holds for the whole load.
let personWords: readonly string[] = []
export const wordsFrom = (option: unknown): string[] =>
  typeof option === 'string' ? option.split(',').map(w => w.trim()).filter(w => w !== '' && !STATES.includes(w)) : []
export const usePersonWords = (words: readonly string[]) => { personWords = words }
const escaped = (w: string) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
const stateOf = (line: string) => line.match(new RegExp(String.raw`\s*\((${[...STATES, ...personWords].map(escaped).join('|')})\)`))
const NO_TASKS = /^열린 작업(\s*\(이 세션\))?:\s*없음/

function parseTask(line: string): Task {
  const state = stateOf(line)
  const head = state ? line.slice(0, state.index) : line
  const tail = state ? line.slice((state.index ?? 0) + state[0].length) : ''
  const dash = head.indexOf(' — ')
  return {
    when: dash < 0 ? '' : plain(head.slice(0, dash)),
    text: plain(dash < 0 ? head : head.slice(dash + 3)),
    state: state?.[1] ?? '',
    note: plain(tail.replace(/^\s*—\s*/, '')),
  }
}

// The open tasks of a reply; [] when it says there are none, null when it has no list of numbered items.
export function parseTasks(reply: string): Task[] | null {
  const found = splitOpenTasks(reply)
  if (found === null) {
    const lines = reply.split('\n')
    const inFence = fenced(lines)
    return lines.some((l, i) => !inFence[i] && NO_TASKS.test(l)) ? [] : null
  }
  // An indented line with no number is a keyword line of the item above it, or goes on from that item (keys.ts).
  const items = groupItems(found.items, NUMBERED)
  return items.length === 0 ? null : items.map(i => ({ ...parseTask(i.head), ...fieldsOf(i.keys) }))
}

// Replies reword a task from one list to the next, so names are compared by shared letter pairs (Dice). Numbers and
// Latin words (a server, a pull request, staging or prod) tell tasks apart, so those must be the same: a task shown
// twice does less harm than one that is hidden or gets another's decisions.
const SAME = 0.7
export const telling = (text: string) => [...new Set(text.toLowerCase().match(/\d+|[a-z]+/g) ?? [])].sort().join(' ')
const pairs = (text: string) => {
  const t = text.replace(/[^\p{L}\p{N}]/gu, '')
  return new Set(Array.from({ length: Math.max(0, t.length - 1) }, (_, i) => t.slice(i, i + 2)))
}
export function sameTask(a: string, b: string): boolean {
  if (a === b) return true
  if (telling(a) !== telling(b)) return false
  const [x, y] = [pairs(a), pairs(b)]
  if (x.size + y.size === 0) return false
  return (2 * [...x].filter(p => y.has(p)).length) / (x.size + y.size) >= SAME
}

export function afterReply(board: Board, reply: string): Board {
  const context = parseContext(reply)
  const tasks = parseTasks(reply)
  const was = board.context?.task
  const moved = context !== null && was !== undefined && context.task !== was
  const inList = (name: string) => tasks?.some(t => sameTask(t.text, name)) ?? false
  const left = tasks === null ? [] : board.tasks.map(t => t.text).filter(name => !inList(name))
  return {
    ...board,
    answered: board.answered === true || reply.trim() !== '',
    context: context ?? board.context,
    earlier: moved ? [was, ...board.earlier.filter(n => n !== was && n !== context.task)].slice(0, EARLIER_KEPT) : board.earlier,
    tasks: tasks ?? board.tasks,
    dropped: tasks === null ? board.dropped : [...board.dropped.filter(name => !inList(name)), ...left].slice(-LIST_KEPT),
  }
}

// The desktop app's step list: the whole plan (`items`), or a move of it (`advance`, `done`, `start`, 1-based).
export type PlanCall = { items?: unknown; advance?: unknown; done?: unknown; start?: unknown }
const STATUSES = ['pending', 'in_progress', 'completed']
const isStep = (s: any): s is Step => typeof s?.content === 'string' && STATUSES.includes(s?.status)
const complete = (s: Step): Step => ({ ...s, status: 'completed' })

export function applyPlan(board: Board, call: PlanCall): Board {
  if (Array.isArray(call.items)) {
    const steps = call.items.filter(isStep).map(s => ({ content: s.content, status: s.status }))
    const names = new Set(steps.map(s => s.content))
    const ended = board.steps.filter(s => s.status === 'completed').map(s => s.content)
    return { ...board, steps, finished: [...board.finished, ...ended].filter(n => !names.has(n)).slice(-LIST_KEPT) }
  }
  let steps = board.steps
  if (Array.isArray(call.done)) {
    const done = new Set(call.done)
    steps = steps.map((s, i) => (done.has(i + 1) ? complete(s) : s))
  }
  if (call.advance === true) {
    steps = steps.map(s => (s.status === 'in_progress' ? complete(s) : s))
    const next = steps.findIndex(s => s.status === 'pending')
    steps = steps.map((s, i): Step => (i === next ? { ...s, status: 'in_progress' } : s))
  }
  if (typeof call.start === 'number') {
    const at = call.start - 1
    steps = steps.map((s, i): Step => (i === at ? { ...s, status: 'in_progress' } : s.status === 'in_progress' ? { ...s, status: 'pending' } : s))
  }
  return { ...board, steps }
}

// The app checks the last step off when a turn ends normally, with no call for it.
export const afterNormalEnd = (board: Board): Board =>
  board.steps.some(s => s.status === 'pending') ? board : { ...board, steps: board.steps.map(complete) }

export const afterClear = (board: Board): Board =>
  ({ ...EMPTY_BOARD, context: board.context, earlier: board.earlier, tasks: board.tasks })

// A /clear carries the context over, so what the board holds does not say whether this conversation had a reply; it
// does only for a board kept before the field.
export const hasAnswered = (board: Board): boolean => board.answered ?? (board.context !== null || board.tasks.length > 0)

export const isMine = (task: Task) => [...MINE, ...personWords].includes(task.state)

// ---- context gauge ----

const NEAR = 0.8 // yellow from 80% of the limit: 32% of the window when the limit is 40% (slider.tsx too)
export type Level = 'ok' | 'near' | 'over'
export const gaugeLevel = (percent: number, limit: number | null): Level =>
  limit === null ? 'ok' : percent >= limit ? 'over' : percent >= limit * NEAR ? 'near' : 'ok'
