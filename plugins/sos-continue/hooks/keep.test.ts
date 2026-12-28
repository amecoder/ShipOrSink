import { expect, mock, test } from 'claude-code/testing'
import { DESCRIPTION } from './keep'

// keep_on_clear: a background task the mod holds so the desktop app does not stop the session on a typed /clear
// (docs/features/2026-12-28_clear-keep). Test names start with their TC number: tests/test-clear-keep.sh reads them.

const HOUR = 3_600_000
const NEXT = '끝냈어.\n\n---\n\n열린 작업 (이 세션)\n  1. 지금 — 로그인 오류 고치기 (진행 중) — `/clear` 뒤에 시작'
const WAITING = '끝냈어.\n\n---\n\n열린 작업 (이 세션)\n  1. 12-30 10:00 — 오류율 다시 재기 (예정)'
const NONE = '끝냈어.\n\n---\n\n열린 작업: 없음'

const world = (on: any, options: Record<string, unknown> = { keep_on_clear: true }) => {
  const w = { options, starts: [] as any[], stops: [] as string[], entered: [] as string[], deny: false, denyStop: false, clears: 0, gate: null as Promise<void> | null }
  mock.store(on, {})
  on('command.register', (_: any, e: any) => ({ value: { command: e.name } }))
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('session.id', () => ({ value: 'sess-aaaa-1111' }))
  on('env.get', () => ({ value: undefined }))
  on('settings.read', async () => { await w.gate; return ({ value: { pluginConfigs: { 'sos@shiporsink': { options: w.options } } } }) })
  on('agent.list', () => ({ value: [] }))
  on('tool.list', () => ({ value: [] }))
  on('ui.toast', () => ({ value: undefined }))
  on('prompt.submit', (_: any, e: any) => { w.entered.push(e.text); return { text: e.text } })
  on('turn.complete', (_: any, e: any) => ({ text: e.answer }))
  on('classic.Stop', () => ({}))
  on('command.run', { command: 'clear' }, () => { w.clears += 1; return { text: '' } })
  on('tool.call', (_: any, e: any) => {
    if (e.tool === 'TaskStop') { w.stops.push(e.task_id); return w.denyStop ? { deny: 'locked' } : { result: {}, text: '' } }
    if (w.deny) return { deny: 'locked' }
    w.starts.push(e)
    return { result: { stdout: '', stderr: '', interrupted: false, backgroundTaskId: `task-${w.starts.length}` }, text: '' }
  })
  const clock = mock.clock(on, { now: new Date('2026-12-28T12:00:00').getTime() })
  return { w, clock, start: ($: any, surface = 'desktop') => $.session.start({ cwd: '/', surface, isInteractive: true }) }
}
const finish = ($: any, answer = NEXT, extra: Record<string, unknown> = {}) =>
  $.turn.complete({ answer, durationMs: 1, isAborted: false, turnId: 't', reason: 'answer', ...extra })
const notice = (...names: string[]) => names.map(n =>
  `<task-notification>\n<task-id>x</task-id>\n<summary>Background command "${n}" completed (exit code 0)</summary>\n</task-notification>`).join('\n')
const tell = ($: any, text: string, kind = 'task-notification') => $.prompt.submit({ text, origin: { kind }, wait: false })

test('CK-001-1 work to go on with: one background sleep, named, outside the sandbox', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  const r = await finish($)
  expect(r.text).toBe(NEXT)
  expect(w.starts.length).toBe(1)
  expect(w.starts[0].tool).toBe('Bash')
  expect(w.starts[0].command).toMatch(/^sleep \d+$/)
  expect(w.starts[0].run_in_background).toBe(true)
  expect(w.starts[0].dangerouslyDisableSandbox).toBe(true)
  expect(w.starts[0].description).toContain('[sos-keep]')
})

