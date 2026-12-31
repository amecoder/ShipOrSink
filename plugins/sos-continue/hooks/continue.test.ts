import { expect, mock, test } from 'claude-code/testing'
import { ACCEPTED, KEEPALIVE, openTasks, startable } from './continue'

// Test names start with their TC number (docs/features/2026-12-27_auto-continue/TC.md): tests/test-continue-mod.sh
// reads the results per TC.

const SID = 'sess-aaaa-1111'
const REQUEST = `[sos-continue] request id=0123456789abcdef session=${SID}\n자동 이어 가기를 요청했다.`
// Each run of the script prints a new id (second review: an id seen before is refused), so the engine answers so too.
let runs = 0
const fresh = (text: string) => text.replace('0123456789abcdef', (++runs).toString(16).padStart(16, '0'))
const ANSWER = [
  '검증까지 끝냈어.',
  '',
  '---',
  '',
  '열린 작업 (이 세션)',
  '  1. 지금 — 로그인 오류 고치기 (진행 중) — `/clear` 뒤에 시작',
  '  2. 12-30 10:00 — 오류율 다시 재기 (예정)',
].join('\n')

type World = { clears: number; toasts: string[]; agents: unknown[]; cron: unknown; tools: string[]; refuseClear: boolean; onRead: () => Promise<void>; bash: (e: any) => unknown }

// What the engine answers beneath the mod. The clock starts at noon and the test moves it.
const world = (on: any, surface: string | null = 'desktop', entry?: string) => {
  const w: World = { clears: 0, toasts: [], agents: [], cron: { result: 'No scheduled jobs.', text: 'No scheduled jobs.' }, tools: ['Bash', 'CronList'], refuseClear: false, onRead: async () => {},
    bash: () => { const t = fresh(REQUEST); return { result: { stdout: t, stderr: '', interrupted: false }, text: t } } }
  mock.store(on, {})
  on('command.register', () => ({ value: { command: 'sos-continue' } }))
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('session.id', () => ({ value: SID }))
  // the environment is the test's own: run from the app, the real one says claude-desktop
  on('env.get', (_: any, e: any) => ({ value: e.name === 'CLAUDE_CODE_ENTRYPOINT' ? entry : undefined }))
  // the sos option auto_continue on, as /plugin configure stores it (review 2026-12-27: the mod reads it itself)
  on('settings.read', async () => { await w.onRead(); return { value: { pluginConfigs: { 'sos@shiporsink': { options: { auto_continue: true } } } } } })
  on('agent.list', () => ({ value: w.agents }))
  on('tool.list', () => ({ value: w.tools.map(name => ({ name, description: '', mcp: false })) }))
  on('ui.toast', (_: any, e: any) => { w.toasts.push(String(e?.text ?? e)); return { value: undefined } })
  on('prompt.submit', (_: any, e: any) => ({ text: e.text }))
  on('turn.complete', (_: any, e: any) => ({ text: e.answer }))
  on('command.run', { command: 'clear' }, () => {
    if (w.refuseClear) throw new Error('past a Stop')
    w.clears += 1
    return { text: '' }
  })
  on('tool.call', (_: any, e: any) => {
    if (e.tool === 'CronList') return w.cron
    return w.bash(e)
  })
  const clock = mock.clock(on, { now: new Date('2026-12-27T12:00:00').getTime() })
  return { w, clock, start: ($: any) => $.session.start({ cwd: '/', surface, isInteractive: true }) }
}
const request = ($: any, extra: Record<string, unknown> = {}) => $.tool.call({ tool: 'Bash', command: 'python3 /x/scripts/sos_continue.py request', ...extra })
const finish = ($: any, answer = ANSWER, extra: Record<string, unknown> = {}) =>
  $.turn.complete({ answer, durationMs: 10, isAborted: false, turnId: 't1', reason: 'answer', ...extra })
const ctx = (r: any): string => (r?.context ?? []).join('\n')
const log = async ($: any) => (await $.command.run({ command: 'sos-continue', args: '' })).text as string

test('TC-012-1 a request line of this session is accepted: the result carries the mod line', async ($: any, on: any) => {
  const { start } = world(on)
  await start($)
  const r = await request($)
  expect(ctx(r)).toContain(ACCEPTED)
  expect(r.text).toContain('[sos-continue] request id=')
})

