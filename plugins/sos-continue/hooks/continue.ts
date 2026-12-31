import { putLast } from './last'
import type { EngineInterface, Register } from 'claude-code'
import { isOn, isOwnNotice, keepAfter, seeTasks, sosOptions } from './keep'
import type { Said } from './keep'

// Auto-continue after the sos context guard (docs/features/2026-12-27_auto-continue in the ShipOrSink repo).
// Claude runs sos's `sos_continue.py request` when the turn's work is done; the script prints a request line with
// the session id. This mod hears that Bash result in its own session, adds the 「mod 접수」 line to what Claude reads,
// and once the turn has ended clears the conversation with /clear, one time for one request. sos's session-end hook
// saves the open tasks and its wake hook starts the next turn from them. Anything that does not fit (another
// session's id, a subagent, not the desktop app, a decision still asked,
// running agents or other schedules) leaves the conversation as it is and says why, so Claude or the person asks
// for a clear as before. No prompt text is kept: a prompt is logged only by where it came from.
//
// /sos-clear is the clear a person types (docs/features/2026-12-28_sos-clear). The desktop app stops a session with no
// schedule, /loop or background task before it clears for a typed /clear, so no wake hook runs; it never hands that
// /clear to the engine. Any other command it passes on, and the /clear this mod runs from there keeps the session.

export const KEEPALIVE = '[clear-keepalive]'
// What a stealth run (docs/features/2026-12-28_one-switch) hears when its clear did not come: sos's stealth_loop knows
// this beginning and does not take the prompt for a person's.
export const RUN_NOTE = '[sos-continue] 스텔스 이어 가기:'
export const ACCEPTED =
  '[sos-continue] mod 접수: 이 턴이 끝나고 세션이 쉬면 /clear 를 한 번 실행한다. 사용자에게 /clear 를 부탁하지 않는다. 답 끝 「열린 작업」에 이어 할 일을 (진행 중) 과 「/clear 뒤에 시작」으로 적는다.'
// The request line came, but the command held more than the request (a `; echo`, a pipe, `~`): not taken, since another
// part of it could have printed the line. Said aloud, so Claude runs the command alone instead of asking a person.
export const RETRY =
  '[sos-continue] mod 재시도: 요청 명령에 다른 명령이나 기호가 붙어 있어 받지 않았다. 안내받은 비우기 요청 명령을 글자 그대로, 앞뒤에 아무것도 붙이지 않고 Bash 로 단독으로 한 번 더 실행한다. 아직 사용자에게 비우기를 부탁하지 않는다.'
// Added to every conversation, so Claude knows the command is there: an old or absent mod adds nothing.
export const NOTICE =
  '[sos-continue] /sos-clear 를 쓸 수 있다. 사용자에게 대화 비우기를 부탁할 때 /clear 대신 /sos-clear 를 알려 준다. 앱에서 /clear 는 세션을 꺼서 열린 작업이 저절로 이어지지 않을 수 있다.'