for (const [why, options] of [['unset', {}], ['false', { keep_on_clear: false }], ['off', { keep_on_clear: 'off' }]] as const) {
  test(`CK-002-1 the option ${why}: nothing is started`, async ($: any, on: any) => {
    const { w, start } = world(on, options)
    await start($)
    await finish($)
    expect(w.starts).toEqual([])
    expect(w.stops).toEqual([])
  })
}

test('CK-002-2 a terminal starts nothing', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($, 'terminal')
  await finish($)
  expect(w.starts).toEqual([])
})

test('CK-002-3 a subagent turn or an aborted turn starts nothing', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  await finish($, NEXT, { agentId: 'a1' })
  await finish($, NEXT, { isAborted: true, reason: 'aborted' })
  expect(w.starts).toEqual([])
})

for (const [why, answer] of [['only waiting work', WAITING], ['no open tasks', NONE], ['no list', '짧은 답이야.']] as const) {
  test(`CK-003-1 ${why}: nothing is started`, async ($: any, on: any) => {
    const { w, start } = world(on)
    await start($)
    await finish($, answer)
    expect(w.starts).toEqual([])
  })
}

test('CK-003-2 a list with nothing to go on with ends the hold', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  await finish($)
  await finish($, WAITING)
  expect(w.stops).toEqual(['task-1'])
})

test('CK-003-3 a short answer without a list keeps it: the saved list still stands', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  await finish($)
  await finish($, '알겠어, 기다릴게.')
  expect(w.starts.length).toBe(1)
  expect(w.stops).toEqual([])
})

test('CK-003-4 the option turned off ends the hold at the next turn', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  await finish($)
  w.options = { keep_on_clear: false }
  await finish($)
  expect(w.stops).toEqual(['task-1'])
})

test('CK-003-5 a hold that ended but could not be stopped is stopped again, not taken up, after a short answer', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  await finish($)
  w.denyStop = true
  await finish($, WAITING)
  w.denyStop = false
  await $.classic.Stop({ background_tasks: [{ id: 'task-1', type: 'shell', status: 'running', description: DESCRIPTION }] })
  await finish($, '알겠어.')
  expect(w.starts.length).toBe(1)
  expect(w.stops).toEqual(['task-1', 'task-1'])
  await finish($)
  expect(w.starts.length).toBe(2)
})

test('CK-003-6 work to go on with whose start was refused is held after the next short answer', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  await finish($)
  w.denyStop = true
  await finish($, WAITING)
  w.deny = true
  await finish($)
  w.deny = false
  w.denyStop = false
  await finish($, '알겠어.')
  expect(w.starts.length).toBe(2)
})

test('CK-004-1 many turns hold one task', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  await finish($)
  await Promise.all([finish($), finish($), finish($)])
  expect(w.starts.length).toBe(1)
  expect(w.stops).toEqual([])
})

test('CK-004-2 turns past the end of its sleep: a new one first, then the old one ends', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  for (let i = 0; i < 4; i += 1) {
    await finish($)
    await clock.advance(5 * HOUR)
  }
  expect(w.starts.length).toBe(2)
  expect(w.stops).toEqual(['task-1'])
})

test('CK-004-3 a task left by a reloaded mod is replaced', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  await $.classic.Stop({ background_tasks: [
    { id: 'left', type: 'shell', status: 'running', description: DESCRIPTION },
    { id: 'other', type: 'shell', status: 'running', description: 'build' },
    { id: 'alike', type: 'shell', status: 'running', description: '[sos-keep] build' },
  ] })
  await finish($)
  expect(w.starts.length).toBe(1)
  expect(w.stops).toEqual(['left'])
})

test('CK-004-5 a left task lasts on after a short answer, and is not stopped with the option off for another name', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  await $.classic.Stop({ background_tasks: [{ id: 'left', type: 'shell', status: 'running', description: DESCRIPTION }] })
  await finish($, '알겠어.')
  expect(w.starts.length).toBe(1)
  expect(w.stops).toEqual(['left'])
  await $.classic.Stop({ background_tasks: [{ id: 'task-1', type: 'shell', status: 'running', description: DESCRIPTION }] })
  await finish($, '응.')
  expect(w.stops).toEqual(['left'])
  w.options = {}
  await $.classic.Stop({ background_tasks: [{ id: 'alike', type: 'shell', status: 'running', description: '[sos-keep] build' }] })
  await finish($)
  expect(w.stops).toEqual(['left'])
})

