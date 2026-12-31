// What runs in this session, as rows (docs/features/2027-01-01_board-running, AC-04 to AC-09). Pure functions;
// watch.ts reads the lists.
import type { RunningAgent, Work, WorkRow } from '../types'
import { clock } from './clearline'

export const EMPTY_WORK: Work = { agents: [], isUnread: false, past: [], jobs: [], crons: [], listedAt: null, now: 0 }
const MIN_MS = 60_000
// An agent's shell command may run ten minutes in the foreground, and its tokens stand still that long.
const STILL_MS = 10 * MIN_MS
const LIVE = ['pending', 'running', 'waiting']
const ENDED_BADLY = ['failed', 'killed']
const KINDS: Record<string, string> = { shell: '백그라운드 셸', workflow: '워크플로', monitor: '모니터' }
const OWN_JOB = '[sos-keep]'
const OWN_CRON = '[clear-keepalive]'
const CLIPPED = / ?(?:\.\.\. )?\[\+\d+ chars\]$/

type Listed = { id: string; label?: string; description?: string; type?: string; status: string; startTime: number; tokenCount: number }
export type Job = { id: string; type: string; description?: string; command?: string; name?: string }
export type Cron = { id: string; schedule: string; recurring: boolean; prompt: string }

const firstLine = (text: string | undefined): string => (text ?? '').split('\n').map(l => l.trim()).find(l => l !== '') ?? ''
export const isLive = (a: RunningAgent): boolean => LIVE.includes(a.status)

// The agents that run or wait, and those that ended badly since the last answer (`past` holds the ones already told).
// changedAt: since when the token count stands where it is.
export function withAgents(work: Work, list: readonly Listed[], now: number): Work {
  const agents = list
    .filter(a => LIVE.includes(a.status) || (ENDED_BADLY.includes(a.status) && !work.past.includes(a.id)))
    .map((a): RunningAgent => {
      const was = work.agents.find(o => o.id === a.id)
      const isSame = was !== undefined && was.tokens === a.tokenCount && was.status === a.status
      return {
        id: a.id, title: firstLine(a.label) || firstLine(a.description), type: a.type ?? '', status: a.status,
        startedAt: a.startTime, tokens: a.tokenCount, changedAt: isSame ? was.changedAt : now,
      }
    })
  const past = work.past.filter(id => list.some(a => a.id === id && !LIVE.includes(a.status)))
  return { ...work, agents, past, now, isUnread: false }
}

// The next answer ended: those that ended badly have been seen.
export const settled = (work: Work): Work => {
  const seen = work.agents.filter(a => !isLive(a)).map(a => a.id)
  return { ...work, agents: work.agents.filter(isLive), past: [...work.past, ...seen] }
}

// A shell's description is the command itself where Claude wrote none, and a command may hold a secret: a description
// that holds the command, is a part of it, or has no command to be compared with is not told.
function jobTitle(job: Job): string {
  const kind = KINDS[job.type] ?? job.type
  const told = firstLine(job.type === 'workflow' ? job.name || job.description : job.description)
  if (job.type !== 'shell' || told === '') return told || kind
  const command = (job.command ?? '').replace(CLIPPED, '').trim()
  const whole = (job.description ?? '').replace(CLIPPED, '').trim()
  const words = told.replace(CLIPPED, '').trim() // what would be shown
  return command === '' || command.includes(words) || whole.includes(command) ? kind : told
}

const two = (n: string) => n.padStart(2, '0')
export function whenOf(cron: Cron): string {
  const [min = '', hour = '', day = '', month = '', week = '', ...more] = cron.schedule.trim().split(/\s+/)
  const isNumber = (...parts: string[]) => parts.every(p => /^\d+$/.test(p))
  const isAny = (...parts: string[]) => parts.every(p => p === '*')
  if (more.length === 0 && isAny(week)) {
    if (isAny(hour, day, month) && !cron.recurring) return `한 번만 (${cron.schedule})`
    if (/^\*\/\d+$/.test(min) && isAny(hour, day, month)) return `${min.slice(2)}분마다`
    if (isNumber(min) && isAny(hour, day, month)) return `매시간 ${min}분`
    if (isNumber(min, hour) && isAny(day, month)) return `${cron.recurring ? '매일 ' : ''}${two(hour)}:${two(min)}`
    if (isNumber(min, hour, day, month)) return `${two(month)}-${two(day)} ${two(hour)}:${two(min)}`
  }
  return cron.schedule
}

