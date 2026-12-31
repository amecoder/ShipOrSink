// The engine as the board's tests stand it up. Imported by tests alone.
import { mock } from 'claude-code/testing'

export const LINE = '▶ [맥 · my-app] 작업: 작업 현황 패널 — 설계 정리 끝 (남은 것: 사용자 승인)'
export const reply = (items: string[], line = LINE) => `${line}\n\n본문이야.\n\n열린 작업 (이 세션)\n${items.map((t, i) => `  ${i + 1}. ${t}`).join('\n')}`
export const ASK = '지금 — 패널을 만들지 정하기 (결정 대기)'
export const LATER = '12-26 — 스킬 3개의 사용 횟수 다시 세기 (예정) — `docs/a.md`'

export const PANE = {
  plugin: 'sos-board', component: 'Pane', requestId: 'work-board', surface: 'desktop',
  props: { title: '작업 현황', isFocused: false, bodyColumns: 50, placement: 'dock', scroll: { offset: 0, bodyRows: 40 }, view: {} },
} as const
export const NOON = new Date(2026, 11, 20, 12).getTime()
export const SETTINGS = JSON.stringify({ enabledPlugins: { 'sos@shiporsink': true } })

// `set`, `sent` and `toasts` collect what the mod asked of the engine; `deny` and `drop` make the engine refuse,
// `raise` makes prompt.submit throw.
export type Opts = {
  placed?: boolean; settings?: string | Error; store?: Record<string, unknown>; percent?: number; root?: string; now?: number
  handoff?: string // the project's HANDOFF.md; missing when undefined
  hold?: number // how long a read of HANDOFF.md takes, in the clock's ms: it answers what the file held as it began
  reads?: number; clock?: any // world fills these: how often HANDOFF.md was read, and the clock a test moves on
  last?: unknown // what sos-continue put out; undefined: that mod is not there
  agents?: unknown[] | Error; asked?: number // the agent list, and how often it was read
  set?: { key: string; value: unknown }[]; sent?: { text: string; origin: any }[]; toasts?: string[]; deny?: string; drop?: string; raise?: string
}
export const sosSettings = (options: Record<string, unknown>) =>
  JSON.stringify({ enabledPlugins: { 'sos@shiporsink': true }, pluginConfigs: { 'sos@shiporsink': { options } } })
export const world = (on: any, opts: Opts = {}) => {
  const open = new Set<string>()
  const placed = opts.placed ?? true
  mock.store(on, opts.store ?? {})
  mock.env(on, { HOME: '/home/me' })
  on('fs.read', async (_: any, e: any) => {
    if (String(e.path).endsWith('/HANDOFF.md')) {
      opts.reads = (opts.reads ?? 0) + 1
      if (opts.handoff === undefined) throw new Error('ENOENT: no such file')
      const value = opts.handoff
      if (opts.hold !== undefined) await opts.clock.sleep(opts.hold)
      return { value }
    }
    const s = opts.settings ?? SETTINGS
    if (s instanceof Error) throw s
    return { value: s }
  })
  on('ui.log', () => ({ value: undefined }))
  on('state.get', { plugin: 'sos-continue' }, () => ({ value: { value: opts.last, version: opts.last === undefined ? 0 : 1 } }))
  on('agent.list', () => {
    opts.asked = (opts.asked ?? 0) + 1
    if (opts.agents instanceof Error) throw opts.agents
    return { value: opts.agents ?? [] }
  })
  on('classic.Stop', () => ({}))
  on('theme.set', () => ({ value: { isDrawn: true } }))
  on('command.register', () => ({ value: { command: 'fold' } }))
  on('ui.open', (_: any, e: any) => { open.add(e.id); return { value: placed ? { isPlaced: true } : { isPlaced: false, reason: 'no' } } })
  on('ui.close', (_: any, e: any) => { open.delete(e.id); return { value: undefined } })
  on('ui.panes', () => ({ value: [...open].map(id => ({ id, title: id, isShown: placed, isFocused: false, isPlaced: placed })) }))
  on('session.id', () => ({ value: 's1' }))
  on('session.usage', () => ({ value: { startedAt: 0, context: usage(opts.percent ?? 10), rateLimits: [] } }))
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('session.end', (_: any, e: any) => ({ sessionId: e.sessionId }))
  on('session.measure', (_: any, e: any) => ({ changed: e.changed }))
  on('turn.complete', (_: any, e: any) => ({ text: e.answer }))
  on('turn.start', (_: any, e: any) => ({ turnId: e.turnId }))
  on('prompt.submit', (_: any, e: any) => {
    if (opts.raise !== undefined) throw new Error(opts.raise)
    opts.sent?.push({ text: e.text, origin: e.origin })
    return opts.drop === undefined ? { text: e.text } : { drop: opts.drop }
  })
  on('session.repo', () => ({ value: { root: opts.root ?? '/repo', remote: null, internal: false, name: null } }))
  on('session.root', () => ({ value: opts.root ?? '/repo' }))
  // /config: what a plugin sets lands in settings.json, as the engine writes it.
  on('config.set', (_: any, e: any) => {
    opts.set?.push({ key: e.key, value: e.value })
    if (opts.deny !== undefined) return { deny: opts.deny }
    const s = JSON.parse(String(opts.settings ?? SETTINGS))
    const options = { ...s.pluginConfigs?.['sos@shiporsink']?.options, [e.key.replace('sos.', '')]: e.value }
    opts.settings = JSON.stringify({ ...s, pluginConfigs: { 'sos@shiporsink': { options } } })
    return { value: e.value }
  })
  on('ui.toast', (_: any, e: any) => { opts.toasts?.push(String(e.text)); return { value: undefined } })
  opts.clock = mock.clock(on, { now: opts.now ?? NOON })
  return open
}
export const usage = (percent: number) => ({ tokens: percent * 10_000, window: 1_000_000, percent })
export const start = ($: any) => $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
export const finish = ($: any, answer: string, extra = {}) => $.turn.complete({ answer, durationMs: 1, isAborted: false, turnId: 't', reason: 'answer', ...extra })
export const texts = async (ui: any) => (await ui.findAll({ type: 'Text' })).map((t: any) => t.text).join('\n')
export const BLOCK = `${LINE}

상자가 좁아. 뺄지 정해야 해.

고를 수 있는 건 아래와 같아.
- 개수 상자 빼기
- 그대로 두기

내 추천은 "개수 상자 빼기"야.
- 글자가 먼저야.

열린 작업 (이 세션)
  1. ${ASK}
  2. ${LATER}`
export const submit = ($: any, text: string, extra = {}) => $.prompt.submit({ text, wait: false, origin: { kind: 'composer' }, ...extra })

