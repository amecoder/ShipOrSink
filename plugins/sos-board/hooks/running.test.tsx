import { expect, test } from 'claude-code/testing'
import { NOON, PANE, finish, sosSettings, start, submit, texts, usage, world } from './world'
import type { Opts } from './world'

// Test names start with their TC number (docs/features/2027-01-01_board-running/TC.md): tests/test-board-running.sh
// reads the results per number.

const MIN = 60_000
const AUTO = sosSettings({ auto_continue: true, context_guard_pct: 65 })
const said = (event: string, why: string | null = null, extra = {}) => ({ at: NOON, event, why, isApp: true, ...extra })
const agent = (id: string, extra = {}) => ({ id, label: `일 ${id}`, description: '설명', type: 'general-purpose', status: 'running', startTime: NOON, tokenCount: 42_000, ...extra })
const job = (id: string, type: string, extra = {}) => ({ id, type, status: 'running', description: `작업 ${id}`, ...(type === 'shell' ? { command: 'bash run.sh' } : {}), ...extra })
const stop = ($: any, background_tasks: unknown[], session_crons: unknown[] = []) =>
  $.classic.Stop({ hook_event_name: 'Stop', session_id: 's1', transcript_path: '/t', cwd: '/', stop_hook_active: false, background_tasks, session_crons })
const ended = ($: any, id: string, status = 'completed') =>
  submit($, `<task-notification>\n<task-id>${id}</task-id>\n<status>${status}</status>\n</task-notification>`, { origin: { kind: 'task-notification' } })
const shown = async ($: any) => {
  const ui = await $.ui.mount(PANE)
  const all = await texts(ui)
  await ui.unmount()
  return all
}

// ---- the clear line ----

for (const [percent, last, words] of [
  [42, said('ready'), '65%에서 스스로 비워'],
  [65, said('ready'), '이 일이 끝나면 비울 차례'],
  [69, said('accept'), '답이 끝나면 비울게'],
] as const) {
  test(`BR-01 at ${percent}% after ${last.event}: ${words}`, async ($: any, on: any) => {
    world(on, { settings: AUTO, percent, last })
    await start($)
    const all = await shown($)
    expect(all).toContain(words)
    expect(all).not.toContain('이 일만 끝내고 /clear')
    expect(all).not.toContain('비우지 못함')
  })
}

test('BR-01 run_to_done alone says it is for approved work, and keeps the old advice over the limit', async ($: any, on: any) => {
  world(on, { settings: sosSettings({ run_to_done: true, context_guard_pct: 65 }), percent: 70, last: said('ready') })
  await start($)
  const all = await shown($)
  expect(all).toContain('승인된 일이면')
  expect(all).toContain('이 일만 끝내고 /clear')
})

for (const [why, opts] of [
  ['both options off', { settings: sosSettings({ context_guard_pct: 65 }), last: said('ready') }],
  ['no sos-continue', { settings: AUTO, last: undefined }],
  ['not the desktop app', { settings: AUTO, last: said('ready', null, { isApp: false }) }],
  ['a value that cannot be read', { settings: AUTO, last: 'broken' }],
] as const) {
  test(`BR-01 ${why}: no clear line, the old advice stays`, async ($: any, on: any) => {
    world(on, { ...opts, percent: 70 })
    await start($)
    const all = await shown($)
    expect(all).not.toContain('비울 차례')
    expect(all).toContain('이 일만 끝내고 /clear')
  })
}

for (const event of ['refuse', 'skip', 'cancel', 'clear-refused', 'retry']) {
  test(`BR-02 ${event}: the reason and the time are shown`, async ($: any, on: any) => {
    world(on, { settings: AUTO, percent: 69, last: said(event, `까닭 ${event}`) })
    await start($)
    const all = await shown($)
    expect(all).toContain(`비우지 못함: 까닭 ${event}`)
    expect(all).toContain('12:00')
  })
}

// ---- agents ----

