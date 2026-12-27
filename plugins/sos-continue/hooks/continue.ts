import type { EngineInterface, Register } from 'claude-code'

// Auto-continue after the sos context guard (docs/features/2026-12-27_auto-continue in the ShipOrSink repo).
// Claude runs sos's `sos_continue.py request` when the turn's work is done; the script prints a request line with
// the session id. This mod hears that Bash result in its own session, adds the 「mod 접수」 line to what Claude reads,
// and once the turn has ended clears the conversation with /clear, one time for one request. sos's session-end hook
// saves the open tasks and its wake hook starts the next turn from them. Anything that does not fit (another
// session's id, a subagent, not the desktop app, a prompt that came over Remote Control, a decision still asked,
// running agents or other schedules) leaves the conversation as it is and says why, so Claude or the person asks
// for /clear as before. It reads no prompt text: a prompt is logged only by where it came from.

export const KEEPALIVE = '[clear-keepalive]'
export const ACCEPTED =
  '[sos-continue] mod 접수: 이 턴이 끝나고 세션이 쉬면 /clear 를 한 번 실행한다. 사용자에게 /clear 를 부탁하지 않는다. 답 끝 「열린 작업」에 이어 할 일을 (진행 중) 과 「/clear 뒤에 시작」으로 적는다.'
const REQUEST = /^\[sos-continue\] request id=([0-9a-f]{8,32}) session=([A-Za-z0-9_-]{1,128})$/m
// Read on the line with markdown emphasis and a heading mark taken off, as sos's save hook reads it
// (plugins/sos/hooks/resume_transcript.py): a list the hook would not save is a list the mod does not clear for.
const HEADING = /^열린 작업(\s*\(이 세션\))?$/
const INLINE = /^열린 작업\s*:\s*\S/
const FLUSH = /^\d+\.\s/
// The request command, whole: python3, an absolute path to scripts/sos_continue.py (quoted or not), request.
const COMMAND = /^python3\s+(?:'(\/[^']+)'|"(\/[^"]+)"|(\/[^\s'"]+))\s+request$/
const SCRIPT_END = '/scripts/sos_continue.py'
const ON = new Set(['true', '1', 'yes', 'on'])
const PLUGIN_ID = 'sos@shiporsink'
const FENCE = /^\s*(```|~~~)/
const ITEM = /^\s*\d+\.\s/
const NO_JOBS = /^no scheduled jobs\.?$/i
const DECISION = /고를 수 있는 건|진행할까/
const JOB = /\b[0-9a-f]{8}\b/
const BUSY = new Set(['pending', 'running', 'waiting'])
const LOG = 'log'
const PENDING = 'pending'
const MAX = 200
const CLEAR_DELAY_MS = 500

type Pending = { id: string; sid: string }
type Row = { at: string; event: string; [key: string]: unknown }

let surface: string | null = null
let lastOrigin: string | null = null
let prompts = 0 // every prompt counts; a clear goes ahead only if none came since its turn ended
let cancelled = false

const stamp = (ms: number): string => new Date(ms).toLocaleString('sv-SE')

const note = async ($: EngineInterface, event: string, extra: Record<string, unknown> = {}): Promise<void> => {
  const at = stamp(await $.clock.now())
  const rows = ((await $.store.get(LOG)) as Row[] | undefined) ?? []
  await $.store.set(LOG, [...rows, { at, event, ...extra }].slice(-MAX))
}

// The answer's lines with fenced code blanked out.
const unfenced = (text: string): string[] => {
  let inFence = false
  return text.split('\n').map(line => {
    const fence = FENCE.test(line)
    const out = fence || inFence ? '' : line
    inFence = inFence !== fence
    return out
  })
}

const plain = (line: string): string => line.replace(/[*_]/g, '').trim().replace(/^#+\s*/, '')

// The numbered items of the answer's last 「열린 작업」 list; [] for none or 「열린 작업: 없음」. Blank lines right
// under the heading are skipped; the list then runs to a blank line or a line that is neither indented nor numbered.
export const openTasks = (answer: string): string[] => {
  const lines = unfenced(answer)
  const at = lines.reduce((last, line, i) => (HEADING.test(plain(line)) || INLINE.test(plain(line)) ? i : last), -1)
  if (at < 0 || INLINE.test(plain(lines[at] ?? ''))) return []
  const rest = lines.slice(at + 1)
  const from = rest.findIndex(l => l.trim() !== '')
  const body = from < 0 ? [] : rest.slice(from)
  const end = body.findIndex(l => l.trim() === '' || !(FLUSH.test(l) || /^\s/.test(l)))
  return (end < 0 ? body : body.slice(0, end)).filter(l => ITEM.test(l))
}

// Whether some item is work the next conversation starts by itself.
export const startable = (items: string[]): boolean =>
  items.some(i => i.includes('(진행 중)') || /\/clear`?\s*뒤에 시작/.test(i))

