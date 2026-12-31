// The work board: a pane beside the chat with the context usage, what is being done, what is done and the open tasks.
// Keeping a board per session in the store follows kaameo-lab/sidecar, the rows follow sirkitree/pinboard
// (both MIT, THIRD_PARTY_NOTICES.md). Their model calls and prompt sections are left out.
import { atom, read, update } from 'claude-code'
import type { EngineInterface, On, PromptOrigin, Timer } from 'claude-code'
import type { Board, Gauge, Groups, Saved } from '../types'
import { FIRST_GROUPS, PANE } from './first'
import type { PlanCall } from './board'
import { EMPTY_BOARD, afterClear, afterNormalEnd, afterReply, applyPlan, hasAnswered, parseContext, parseTasks } from './board'
import { answer, parseAsks, recordAnswer, recordReply } from './log'
import { changeLog, putLog } from './keep'
import { parseSaved } from './handoff'
import { measure } from './sos'
import { GROUPS_KEY, registerView } from './view'
import { agentStarts, answerEnded, takeLists, takeNotice, watchAgents } from './watch'

const TITLE = '작업 현황'
const SHAPE = 'board-2' // change it with boardAtom's
const PLAN_TOOL = 'mcp__ccd_turn__update_plan'
const SESSIONS_KEPT = 20

// The scan that checks a module reads an atom only where it is declared, so each file declares its own: keep them alike.
const boardAtom = atom({ plugin: 'sos-board', key: 'board' } as const, EMPTY_BOARD, { shape: 'board-2' })
const gaugeAtom = atom({ plugin: 'sos-board', key: 'gauge' } as const, null as Gauge | null, { shape: 'gauge-3' })
const groupsAtom = atom({ plugin: 'sos-board', key: 'groups' } as const, FIRST_GROUPS, { shape: 'groups-2' })
const runningAtom = atom({ plugin: 'sos-board', key: 'running' } as const, false)
const savedAtom = atom({ plugin: 'sos-board', key: 'saved' } as const, [] as Saved[], { shape: 'saved-1' })

// Whether the pane is on screen after the call: false where no surface can place it, so the caller falls back.
export async function showBoard($: EngineInterface): Promise<boolean> {
  await quietly($, 'saved tasks not read', () => putSaved($))
  try {
    const opened = await $.ui.open({ id: PANE, title: TITLE })
    if (!opened.isPlaced) await $.ui.close({ id: PANE })
    return opened.isPlaced
  } catch (error) {
    $.ui.log(`sos-board: pane not opened: ${String(error)}`, { to: 'debug' })
    return false
  }
}

// Whether it closed the pane: false where none was on screen.
export async function hideBoard($: EngineInterface): Promise<boolean> {
  try {
    const isUp = (await $.ui.panes()).some(p => p.id === PANE && p.isPlaced)
    if (isUp) await $.ui.close({ id: PANE })
    return isUp
  } catch (error) {
    $.ui.log(`sos-board: pane not closed: ${String(error)}`, { to: 'debug' })
    return false
  }
}

const keyOf = (id: string) => `board:${id}`

async function save($: EngineInterface, id: string) {
  await $.store.set(keyOf(id), { shape: SHAPE, board: await read($, boardAtom) })
  const held = await $.store.get('sessions')
  const others = Array.isArray(held) ? held.filter((one): one is string => typeof one === 'string' && one !== id) : []
  const order = [id, ...others]
  await $.store.set('sessions', order.slice(0, SESSIONS_KEPT))
  for (const old of order.slice(SESSIONS_KEPT)) await $.store.delete(keyOf(old))
}

// Whether the store held a board of this shape for the session.
async function restore($: EngineInterface, id: string): Promise<boolean> {
  const kept = (await $.store.get(keyOf(id))) as { shape?: unknown; board?: Board } | null | undefined
  if (kept?.shape !== SHAPE || kept.board === undefined) return false
  const { board } = kept
  await update($, boardAtom, () => board)
  return true
}