test('BR-04 an agent shows what it does, its type, time and tokens, and follows within five seconds', async ($: any, on: any) => {
  const opts: Opts = { agents: [agent('a1'), agent('a2', { status: 'waiting', tokenCount: 110_000 }), agent('a3', { status: 'idle' }), agent('a4', { status: 'completed' })] }
  world(on, opts)
  await start($)
  await opts.clock.advance(3 * MIN)
  let all = await shown($)
  for (const part of ['돌고 있는 일  2', '일 a1', 'general-purpose · 3분 · 4.2만 토큰', '일 a2', '11만 토큰']) expect(all).toContain(part)
  for (const part of ['일 a3', '일 a4']) expect(all).not.toContain(part)
  opts.agents = [agent('a1', { tokenCount: 60_000, label: '새로 하는 일' })]
  await opts.clock.advance(5_000)
  all = await shown($)
  expect(all).toContain('새로 하는 일')
  expect(all).toContain('6만 토큰')
  expect(all).not.toContain('일 a2')
  opts.agents = [agent('a1', { status: 'completed' })]
  await opts.clock.advance(5_000)
  expect(await shown($)).not.toContain('돌고 있는 일')
})

test('BR-04 a failed agent stays as 실패 until the next answer ends', async ($: any, on: any) => {
  const opts: Opts = { agents: [agent('a1')] }
  world(on, opts)
  await start($)
  opts.agents = [agent('a1', { status: 'failed' }), agent('a2', { status: 'killed' })]
  await opts.clock.advance(5_000)
  const all = await shown($)
  expect(all).toContain('일 a1')
  expect(all).toContain('실패')
  await finish($, '답')
  expect(await shown($)).not.toContain('일 a1')
  await opts.clock.advance(60_000)
  expect(await shown($)).not.toContain('일 a1')
})

test('BR-04 the time of one that failed stands still while another runs', async ($: any, on: any) => {
  const opts: Opts = { agents: [agent('a1'), agent('a2')] }
  world(on, opts)
  await start($)
  await opts.clock.advance(2 * MIN)
  opts.agents = [agent('a1', { status: 'failed' }), agent('a2', { tokenCount: 90_000 })]
  await opts.clock.advance(5_000)
  await opts.clock.advance(7 * MIN)
  const all = await shown($)
  expect(all).toContain('2분 · 4.2만 토큰')
  expect(all).toContain('9분 · 9만 토큰')
})

test('BR-04 an agent started in the middle of a turn appears', async ($: any, on: any) => {
  const opts: Opts = { agents: [] }
  world(on, opts)
  on('agent.spawn', () => { opts.agents = [agent('a9')]; return { model: 'm', agentId: 'a9' } })
  await start($)
  await $.agent.spawn({ prompt: 'p', description: 'd', subagentType: 'Explore' })
  await opts.clock.advance(5_000)
  expect(await shown($)).toContain('일 a9')
})

// ---- background tasks and schedules ----

test('BR-05 shells, workflows, monitors and schedules are listed with the time of the list, a subagent once', async ($: any, on: any) => {
  const opts: Opts = { agents: [agent('a1')] }
  world(on, opts)
  await start($)
  await stop($, [
    job('b1', 'shell', { description: '전체 검사 돌리기', command: 'bash all.sh' }), job('w1', 'workflow', { name: 'review-changes' }),
    job('m1', 'monitor', { description: '배포 기다리기' }), job('a1', 'subagent', { description: '일 a1' }),
  ], [{ id: 'c1', schedule: '10 * * * *', recurring: true, prompt: '배포 상태 확인하기\n둘째 줄' }, { id: 'c2', schedule: '5 14 3 2 *', recurring: false, prompt: '다시 재기' }])
  const all = await shown($)
  for (const part of ['돌고 있는 일  6', '전체 검사 돌리기', '백그라운드 셸', 'review-changes', '워크플로', '배포 기다리기', '모니터', '배포 상태 확인하기', '예약 · 매시간 10분', '예약 · 02-03 14:05', '답이 끝난 12:00 기준']) expect(all).toContain(part)
  expect(all).not.toContain('둘째 줄')
  expect(all.split('일 a1').length).toBe(2)
})