for (const [why, setup, word] of [
  ['another session', (w: World) => { w.bash = () => ({ result: {}, text: fresh(REQUEST).replace(SID, 'other-session') }) }, '다른 세션'],
  ['a subagent', null, '하위 에이전트'],
  ['the terminal', null, '데스크톱 앱이 아니'],
] as const) {
  test(`TC-012-2 a request from ${why} is refused with the reason and nothing clears`, async ($: any, on: any) => {
    const { w, clock, start } = world(on, why === 'the terminal' ? 'terminal' : 'desktop')
    if (setup) setup(w)
    await start($)
    const r = await request($, why === 'a subagent' ? { agentId: 'a1' } : {})
    expect(ctx(r)).toContain('[sos-continue] mod 거절')
    expect(ctx(r)).toContain(word)
    await finish($)
    await clock.advance(5_000)
    expect(w.clears).toBe(0)
  })
}

// D42: the person works over Remote Control too, so the turn of a prompt that came that way clears like any other.
test('TC-012-9 a request in the turn of a remote prompt is taken, and clears once', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await $.prompt.submit({ text: '이어서', origin: { kind: 'bridge' }, wait: false })
  expect(ctx(await request($))).toContain(ACCEPTED)
  await finish($)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
})

test('TC-012-9 a remote prompt that comes after the request still cancels the clear', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await request($)
  await $.prompt.submit({ text: '잠깐', origin: { kind: 'bridge' }, wait: false })
  await finish($)
  await clock.advance(5_000)
  expect(w.clears).toBe(0)
})

for (const kind of ['bridge', 'composer']) {
  test(`TC-012-9 a ${kind} prompt that comes while the request is being checked refuses it`, async ($: any, on: any) => {
    const { w, clock, start } = world(on)
    await start($)
    let wrote = 0
    w.onRead = async () => { if (wrote++ === 0) await $.prompt.submit({ text: '잠깐', origin: { kind }, wait: false }) }
    const said = ctx(await request($))
    expect(wrote).toBeGreaterThan(0)
    expect(said).toContain('[sos-continue] mod 거절')
    expect(said).toContain('새 글')
    await finish($)
    await clock.advance(5_000)
    expect(w.clears).toBe(0)
  })
}

test('TC-012-9 a remote turn that asks for a decision does not clear', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await $.prompt.submit({ text: '이어서', origin: { kind: 'bridge' }, wait: false })
  await request($)
  await finish($, `${ANSWER}\n\n고를 수 있는 건 아래와 같아.\n- 하기\n- 말기`)
  await clock.advance(5_000)
  expect(w.clears).toBe(0)
})

// Measured 2026-12-28 on Linux and Mac: a session the desktop app runs has surface null, at its start and later.
test('TC-012-6 a desktop app session that names no surface is taken, and clears once', async ($: any, on: any) => {
  const { w, clock, start } = world(on, null, 'claude-desktop')
  await start($)
  expect(ctx(await request($))).toContain(ACCEPTED)
  await finish($)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
})

for (const [surface, entry] of [[null, 'cli'], [null, 'sdk-cli'], [null, undefined], ['terminal', 'claude-desktop'], ['vscode', 'claude-desktop']] as const) {
  test(`TC-012-7 surface ${surface}, entry point ${entry}: not the app, and the refusal says what it read`, async ($: any, on: any) => {
    const { w, clock, start } = world(on, surface, entry)
    await start($)
    const said = ctx(await request($))
    expect(said).toContain('데스크톱 앱이 아니다')
    expect(said).toContain(`화면 ${surface ?? '없음'}, 실행 ${entry ?? '없음'}`)
    await finish($)
    await clock.advance(5_000)
    expect(w.clears).toBe(0)
  })
}

test('TC-012-3 an error result or one without a request line is left as it is', async ($: any, on: any) => {
  const { w, start } = world(on)
  w.bash = (e: any) => (e.command === 'fail' ? { result: {}, text: REQUEST, isError: true } : { result: {}, text: 'hello' })
  await start($)
  expect(ctx(await $.tool.call({ tool: 'Bash', command: 'fail' }))).not.toContain('[sos-continue]')
  expect(ctx(await $.tool.call({ tool: 'Bash', command: 'ls' }))).not.toContain('[sos-continue]')
})

test('TC-013-1 after the turn the mod clears once, outside the hook, and never twice for one request', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await request($)
  await finish($)
  expect(w.clears).toBe(0)
  await clock.advance(1_000)
  expect(w.clears).toBe(1)
  await finish($)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
  expect(await log($)).toContain('"event":"clear"')
})

