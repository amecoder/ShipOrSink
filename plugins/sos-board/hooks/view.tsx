// How the work board looks: a list that answers "what now, what is mine, how far is the rest", and a screen per task
// with what was decided. This file reads the values and picks the screen; the screens are list.tsx, detail.tsx and
// settings.tsx, built from the pieces in kit.tsx.
import { atom, read, update } from 'claude-code'
import type { EngineInterface, On } from 'claude-code'
import type { Board, Clear, Gauge, Group, Options, Saved, Screen } from '../types'
import { EMPTY_BOARD, hasAnswered } from './board'
import { clearFrom, clearLine } from './clearline'
import { detail } from './detail'
import { FIRST_GROUPS, LIST, PANE } from './first'
import { changeLog } from './keep'
import { lastOf, notShown, pastOf } from './handoff'
import type { Kit } from './kit'
import { submitted } from './kit'
import { list } from './list'
import { taskMap } from './map'
import { EMPTY_LOG, pressed, recordAnswer } from './log'
import type { Reply } from './log'
import { EMPTY_WORK } from './running'
import { everyDecision, settings } from './settings'
import { isLimit } from './slider'
import { readSos, setLimit } from './sos'

// The same values panel.tsx writes (see the note there).
const boardAtom = atom({ plugin: 'sos-board', key: 'board' } as const, EMPTY_BOARD, { shape: 'board-2' })
const gaugeAtom = atom({ plugin: 'sos-board', key: 'gauge' } as const, null as Gauge | null, { shape: 'gauge-3' })
const logAtom = atom({ plugin: 'sos-board', key: 'log' } as const, EMPTY_LOG, { shape: 'log-1' })
const groupsAtom = atom({ plugin: 'sos-board', key: 'groups' } as const, FIRST_GROUPS, { shape: 'groups-2' })
const runningAtom = atom({ plugin: 'sos-board', key: 'running' } as const, false)
const screenAtom = atom({ plugin: 'sos-board', key: 'screen' } as const, LIST, { shape: 'screen-2' })
const optionsAtom = atom({ plugin: 'sos-board', key: 'options' } as const, null as Options | null, { shape: 'options-3' })
const savedAtom = atom({ plugin: 'sos-board', key: 'saved' } as const, [] as Saved[], { shape: 'saved-1' })

const workAtom = atom({ plugin: 'sos-board', key: 'work' } as const, EMPTY_WORK, { shape: 'work-1' })
const clearAtom = atom({ plugin: 'sos-continue', key: 'last' } as const, null as Clear | null)

export const GROUPS_KEY = 'groups'

async function fold($: EngineInterface, group: Group) {
  const groups = await read($, groupsAtom)
  const next = { ...groups, [group]: !groups[group] }
  await update($, groupsAtom, () => next)
  await $.store.set(GROUPS_KEY, next)
}

async function show($: EngineInterface, at: Screen['at'], task = '', from?: 'saved') {
  if (at === 'settings') await readSos($)
  await update($, screenAtom, (): Screen => ({ at, task, opened: [], ...(from === undefined ? {} : { from }) }))
}

async function flip($: EngineInterface, id: string) {
  await update($, screenAtom, s => ({ ...s, opened: s.opened.includes(id) ? s.opened.filter(o => o !== id) : [...s.opened, id] }))
}

// Sends a button's words as the person's answer and keeps the decision here: the module's own prompt.submit hook
// takes no words a plugin sent.
async function sendAnswer($: EngineInterface, reply: Reply) {
  const { text } = reply
  const { asks, context } = await read($, boardAtom)
  if (asks.length === 0) return // a second press
  await update($, boardAtom, b => ({ ...b, asks: [] }))
  const refused = await submitted($, text)
  if (refused !== null) {
    await update($, boardAtom, (b): Board => (b.asks.length === 0 ? { ...b, asks } : b))
    $.ui.toast(`답을 보내지 못했어: ${refused}`)
    return
  }
  const decisions = pressed(asks, reply, await $.clock.now())
  if (context !== null && decisions.length > 0) await changeLog($, log => recordAnswer(log, context.task, decisions))
}

// A task button's words go once: a press while a turn runs, or right after another press, sends nothing. The engine's
// turn.start and turn.complete keep the value from there; a refusal gives it back and says why.
async function sendWords($: EngineInterface, text: string) {
  // Read and set in one update, so two presses at once cannot both find it off.
  let wasRunning = false
  await update($, runningAtom, isOn => {
    wasRunning = isOn
    return true
  })
  if (wasRunning) return
  const refused = await submitted($, text)
  if (refused === null) return
  await update($, runningAtom, () => false)
  $.ui.toast(`보내지 못했어: ${refused}`)
}

export function registerView(on: On) {
  // Let go of the knob: what a surface module posts is checked before it is saved.
  on('ui.message', { component: 'Pane', requestId: PANE }, async ($, e, next) => {
    const limit = (e.data as { limit?: unknown } | null)?.limit
    if (e.element === 'limit' && isLimit(limit)) await setLimit($, limit)
    return next(e)
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const board = await read($, boardAtom)
    const isRunning = await read($, runningAtom)
    const screen = await read($, screenAtom)
    const options = await read($, optionsAtom)
    // What other sessions saved (hooks/handoff.ts), and of that what this session does not list yet.
    const past = pastOf(await read($, savedAtom), await $.session.id())
    const saved = notShown(past, board.tasks)
    const gauge = await read($, gaugeAtom)
    const clear = clearFrom(await read($, clearAtom).catch(() => null)) // another mod's: the pane stands without it
    const kit: Kit = {
      e, board, screen, options, isRunning, past, saved,
      gauge,
      clear: gauge === null ? null : clearLine(options, clear, gauge.percent, gauge.limit),
      work: await read($, workAtom),
      log: await read($, logAtom),
      groups: await read($, groupsAtom),
      isAsked: board.asks.length > 0 && !isRunning,
      isTerminal: e.surface === 'terminal',
      savedTasks: saved.flatMap(s => s.tasks),
      last: hasAnswered(board) ? null : lastOf(past, board.tasks),
      show: (at, task, from) => show($, at, task, from),
      flip: id => flip($, id),
      fold: g => fold($, g),
      answer: r => sendAnswer($, r),
      send: text => sendWords($, text),
    }
    if (screen.at === 'task') return detail($, kit, screen.task)
    if (screen.at === 'decisions') return everyDecision($, kit)
    if (screen.at === 'map') return taskMap($, kit)
    return screen.at === 'settings' && options !== null ? settings($, kit, options) : list($, kit)
  })
}