test('BR-05 a finished one leaves on its notice; an event of one that still runs does not take it away', async ($: any, on: any) => {
  world(on)
  await start($)
  await stop($, [job('b1', 'shell'), job('m1', 'monitor')])
  await ended($, 'b1')
  await submit($, '<task-notification>\n<task-id>m1</task-id>\n<summary>줄 하나</summary>\n</task-notification>', { origin: { kind: 'task-notification' } })
  const all = await shown($)
  expect(all).not.toContain('작업 b1')
  expect(all).toContain('작업 m1')
  await submit($, '<task-notification><task-id>m1</task-id><status>completed</status></task-notification> 이건 뭐야?')
  expect(await shown($)).toContain('작업 m1') // a person's words, not a notice
  await stop($, [])
  expect(await shown($)).not.toContain('돌고 있는 일')
})

test('BR-05 a schedule that runs once is not told as a repeating one', async ($: any, on: any) => {
  world(on)
  await start($)
  await stop($, [], [{ id: 'c1', schedule: '10 * * * *', recurring: false, prompt: '한 번' }, { id: 'c2', schedule: '*/5 * * * *', recurring: false, prompt: '한 번 더' }, { id: 'c3', schedule: '*/5 * * * *', recurring: true, prompt: '자주' }])
  const all = await shown($)
  expect(all).not.toContain('매시간')
  expect(all.split('5분마다').length).toBe(2)
  expect(all.split('한 번만').length).toBe(3)
})

// ---- no change ----

test('BR-07 ten minutes with the same tokens is marked, nine or a growing count is not', async ($: any, on: any) => {
  const opts: Opts = { agents: [agent('a1'), agent('a2', { status: 'waiting' })] }
  world(on, opts)
  await start($)
  await opts.clock.advance(9 * MIN)
  expect(await shown($)).not.toContain('변화 없음')
  await opts.clock.advance(3 * MIN)
  const all = await shown($)
  expect(all).toContain('12분째 변화 없음')
  expect(all.split('변화 없음').length).toBe(2) // the one that waits for another is not marked
  opts.agents = [agent('a1', { tokenCount: 42_001 })]
  await opts.clock.advance(5_000)
  expect(await shown($)).not.toContain('변화 없음')
})

// ---- what is not shown ----

test('BR-08 nothing runs: no group; the fold is kept', async ($: any, on: any) => {
  const opts: Opts = { agents: [] }
  world(on, opts)
  await start($)
  expect(await shown($)).not.toContain('돌고 있는 일')
  await stop($, [job('b1', 'shell')])
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'group:work' })
  const all = await texts(ui)
  expect(all).toContain('돌고 있는 일  1')
  expect(all).not.toContain('작업 b1')
  await ui.unmount()
})

test('BR-08 sos\'s own sleep and schedule, and the text of a command, are never shown', async ($: any, on: any) => {
  world(on)
  await start($)
  await stop($, [
    job('k1', 'shell', { description: '[sos-keep] /clear 뒤에도 이어 가도록 세션을 켜 둔다', command: 'sleep 28800' }),
    job('b1', 'shell', { description: 'curl -H token=SECRET x', command: 'curl -H token=SECRET x' }),
    job('b2', 'shell', { description: 'curl -H token=SEC... [+9 chars]', command: 'curl -H token=SECRET x' }),
    job('b3', 'shell', { description: '', command: 'echo SECRET' }),
    job('b4', 'shell', { description: '실행: echo SECRET', command: 'echo SECRET' }),
    job('b5', 'shell', { description: 'echo SECRET', command: undefined }),
    job('b6', 'shell', { description: 'curl -H token=SECRET\n배포 상태 확인', command: 'curl -H token=SECRET https://example.org' }),
  ], [{ id: 'c1', schedule: '0 0 1 2 *', recurring: false, prompt: '[clear-keepalive] 할 일은 없다' }])
  const all = await shown($)
  expect(all).toContain('돌고 있는 일  6')
  for (const part of ['SEC', 'sos-keep', 'clear-keepalive', 'curl', 'echo']) expect(all).not.toContain(part)
})