test('CK-004-4 a task a person stopped is started again after the next turn', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  await finish($)
  await $.classic.Stop({ background_tasks: [{ id: 'task-1', type: 'shell', status: 'running', description: DESCRIPTION }] })
  await finish($)
  expect(w.starts.length).toBe(1)
  await $.classic.Stop({ background_tasks: [] })
  await finish($)
  expect(w.starts.length).toBe(2)
})

test('CK-005-1 it ends keep_hours after the last turn', async ($: any, on: any) => {
  const { w, clock, start } = world(on, { keep_on_clear: true, keep_hours: 2 })
  await start($)
  await finish($)
  await clock.advance(1.5 * HOUR)
  await finish($)
  await clock.advance(1.9 * HOUR)
  expect(w.stops).toEqual([])
  await clock.advance(0.2 * HOUR)
  expect(w.stops).toEqual(['task-1'])
})

test('CK-005-6 the old deadline passing while a turn ends does not end the longer hold', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await finish($)
  let open = () => {}
  w.gate = new Promise<void>(done => { open = done })
  await clock.advance(8 * HOUR - 1)
  const ending = finish($)
  await clock.advance(1)
  open()
  await ending
  await clock.advance(1_000)
  expect(w.stops).toEqual([])
  await clock.advance(8 * HOUR)
  expect(w.stops).toEqual(['task-1'])
})

for (const bad of [0, 25, 1.5, 'x']) {
  test(`CK-005-2 keep_hours ${bad} reads as 8`, async ($: any, on: any) => {
    const { w, clock, start } = world(on, { keep_on_clear: true, keep_hours: bad })
    await start($)
    await finish($)
    await clock.advance(7.9 * HOUR)
    expect(w.stops).toEqual([])
    await clock.advance(0.2 * HOUR)
    expect(w.stops).toEqual(['task-1'])
  })
}

test('CK-005-3 the notice of its own end starts no turn', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  const r = await tell($, notice(DESCRIPTION))
  expect(r.drop).toContain('sos-continue')
  expect(w.entered).toEqual([])
})

test('CK-005-4 another task, a mixed notice and a typed text all enter', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  await tell($, notice('build'))
  await tell($, notice(DESCRIPTION, 'build'))
  await tell($, notice(DESCRIPTION), 'composer')
  await tell($, notice('[sos-keep] build'))
  expect(w.entered.length).toBe(4)
})

test('CK-005-5 a refused start leaves the turn as it is, and the next turn tries again', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  w.deny = true
  expect((await finish($)).text).toBe(NEXT)
  w.deny = false
  await finish($)
  expect(w.starts.length).toBe(1)
})

test('CK-007-1 /sos-clear still clears while the task runs, also when its notice arrives meanwhile', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await finish($)
  await $.command.run({ command: 'sos-clear', args: '' })
  await tell($, notice(DESCRIPTION))
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
})

test('RD-002 with run_to_done beside keep_on_clear one turn holds the session once and clears once', async ($: any, on: any) => {
  on('tool.call', { tool: 'Bash' }, (_: any, e: any, next: any) => (String(e.command).startsWith('python3 ')
    ? { result: {}, text: '[sos-continue] request id=00000000000000aa session=sess-aaaa-1111' } : next(e)))
  const { w, clock, start } = world(on, { keep_on_clear: true, run_to_done: true })
  await start($)
  await $.tool.call({ tool: 'Bash', command: 'python3 /opt/sos/scripts/sos_continue.py request --feature /r/docs/features/a' })
  await finish($, `${NEXT} docs/features/a`)
  await clock.advance(5_000)
  expect(w.starts.length).toBe(1)
  expect(w.clears).toBe(1)
})