// What outlives the conversation, drawn again: which groups are open and the log.
async function putKept($: EngineInterface) {
  const groups = (await $.store.get(GROUPS_KEY)) as Partial<Groups> | null | undefined
  await update($, groupsAtom, () => ({ ...FIRST_GROUPS, ...groups }))
  await putLog($)
}

// The open tasks ended sessions saved in the project's HANDOFF.md; none where the file is missing or unreadable.
// Read as a session starts or loads and as each turn starts, so a clear of either kind finds what the ending session saved.
// Reads overlap: one that began before another was asked for is let go, so an older list never lands on a newer one.
let savedReads = 0

async function putSaved($: EngineInterface) {
  savedReads += 1
  const mine = savedReads
  const text = await $.fs.read(`${await $.session.root()}/HANDOFF.md`).then(String, () => '')
  const saved = parseSaved(text)
  // Checked inside the change, which update runs again when another write came between. An unchanged list keeps its
  // value too, so reading again draws nothing.
  await update($, savedAtom, held => (mine !== savedReads || JSON.stringify(held) === JSON.stringify(saved) ? held : saved))
}

// An app that clears by restarting the process may start the new one before the old one's SessionEnd hook has saved
// (no order is promised across processes), so until the first reply the file is read again for a while. The save
// hook's own time limit is 10 seconds.
const REREAD_MS = 2000
const REREADS = 15
let rereading: Timer | null = null

async function rereadSaved($: EngineInterface) {
  rereading?.cancel()
  rereading = null
  if (hasAnswered(await read($, boardAtom))) return
  let left = REREADS
  const timer = $.clock.every(REREAD_MS, () => {
    left -= 1
    if (left <= 0) timer.cancel() // before anything that can fail, so the count always ends it
    void quietly($, 'saved tasks not read again', async () => {
      if (hasAnswered(await read($, boardAtom))) timer.cancel()
      else await putSaved($)
    })
  })
  rereading = timer
}

// Words the person wrote, not a notice, a schedule or another session.
const PERSON: PromptOrigin['kind'][] = ['composer', 'bridge', 'sdk', 'slack-ping', 'unclassified']

// The board only reports: what goes wrong in it goes to the debug log and never stops the session's own event.
async function quietly($: EngineInterface, what: string, work: () => Promise<unknown>) {
  try {
    await work()
  } catch (error) {
    $.ui.log(`sos-board: ${what}: ${String(error)}`, { to: 'debug' })
  }
}

// Called from the module's one session.start hook (register.tsx): an event takes one hook without a matcher.
export async function startBoard($: EngineInterface): Promise<void> {
  await quietly($, 'board not restored', async () => {
    // A reload finds the board still held; a fresh process finds it empty.
    const board = await read($, boardAtom)
    if (board.context === null && board.tasks.length === 0) await restore($, await $.session.id())
    await measure($, (await $.session.usage()).context.percent)
  })
  await quietly($, 'log not restored', () => putKept($))
  await quietly($, 'saved tasks not read', () => putSaved($))
  await quietly($, 'saved tasks not read again', () => rereadSaved($))
  await quietly($, 'agents not read', () => watchAgents($))
}

// What /clear leaves on the board. The engine empties a plugin's values as it binds the new conversation, after
// session.end, so what session.end writes is lost (measured 2026-12-19, 2.1.353): it is written again once bound.
let carried: Board | null = null

async function putCarried($: EngineInterface) {
  if (carried === null) return
  const board = carried
  carried = null
  await update($, boardAtom, () => board)
}

