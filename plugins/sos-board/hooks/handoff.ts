// The open tasks an ended session saved in the project's HANDOFF.md (a session-end hook writes the block between
// the open-tasks markers, one list per session). Pure functions: the pane reads the file (panel.tsx) and draws them
// apart from this session's own list, so they stay in sight after a clear of either kind (measured 2026-12-22).
import type { Saved, Task } from '../types'
import { parseTasks, sameTask } from './board'

const START = '<!-- open-tasks:start -->'
const END = '<!-- open-tasks:end -->'
const SESSION = /^<!--\s*open-tasks:session\s+id=([^\s>]+)(?:\s+saved=(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}))?[^>]*-->$/
const HEADING = /^#{1,6}\s/

type Part = { label: string; lines: string[] }

const labelOf = (m: RegExpMatchArray) => {
  const [, id = '', , month, date, hour, minute] = m
  const at = month === undefined ? '' : ` · ${month}-${date} ${hour}:${minute} 저장`
  return `세션 ${id.slice(0, 8)}${at}`
}

// One list per session, newest first as the file keeps them; [] without both markers or a numbered item.
export function parseSaved(text: string): Saved[] {
  const lines = text.split('\n').map(l => l.trimEnd())
  const from = lines.findIndex(l => l.trim() === START)
  const to = lines.findIndex((l, i) => i > from && l.trim() === END)
  if (from < 0 || to < 0) return []
  const parts = lines.slice(from + 1, to).reduce<Part[]>((out, line) => {
    const marker = line.trim().match(SESSION)
    if (marker) return [...out, { label: labelOf(marker), lines: [] }]
    if (HEADING.test(line)) return out
    const last = out[out.length - 1] ?? { label: '', lines: [] }
    return [...out.slice(0, -1), { ...last, lines: [...last.lines, line] }]
  }, [{ label: '', lines: [] }])
  return parts
    .map(p => ({ label: p.label, tasks: parseTasks(p.lines.join('\n')) ?? [] }))
    .filter(p => p.tasks.length > 0)
}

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
