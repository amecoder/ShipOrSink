import type { EngineInterface } from 'claude-code'

// keep_on_clear (docs/features/2026-12-28_clear-keep in the ShipOrSink repo): the desktop app does not stop a session
// on a typed /clear while a background task runs in it, and the next conversation then goes on by itself. With the sos
// option on, a turn that leaves work to go on with leaves one sleeping task behind; it ends `keep_hours` after the last
// turn, or as soon as an answer lists no such work.

// Our task is known by this whole text: another task whose name only begins alike is not ours to stop or to hide.
export const DESCRIPTION = '[sos-keep] /clear 뒤에도 이어 가도록 세션을 켜 둔다'
const PLUGIN_ID = 'sos@shiporsink'
const ON = new Set(['true', '1', 'yes', 'on'])
const HOUR_MS = 3_600_000
const DEFAULT_HOURS = 8
const MAX_HOURS = 24
const NOTICE = /<task-notification>[\s\S]*?<\/task-notification>/g

type Held = { task: string; ends: number } // ends: when its sleep runs out by itself
export type Said = 'next' | 'nothing' | 'no-list' // what the answer's open tasks say

let held: Held | null = null
let left: string[] = [] // tasks of ours the engine lists and this module did not start: a reload forgot them
let timer: { cancel: () => void } | null = null
let isOver = false // the last hold was ended: a task of it still there is to be stopped, not taken up again
let deadline = 0 // the timer that counts: one that fired while a turn was moving it is void
let line: Promise<void> = Promise.resolve() // one change at a time, so two turns never start two tasks

export const isOn = (value: unknown): boolean =>
  value === true || (typeof value === 'string' && ON.has(value.trim().toLowerCase()))

// The sos options as the settings hold them (the mod cannot see sos's environment); none when unreadable.
export async function sosOptions($: EngineInterface): Promise<Record<string, unknown>> {
  try {
    const all = (await $.settings.read()) as { pluginConfigs?: Record<string, { options?: Record<string, unknown> }> }
    return all?.pluginConfigs?.[PLUGIN_ID]?.options ?? {}
  } catch {
    return {}
  }
}

const holdMs = (value: unknown): number => {
  const hours = Number(value ?? DEFAULT_HOURS)
  return (Number.isInteger(hours) && hours >= 1 && hours <= MAX_HOURS ? hours : DEFAULT_HOURS) * HOUR_MS
}

function debug($: EngineInterface, what: string, error: unknown): void {
  $.ui.log(`sos-continue: ${what}: ${String(error)}`, { to: 'debug' })
}

async function stop($: EngineInterface, task: string): Promise<void> {
  try {
    const r = await $.tool.call({ tool: 'TaskStop', task_id: task })
    if (r.deny !== undefined) debug($, 'keep task not stopped', r.deny)
  } catch (error) {
    debug($, 'keep task not stopped', error) // it has ended already
  }
}

async function release($: EngineInterface): Promise<void> {
  timer?.cancel()
  timer = null
  deadline += 1
  isOver = true
  const tasks = [...(held ? [held.task] : []), ...left]
  held = null
  left = []
  for (const task of tasks) await stop($, task)
}

// Outside the sandbox: on Linux a sandboxed command leaves empty placeholder files in the project while it runs.
async function start($: EngineInterface, seconds: number): Promise<string | null> {
  const r = await $.tool.call({
    tool: 'Bash', command: `sleep ${seconds}`, description: DESCRIPTION, run_in_background: true, dangerouslyDisableSandbox: true,
  })
  const task = r.deny === undefined && r.isError !== true ? (r.result as { backgroundTaskId?: string }).backgroundTaskId : undefined
  if (!task) debug($, 'keep task not started', r.deny ?? r.text)
  return task ?? null
}

async function hold($: EngineInterface, ms: number): Promise<void> {
  const now = await $.clock.now()
  if (held === null || held.ends < now + ms) {
    // twice the hold, so most turns only move the timer; also the end of a task whose timer a reload dropped
    const task = await start($, (2 * ms) / 1000)
    if (task === null) return
    if (held) left = [held.task, ...left]
    held = { task, ends: now + 2 * ms }
    isOver = false
  }
  timer?.cancel()
  const mine = ++deadline
  timer = $.clock.after(ms, () => queue($, async () => { if (mine === deadline) await release($) }))
  const old = left
  left = []
  for (const task of old) await stop($, task) // one that could not be stopped is in the list of the next Stop again
}

function queue($: EngineInterface, change: () => Promise<void>): Promise<void> {
  line = line.then(change).catch(error => debug($, 'keep', error))
  return line
}

async function settle($: EngineInterface, said: Said): Promise<void> {
  const options = await sosOptions($)
  if (!isOn(options.keep_on_clear) || said === 'nothing') return release($)
  if (said === 'no-list' && held === null && isOver) return release($)
  // no list in the answer: the one saved before still stands, so a running hold only lasts longer
  if (said === 'next' || held !== null || left.length > 0) return hold($, holdMs(options.keep_hours))
}

// After a turn that ended with an answer in the desktop app.
export function keepAfter($: EngineInterface, said: Said): Promise<void> {
  return queue($, () => settle($, said))
}

// The engine's own list of background tasks, at each stop: a task a person stopped is no longer held.
export const seeTasks = (tasks: readonly { id: string; type: string; description: string }[]): void => {
  const ours = tasks.filter(t => t.type === 'shell' && t.description === DESCRIPTION).map(t => t.id)
  if (held !== null && !ours.includes(held.task)) held = null
  left = ours.filter(id => id !== held?.task)
}

// Whether a notification tells only of our own tasks: it must not start a turn.
export const isOwnNotice = (kind: string | null, text: string): boolean => {
  if (kind !== 'task-notification') return false
  const notices = text.match(NOTICE) ?? []
  return notices.length > 0 && notices.every(n => n.includes(`<summary>Background command "${DESCRIPTION}" `))
}
