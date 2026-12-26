// The task map as one SVG for the desktop: a card per open task in layers set by 뒤, the links drawn under the cards,
// unlinked tasks apart at the bottom (SPEC AC-28, DESIGN.md 「mapsvg.ts」, D-25). Pure; map.tsx draws it.
import type { MapNode, TaskMap, Tone } from './graph'

export const LABEL_CHARS = 12
export const MAX_SVG = 131072
export type Place = { id: string; x: number; y: number }

const WIDTH = 360
const CARD_W = 156
const CARD_H = 44
const ROW_GAP = 30
const LONE_GAP = 10
const SUMMARY_H = 18
const SUMMARY_GAP = 12
const LONE_TITLE_H = 14
const LEFT = 16
const RIGHT = 188
const MIDDLE = 102
const INK = '#6e7781'
const LINE = '#8b949e'
const TONE: Record<Tone, string> = { blue: '#3b82f6', orange: '#e8710a', gray: '#8b949e' }

const openOf = (map: TaskMap) => map.groups.flatMap(g => g.nodes).filter(n => !n.isDone)

// Layers from 뒤 alone: a task with nothing before it is layer 0, the rest one below the deepest task before them.
// A ring is cut where the walk meets a task it is still inside, so it ends.
function layers(map: TaskMap, ids: string[]): Map<string, number> {
  const after = map.edges.filter(e => e.kind === 'after')
  const cut = new Set<string>()
  const state = new Map<string, 'in' | 'out'>()
  const walk = (id: string) => {
    state.set(id, 'in')
    for (const e of after.filter(x => x.to === id)) {
      if (state.get(e.from) === 'in') cut.add(`${e.from}>${e.to}`)
      else if (state.get(e.from) === undefined) walk(e.from)
    }
    state.set(id, 'out')
  }
  for (const id of ids) if (state.get(id) === undefined) walk(id)
  const memo = new Map<string, number>()
  const depth = (id: string): number => {
    const known = memo.get(id)
    if (known !== undefined) return known
    const before = after.filter(e => e.to === id && !cut.has(`${e.from}>${e.to}`))
    const d = before.length === 0 ? 0 : Math.max(...before.map(e => depth(e.from))) + 1
    memo.set(id, d)
    return d
  }
  const out = new Map<string, number>()
  const hasAfter = (id: string) => after.some(e => e.from === id || e.to === id)
  for (const id of ids) if (hasAfter(id)) out.set(id, depth(id))
  // A task linked by 같은 일 or a shared document alone sits on the shallowest layer of its partners that have one.
  for (const id of ids) {
    if (out.has(id)) continue
    const partners = map.edges.filter(e => e.from === id || e.to === id).map(e => (e.from === id ? e.to : e.from))
    const known = partners.map(p => out.get(p)).filter((l): l is number => l !== undefined)
    out.set(id, known.length === 0 ? 0 : Math.min(...known))
  }
  return out
}

// Where each card goes; lone holds the tasks with no link at all.
export function layout(map: TaskMap): { places: Place[]; lone: Place[]; height: number } {
  const nodes = openOf(map)
  const order = nodes.map(n => n.id)
  const linked = new Set(map.edges.flatMap(e => [e.from, e.to]))
  const graphIds = order.filter(id => linked.has(id))
  const loneIds = order.filter(id => !linked.has(id))
  const layer = layers(map, graphIds)
  const column = new Map<string, number>()
  const places: Place[] = []
  let y = map.groups.length * SUMMARY_H + SUMMARY_GAP
  const deepest = Math.max(-1, ...graphIds.map(id => layer.get(id) ?? 0))
  for (let l = 0; l <= deepest; l++) {
    const here = graphIds.filter(id => layer.get(id) === l)
    // Under the average column of its partners above; without one, after them, in map order.
    const key = (id: string) => {
      const above = map.edges
        .filter(e => e.from === id || e.to === id)
        .map(e => (e.from === id ? e.to : e.from))
        .filter(p => (layer.get(p) ?? Infinity) < l)
        .map(p => column.get(p))
        .filter((c): c is number => c !== undefined)
      return above.length === 0 ? Infinity : above.reduce((a, b) => a + b, 0) / above.length
    }
    const sorted = [...here].sort((a, b) => key(a) - key(b) || order.indexOf(a) - order.indexOf(b))
    for (let r = 0; r < sorted.length; r += 2) {
      const pair = sorted.slice(r, r + 2)
      pair.forEach((id, c) => {
        places.push({ id, x: pair.length === 1 ? MIDDLE : c === 0 ? LEFT : RIGHT, y })
        column.set(id, pair.length === 1 ? 0.5 : c)
      })
      y += CARD_H + ROW_GAP
    }
  }
  const lone: Place[] = []
  if (loneIds.length > 0) {
    y += LONE_TITLE_H
    for (let r = 0; r < loneIds.length; r += 2) {
      const pair = loneIds.slice(r, r + 2)
      pair.forEach((id, c) => lone.push({ id, x: pair.length === 1 ? MIDDLE : c === 0 ? LEFT : RIGHT, y }))
      y += CARD_H + LONE_GAP
    }
  }
  return { places, lone, height: y }
}