export function registerBoard(on: On) {
  // /clear and /resume go on in this process under another id, with no session.start.
  on('session.end', async ($, e, next) => {
    await quietly($, 'board not kept', async () => {
      await save($, e.sessionId)
      if (e.reason !== 'clear' && e.reason !== 'resume') return
      const left = e.reason === 'clear' ? afterClear(await read($, boardAtom)) : EMPTY_BOARD
      carried = left
      await update($, boardAtom, () => left)
      await update($, gaugeAtom, () => null)
    })
    return next(e)
  })

  on('session.load', async ($, e, next) => {
    const loaded = await next(e)
    if ('id' in loaded && typeof loaded.id === 'string') {
      const { id } = loaded
      await quietly($, 'board not restored', async () => {
        if (await restore($, id)) carried = null
        else await putCarried($)
        await measure($, (await $.session.usage()).context.percent)
      })
      await quietly($, 'log not restored', () => putKept($))
      await quietly($, 'saved tasks not read', () => putSaved($))
      await quietly($, 'saved tasks not read again', () => rereadSaved($))
      await quietly($, 'agents not read', () => watchAgents($))
    }
    return loaded
  })

  // A surface that clears without raising session.load gets the board back as its next turn begins.
  on('turn.start', async ($, e, next) => {
    if (e.agentId === undefined) {
      await quietly($, 'board not carried', async () => {
        if (carried === null) return
        await putCarried($)
        await putKept($)
      })
      await quietly($, 'turn not shown', () => update($, runningAtom, () => true))
      await quietly($, 'saved tasks not read', () => putSaved($))
    }
    return next(e)
  })

  // What the last reply asked is answered by the person's next words.
  on('prompt.submit', async ($, e, next) => {
    if (e.origin.kind === 'task-notification') await quietly($, 'notice not read', () => takeNotice($, e.text))
    const { asks, context } = await read($, boardAtom)
    const entered = await next(e)
    const isAnswer = e.command === undefined && e.isMeta !== true && PERSON.includes(e.origin.kind) && !('drop' in entered)
    if (asks.length === 0 || !isAnswer) return entered
    await quietly($, 'decision not kept', async () => {
      await update($, boardAtom, b => ({ ...b, asks: [] }))
      await save($, await $.session.id())
      const decisions = answer(asks, e.text, await $.clock.now())
      if (context !== null && decisions.length > 0) await changeLog($, log => recordAnswer(log, context.task, decisions))
    })
    return entered
  }).catch(($, e, next) => next(e)) // reading the board must never hold a prompt back

  on('session.measure', async ($, e, next) => {
    await quietly($, 'usage not shown', () => measure($, e.context.percent))
    return next(e)
  })

  on('tool.call', { tool: PLAN_TOOL }, async ($, e, next) => {
    const ran = await next(e)
    if (e.agentId !== undefined || ran.deny !== undefined || ran.isError) return ran
    await quietly($, 'steps not shown', () => update($, boardAtom, b => applyPlan(b, e as PlanCall)))
    return ran
  })

  on('turn.complete', async ($, e, next) => {
    if (e.agentId === undefined) {
      await quietly($, 'reply not read', async () => {
        await update($, boardAtom, b => {
          const told = { ...afterReply(b, e.answer), asks: parseAsks(e.answer) }
          return e.reason === 'answer' ? afterNormalEnd(told) : told
        })
        await save($, await $.session.id())
      })
      await quietly($, 'turn end not shown', () => update($, runningAtom, () => false))
      await quietly($, 'log not kept', async () => {
        const { context } = await read($, boardAtom)
        const at = await $.clock.now()
        const now = parseContext(e.answer)?.now ?? ''
        await changeLog($, log => recordReply(log, { task: context?.task, now, reply: e.answer, tasks: parseTasks(e.answer), at }))
      })
      await quietly($, 'agents not read', () => answerEnded($))
    }
    return next(e)
  })

  // What runs beside the conversation (watch.ts).
  on('classic.Stop', async ($, e, next) => {
    await quietly($, 'background work not read', () => takeLists($, e.background_tasks, e.session_crons))
    return next(e)
  }).catch(($, e, next) => next(e))

  on('agent.spawn', async ($, e, next) => {
    const spawned = await next(e)
    await quietly($, 'agents not read', () => agentStarts($))
    return spawned
  }).catch(($, e, next) => next(e)) // reading the list must never stop an agent

  registerView(on)
}