const TYPED = 'sos-clear'
const APP_ENTRY = 'claude-desktop'
// the whole text is such reports, as in the sos plugin's stealth_loop.py (HANDBACK): words beside one are a person's
const OWN_NEWS = /^\s*(?:<(agent-message|task-notification)(?:\s[^>]*)?>(?:(?!<\/\1>)[\s\S])*<\/\1>\s*)+$/
const TYPED_LINE = /^\s*\/sos-clear\s*$/
// The script prints a fresh 16-hex id each run (secrets.token_hex(8)); an id seen before is refused.
const REQUEST = /^\[sos-continue\] request id=([0-9a-f]{16}) session=([A-Za-z0-9_-]{1,128})$/m
// Read on the line with markdown emphasis and a heading mark taken off, as sos's save hook reads it
// (plugins/sos/hooks/resume_transcript.py): a list the hook would not save is a list the mod does not clear for.
const HEADING = /^열린 작업(\s*\(이 세션\))?$/
const INLINE = /^열린 작업\s*:\s*\S/
const FLUSH = /^\d+\.\s/
// The request command, whole: python3, an absolute path to scripts/sos_continue.py (quoted or not), request, and for
// run_to_done (docs/features/2026-12-28_run-to-done) the approved feature's folder, which the script judges. The same rule as sos's restate_continue: any shell character in the call means it is not that command.
const COMMAND = /^python3 +(?:'(\/[^']+)'|"(\/[^"]+)"|(\/[^\s'"]+)) +request( +--feature +(?:'[^'-][^']*'|"[^"-][^"]*"|[^\s'"-][^\s'"]*))?$/
const SHELL_CHARS = /[;&|<>`$()\n\r\\*?[\]{}~#]/
// The request command where a command stands in a longer one: python3, a path to sos_continue.py (quoted or not),
// request. Read with other quoted text taken out: `printf '… sos_continue.py request'` runs nothing, and neither
// does a here-document's text, so a command that holds one is not read at all.
const QUOTED = /'[^']*'|"(?:\\[\s\S]|[^"\\])*"/g
const SCRIPT_PATH = /^['"][^'"\n]*sos_continue\.py['"]$/
const WITHIN = /(?:^|[;&|(\n])\s*(?:env[ \t]+)?(?:\w+=\S*[ \t]+)*(?:timeout[ \t]+\S+[ \t]+)?python3[ \t]+(?:'[^'\n]*sos_continue\.py'|"[^"\n]*sos_continue\.py"|[^\s'"]*sos_continue\.py)[ \t]+request\b/
const REQUESTS = new RegExp(REQUEST.source, 'gm')
const SEEN = 'seen'
const SEEN_MAX = 100
const SCRIPT_END = '/scripts/sos_continue.py'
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
const NEW_WORDS = '새 글이 들어왔다'
const BAD_COMMAND = '요청 명령에 받을 수 없는 기호나 다른 명령이 들어 있다'

type Pending = { id: string; sid: string; feature?: string } // feature: the approved folder's name, when one was given
type Row = { at: string; event: string; [key: string]: unknown }

let surface: string | null = null
let prompts = 0 // every prompt counts; a clear goes ahead only if none came since its turn ended
let news = 0 // those of them that are only a subagent's report or a finished task: nobody's word to a run
let cancelled = false
let retried = false // asked once this turn to run the command alone: a second time it is refused, so it never goes round
let latest = 0 // the clear on its way: a newer one takes its place, so two never run
let running = 0 // the clear whose /clear has not answered yet (0: none)
let unregistered = false // /sos-clear could not be registered: nothing names it

// The clear to ask a person for: only one that is there.
const toType = (): string => (unregistered ? '/clear' : `/${TYPED}`)

const stamp = (ms: number): string => new Date(ms).toLocaleString('sv-SE')

const note = async ($: EngineInterface, event: string, extra: Record<string, unknown> = {}): Promise<void> => {
  const at = stamp(await $.clock.now())
  const rows = ((await $.store.get(LOG)) as Row[] | undefined) ?? []
  await $.store.set(LOG, [...rows, { at, event, ...extra }].slice(-MAX))
}

// Put out for the work board, beside the log: drawing it must never hold a clear up, so a failure is let go.
const tell = async ($: EngineInterface, event: string, why: string | null = null): Promise<void> => {
  await putLast($, { event, why, isApp: (await notApp($)) === null }).catch(() => undefined)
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

// The line with a heading mark and a bold or italic wrapper around 「열린 작업」 taken off; nothing inside the text is
// touched (second review: fix_user_id stays fix_user_id). The same rule as resume_transcript.plain.
const LEAD = /^(?:#+\s*)?(\*\*|__|\*|_)?열린 작업/
export const plain = (line: string): string => {
  const t = line.trim()
  const m = t.match(LEAD)
  if (!m) return t
  const wrap = m[1] ?? ''
  let rest = t.slice(m[0].length)
  if (wrap && rest.startsWith(wrap)) rest = rest.slice(wrap.length)
  else if (wrap && rest.endsWith(wrap)) rest = rest.slice(0, -wrap.length)
  return `열린 작업${rest}`
}

// The numbered items of the answer's last 「열린 작업」 list; [] for none or 「열린 작업: 없음」. Blank lines right
// under the heading are skipped; the list then runs to a blank line or a line that is neither indented nor numbered.
export const openTasks = (answer: string): string[] => listed(answer).filter(l => ITEM.test(l))

// That list's lines, the keyword lines under the items included.
const listed = (answer: string): string[] => {
  const lines = unfenced(answer)
  const at = lines.reduce((last, line, i) => (HEADING.test(plain(line)) || INLINE.test(plain(line)) ? i : last), -1)
  if (at < 0 || INLINE.test(plain(lines[at] ?? ''))) return []
  const rest = lines.slice(at + 1)
  const from = rest.findIndex(l => l.trim() !== '')
  const body = from < 0 ? [] : rest.slice(from)
  const end = body.findIndex(l => l.trim() === '' || !(FLUSH.test(l) || /^\s/.test(l)))
  return end < 0 ? body : body.slice(0, end)
}

// Whether some item is work the next conversation starts by itself.
export const startable = (items: string[]): boolean =>
  items.some(i => i.includes('(진행 중)') || /\/clear`?\s*뒤에 시작/.test(i))

const WORD = /[\p{L}\p{N}_-]/u

// Whether the text names the folder: the whole name, not the start or the end of a longer one.
const names = (text: string, folder: string): boolean =>
  text.split(folder).slice(0, -1).some((before, i) => {
    const after = text.split(folder)[i + 1] ?? ''
    return !WORD.test(before.slice(-1)) && !WORD.test(after.slice(0, 1))
  })

// What the wake rules (plugins/sos/hooks/resume_lib.py RULES) have a new conversation start: (진행 중), and work said to
// be for after /clear or for a new session, whatever its mark.
const begins = (item: string): boolean => startable([item]) || /\/clear`?\s*뒤|새 세션/.test(item)

// Every feature folder the text names is this one, and it names it.
const FEATURE = /docs\/features\/([^\s/`'"),]+)/g
const isAbout = (text: string, folder: string): boolean =>
  names(text, folder) && [...text.matchAll(FEATURE)].every(m => m[1] === folder)

// The first item the next conversation would start that is not the approved folder's, or null. An item is its numbered
// line and the keyword lines under it.
export const beyond = (answer: string, folder: string): string | null => {
  const items = listed(answer).reduce<string[]>(
    (all, line) => (ITEM.test(line) ? [...all, line] : all.length === 0 ? all : [...all.slice(0, -1), `${all[all.length - 1]}\n${line}`]), [])
  const stray = items.find(i => begins(i) && (folder === '' || !isAbout(i, folder)))
  return stray === undefined ? null : (stray.split('\n')[0] ?? '').trim()
}

// What the answer leaves for the next conversation, for keep_on_clear.
export const saidOf = (answer: string): Said => {
  const isListed = unfenced(answer).some(line => HEADING.test(plain(line)) || INLINE.test(plain(line)))
  if (!isListed) return 'no-list'
  return startable(openTasks(answer)) ? 'next' : 'nothing'
}

type Jobs = 'none' | 'other' | 'unknown'

// What one part of an answer (its text or its result) says, or null when that part is empty.
const jobsOf = (v: unknown): Jobs | null => {
  if (Array.isArray(v)) {
    const entries = v.map(e => JSON.stringify(e))
    if (entries.some(e => !JOB.test(e))) return 'unknown'
    return entries.some(e => !e.includes(KEEPALIVE)) ? 'other' : 'none'
  }
  if (typeof v !== 'string' || v.trim() === '') return null
  const lines = v.split('\n').map(l => l.trim()).filter(l => l !== '')
  if (lines.length === 1 && NO_JOBS.test(lines[0] ?? '')) return 'none'
  if (lines.some(l => !JOB.test(l))) return 'unknown'
  return lines.some(l => !l.includes(KEEPALIVE)) ? 'other' : 'none'
}

// What the job list says, from its text and its result both: every 8-hex job id line or entry counts, and when the
// two parts disagree, or say nothing, or hold a line without a job id, the list is unreadable.
export const jobsIn = (r: unknown): Jobs => {
  const o = r as { text?: unknown; result?: unknown }
  const said = [jobsOf(o?.text), jobsOf(o?.result)].filter((v): v is Jobs => v !== null)
  if (said.length === 0 || said.includes('unknown')) return 'unknown'
  return said.every(v => v === said[0]) ? (said[0] as Jobs) : 'unknown'
}

// Whether the command is the request command, whole, naming a sos_continue.py by an absolute path with no `..`.
export const isRequest = (command: unknown): boolean => {
  if (typeof command !== 'string' || SHELL_CHARS.test(command)) return false
  const m = command.trim().match(COMMAND)
  const path = m ? (m[1] ?? m[2] ?? m[3] ?? '') : ''
  return path.endsWith(SCRIPT_END) && !path.split('/').includes('..')
}

const runsRequest = (command: string): boolean => {
  const bare = command.replace(QUOTED, q => (SCRIPT_PATH.test(q) ? q : "''"))
  return !bare.includes('<<') && WITHIN.test(bare)
}

// Whether this session's request came out of a command that also held something else.
const isCombined = async ($: EngineInterface, e: { command: string; agentId?: unknown }, text: string): Promise<boolean> =>
  e.agentId === undefined && !isRequest(e.command) && runsRequest(e.command) &&
  (await ownRequest($, text))

const ownRequest = async ($: EngineInterface, text: string): Promise<boolean> => {
  const sid = await $.session.id()
  return [...text.matchAll(REQUESTS)].some(m => m[2] === sid)
}

// The option a request needs: run_to_done where it names a folder, auto_continue where it does not.
const optionFor = (command: string): 'run_to_done' | 'auto_continue' =>
  command.trim().match(COMMAND)?.[4] === undefined ? 'auto_continue' : 'run_to_done'

// The last part of the folder a request names; undefined when it names none.
const folderOf = (command: string): string | undefined =>
  command.trim().match(COMMAND)?.[4]?.replace(/^ +--feature +/, '').replace(/^['"]|['"]$/g, '').replace(/\/+$/, '').split('/').pop()

// Why an id is refused: it was taken before. Otherwise it is remembered (the last SEEN_MAX ids) and null comes back.
const replayed = async ($: EngineInterface, id: string): Promise<string | null> => {
  const seen = ((await $.store.get(SEEN)) as string[] | undefined) ?? []
  if (seen.includes(id)) return '이미 받은 요청 줄이다'
  await $.store.set(SEEN, [...seen, id].slice(-SEEN_MAX))
  return null
}

const refuse = (why: string) => `[sos-continue] mod 거절: ${why}. 사용자에게 ${toType()} 를 부탁한다.`

// Why this is not the desktop app, or null when it is. The app runs the engine as a host does, so a session it
// started names no surface, at its start or later (measured 2026-12-28); the entry point it sets says so then. A
// surface that is named wins: a terminal opened inside the app inherits the entry point. A `claude -p` run from the
// app's own Bash looks the same as the app and is not told apart.
const notApp = async ($: EngineInterface): Promise<string | null> => {
  const entry = await $.env.get('CLAUDE_CODE_ENTRYPOINT').catch(() => undefined)
  if (surface === 'desktop' || (surface === null && entry === APP_ENTRY)) return null
  return `데스크톱 앱이 아니다(화면 ${surface ?? '없음'}, 실행 ${entry ?? '없음'})`
}

// Why a request heard in a Bash result is not taken, or null to take it.
const notTaken = async ($: EngineInterface, sid: string, agentId: unknown, command: string): Promise<string | null> => {
  if (agentId !== undefined) return '하위 에이전트의 요청이다'
  const needs = optionFor(command)
  if (!isOn((await sosOptions($))[needs])) return `sos 설정 ${needs} 이(가) 꺼져 있다`
  if (sid !== (await $.session.id())) return '다른 세션의 요청이다'
  return notApp($)
}

// Why the conversation is not cleared after this turn, or null to clear it.
const notNow = async ($: EngineInterface, e: { answer: string; reason: string; isAborted: boolean }, feature?: string): Promise<string | null> => {
  if (e.reason !== 'answer' || e.isAborted) return '턴이 끝까지 가지 않았다'
  const items = openTasks(e.answer)
  if (items.length === 0) return '답 끝에 열린 작업 목록이 없다'
  if (!startable(items)) return '열린 작업에 이어 할 일((진행 중) 이나 「/clear 뒤에 시작」)이 없다'
  // run_to_done carries on approved work alone; with auto_continue on as well, any work may go on
  if (feature !== undefined && !isOn((await sosOptions($)).auto_continue)) {
    const stray = beyond(e.answer, feature)
    if (stray) return `이어 할 일에 승인된 기능 ${feature} 의 것이 아닌 일이 있다(${stray.slice(0, 60)})`
  }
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

// The turn of a stealth run ended for a clear that is not coming: a prompt starts the next one.
// Not when somebody wrote meanwhile: a person pauses the run.
const goOn = ($: EngineInterface, why: string, seen: number): void => {
  $.clock.after(CLEAR_DELAY_MS, async () => {
    if (prompts !== seen) return
    await $.prompt.submit({ text: `${RUN_NOTE} 비우지 않았다(${why}). 상태 파일을 읽고 다음 단계를 진행해.` })
  })
}

// Clear shortly after the hook that asks for it has ended. `who` is a request's id, or TYPED for the person's command.
const clearLater = ($: EngineInterface, who: string, seen: number, isRun = false): void => {
  if (running !== 0) return // that clear is this one
  const mine = ++latest
  $.clock.after(CLEAR_DELAY_MS, async () => {
    if (mine !== latest) return
    if (prompts !== seen) {
      if (who === TYPED) $.ui.toast('sos-continue: 새 글이 와서 비우지 않았어. 비우려면 /sos-clear 를 다시 입력해 줘.')
      await tell($, 'cancel', NEW_WORDS)
      return note($, 'cancel', { id: who, why: 'prompt' })
    }
    running = mine
    try {
      await $.command.run({ command: 'clear' })
      if (running === mine) running = 0
      await tell($, 'clear')
      await note($, 'clear', { id: who }).catch(() => undefined) // it did clear: a log that fails is no refusal
    } catch (err) {
      if (running === mine) running = 0
      const what = who === TYPED ? '비우지 못했어' : '자동으로 비우지 못했다'
      $.ui.toast(`sos-continue: ${what}. /clear 를 직접 입력해 줘.`)
      if (isRun) goOn($, '비우기가 실행되지 않았다', seen)
      await tell($, 'clear-refused', '비우기가 실행되지 않았다')
      await note($, 'clear-refused', { id: who, error: String((err as Error)?.message ?? err).slice(0, 200) })
    }
  })
}

// The person's /sos-clear: like /clear it asks nothing, and an accepted request is dropped (this clear does its work).
const typedClear = async ($: EngineInterface): Promise<string> => {
  // on its way before anything is awaited, so a conversation swapped meanwhile takes it back
  clearLater($, TYPED, prompts)
  cancelled = false
  // only tidying: the clear is on its way whether or not this lands, and a request left behind names the old session
  await $.store.delete(PENDING).catch(() => undefined)
  return '대화를 비울게. 저장된 열린 작업이 있으면 새 대화가 이어 가.'
}

// What to show beneath the answer when this turn's request is not carried out, or null (cleared later, or no request).
const afterTurn = async (
  $: EngineInterface, e: { answer: string; reason: string; isAborted: boolean }, seen: number,
): Promise<string | null> => {
  const p = (await $.store.get(PENDING)) as Pending | undefined
  const wasCancelled = cancelled
  cancelled = false
  if (!p || p.sid !== (await $.session.id())) {
    return wasCancelled ? `자동으로 비우지 않았다: 새 글이 들어왔다. ${toType()} 를 직접 입력해 줘.` : null
  }
  await $.store.delete(PENDING)
  const why = (await notNow($, e, p.feature)) ?? (prompts !== seen ? NEW_WORDS : null)
  if (!why) {
    clearLater($, p.id, seen, p.feature !== undefined)
    return null
  }
  await tell($, 'skip', why)
  await note($, 'skip', { id: p.id, why })
  if (p.feature !== undefined && e.isAborted) return `자동으로 비우지 않았다: ${why}. 스텔스를 이으려면 「이어서 진행」이라고 써 줘.`
  if (p.feature !== undefined && prompts === seen) {
    goOn($, why, seen)
    return `자동으로 비우지 않았다: ${why}. 스텔스는 이어 간다.`
  }
  return `자동으로 비우지 않았다: ${why}. ${toType()} 를 직접 입력해 줘.`
}

// keep_on_clear: hold the session, or let it go, by what the answer leaves for the next conversation.
const keepTurn = async ($: EngineInterface, e: { answer: string; reason: string; isAborted: boolean }): Promise<void> => {
  if (e.reason !== 'answer' || e.isAborted || (await notApp($)) !== null) return
  await keepAfter($, saidOf(e.answer))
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
    // not immediate: typed while an answer is being written, it runs once that turn has ended
    unregistered = await $.command.register({ name: TYPED, description: '세션을 켠 채 대화를 비우고 열린 작업을 이어 간다' }).then(() => false, () => true)
    await $.command.register({ name: 'sos-continue', description: 'sos-continue 기록 보기 (reset 이면 비우기)', argumentHint: '[reset]', immediate: true })
    await tell($, 'ready')
    return next(e)
  }).catch(($, e, next) => next(e))

  on('command.run', { command: 'sos-continue' }, async ($, e) => ({ text: await show($, e.args), isTextDisplayOnly: true }))

  on('command.run', { command: TYPED }, async $ => ({ text: await typedClear($), isTextDisplayOnly: true }))

  on('classic.SessionStart', async ($, e, next) => {
    const source = (e as { source?: string }).source
    if (source === 'clear' || source === 'resume') {
      // another conversation now: a clear still waiting was meant for the one before
      latest += 1
      prompts += 1 // and so was one a turn's end is still deciding on
      running = 0
      await tell($, 'ready')
    }
    const started = await next(e)
    if (unregistered) return started
    return { ...started, additionalContext: [...(started.additionalContext ?? []), NOTICE] }
  }).catch(($, e, next) => next(e))

  on('prompt.submit', async ($, e, next) => {
    // the command line itself is no new prompt: counted, it would cancel its own clear
    if (TYPED_LINE.test(String(e.text ?? ''))) return next(e)
    const kind = (e.origin as { kind?: string } | undefined)?.kind ?? null
    if (isOwnNotice(kind, String(e.text ?? ''))) return { drop: 'sos-continue: 세션을 켜 두던 작업이 끝났다' }
    const isNews = OWN_NEWS.test(String(e.text ?? ''))
    prompts += 1
    if (isNews) news += 1
    const p = (await $.store.get(PENDING)) as Pending | undefined
    // a subagent's report or a finished task coming into a run's last turn is nobody's word: the run still clears
    if (p && !(p.feature !== undefined && isNews)) {
      await $.store.delete(PENDING)
      cancelled = true
      await tell($, 'cancel', NEW_WORDS)
      await note($, 'cancel', { id: p.id, why: 'prompt', origin: kind })
    }
    return next(e)
  }).catch(($, e, next) => next(e))

  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    const seen = prompts // before any await: a prompt that comes while the request runs or is checked refuses it
    const seenNews = news
    const ran = await next(e)
    if (ran.deny !== undefined) return ran
    // before the error check: a later command that failed does not undo the request
    if (await isCombined($, { command: String(e.command), agentId: e.agentId }, ran.text ?? '')) {
      const again = retried
      retried = true
      await note($, 'retry', { again })
      if (again) await tell($, 'retry', BAD_COMMAND)
      const said = again ? refuse(BAD_COMMAND) : RETRY
      return { ...ran, context: [...(ran.context ?? []), said] }
    }
    if (ran.isError === true || !isRequest(e.command)) return ran
    const m = (ran.text ?? '').match(REQUEST)
    if (!m) return ran
    const why = (await notTaken($, m[2] ?? '', e.agentId, String(e.command))) ?? (await replayed($, m[1] ?? ''))
    if (why) {
      // one taken before still stands, and it is what will happen
      if ((await $.store.get(PENDING)) === undefined) await tell($, 'refuse', why)
      await note($, 'refuse', { id: m[1], why })
      return { ...ran, context: [...(ran.context ?? []), refuse(why)] }
    }
    const feature = folderOf(String(e.command))
    await $.store.set(PENDING, { id: m[1] ?? '', sid: m[2] ?? '', feature })
    if (prompts - seen > (feature === undefined ? 0 : news - seenNews)) {
      await $.store.delete(PENDING)
      await tell($, 'refuse', NEW_WORDS)
      await note($, 'refuse', { id: m[1], why: 'prompt' })
      return { ...ran, context: [...(ran.context ?? []), refuse(NEW_WORDS)] }
    }
    cancelled = false
    await tell($, 'accept')
    await note($, 'accept', { id: m[1] })
    return { ...ran, context: [...(ran.context ?? []), ACCEPTED] }
  }).catch(($, e, next) => next(e))

  on('classic.Stop', async ($, e, next) => {
    if (e.background_tasks) seeTasks(e.background_tasks)
    return next(e)
  }).catch(($, e, next) => next(e))

  on('turn.complete', async ($, e, next) => {
    const seen = prompts // before any await: a prompt arriving while this hook checks still cancels
    const done = await next(e)
    if (e.agentId !== undefined) return done
    retried = false
    const kept = keepTurn($, e) // beside the clear's own checks, which must not start later for it
    const said = await afterTurn($, e, seen)
    await kept
    return said ? { ...done, text: said } : done
  }).catch(($, e, next) => next(e))
}