// What the job list says: no jobs, only the keep-alive job, another job, or something it cannot read. Every line
// and entry must name an 8-hex job id unless the whole answer is "No scheduled jobs."; anything else is unknown.
export const jobsIn = (r: unknown): 'none' | 'other' | 'unknown' => {
  const o = r as { text?: unknown; result?: unknown }
  if (Array.isArray(o?.result)) {
    const entries = o.result.map(e => JSON.stringify(e))
    if (entries.some(e => !JOB.test(e))) return 'unknown'
    return entries.some(e => !e.includes(KEEPALIVE)) ? 'other' : 'none'
  }
  const text = [o?.text, o?.result].find(v => typeof v === 'string' && v.trim() !== '') as string | undefined
  if (text === undefined) return 'unknown'
  const lines = text.split('\n').map(l => l.trim()).filter(l => l !== '')
  if (lines.length === 1 && NO_JOBS.test(lines[0] ?? '')) return 'none'
  if (lines.some(l => !JOB.test(l))) return 'unknown'
  return lines.some(l => !l.includes(KEEPALIVE)) ? 'other' : 'none'
}

// Whether the command is the request command, whole, naming a sos_continue.py by an absolute path with no `..`.
export const isRequest = (command: unknown): boolean => {
  const m = typeof command === 'string' ? command.trim().match(COMMAND) : null
  const path = m ? (m[1] ?? m[2] ?? m[3] ?? '') : ''
  return path.endsWith(SCRIPT_END) && !path.split('/').includes('..')
}

// The sos option auto_continue as the settings hold it (the mod cannot see sos's environment); off when unreadable.
const autoOn = async ($: EngineInterface): Promise<boolean> => {
  try {
    const all = (await $.settings.read()) as { pluginConfigs?: Record<string, { options?: Record<string, unknown> }> }
    const value = all?.pluginConfigs?.[PLUGIN_ID]?.options?.auto_continue
    return value === true || (typeof value === 'string' && ON.has(value.trim().toLowerCase()))
  } catch {
    return false
  }
}

const refuse = (why: string) => `[sos-continue] mod 거절: ${why}. 지금처럼 사용자에게 /clear 를 부탁한다.`

// Why a request heard in a Bash result is not taken, or null to take it.
const notTaken = async ($: EngineInterface, sid: string, agentId: unknown): Promise<string | null> => {
  if (agentId !== undefined) return '하위 에이전트의 요청이다'
  if (!(await autoOn($))) return 'sos 설정 auto_continue 가 꺼져 있다'
  if (sid !== (await $.session.id())) return '다른 세션의 요청이다'
  if (surface !== 'desktop') return '데스크톱 앱이 아니다'
  if (lastOrigin === 'bridge') return '원격 접속(Remote Control)으로 받은 글의 턴이다'
  return null
}

// Why the conversation is not cleared after this turn, or null to clear it.
const notNow = async ($: EngineInterface, e: { answer: string; reason: string; isAborted: boolean }): Promise<string | null> => {
  if (e.reason !== 'answer' || e.isAborted) return '턴이 끝까지 가지 않았다'
  const items = openTasks(e.answer)
  if (items.length === 0) return '답 끝에 열린 작업 목록이 없다'
  if (!startable(items)) return '열린 작업에 이어 할 일((진행 중) 이나 「/clear 뒤에 시작」)이 없다'
  if (DECISION.test(unfenced(e.answer).join('\n'))) return '답이 사용자의 결정을 묻는다'
  try {
    if ((await $.agent.list()).some(a => BUSY.has(a.status))) return '돌고 있는 에이전트가 있다'
  } catch {
    return '에이전트 목록을 읽지 못했다'
  }
  return schedules($)
}

