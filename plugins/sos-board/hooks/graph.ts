// The task map as data: one group per conversation (this one first, then what the past ones saved), a node per task,
// and the links between them, written (뒤·같은 일) or guessed (a condition, a shared document). Pure functions; the
// desktop drawing is mapsvg.ts and the other surfaces draw treeText (SPEC AC-25 to AC-30).
import type { Ref, Saved, Task } from '../types'
import { telling } from './board'
import { docsIn } from './log'

export type Tone = 'blue' | 'orange' | 'gray'
export type MapNode = { id: string; no: number | null; text: string; mark: string; tone: Tone; isDone: boolean }
// key: 'now', a session id, or `old:<n>` for the older single-list block. tag: the card's tag (mapsvg.ts).
export type MapGroup = { key: string; title: string; tag: string; nodes: MapNode[] }
// isMutual: the other end also pointed back; the one line stays, but neither hangs under the other (EC-04).
export type Edge = { from: string; to: string; kind: 'after' | 'same' | 'doc'; isGuess: boolean; hint: string; isMutual?: boolean }
export type TaskMap = { groups: MapGroup[]; edges: Edge[]; cut: number } // cut: past sessions left out

export const PAST_SHOWN = 6
export const DONE_SHOWN = 3
const NOW = 'now'

// "… · 5개 중 3개 완료" where the section records what it finished, "… · 열린 일 N개 · 끝난 일 기록 없음" where not.
export function progressOf(saved: Saved): string {
  const label = saved.label === '' ? '지난 대화' : saved.label
  const open = saved.tasks.length
  if (saved.done === undefined) return `${label} · 열린 일 ${open}개 · 끝난 일 기록 없음`
  const done = doneCount(saved)
  return `${label} · ${open + done}개 중 ${done}개 완료`
}
// The heading's N or the names written, whichever is more: a hook may shorten one or leave out the other.
const doneCount = (saved: Saved) => Math.max(saved.done?.count ?? 0, saved.done?.names.length ?? 0)

const look = (t: Task, isMine: (t: Task) => boolean): { mark: string; tone: Tone } =>
  t.state === '결정 대기' ? { mark: '?', tone: 'orange' }
  : isMine(t) ? { mark: '!', tone: 'orange' }
  : t.state === '진행 중' ? { mark: '▸', tone: 'blue' }
  : { mark: '○', tone: 'gray' }

type Built = { group: MapGroup; tasks: Task[] }

function build(key: string, title: string, tag: string, tasks: Task[], isMine: (t: Task) => boolean, saved?: Saved): Built {
  const open = tasks.map((t, i): MapNode => ({ id: `${key}:${i}`, no: i + 1, text: t.text, isDone: false, ...look(t, isMine) }))
  const names = saved?.done?.names ?? []
  const shown = names.slice(0, DONE_SHOWN)
  const rest = saved === undefined ? 0 : doneCount(saved) - shown.length
  const done = [...shown, ...(rest > 0 ? [`외 ${rest}개`] : [])]
    .map((text, n): MapNode => ({ id: `${key}:done:${n}`, no: null, text, mark: '✓', tone: 'gray', isDone: true }))
  return { group: { key, title, tag, nodes: [...open, ...done] }, tasks }
}

// The open node a mark points at, seen from group `at`; null where there is none.
function target(built: Built[], at: number, ref: Ref): MapNode | null {
  const g = ref.session === '' ? built[at] : built.find(b => b.group.key !== NOW && b.group.key.startsWith(ref.session))
  const node = g?.group.nodes[ref.number - 1]
  return node === undefined || node.isDone ? null : node
}

// A `when` that waits for something: not empty, not 지금 or 날짜 없음, not a date.
const isCondition = (when: string) =>
  when !== '' && when !== '지금' && when !== '날짜 없음' && !/^(\d{4}-)?\d{2}-\d{2}/.test(when)
