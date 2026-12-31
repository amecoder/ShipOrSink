// Reads what runs in this session (running.ts turns it into rows). The agents are read every five seconds, and only
// while one runs; shells, workflows, monitors and schedules come with each answer's end. Reading calls no model.
import { atom, update } from 'claude-code'
import type { EngineInterface, Timer } from 'claude-code'
import type { Cron, Job } from './running'
import { EMPTY_WORK, endedIn, isLive, settled, withAgents, withLists, without } from './running'

// The same value view.tsx reads (see the note in panel.tsx).
const workAtom = atom({ plugin: 'sos-board', key: 'work' } as const, EMPTY_WORK, { shape: 'work-1' })

const EVERY_MS = 5000
const RESTS = 2 // empty reads before it stops: an agent just spawned may not be listed yet
let timer: Timer | null = null
let empty = 0

function rest() {
  timer?.cancel()
  timer = null
}

// Whether an agent runs. While the list cannot be read no agents are drawn, but what is known of them is kept.
async function readAgents($: EngineInterface): Promise<boolean> {
  const list = await $.agent.list().catch(() => null)
  const now = await $.clock.now()
  const work = await update($, workAtom, w => {
    const next = list === null ? { ...w, isUnread: true } : withAgents(w, list, now)
    return next.agents.length === 0 && w.agents.length === 0 && next.past.length === w.past.length ? w : next // nothing to draw again
  })
  return !work.isUnread && work.agents.some(isLive)
}

export async function watchAgents($: EngineInterface): Promise<void> {
  empty = 0
  const isBusy = await readAgents($)
  if (timer !== null || !isBusy) return
  begin($)
}

// An agent is starting, listed or not.
export async function agentStarts($: EngineInterface): Promise<void> {
  empty = 0
  if (timer === null) begin($)
  await readAgents($)
}

function begin($: EngineInterface) {
  timer = $.clock.every(EVERY_MS, () => {
    void readAgents($).then(isBusy => {
      empty = isBusy ? 0 : empty + 1
      if (empty >= RESTS) rest()
    }, () => rest())
  })
}

export async function answerEnded($: EngineInterface): Promise<void> {
  await update($, workAtom, settled)
  await watchAgents($)
}

export async function takeLists($: EngineInterface, jobs: readonly Job[] | undefined, crons: readonly Cron[] | undefined): Promise<void> {
  if (jobs === undefined && crons === undefined) return
  const now = await $.clock.now()
  await update($, workAtom, w => withLists(w, jobs ?? [], crons ?? [], now))
}

export async function takeNotice($: EngineInterface, text: string): Promise<void> {
  const ids = endedIn(text)
  if (ids.length > 0) await update($, workAtom, w => without(w, ids))
}
