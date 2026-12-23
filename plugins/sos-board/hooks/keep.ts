// The repository's log in the store, and the one way both the pane's hooks (panel.tsx) and its buttons (view.tsx)
// write it.
import { atom, update } from 'claude-code'
import type { EngineInterface } from 'claude-code'
import type { Log } from '../types'
import { EMPTY_LOG } from './log'

const LOG_SHAPE = 'log-1' // change it with logAtom's
// The same value panel.tsx and view.tsx declare (see the note in panel.tsx).
const logAtom = atom({ plugin: 'sos-board', key: 'log' } as const, EMPTY_LOG, { shape: 'log-1' })

// A worktree shares its repository's log; a folder outside any keeps its own.
async function logKey($: EngineInterface) {
  return `log:${(await $.session.repo())?.root ?? (await $.session.root())}`
}

function logIn(value: unknown): Log {
  const kept = value as { shape?: unknown; log?: Log } | null | undefined
  return kept?.shape === LOG_SHAPE && kept.log !== undefined ? kept.log : EMPTY_LOG
}

const TRIES = 8

// Other windows on the repository write the same log, so a write lands only on the version it was made from and is
// made again from what the other window wrote. The callers log a throw and go on (panel.tsx quietly).
export async function changeLog($: EngineInterface, change: (log: Log) => Log): Promise<void> {
  const key = await logKey($)
  for (let i = 0; i < TRIES; i++) {
    const held = await $.store.get(key, { isVersioned: true })
    // An engine without versions answers the bare value: writing from it would lose the log.
    if (typeof held?.version !== 'number') throw new Error('this Claude Code has no versioned store: update it')
    const log = change(logIn(held.value))
    if (!(await $.store.set(key, { shape: LOG_SHAPE, log }, { ifVersion: held.version })).isSet) continue
    await update($, logAtom, () => log)
    return
  }
  throw new Error(`log not saved: another window wrote it ${TRIES} times`)
}

export async function putLog($: EngineInterface): Promise<void> {
  const log = logIn(await $.store.get(await logKey($)))
  await update($, logAtom, () => log)
}