const conditionWords = (when: string): { latin: string[]; hangul: string[] } => {
  const words = when.replace(/\s*(뒤|후|이후|다음)$/, '')
  const latin = telling(words).split(' ').filter(w => w !== '')
  return { latin, hangul: latin.length > 0 ? [] : words.match(/[가-힣]{2,}/g) ?? [] }
}
const fits = (name: string, { latin, hangul }: { latin: string[]; hangul: string[] }) => {
  const own = telling(name).split(' ')
  return latin.length > 0 ? latin.every(w => own.includes(w)) : hangul.length > 0 && hangul.every(w => name.includes(w))
}
// Of the tasks of the same list that fit, the nearest above, else the nearest below.
function waitedFor(tasks: Task[], i: number): number | null {
  const words = conditionWords(tasks[i]?.when ?? '')
  const above = tasks.slice(0, i).map((t, j) => ({ t, j })).reverse().find(({ t }) => fits(t.text, words))
  if (above !== undefined) return above.j
  const below = tasks.slice(i + 1).map((t, j) => ({ t, j: i + 1 + j })).find(({ t }) => fits(t.text, words))
  return below?.j ?? null
}

function linksOf(built: Built[]): Edge[] {
  const edges: Edge[] = []
  const add = (e: Edge) => {
    if (e.from === e.to || edges.some(o => o.from === e.from && o.to === e.to)) return
    const back = edges.findIndex(o => o.from === e.to && o.to === e.from)
    if (back < 0) edges.push(e)
    // Only two written 뒤 make a pair; a guess against a line already there is dropped (INV-04).
    else if (edges[back]?.kind === 'after' && e.kind === 'after' && !edges[back]?.isGuess && !e.isGuess) edges[back] = { ...(edges[back] as Edge), isMutual: true }
  }
  const each = (f: (b: Built, at: number, t: Task, i: number) => void) => built.forEach((b, at) => b.tasks.forEach((t, i) => f(b, at, t, i)))
  each((b, at, t, i) => {
    for (const ref of t.after ?? []) {
      const from = target(built, at, ref)
      if (from !== null) add({ from: from.id, to: `${b.group.key}:${i}`, kind: 'after', isGuess: false, hint: '' })
    }
  })
  each((b, at, t, i) => {
    for (const ref of t.same ?? []) {
      const to = target(built, at, ref)
      if (to !== null) add({ from: `${b.group.key}:${i}`, to: to.id, kind: 'same', isGuess: false, hint: '' })
    }
  })
  each((b, _, t, i) => {
    if ((t.after ?? []).length > 0 || !isCondition(t.when)) return
    const j = waitedFor(b.tasks, i)
    if (j !== null) add({ from: `${b.group.key}:${j}`, to: `${b.group.key}:${i}`, kind: 'after', isGuess: true, hint: t.when })
  })
  const byDoc = new Map<string, string[]>()
  each((b, _, t, i) => {
    for (const doc of docsIn(`${t.note} ${t.why ?? ''}`)) byDoc.set(doc, [...(byDoc.get(doc) ?? []), `${b.group.key}:${i}`])
  })
  for (const [doc, ids] of byDoc) {
    ids.slice(1).forEach((id, n) => add({ from: ids[n] ?? id, to: id, kind: 'doc', isGuess: true, hint: doc }))
  }
  return edges
}

// This conversation first, then the past ones as HANDOFF.md keeps them (newest first), PAST_SHOWN of them.
export function mapOf(tasks: Task[], past: Saved[], isMine: (t: Task) => boolean): TaskMap {
  const kept = past.slice(0, PAST_SHOWN)
  const built = [
    build(NOW, `이 대화 · 열린 일 ${tasks.length}개`, '이 대화', tasks, isMine),
    ...kept.map((s, n) => {
      const key = s.id === undefined || s.id === '' ? `old:${n}` : s.id
      return build(key, progressOf(s), s.id === undefined || s.id === '' ? '지난 대화' : s.id.slice(0, 8), s.tasks, isMine, s)
    }),
  ]
  return { groups: built.map(b => b.group), edges: linksOf(built), cut: past.length - kept.length }
}

