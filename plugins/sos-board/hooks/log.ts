// What was decided in each task and how it went, kept per repository so it outlives /clear. Read from the fixed
// forms of the sos output style (the decision block, "이대로 진행할까?") and the person's next words: no model is
// called (docs/specs/2026-12-20_작업-현황-패널-디자인.md). Pure functions.
import type { Ask, Decision, Entry, Log, Task } from '../types'
import { plain, sameTask } from './board'
import { fenced, splitOpenTasks } from './text'

export const EMPTY_LOG: Log = { entries: [], origins: [] }
const ENTRIES_KEPT = 40
const ORIGINS_KEPT = 80
const PAST_KEPT = 30
const DECISIONS_KEPT = 30
const DOCS_KEPT = 8
const WORDS_KEPT = 400

const cut = (text: string) => (text.length > WORDS_KEPT ? `${text.slice(0, WORDS_KEPT)}…` : text)

// ---- what a reply asks ----

const OPTIONS = /^고를 수 있는 건/
const PICK = /^내 추천은\s*["“「](.+)["”」]/
const GO_ON = /진행할까\s*\??/
const PLAN_TAIL = 5 // "이대로 진행할까?" asks only where it closes the reply
const CONTEXT_LINE = /^▶\s*\[/
const UNDERSTOOD = /이해한|이해했/
const STATUS_LINE = /^상태:/
const BULLET = /^\s*[-*]\s+(.*)$/

// The reply's own lines: the open tasks list and fenced examples taken out.
function bodyLines(reply: string): string[] {
  const lines = (splitOpenTasks(reply)?.body ?? reply).split('\n')
  const inFence = fenced(lines)
  return lines.filter((l, i) => !inFence[i] && !/^열린 작업:/.test(l) && !/^(---|\$\\color\{orange\})/.test(l))
}

// The bullets right under line `at`, blank lines before the first one allowed.
function bulletsUnder(lines: string[], at: number): string[] {
  const out: string[] = []
  for (const l of lines.slice(at + 1)) {
    const item = l.match(BULLET)?.[1]
    if (item !== undefined) out.push(plain(item))
    else if (l.trim() !== '' || out.length > 0) break
  }
  return out
}

function paragraphAbove(lines: string[], at: number): string {
  let end = at
  while (end > 0 && (lines[end - 1] ?? '').trim() === '') end--
  let from = end
  while (from > 0 && (lines[from - 1] ?? '').trim() !== '') from--
  return cut(plain(lines.slice(from, end).filter(l => !CONTEXT_LINE.test(l)).join(' ')))
}

export function parseAsks(reply: string): Ask[] {
  const lines = bodyLines(reply)
  const starts = lines.flatMap((l, i) => (OPTIONS.test(l) ? [i] : []))
  const picks = starts.flatMap((at, n): Ask[] => {
    const end = starts[n + 1] ?? lines.length
    const pickAt = lines.findIndex((l, i) => i > at && i < end && PICK.test(l))
    if (pickAt < 0) return []
    return [{
      kind: 'pick',
      about: paragraphAbove(lines, at),
      options: bulletsUnder(lines, at),
      pick: plain(lines[pickAt]?.match(PICK)?.[1] ?? ''),
      why: bulletsUnder(lines, pickAt).map(cut),
    }]
  })
  if (picks.length > 0) return picks
  const told = lines.filter(l => l.trim() !== '' && !CONTEXT_LINE.test(l))
  if (!told.slice(-PLAN_TAIL).some(l => GO_ON.test(l))) {
    // No options and no plan: a reply that closes on a question still waits for the person.
    const last = told.filter(l => !STATUS_LINE.test(l)).at(-1)
    const said = last === undefined ? '' : plain(last).trim()
    return /[?？]$/.test(said) ? [{ kind: 'question', about: cut(said), options: [], pick: '', why: [] }] : []
  }
  return [{ kind: 'plan', about: cut(plain(told.find(l => UNDERSTOOD.test(l)) ?? told[0] ?? '')), options: [], pick: '', why: [] }]
}

// ---- what the person answered ----

// The approving words of sos's restate gate (restate_gate.py APPROVAL), so a decision is read as the gate reads it.
const APPROVES = /^(승인(해|할게|한다|이야|해요)?|진행해(줘|라|요|봐)?|진행하자|응+|맞[아어]요?|좋아요?|추천대로|하자|시작하자|만들자|가자|ㅇㅇ+|dmd|tmddls|굿|어+|그래요?|그러자|네|예|yes|yep|yeah|ok|okay|sure|good|approved?|proceed|lgtm|agreed|continue)$/i
const BESIDE = new Set(['그럼', '바로', '지금', '요', '너', '그렇게', '그대로', '해', '해줘', '줘', '봐', 'please', 'then'])
const REFUSES = /(^|\s)안(\s|$)|안\s?돼|아니|말고|하지\s?마|하지\s?말|없이|말아|멈춰|보류|취소/

export function isApproval(text: string): boolean {
  if (REFUSES.test(text)) return false
  const words = text
    .replace(/추천\s+대로/g, '추천대로')
    .replace(/(이대로|이어서|계속)\s+(진행(해(줘|라|요|봐)?|하자)?|하자|시작하자|가자|만들자)(?=$|[\s.,!?~])/g, '승인')
    .split(/[\s.,!?~…·"'“”]+/)
    .filter(w => w !== '')
  if (words.length === 1 && words[0] === '진행') return true
  return words.some(w => APPROVES.test(w)) && words.every(w => APPROVES.test(w) || BESIDE.has(w))
}

const letters = (text: string) => text.replace(/[^\p{L}\p{N}]/gu, '').toLowerCase()

// Words that turn an option around where they are added to it.
const NEGATES = /않|(^|\s)못(\s|[하해할함한했합])|지\s?못/
const turns = (text: string) => REFUSES.test(text) || NEGATES.test(text)

// The one option the words name; undefined when they name none, several or turn one down. An option may hold such a
// word itself (배포 취소), so only the words around it are read for one.
function named(options: string[], text: string): string | undefined {
  const said = letters(text)
  const hits = options.filter(o => letters(o) !== '' && said.includes(letters(o)))
  const widest = hits.filter(o => !hits.some(other => other !== o && letters(other).includes(letters(o))))
  const [hit] = widest
  if (hit !== undefined) return widest.length === 1 && !turns(text.replace(hit, ' ')) ? hit : undefined
  if (turns(text)) return undefined
  const alike = options.filter(o => sameTask(o, text))
  return alike.length === 1 ? alike[0] : undefined
}

// A button that says one thing must never answer for another, so the recommended option is the one with the very
// same name. A recommendation worded in any other way is a button of its own.
const optionOf = (options: string[], choice: string): string | undefined => (options.includes(choice) ? choice : undefined)
function othersOf(options: string[], choice: string): string[] {
  const same = optionOf(options, choice)
  return options.filter(o => o !== same)
}

// The buttons that answer: the options of one decision, the picks of several at once, or going on with a plan.
// Their words are ones `answer` and sos's restate gate read.
export type Reply = { label: string; text: string; isPick: boolean }
export function replyFor(asks: Ask[]): Reply[] {
  const [ask] = asks
  if (ask === undefined) return []
  if (asks.length > 1) return [{ label: '모두 추천대로', text: '추천대로', isPick: true }]
  if (ask.kind === 'question') return []
  if (ask.kind === 'plan') return [{ label: '이대로 진행', text: '이대로 진행', isPick: true }]
  const pick = optionOf(ask.options, ask.pick)
  const options = pick === undefined ? [ask.pick, ...ask.options] : ask.options
  return options.map(o => (o === (pick ?? ask.pick) ? { label: o, text: '추천대로', isPick: true } : { label: o, text: `「${o}」로 하자`, isPick: false }))
}

// The decision a pressed button makes: the option it shows, with no reading of its words.
export function pressed(asks: Ask[], reply: Reply, at: number): Decision[] {
  const [ask] = asks
  if (ask === undefined || asks.length > 1 || ask.kind !== 'pick') return answer(asks, reply.text, at)
  const { about, options, why } = ask
  return [{ at, about, choice: reply.label, others: othersOf(options, reply.label), why: reply.isPick ? why : [], isOwnWords: false }]
}

// Whether words that name no option are kept as the decision: the `keep_own_words` option. Off at first, because
// such words may be a new request that decides nothing. One module-wide value, as usePersonWords (board.ts).
let ownWords = false
export const useOwnWords = (isOn: boolean) => { ownWords = isOn }

export function answer(asks: Ask[], text: string, at: number): Decision[] {
  const isYes = isApproval(text)
  const decided = asks.flatMap((ask): Decision[] => {
    const { about, options } = ask
    if (ask.kind === 'question') return []
    if (ask.kind === 'plan') return isYes ? [{ at, about, choice: '계획대로 진행하기', others: [], why: [], isOwnWords: false }] : []
    const choice = isYes ? ask.pick : named(options, text)
    if (choice === undefined) return []
    const isPick = isYes || othersOf(options, ask.pick).every(o => o !== choice)
    return [{ at, about, choice, others: othersOf(options, choice), why: isPick ? ask.why : [], isOwnWords: false }]
  })
  const first = asks.find(a => a.kind === 'pick')
  if (!ownWords || decided.length > 0 || first === undefined || text.trim() === '') return decided
  return [{ at, about: first.about, choice: cut(text.trim()), others: first.options, why: [], isOwnWords: true }]
}

// ---- the log ----

const DOC = /(?:^|[\s(`「"'])((?:~\/|\.{0,2}\/)?[\p{L}\p{N}_.-]+(?:\/[\p{L}\p{N}_.~-]+)+\.(?:md|html|pdf))(?![\p{L}\p{N}])/gu
export const docsIn = (text: string): string[] => [...new Set([...text.matchAll(DOC)].map(m => m[1] ?? ''))]

const fresh = (name: string, at: number): Entry => ({ name, startedAt: at, past: [], docs: [], decisions: [] })
const find = (log: Log, name: string) => log.entries.find(e => e.name === name) ?? log.entries.find(e => sameTask(e.name, name))

// The entry changed, or a new one, moved to the front.
function put(log: Log, name: string, at: number, change: (entry: Entry) => Entry): Log {
  const held = find(log, name)
  const rest = log.entries.filter(e => e !== held)
  return { ...log, entries: [change(held ?? fresh(name, at)), ...rest].slice(0, ENTRIES_KEPT) }
}

export type Told = { task: string | undefined; now: string; reply: string; tasks: Task[] | null; at: number }

export function recordReply(log: Log, { task, now, reply, tasks, at }: Told): Log {
  if (task === undefined) return log
  const docs = docsIn(bodyLines(reply).join('\n'))
  const next = put(log, task, at, e => ({
    ...e,
    past: now === '' || e.past.at(-1)?.now === now ? e.past : [...e.past, { at, now }].slice(-PAST_KEPT),
    docs: [...e.docs.filter(d => !docs.includes(d)), ...docs].slice(-DOCS_KEPT),
  }))
  // An open task belongs to the task it first came up in, however often later replies list it again.
  const known = (text: string) => next.origins.some(o => sameTask(o.text, text))
  const added = (tasks ?? []).filter(t => !known(t.text)).map(t => ({ text: t.text, from: task }))
  return { ...next, origins: [...next.origins, ...added].slice(-ORIGINS_KEPT) }
}

export const recordAnswer = (log: Log, task: string, decisions: Decision[]): Log =>
  decisions.length === 0 ? log
  : put(log, task, decisions[0]?.at ?? 0, e => ({ ...e, decisions: [...e.decisions, ...decisions].slice(-DECISIONS_KEPT) }))

// Every decision, the latest first, with the task it belongs to.
export const allDecisions = (log: Log): { task: string; decision: Decision }[] =>
  log.entries.flatMap(e => e.decisions.map(decision => ({ task: e.name, decision }))).sort((a, b) => b.decision.at - a.decision.at)

// The log of a task by its name, or of the task an open one came from.
export function entryFor(log: Log, text: string): Entry | null {
  const own = find(log, text)
  if (own !== undefined) return own
  const from = log.origins.find(o => sameTask(o.text, text))?.from
  return from === undefined ? null : find(log, from) ?? null
}