const escaped = (text: string) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
export const shortened = (text: string) => {
  const chars = Array.from(text)
  return chars.length > LABEL_CHARS ? `${chars.slice(0, LABEL_CHARS).join('')}…` : text
}

function card(n: MapNode, tag: string, p: Place): string {
  const color = TONE[n.tone]
  const cx = p.x + 16
  const cy = p.y + CARD_H / 2
  const dot = n.mark === '○'
    ? `<circle cx="${cx}" cy="${cy}" r="7" fill="none" stroke="${LINE}" stroke-width="1.5"/>`
    : `<circle cx="${cx}" cy="${cy}" r="8" fill="${color}"/><text x="${cx}" y="${cy + 4}" font-size="10" font-weight="bold" fill="#ffffff" text-anchor="middle">${escaped(n.mark)}</text>`
  return [
    `<rect x="${p.x}" y="${p.y}" width="${CARD_W}" height="${CARD_H}" rx="8" fill="${color}" fill-opacity="0.12" stroke="${color}" stroke-width="1.5"/>`,
    dot,
    `<text x="${p.x + 30}" y="${p.y + 17}" font-size="10" fill="${INK}">${escaped(`${tag} · ${n.no ?? ''}`)}</text>`,
    `<text x="${p.x + 30}" y="${p.y + 33}" font-size="12" fill="${INK}">${escaped(shortened(n.text))}</text>`,
  ].join('')
}

// A link between rows runs from the upper card's bottom middle to the lower card's top middle; in one row it joins
// the facing sides. Guessed links are dashed and 뒤 has its arrowhead at the task done after.
function path(from: Place, to: Place, kind: string, isGuess: boolean): string {
  const half = CARD_W / 2
  let d: string
  if (from.y === to.y) {
    const [a, b] = from.x < to.x ? [from.x + CARD_W, to.x] : [from.x, to.x + CARD_W]
    d = `M ${a} ${from.y + CARD_H / 2} L ${b} ${to.y + CARD_H / 2}`
  } else {
    const isDown = from.y < to.y
    const y1 = isDown ? from.y + CARD_H : from.y
    const y2 = isDown ? to.y : to.y + CARD_H
    const mid = (y1 + y2) / 2
    d = `M ${from.x + half} ${y1} C ${from.x + half} ${mid} ${to.x + half} ${mid} ${to.x + half} ${y2}`
  }
  const dash = isGuess ? ' stroke-dasharray="4 3"' : ''
  const arrow = kind === 'after' ? ' marker-end="url(#arrow)"' : ''
  return `<path d="${d}" fill="none" stroke="${LINE}" stroke-width="1.5"${dash}${arrow}/>`
}

// The whole drawing, or '' when it would pass the engine's size limit (map.tsx then draws the tree).
export function mapSvg(map: TaskMap): string {
  const { places, lone, height } = layout(map)
  const at = new Map([...places, ...lone].map(p => [p.id, p]))
  const tagOf = new Map(map.groups.flatMap(g => g.nodes.map(n => [n.id, g.tag] as const)))
  const nodes = openOf(map)
  const summary = map.groups.map((g, i) => `<text x="8" y="${i * SUMMARY_H + 13}" font-size="11" font-weight="bold" fill="${INK}">${escaped(g.title)}</text>`)
  const lines = map.edges.flatMap(e => {
    const a = at.get(e.from)
    const b = at.get(e.to)
    return a === undefined || b === undefined ? [] : [path(a, b, e.kind, e.isGuess)]
  })
  const loneTitle = lone.length === 0 ? [] : [`<text x="8" y="${(lone[0]?.y ?? 0) - 4}" font-size="11" font-weight="bold" fill="${INK}">연결 없는 일</text>`]
  const cards = nodes.flatMap(n => {
    const p = at.get(n.id)
    return p === undefined ? [] : [card(n, tagOf.get(n.id) ?? '', p)]
  })
  const svg = [
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${WIDTH} ${height}" width="${WIDTH}" height="${height}">`,
    `<defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><polygon points="0,0 8,4 0,8" fill="${LINE}"/></marker></defs>`,
    ...summary, ...lines, ...loneTitle, ...cards,
    '</svg>',
  ].join('')
  return svg.length > MAX_SVG ? '' : svg
}
