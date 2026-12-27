// The open tasks an ended session saved in the project's HANDOFF.md (a session-end hook writes the block between
// the open-tasks markers, one list per session). Pure functions: the pane reads the file (panel.tsx) and draws them
// apart from this session's own list, so they stay in sight after a clear of either kind (measured 2026-12-22).
import type { Done, Saved, Task } from '../types'
import { parseTasks, plain, sameTask } from './board'

const START = '<!-- open-tasks:start -->'
const END = '<!-- open-tasks:end -->'
const SESSION = /^<!--\s*open-tasks:session\s+id=([^\s>]+)(?:\s+saved=(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}))?[^>]*?(?:\s+device=([A-Za-z0-9_-]{1,32}))?\s*-->$/
// The save hook's device marks, as the panel names them; another word shows as written.
const DEVICES: Record<string, string> = { mac: '맥', linux: '리눅스', windows: '윈도우' }
const HEADING = /^#{1,6}\s/
// 「끝난 일 (이 세션) N」, N optional, and the `- ` names indented under it (plugins/sos-board/HANDOFF-FORMAT.md).
const DONE_HEAD = /^\s*끝난 일\s*\(이 세션\)(?:\s+(\d+))?\s*$/
const DONE_NAME = /^\s+-\s+(.+)$/

type Part = { label: string; id?: string; lines: string[] }

// The section's lines without its done block, and what the block says; done is undefined without a block. A section
// has one done block (HANDOFF-FORMAT.md): only the first is taken off.
function splitDone(lines: string[]): { rest: string[]; done?: Done } {
  const at = lines.findIndex(l => DONE_HEAD.test(l))
  if (at < 0) return { rest: lines }
  const names = lines.slice(at + 1).findIndex(l => !DONE_NAME.test(l))
  const end = names < 0 ? lines.length : at + 1 + names
  const listed = lines.slice(at + 1, end).map(l => plain(l.match(DONE_NAME)?.[1] ?? ''))
  const said = Number(lines[at]?.match(DONE_HEAD)?.[1] ?? 0)
  return { rest: [...lines.slice(0, at), ...lines.slice(end)], done: { count: Math.max(said, listed.length), names: listed } }
}

const labelOf = (m: RegExpMatchArray) => {
  const [, id = '', , month, date, hour, minute, device] = m
  const at = month === undefined ? '' : ` · ${month}-${date} ${hour}:${minute} 저장`
  const on = device === undefined ? '' : ` · ${DEVICES[device] ?? device}`
  return `세션 ${id.slice(0, 8)}${on}${at}`
}

// One list per session, newest first as the file keeps them; [] without both markers. A section with neither an open
// task nor a done block is left out.
export function parseSaved(text: string): Saved[] {
  const lines = text.split('\n').map(l => l.trimEnd())
  const from = lines.findIndex(l => l.trim() === START)
  const to = lines.findIndex((l, i) => i > from && l.trim() === END)
  if (from < 0 || to < 0) return []
  const parts = lines.slice(from + 1, to).reduce<Part[]>((out, line) => {
    const marker = line.trim().match(SESSION)
    if (marker) return [...out, { label: labelOf(marker), id: marker[1] ?? '', lines: [] }]
    if (HEADING.test(line)) return out
    const last = out[out.length - 1] ?? { label: '', lines: [] }
    return [...out.slice(0, -1), { ...last, lines: [...last.lines, line] }]
  }, [{ label: '', lines: [] }])
  return parts.flatMap((p): Saved[] => {
    // The done block is a session section's (AC-11); the older single-list block reads every line as before.
    const { rest, done } = p.id === undefined ? { rest: p.lines } : splitDone(p.lines)
    const tasks = parseTasks(rest.join('\n')) ?? []
    if (tasks.length === 0 && done === undefined) return []
    return [{ label: p.label, ...(p.id === undefined ? {} : { id: p.id }), tasks, ...(done === undefined ? {} : { done }) }]
  })
}

// Sessions that are not this one: a section saved under this session's id is this conversation's own. The older
// single-list block has no id and counts as a past one.
export const pastOf = (saved: Saved[], sessionId: string): Saved[] => saved.filter(s => s.id !== sessionId)

// The conversation that ended last: the hook writes a new section above the others.
export const lastOf = (past: Saved[], tasks: Task[]): Saved | null => notShown(past.slice(0, 1), tasks)[0] ?? null

// What is left to show: a task this session already lists, or a newer saved list already shows, is left out.
export function notShown(saved: Saved[], tasks: Task[]): Saved[] {
  const shown = (seen: Task[], t: Task) => seen.some(s => sameTask(s.text, t.text))
  return saved
    .reduce<{ out: Saved[]; seen: Task[] }>(({ out, seen }, list) => {
      const fresh = list.tasks.filter((t, i) => !shown(seen, t) && !shown(list.tasks.slice(0, i), t))
      return { out: [...out, { ...list, tasks: fresh }], seen: [...seen, ...fresh] }
    }, { out: [], seen: tasks })
    .out.filter(list => list.tasks.length > 0)
}