// The lists an answer's end hands over. Agents have rows of their own; what sos started for itself is not told.
export function withLists(work: Work, jobs: readonly Job[], crons: readonly Cron[], now: number): Work {
  return {
    ...work, listedAt: now,
    jobs: jobs.filter(j => j.type !== 'subagent' && !(j.description ?? '').startsWith(OWN_JOB))
      .map(j => ({ id: j.id, title: jobTitle(j), kind: KINDS[j.type] ?? j.type })),
    crons: crons.filter(c => !c.prompt.startsWith(OWN_CRON)).map(c => ({ id: c.id, title: firstLine(c.prompt), kind: whenOf(c) })),
  }
}

// The ids a notice says have ended; a monitor's line in between carries no such status.
const NOTICE = /<task-notification>[\s\S]*?<\/task-notification>/g
export const endedIn = (text: string): string[] =>
  (text.match(NOTICE) ?? []).filter(n => /<status>(?:completed|failed|killed|stopped)<\/status>/.test(n))
    .map(n => n.match(/<task-id>([^<]+)<\/task-id>/)?.[1] ?? '').filter(id => id !== '')
export const without = (work: Work, ids: string[]): Work => ({ ...work, jobs: work.jobs.filter(j => !ids.includes(j.id)) })

const minutes = (ms: number): number => Math.max(0, Math.floor(ms / MIN_MS))
const span = (ms: number): string => {
  const m = minutes(ms)
  return m < 1 ? '1분 안 됨' : m < 60 ? `${m}분` : `${Math.floor(m / 60)}시간${m % 60 === 0 ? '' : ` ${m % 60}분`}`
}
const tokens = (n: number): string => {
  if (n < 10_000) return `${n.toLocaleString('en-US')} 토큰`
  const man = n / 10_000
  return `${man >= 10 ? Math.floor(man) : Number(man.toFixed(1))}만 토큰`
}

function agentRow(a: RunningAgent, now: number): WorkRow {
  const until = isLive(a) ? now : a.changedAt // one that ended took that long, and no longer
  const about = [a.type || '에이전트', span(until - a.startedAt), tokens(a.tokens)].join(' · ')
  const row = { id: a.id, title: a.title || '에이전트' }
  if (a.status === 'failed') return { ...row, mark: 'bad', about, warning: '실패' }
  if (a.status === 'killed') return { ...row, mark: 'bad', about, warning: '실패 · 강제로 끝남' }
  const still = now - a.changedAt
  const isStill = a.status === 'running' && still >= STILL_MS
  return { ...row, mark: isStill ? 'bad' : 'live', about, warning: isStill ? `${minutes(still)}분째 변화 없음` : '' }
}

// The rows of the group, the live ones apart from those known only since an answer ended.
export function workRows(work: Work): { agents: WorkRow[]; listed: WorkRow[]; since: string } {
  return {
    agents: (work.isUnread ? [] : work.agents).map(a => agentRow(a, work.now)),
    listed: [
      ...work.jobs.map((j): WorkRow => ({ id: j.id, title: j.title, mark: 'job', about: j.title === j.kind ? '' : j.kind, warning: '' })),
      ...work.crons.map((c): WorkRow => ({ id: c.id, title: c.title, mark: 'later', about: `예약 · ${c.kind}`, warning: '' })),
    ],
    since: work.listedAt === null ? '' : `답이 끝난 ${clock(work.listedAt)} 기준`,
  }
}
