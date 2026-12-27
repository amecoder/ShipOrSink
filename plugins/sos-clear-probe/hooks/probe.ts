import type { EngineInterface, Register } from 'claude-code'
import type { Entry } from '../types'

// A test mod for the Mac app: which events reach a plugin around a /clear the person types, and when.
// The desktop app stops a session with no background task, schedule or /loop before it clears it, so the
// SessionStart:clear hook that starts the next task never runs. What this mod writes decides whether a plugin
// hears the /clear before the app stops the session (then it can arm the keep-alive schedule itself).
// It reads no prompt text: a submitted prompt is logged only as whether it is the /clear command.

export const KEEPALIVE = '[clear-keepalive] /clear 자동 시작용 예약이다. 할 일은 없다. 한 줄로 끝낸다.'
const LOG = 'log'
const CRON = 'cron'
const MAX = 200
const DROP_AFTER_MS = 5_000
const WEEKS_AHEAD = 4

let armOnClear = false

// Local time to the millisecond: a hook and the app log's `Stopping session` can fall in the same second.
export const stamp = (ms: number): string => `${new Date(ms).toLocaleString('sv-SE')}.${String(ms % 1000).padStart(3, '0')}`

export const note = async ($: EngineInterface, event: string, extra: Record<string, unknown> = {}): Promise<void> => {
  const at = stamp(await $.clock.now())
  const rows = ((await $.store.get(LOG)) as Entry[] | undefined) ?? []
  await $.store.set(LOG, [...rows, { at, event, ...extra }].slice(-MAX))
}

// A one-shot cron about four weeks ahead, in local time: it never fires while the test runs.
export const cronAhead = (ms: number): string => {
  const d = new Date(ms + WEEKS_AHEAD * 7 * 24 * 3600 * 1000)
  return `${d.getMinutes()} ${d.getHours()} ${d.getDate()} ${d.getMonth() + 1} *`
}

// Everything an answer says, its text and its result both: a tool may put the job list in either.
const text = (r: unknown): string => {
  const o = r as { text?: unknown; result?: unknown }
  const parts = [typeof o?.text === 'string' ? o.text : '', JSON.stringify(o?.result ?? '')]
  return parts.join('\n')
}

// The job id CronCreate answers (8 hex digits in today's engine), or null when the answer has none.
export const jobId = (answer: string): string | null => answer.match(/\b[0-9a-f]{8}\b/)?.[0] ?? null

export const arm = async ($: EngineInterface, why: string): Promise<void> => {
  if (await $.store.get(CRON)) return note($, 'arm-skip', { why, reason: 'already armed' })
  try {
    const r = await $.tool.call({ tool: 'CronCreate', cron: cronAhead(await $.clock.now()), prompt: KEEPALIVE, recurring: false })
    const isError = (r as { isError?: unknown })?.isError === true
    // an error answer can carry other hex (a request id): only a scheduled job's answer names the job
    const id = isError ? null : jobId(text(r))
    if (id) await $.store.set(CRON, id)
    await note($, isError ? 'arm-refused' : 'arm', { why, id, isError, ...(isError ? { error: text(r).slice(0, 200) } : {}) })
  } catch (err) {
    await note($, 'arm-refused', { why, error: String((err as Error)?.message ?? err).slice(0, 200) })
  }
}

// Whether the list still holds this job. An entry that names the id and shows its prompt is ours only with the
// keep-alive text (an id can sit in another job's prompt); one that names the id and shows no prompt may be ours,
// so it counts (the id is kept and the delete tried again). CronList prints `<id> — <cron> (...): <prompt>`.
export const ours = (r: unknown, id: string): boolean => {
  const o = r as { text?: unknown; result?: unknown }
  const lines = [...(typeof o?.text === 'string' ? o.text.split('\n') : []), ...(typeof o?.result === 'string' ? o.result.split('\n') : [])]
  const byLine = lines.some(l => {
    if (!l.includes(id)) return false
    const prompt = l.split(': ').slice(1).join(': ')
    return prompt === '' || prompt.includes('[clear-keepalive]')
  })
  const byEntry = Array.isArray(o?.result) && o.result.some(e => {
    if (!JSON.stringify(e).includes(id)) return false
    const prompt = (e as { prompt?: unknown })?.prompt
    return typeof prompt !== 'string' || prompt.includes('[clear-keepalive]')
  })
  return byLine || byEntry
}

