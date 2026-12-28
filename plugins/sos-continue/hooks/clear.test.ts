import { expect, mock, test } from 'claude-code/testing'

// /sos-clear, the clear a person types (docs/features/2026-12-28_sos-clear/TC.md). Test names start with their TC
// number: tests/test-sos-clear.sh reads the results per TC.

const SID = 'sess-aaaa-1111'
const REQUEST = 'python3 /opt/sos/scripts/sos_continue.py request'
const NOTICE = '[sos-continue] /sos-clear 를 쓸 수 있다'
const ANSWER = '끝냈어.\n\n---\n\n열린 작업 (이 세션)\n  1. 지금 — 로그인 오류 고치기 (진행 중) — `/clear` 뒤에 시작'
let runs = 0

const world = (on: any, auto = true) => {
  const w = {
    clears: 0, refuse: false, toasts: [] as string[], specs: [] as any[], tools: [] as string[],
    agents: [] as unknown[], cron: 'No scheduled jobs.', beneath: {} as Record<string, unknown>,
    failRegister: false,
  }
  mock.store(on, {})
  on('command.register', (_: any, e: any) => {
    if (w.failRegister && e.name === 'sos-clear') throw new Error('name taken')
    w.specs.push(e)
    return { value: { command: e.name } }
  })
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('session.id', () => ({ value: SID }))
  on('settings.read', () => ({ value: { pluginConfigs: { 'sos@shiporsink': { options: { auto_continue: auto } } } } }))
  on('agent.list', () => ({ value: w.agents }))
  on('tool.list', () => ({ value: [{ name: 'CronList', description: '', mcp: false }] }))
  on('ui.toast', (_: any, e: any) => { w.toasts.push(String(e?.text ?? e)); return { value: undefined } })
  on('prompt.submit', (_: any, e: any) => ({ text: e.text }))
  on('turn.complete', (_: any, e: any) => ({ text: e.answer }))
  on('classic.SessionStart', () => w.beneath)
  on('command.run', { command: 'clear' }, () => {
    if (w.refuse) throw new Error('past a Stop')
    w.clears += 1
    return { text: '' }
  })
  on('tool.call', (_: any, e: any) => {
    w.tools.push(e.tool)
    if (e.tool === 'CronList') return { result: w.cron, text: w.cron }
    return { result: {}, text: `[sos-continue] request id=${(++runs).toString(16).padStart(16, '0')} session=${SID}` }
  })
  const clock = mock.clock(on, { now: new Date('2026-12-28T12:00:00').getTime() })
  return { w, clock, start: ($: any, surface = 'desktop') => $.session.start({ cwd: '/', surface, isInteractive: true }) }
}
const type = ($: any) => $.command.run({ command: 'sos-clear', args: '' })
const log = async ($: any) => (await $.command.run({ command: 'sos-continue', args: '' })).text as string
const finish = ($: any, answer = ANSWER) => $.turn.complete({ answer, durationMs: 1, isAborted: false, turnId: 't', reason: 'answer' })

for (const surface of ['desktop', 'terminal']) {
  test(`SC-001-1 /sos-clear is registered on ${surface} and waits for a running turn`, async ($: any, on: any) => {
    const { w, start } = world(on)
    await start($, surface)
    const spec = w.specs.find(s => s.name === 'sos-clear')
    expect(spec?.description).toContain('비우')
    expect(spec?.immediate).toBeUndefined()
    expect(spec?.isTerminalOnly).toBeUndefined()
  })
}

test('SC-002-1 one typed command clears once, half a second later', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  const r = await type($)
  expect(r.text).toContain('비울게')
  expect(w.clears).toBe(0)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
  expect(w.toasts).toEqual([])
})

const CASES: [string, { auto?: boolean; surface?: string; set?: (w: any) => void; before?: ($: any) => Promise<unknown> }][] = [
  ['auto_continue off', { auto: false }],
  ['the terminal', { surface: 'terminal' }],
  ['a remote prompt', { before: $ => $.prompt.submit({ text: '안녕', origin: { kind: 'bridge' }, wait: false }) }],
  ['another schedule', { set: w => { w.cron = '1a2b3c4d — 0 9 * * * (recurring): 아침 점검' } }],
  ['a running agent', { set: w => { w.agents = [{ id: 'a1', status: 'running' }] } }],
  ['an answer without open tasks', { before: $ => finish($, '짧은 답이야.') }],
]
for (const [why, c] of CASES) {
  test(`SC-002-2 it clears with ${why}`, async ($: any, on: any) => {
    const { w, clock, start } = world(on, c.auto ?? true)
    await start($, c.surface ?? 'desktop')
    c.set?.(w)
    await c.before?.($)
    await type($)
    await clock.advance(5_000)
    expect(w.clears).toBe(1)
  })
}