// ---- failing and resting ----

test('BR-10 an agent list that cannot be read leaves the rest of the pane and the turn alone', async ($: any, on: any) => {
  const opts: Opts = { agents: new Error('gone') }
  world(on, opts)
  await start($)
  await stop($, [job('b1', 'shell')])
  expect((await finish($, '답이야')).text).toBe('답이야')
  expect(await shown($)).toContain('작업 b1')
})

test('BR-10 one failed read takes the agents away and the next one brings them back', async ($: any, on: any) => {
  const opts: Opts = { agents: [agent('a1')] }
  world(on, opts)
  await start($)
  opts.agents = new Error('once')
  await opts.clock.advance(5_000)
  expect(await shown($)).not.toContain('일 a1')
  opts.agents = [agent('a1')]
  await opts.clock.advance(5_000)
  expect(await shown($)).toContain('일 a1')
})

test('BR-10 a failed read keeps what was known: times, the warning, and a failure told meanwhile', async ($: any, on: any) => {
  const opts: Opts = { agents: [agent('a1'), agent('a2')] }
  world(on, opts)
  await start($)
  await opts.clock.advance(2 * MIN)
  const list = [agent('a1', { status: 'failed' }), agent('a2')]
  opts.agents = list
  await opts.clock.advance(9 * MIN)
  opts.agents = new Error('once')
  await opts.clock.advance(5_000)
  opts.agents = list
  await opts.clock.advance(5_000)
  const all = await shown($)
  expect(all).toContain('2분 · 4.2만 토큰')
  expect(all).toContain('11분째 변화 없음')
  opts.agents = new Error('once')
  await opts.clock.advance(5_000)
  await finish($, '답') // the failure was on the screen before the read failed
  opts.agents = list
  await opts.clock.advance(5_000)
  expect(await shown($)).not.toContain('일 a1')
})

test('BR-10 a failed read does not bring back a failure already told', async ($: any, on: any) => {
  const opts: Opts = { agents: [agent('a1'), agent('a2')] }
  world(on, opts)
  await start($)
  opts.agents = [agent('a1', { status: 'failed' }), agent('a2')]
  await opts.clock.advance(5_000)
  await finish($, '답')
  const list = opts.agents
  opts.agents = new Error('once')
  await opts.clock.advance(5_000)
  opts.agents = list
  await opts.clock.advance(5_000)
  const all = await shown($)
  expect(all).toContain('일 a2')
  expect(all).not.toContain('일 a1')
})

test('BR-10 a Stop without the lists changes nothing', async ($: any, on: any) => {
  world(on)
  await start($)
  await $.classic.Stop({ hook_event_name: 'Stop', session_id: 's1', transcript_path: '/t', cwd: '/', stop_hook_active: false })
  expect(await shown($)).not.toContain('돌고 있는 일')
})

test('BR-10 with no agent running the list is not read again and again', async ($: any, on: any) => {
  const opts: Opts = { agents: [agent('a1')] }
  world(on, opts)
  await start($)
  await opts.clock.advance(20_000)
  expect(opts.asked!).toBeGreaterThan(3)
  opts.agents = []
  await opts.clock.advance(20_000)
  const before = opts.asked!
  await opts.clock.advance(10 * MIN)
  expect(opts.asked!).toBe(before)
})

test('BR-10 the usage follows as before', async ($: any, on: any) => {
  world(on, { settings: AUTO, last: said('ready') })
  await start($)
  await $.session.measure({ context: usage(66), rateLimits: [], changed: ['context'] })
  expect(await shown($)).toContain('비울 차례')
})