// Whether CronList still names the job; a list that cannot be read counts as named (keep the id, try again later).
const listed = async ($: EngineInterface, id: string): Promise<boolean> => {
  try {
    const r = await $.tool.call({ tool: 'CronList' })
    if ((r as { isError?: unknown })?.isError === true) return true
    return ours(r, id)
  } catch {
    return true
  }
}

export const drop = async ($: EngineInterface): Promise<void> => {
  const id = (await $.store.get(CRON)) as string | undefined
  if (!id) return
  // the id is kept until the delete lands, so a refused delete neither forgets the job nor schedules a second one;
  // a job that is gone already (it fired, or the session lost it) is forgotten, or no later /clear could arm again
  let failed = false
  let error = ''
  try {
    const r = await $.tool.call({ tool: 'CronDelete', id })
    failed = (r as { isError?: unknown })?.isError === true
    error = failed ? text(r) : ''
  } catch (err) {
    failed = true
    error = String((err as Error)?.message ?? err)
  }
  if (!failed) await note($, 'drop', { id })
  else if (await listed($, id)) return note($, 'drop-refused', { id, error: error.slice(0, 200) })
  else await note($, 'drop-gone', { id, error: error.slice(0, 200) })
  await $.store.delete(CRON)
}

const show = async ($: EngineInterface, args: string): Promise<string> => {
  if (args.trim() === 'reset') {
    await $.store.delete(LOG)
    return 'sos-clear-probe 기록을 비웠어.'
  }
  const rows = ((await $.store.get(LOG)) as Entry[] | undefined) ?? []
  if (rows.length === 0) return 'sos-clear-probe 기록이 없어.'
  return rows.map(r => JSON.stringify(r)).join('\n')
}

export const register: Register = (on, options) => {
  armOnClear = options?.arm_keepalive === true

  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'clear-probe', description: 'sos-clear-probe 기록 보기 (reset 이면 비우기)', argumentHint: '[reset]', immediate: true })
    await note($, 'session.start', { surface: e.surface, isInteractive: e.isInteractive, arm: armOnClear })
    return next(e)
  }).catch(($, e, next) => next(e))

  on('command.run', { command: 'clear-probe' }, async ($, e) => ({ text: await show($, e.args), isTextDisplayOnly: true }))

  on('command.run', { command: 'clear' }, async ($, e, next) => {
    await note($, 'command.run clear', { origin: (e.origin as { kind?: string })?.kind ?? null })
    if (armOnClear) await arm($, 'command.run')
    return next(e)
  }).catch(($, e, next) => next(e))

  on('session.load', async ($, e, next) => {
    const cleared = Array.isArray(e.messages) && e.messages.length === 0
    await note($, 'session.load', { id: e.id ?? null, cleared })
    if (armOnClear && cleared) await arm($, 'session.load')
    return next(e)
  }).catch(($, e, next) => next(e))

  on('prompt.submit', async ($, e, next) => {
    const t = String(e.text ?? '').trim()
    await note($, 'prompt.submit', { isClear: t === '/clear' || t.startsWith('/clear ') })
    return next(e)
  }).catch(($, e, next) => next(e))

  on('session.end', async ($, e, next) => {
    await note($, 'session.end', { reason: e.reason })
    return next(e)
  }).catch(($, e, next) => next(e))

  on('classic.SessionStart', async ($, e, next) => {
    const source = (e as { source?: string }).source ?? null
    await note($, 'SessionStart', { source })
    if (source === 'clear') $.clock.after(DROP_AFTER_MS, () => drop($))
    return next(e)
  }).catch(($, e, next) => next(e))
}