for (const [why, answer, extra, word] of [
  ['no open tasks list', '다 했어.', {}, '열린 작업'],
  ['nothing to continue', '열린 작업 (이 세션)\n  1. 지금 — 모델 정하기 (결정 대기)', {}, '이어 할 일'],
  ['a decision block', `${ANSWER}\n\n고를 수 있는 건 아래와 같아.\n- 하기\n- 말기`, {}, '결정'],
  ['an interrupted turn', ANSWER, { isAborted: true, reason: 'aborted' }, '끝까지'],
] as const) {
  test(`TC-013-2 ${why}: no clear, and the reason is shown beneath the answer`, async ($: any, on: any) => {
    const { w, clock, start } = world(on)
    await start($)
    await request($)
    const r = await finish($, answer, extra)
    await clock.advance(5_000)
    expect(w.clears).toBe(0)
    expect(r.text).toContain('자동으로 비우지 않았다')
    expect(r.text).toContain(word)
    expect(r.text).toContain('/sos-clear')
  })
}

for (const [why, setup] of [
  ['a running agent', (w: World) => { w.agents = [{ id: 'a1', status: 'running', description: '', type: 'general' }] }],
  ['another scheduled job', (w: World) => { w.cron = { result: '1a2b3c4d — 0 9 * * * (recurring): 아침 보고', text: '1a2b3c4d — 0 9 * * * (recurring): 아침 보고' } }],
  ['an unreadable schedule list', (w: World) => { w.cron = { result: 'denied', text: 'denied', isError: true } }],
] as const) {
  test(`TC-013-3 ${why}: no clear`, async ($: any, on: any) => {
    const { w, clock, start } = world(on)
    setup(w)
    await start($)
    await request($)
    const r = await finish($)
    await clock.advance(5_000)
    expect(w.clears).toBe(0)
    expect(r.text).toContain('자동으로 비우지 않았다')
  })
}

for (const [why, setup] of [
  ['only the keep-alive job', (w: World) => { w.cron = { result: `1a2b3c4d — 0 12 24 1 * (one-shot): ${KEEPALIVE}`, text: `1a2b3c4d — 0 12 24 1 * (one-shot): ${KEEPALIVE}` } }],
  ['no CronList tool', (w: World) => { w.tools = ['Bash']; w.cron = { result: 'no such tool', text: 'no such tool', isError: true } }],
] as const) {
  test(`TC-013-4 ${why}: clears`, async ($: any, on: any) => {
    const { w, clock, start } = world(on)
    setup(w)
    await start($)
    await request($)
    await finish($)
    await clock.advance(1_000)
    expect(w.clears).toBe(1)
  })
}

test('TC-013-5 a prompt before the clear cancels it, and a refused clear leaves a toast and a log line', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await request($)
  await finish($)
  await $.prompt.submit({ text: '잠깐', origin: { kind: 'composer' }, wait: false })
  await clock.advance(5_000)
  expect(w.clears).toBe(0)
  expect(await log($)).toContain('"event":"cancel"')
  w.refuseClear = true
  await request($)
  await finish($)
  await clock.advance(1_000)
  expect(w.clears).toBe(0)
  expect(w.toasts.join('\n')).toContain('/clear')
  expect(await log($)).toContain('"event":"clear-refused"')
})

test('TC-013-6 /sos-continue shows and resets the log; a subagent turn is ignored', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await request($)
  await finish($, ANSWER, { agentId: 'a1' })
  await clock.advance(5_000)
  expect(w.clears).toBe(0)
  expect(await log($)).toContain('"event":"accept"')
  expect((await $.command.run({ command: 'sos-continue', args: 'reset' })).text).toContain('비웠어')
  expect(await log($)).toContain('기록이 없어')
})

test('TC-013-6 the open tasks list and the work to continue are read from the answer', () => {
  expect(openTasks(ANSWER)).toHaveLength(2)
  expect(startable(openTasks(ANSWER))).toBe(true)
  expect(startable(openTasks('열린 작업 (이 세션)\n  1. 지금 — 정하기 (결정 대기)'))).toBe(false)
  expect(openTasks('열린 작업: 없음')).toHaveLength(0)
  expect(openTasks('```\n열린 작업 (이 세션)\n  1. 예시 (진행 중)\n```')).toHaveLength(0)
})