const schedules = async ($: EngineInterface): Promise<string | null> => {
  try {
    if (!(await $.tool.list()).some(t => t.name === 'CronList')) return null
    const r = await $.tool.call({ tool: 'CronList' })
    if ((r as { isError?: unknown }).isError === true || ('deny' in r && r.deny)) return '예약 목록을 읽지 못했다'
    const jobs = jobsIn(r)
    if (jobs === 'unknown') return '예약 목록을 읽지 못했다'
    return jobs === 'other' ? `${KEEPALIVE} 밖의 예약이 있다` : null
  } catch {
    return '예약 목록을 읽지 못했다'
  }
}

const clearLater = ($: EngineInterface, p: Pending, seen: number): void => {
  $.clock.after(CLEAR_DELAY_MS, async () => {
    if (prompts !== seen) return note($, 'cancel', { id: p.id, why: 'prompt' })
    try {
      await $.command.run({ command: 'clear' })
      await note($, 'clear', { id: p.id })
    } catch (err) {
      await note($, 'clear-refused', { id: p.id, error: String((err as Error)?.message ?? err).slice(0, 200) })
      $.ui.toast('sos-continue: 자동으로 비우지 못했다. /clear 를 직접 입력해 줘.')
    }
  })
}

// What to show beneath the answer when this turn's request is not carried out, or null (cleared later, or no request).
const afterTurn = async (
  $: EngineInterface, e: { answer: string; reason: string; isAborted: boolean }, seen: number,
): Promise<string | null> => {
  const p = (await $.store.get(PENDING)) as Pending | undefined
  const wasCancelled = cancelled
  cancelled = false
  if (!p || p.sid !== (await $.session.id())) {
    return wasCancelled ? '자동으로 비우지 않았다: 새 글이 들어왔다. /clear 를 직접 입력해 줘.' : null
  }
  await $.store.delete(PENDING)
  const why = (await notNow($, e)) ?? (prompts !== seen ? '새 글이 들어왔다' : null)
  if (!why) {
    clearLater($, p, seen)
    return null
  }
  await note($, 'skip', { id: p.id, why })
  return `자동으로 비우지 않았다: ${why}. /clear 를 직접 입력해 줘.`
}

const show = async ($: EngineInterface, args: string): Promise<string> => {
  if (args.trim() === 'reset') {
    await $.store.delete(LOG)
    return 'sos-continue 기록을 비웠어.'
  }
  const rows = ((await $.store.get(LOG)) as Row[] | undefined) ?? []
  return rows.length === 0 ? 'sos-continue 기록이 없어.' : rows.map(r => JSON.stringify(r)).join('\n')
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    surface = e.surface
    await $.command.register({ name: 'sos-continue', description: 'sos-continue 기록 보기 (reset 이면 비우기)', argumentHint: '[reset]', immediate: true })
    return next(e)
  }).catch(($, e, next) => next(e))

  on('command.run', { command: 'sos-continue' }, async ($, e) => ({ text: await show($, e.args), isTextDisplayOnly: true }))

  on('prompt.submit', async ($, e, next) => {
    lastOrigin = (e.origin as { kind?: string } | undefined)?.kind ?? null
    prompts += 1
    const p = (await $.store.get(PENDING)) as Pending | undefined
    if (p) {
      await $.store.delete(PENDING)
      cancelled = true
      await note($, 'cancel', { id: p.id, why: 'prompt', origin: lastOrigin })
    }
    return next(e)
  }).catch(($, e, next) => next(e))

  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    const ran = await next(e)
    if (ran.deny !== undefined || ran.isError === true || !isRequest(e.command)) return ran
    const m = (ran.text ?? '').match(REQUEST)
    if (!m) return ran
    const why = await notTaken($, m[2] ?? '', e.agentId)
    if (why) {
      await note($, 'refuse', { id: m[1], why })
      return { ...ran, context: [...(ran.context ?? []), refuse(why)] }
    }
    await $.store.set(PENDING, { id: m[1] ?? '', sid: m[2] ?? '' })
    cancelled = false
    await note($, 'accept', { id: m[1] })
    return { ...ran, context: [...(ran.context ?? []), ACCEPTED] }
  }).catch(($, e, next) => next(e))

  on('turn.complete', async ($, e, next) => {
    const seen = prompts // before any await: a prompt arriving while this hook checks still cancels
    const done = await next(e)
    if (e.agentId !== undefined) return done
    const said = await afterTurn($, e, seen)
    return said ? { ...done, text: said } : done
  }).catch(($, e, next) => next(e))
}