// Nothing to draw: no open task here and no past conversation.
export const isBlank = (map: TaskMap) => map.groups.length === 1 && map.groups[0]?.nodes.length === 0

// The group a node belongs to, looked up rather than cut from the id: the older block's key `old:<n>` has a colon too.
const groupsOf = (map: TaskMap) => new Map(map.groups.flatMap(g => g.nodes.map(n => [n.id, g.key] as const)))
// How a line names a task: `N번` in its own group, else with the group's name.
function where(map: TaskMap, id: string, from: string): string {
  const key = groupsOf(map).get(id)
  const g = map.groups.find(x => x.key === key)
  const no = g?.nodes.find(n => n.id === id)?.no ?? 0
  if (g === undefined || g.key === from) return `${no}번`
  if (g.key === NOW) return `이 대화 ${no}번`
  return g.key.startsWith('old:') ? `지난 대화 ${no}번` : `세션 ${g.key.slice(0, 8)} ${no}번`
}

// The tree the surfaces without the drawing read, and the drawing's alt (AC-29): one string per line.
export function treeText(map: TaskMap): string[] {
  const after = map.edges.filter(e => e.kind === 'after')
  const keys = groupsOf(map)
  const groupOf = (id: string) => keys.get(id) ?? ''
  // A task hangs under the first task of its own group it waits for, unless that walks back to itself
  // or the two wait for each other.
  const parent = (id: string) => after.find(e => e.to === id && !e.isMutual && groupOf(e.from) === groupOf(id))
  const isRoot = (id: string) => {
    const seen = new Set<string>()
    let at: string | undefined = id
    while (at !== undefined && !seen.has(at)) {
      seen.add(at)
      at = parent(at)?.from
    }
    return parent(id) === undefined || at === id
  }
  const notes = (id: string): string[] => {
    const up = isRoot(id) ? undefined : parent(id)
    return [
      ...map.edges.filter(e => e.kind === 'doc' && e.from === id).map(e => `┄┄ 같은 문서(짐작): ${where(map, e.to, groupOf(id))} · ${e.hint}`),
      ...map.edges.filter(e => e.kind === 'same' && e.from === id).map(e => `── 같은 일: ${where(map, e.to, groupOf(id))}`),
      ...after.filter(e => e.to === id && e !== up).map(e => `${e.isGuess ? '┄┄ 뒤(짐작)' : '── 뒤'}: ${where(map, e.from, groupOf(id))}`),
      ...after.filter(e => e.isMutual && e.from === id).map(e => `── 뒤: ${where(map, e.to, groupOf(id))}`),
    ]
  }
  const nodeOf = (id: string) => map.groups.flatMap(g => g.nodes).find(n => n.id === id)
  const lines = (n: MapNode, prefix: string, isLast: boolean): string[] => {
    const up = n.isDone || isRoot(n.id) ? undefined : parent(n.id)
    const branch = `${isLast ? '└' : '├'}${up?.isGuess ? '┄' : '─'}`
    const head = n.isDone ? `${n.mark} ${n.text}` : `${n.mark} ${n.no}. ${n.text}${up?.isGuess ? ` (짐작: ${up.hint})` : ''}`
    const inner = `${prefix}${isLast ? '   ' : '│  '}`
    const kids = n.isDone ? [] : after.filter(e => e.from === n.id && parent(e.to) === e && !isRoot(e.to)).map(e => nodeOf(e.to)).filter((k): k is MapNode => k !== undefined)
    return [
      `${prefix}${branch} ${head}`,
      ...(n.isDone ? [] : notes(n.id).map(l => `${inner}${l}`)),
      ...kids.flatMap((k, i) => lines(k, inner, i === kids.length - 1)),
    ]
  }
  return map.groups.flatMap((g, at) => {
    const tops = g.nodes.filter(n => n.isDone || isRoot(n.id))
    return [...(at === 0 ? [] : ['']), g.title, ...tops.flatMap((n, i) => lines(n, '', i === tops.length - 1))]
  })
}