test('SC-002-3 the command line itself, heard as a prompt, does not cancel its clear', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await type($)
  await $.prompt.submit({ text: '/sos-clear', origin: { kind: 'composer' }, wait: false })
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
  expect(w.toasts).toEqual([])
})

test('SC-003-1 a prompt that comes before the clear keeps the conversation', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await type($)
  await $.prompt.submit({ text: '잠깐만', origin: { kind: 'composer' }, wait: false })
  await clock.advance(5_000)
  expect(w.clears).toBe(0)
  expect(w.toasts).toHaveLength(1)
  expect(w.toasts[0]).toContain('새 글이 와서 비우지 않았어')
  const rows = await log($)
  expect(rows).toContain('"why":"prompt"')
  expect(rows).not.toContain('잠깐만')
})

test('SC-004-1 a typed clear takes the place of an accepted request', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await $.tool.call({ tool: 'Bash', command: REQUEST })
  await type($)
  await finish($)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
})

test('SC-004-1 a typed clear right after the turn joins the clear already on its way', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await $.tool.call({ tool: 'Bash', command: REQUEST })
  await finish($)
  await type($)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
})

test('SC-004-2 typed twice in a row it clears once', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await type($)
  await type($)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
})

test('SC-004-3 it works again in the next conversation', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await type($)
  await clock.advance(5_000)
  await $.classic.SessionStart({ source: 'clear' })
  await type($)
  await clock.advance(5_000)
  expect(w.clears).toBe(2)
})

test('SC-005-1 a refused clear is told and logged, and the next one still runs', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  w.refuse = true
  await type($)
  await clock.advance(5_000)
  expect(w.toasts).toHaveLength(1)
  expect(w.toasts[0]).toContain(' /clear 를 직접 입력해 줘')
  // the test kit replaces what a stubbed command throws, so only a reason being there is checked
  expect(await log($)).toMatch(/"event":"clear-refused","id":"sos-clear","error":"[^"]+"/)
  w.refuse = false
  await type($)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
})

for (const source of ['startup', 'resume', 'clear', 'compact']) {
  test(`SC-006-1 a conversation started by ${source} gets the notice once`, async ($: any, on: any) => {
    const { start } = world(on)
    await start($)
    const r = await $.classic.SessionStart({ source })
    expect((r.additionalContext ?? []).filter((c: string) => c.startsWith(NOTICE))).toHaveLength(1)
  })
}

test('SC-006-2 what other hooks add stays', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  w.beneath = { additionalContext: ['다른 훅의 글'], sessionTitle: '제목' }
  const r = await $.classic.SessionStart({ source: 'startup' })
  expect(r.additionalContext).toContain('다른 훅의 글')
  expect(r.additionalContext).toHaveLength(2)
  expect(r.sessionTitle).toBe('제목')
})

test('SC-007-1 a refused or skipped automatic clear points at /sos-clear', async ($: any, on: any) => {
  const { start } = world(on)
  await start($, 'terminal')
  const r = await $.tool.call({ tool: 'Bash', command: REQUEST })
  expect((r.context ?? []).join('\n')).toContain('/sos-clear 를 부탁한다')
  await start($)
  await $.tool.call({ tool: 'Bash', command: REQUEST })
  expect((await finish($, '목록 없는 답')).text).toContain('/sos-clear 를 직접 입력해 줘')
  await $.tool.call({ tool: 'Bash', command: REQUEST })
  await $.prompt.submit({ text: '잠깐', origin: { kind: 'composer' }, wait: false })
  expect((await finish($)).text).toContain('/sos-clear 를 직접 입력해 줘')
})

test('SC-007-4 with /sos-clear not registered, the same three point at /clear', async ($: any, on: any) => {
  const { w, start } = world(on)
  w.failRegister = true
  await start($, 'terminal')
  const r = await $.tool.call({ tool: 'Bash', command: REQUEST })
  const said = [(r.context ?? []).join('\n')]
  await start($)
  await $.tool.call({ tool: 'Bash', command: REQUEST })
  said.push((await finish($, '목록 없는 답')).text)
  await $.tool.call({ tool: 'Bash', command: REQUEST })
  await $.prompt.submit({ text: '잠깐', origin: { kind: 'composer' }, wait: false })
  said.push((await finish($)).text)
  expect(said[0]).toContain('사용자에게 /clear 를 부탁한다')
  for (const text of said.slice(1)) expect(text).toContain(' /clear 를 직접 입력해 줘')
  for (const text of said) expect(text).not.toContain('/sos-clear')
})

test('SC-008-1 a typed /clear passes untouched', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await $.command.run({ command: 'clear', args: '' })
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
  expect(w.toasts).toEqual([])
  expect(await log($)).toContain('기록이 없어')
})

test('SC-008-2 no schedule is made', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await type($)
  await clock.advance(5_000)
  await $.classic.SessionStart({ source: 'clear' })
  await clock.advance(10_000)
  expect(w.clears).toBe(1)
  expect(w.tools).toEqual([])
})
