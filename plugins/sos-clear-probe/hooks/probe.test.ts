import { expect, mock, test } from 'claude-code/testing'
import { KEEPALIVE, cronAhead, jobId, ours, stamp } from './probe'

const NOON = new Date('2026-12-27T12:00:00').getTime()
const start = ($: any) => $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

// What the engine answers beneath the plugin, and a clock at NOON the test moves on.
const world = (on: any) => {
  mock.store(on, {})
  on('command.register', () => ({ value: { command: 'clear-probe' } }))
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('session.end', (_: any, e: any) => ({ sessionId: e.sessionId }))
  on('prompt.submit', (_: any, e: any) => ({ text: e.text }))
  on('classic.SessionStart', () => ({}))
  return mock.clock(on, { now: NOON })
}
const log = async ($: any) => (await $.command.run({ command: 'clear-probe', args: '' })).text as string

// The engine's two tools, as the test answers them: CronCreate hands out one id, CronDelete takes it.
const cron = (on: any) => {
  const calls: any[] = []
  on('tool.call', ($: any, e: any) => {
    calls.push(e)
    if (e.tool === 'CronCreate') return { result: 'Scheduled job 1a2b3c4d (one-shot)', text: 'Scheduled job 1a2b3c4d (one-shot)' }
    return { result: 'Deleted', text: 'Deleted' }
  })
  return calls
}

test('the keep-alive cron is one-shot, about four weeks ahead, in five fields', () => {
  expect(cronAhead(NOON)).toBe('0 12 24 1 *')
})

test('the job id is read from what CronCreate answers', () => {
  expect(jobId('Scheduled job 1a2b3c4d (one-shot)')).toBe('1a2b3c4d')
  expect(jobId('no id here')).toBe(null)
})

test('a /clear is logged with where it came from; with the option off nothing is scheduled', async ($: any, on: any) => {
  world(on)
  const calls = cron(on)
  on('command.run', { command: 'clear' }, () => ({ text: '' }))
  await start($)
  await $.command.run({ command: 'clear', args: '' })
  await $.session.end({ reason: 'clear', sessionId: 's1' })
  const rows = await log($)
  expect(rows).toContain('"event":"command.run clear"')
  expect(rows).toContain('"event":"session.end","reason":"clear"')
  expect(calls.length).toBe(0)
})

test('with the option on a /clear arms the keep-alive and the new conversation drops it', { options: { arm_keepalive: true } }, async ($: any, on: any) => {
  const clock = world(on)
  const calls = cron(on)
  on('command.run', { command: 'clear' }, () => ({ text: '' }))
  await start($)
  await $.command.run({ command: 'clear', args: '' })
  expect(calls).toHaveLength(1)
  expect(calls[0]).toMatchObject({ tool: 'CronCreate', prompt: KEEPALIVE, recurring: false, cron: '0 12 24 1 *' })
  // A second /clear before the new conversation does not schedule another.
  await $.command.run({ command: 'clear', args: '' })
  expect(calls).toHaveLength(1)
  await $.classic.SessionStart({ source: 'clear' })
  await clock.advance(5_000)
  expect(calls).toHaveLength(2)
  expect(calls[1]).toMatchObject({ tool: 'CronDelete', id: '1a2b3c4d' })
  const rows = await log($)
  for (const part of ['"event":"arm"', '"event":"arm-skip"', '"event":"SessionStart","source":"clear"', '"event":"drop"']) expect(rows).toContain(part)
})

test('a refused schedule is logged and the /clear still runs', { options: { arm_keepalive: true } }, async ($: any, on: any) => {
  world(on)
  on('tool.call', () => { throw new Error('되짚기 장치가 막았다') })
  let ran = false
  on('command.run', { command: 'clear' }, () => { ran = true; return { text: '' } })
  await start($)
  await $.command.run({ command: 'clear', args: '' })
  expect(ran).toBe(true)
  expect(await log($)).toContain('"event":"arm-refused"')
})

test('a prompt is logged only as whether it is /clear', async ($: any, on: any) => {
  world(on)
  await start($)
  await $.prompt.submit({ text: '비밀 문장이야' })
  const rows = await log($)
  expect(rows).toContain('"isClear":false')
  expect(rows).not.toContain('비밀')
})

test('/clear-probe reset empties the log', async ($: any, on: any) => {
  world(on)
  await start($)
  expect((await $.command.run({ command: 'clear-probe', args: 'reset' })).text).toContain('비웠어')
  expect(await log($)).toContain('기록이 없어')
})

test('the time keeps its milliseconds', () => {
  expect(stamp(NOON + 100)).toMatch(/12:00:00\.100$/)
  expect(stamp(NOON + 900)).toMatch(/12:00:00\.900$/)
})

test('an error answer from CronCreate stores no id and deletes nothing', { options: { arm_keepalive: true } }, async ($: any, on: any) => {
  const clock = world(on)
  const calls: any[] = []
  on('tool.call', (_: any, e: any) => { calls.push(e); return { result: 'denied (request deadbeef)', text: 'denied (request deadbeef)', isError: true } })
  on('command.run', { command: 'clear' }, () => ({ text: '' }))
  await start($)
  await $.command.run({ command: 'clear', args: '' })
  await $.classic.SessionStart({ source: 'clear' })
  await clock.advance(5_000)
  expect(calls.map(c => c.tool)).toEqual(['CronCreate'])
  expect(await log($)).toContain('"event":"arm-refused"')
})

test('a refused delete keeps the id: the next /clear schedules no second job and the delete is tried again', { options: { arm_keepalive: true } }, async ($: any, on: any) => {
  const clock = world(on)
  const calls: any[] = []
  let refuse = true
  on('tool.call', (_: any, e: any) => {
    calls.push(e)
    if (e.tool === 'CronCreate') return { result: 'Scheduled job 1a2b3c4d (one-shot)', text: 'Scheduled job 1a2b3c4d (one-shot)' }
    if (e.tool === 'CronList') return { result: `1a2b3c4d one-shot ${KEEPALIVE}`, text: `1a2b3c4d one-shot ${KEEPALIVE}` }
    if (refuse) throw new Error('막혔다')
    return { result: 'Deleted', text: 'Deleted' }
  })
  on('command.run', { command: 'clear' }, () => ({ text: '' }))
  await start($)
  await $.command.run({ command: 'clear', args: '' })
  await $.classic.SessionStart({ source: 'clear' })
  await clock.advance(5_000)
  await $.command.run({ command: 'clear', args: '' })
  expect(calls.filter(c => c.tool === 'CronCreate')).toHaveLength(1)
  refuse = false
  await $.classic.SessionStart({ source: 'clear' })
  await clock.advance(5_000)
  expect(calls.filter(c => c.tool === 'CronDelete').map(c => c.id)).toEqual(['1a2b3c4d', '1a2b3c4d'])
  expect(await log($)).toContain('"event":"drop-refused"')
})

// The kit cannot answer session.load (as sos-board's tests note), so the second way in is checked on the Mac (test 1).

for (const way of ['throws', 'answers isError'] as const) {
  test(`a delete that ${way} while the job is gone forgets it, so the next /clear arms again`, { options: { arm_keepalive: true } }, async ($: any, on: any) => {
    const clock = world(on)
    const calls: any[] = []
    on('tool.call', (_: any, e: any) => {
      calls.push(e)
      if (e.tool === 'CronCreate') return { result: 'Scheduled job 1a2b3c4d (one-shot)', text: 'Scheduled job 1a2b3c4d (one-shot)' }
      if (e.tool === 'CronList') return { result: 'No scheduled jobs.', text: 'No scheduled jobs.' }
      if (way === 'throws') throw new Error('없는 예약')
      return { result: 'not found', text: 'not found', isError: true }
    })
    on('command.run', { command: 'clear' }, () => ({ text: '' }))
    await start($)
    await $.command.run({ command: 'clear', args: '' })
    await $.classic.SessionStart({ source: 'clear' })
    await clock.advance(5_000)
    await $.command.run({ command: 'clear', args: '' })
    expect(calls.filter(c => c.tool === 'CronCreate')).toHaveLength(2)
    expect(await log($)).toContain('"event":"drop-gone"')
  })
}

test('a delete that answers isError while the job is listed keeps the id', { options: { arm_keepalive: true } }, async ($: any, on: any) => {
  const clock = world(on)
  const calls: any[] = []
  on('tool.call', (_: any, e: any) => {
    calls.push(e)
    if (e.tool === 'CronCreate') return { result: 'Scheduled job 1a2b3c4d (one-shot)', text: 'Scheduled job 1a2b3c4d (one-shot)' }
    if (e.tool === 'CronList') return { result: `1a2b3c4d one-shot ${KEEPALIVE}`, text: `1a2b3c4d one-shot ${KEEPALIVE}` }
    return { result: 'denied', text: 'denied', isError: true }
  })
  on('command.run', { command: 'clear' }, () => ({ text: '' }))
  await start($)
  await $.command.run({ command: 'clear', args: '' })
  await $.classic.SessionStart({ source: 'clear' })
  await clock.advance(5_000)
  await $.command.run({ command: 'clear', args: '' })
  expect(calls.filter(c => c.tool === 'CronCreate')).toHaveLength(1)
  expect(await log($)).toContain('"event":"drop-refused"')
})

test('an empty error from CronDelete is a failure, and a job named only in the list result is still there', { options: { arm_keepalive: true } }, async ($: any, on: any) => {
  const clock = world(on)
  const calls: any[] = []
  on('tool.call', (_: any, e: any) => {
    calls.push(e)
    if (e.tool === 'CronCreate') return { result: 'Scheduled job 1a2b3c4d (one-shot)', text: 'Scheduled job 1a2b3c4d (one-shot)' }
    if (e.tool === 'CronList') return { result: [{ id: '1a2b3c4d', prompt: KEEPALIVE }], text: '' }
    return { result: '', text: '', isError: true }
  })
  on('command.run', { command: 'clear' }, () => ({ text: '' }))
  await start($)
  await $.command.run({ command: 'clear', args: '' })
  await $.classic.SessionStart({ source: 'clear' })
  await clock.advance(5_000)
  await $.command.run({ command: 'clear', args: '' })
  expect(calls.filter(c => c.tool === 'CronCreate')).toHaveLength(1)
  expect(await log($)).toContain('"event":"drop-refused"')
})

test('a delete that throws an empty error is a failure too', { options: { arm_keepalive: true } }, async ($: any, on: any) => {
  const clock = world(on)
  const calls: any[] = []
  on('tool.call', (_: any, e: any) => {
    calls.push(e)
    if (e.tool === 'CronCreate') return { result: 'Scheduled job 1a2b3c4d (one-shot)', text: 'Scheduled job 1a2b3c4d (one-shot)' }
    if (e.tool === 'CronList') return { result: `1a2b3c4d ${KEEPALIVE}`, text: `1a2b3c4d ${KEEPALIVE}` }
    throw new Error()
  })
  on('command.run', { command: 'clear' }, () => ({ text: '' }))
  await start($)
  await $.command.run({ command: 'clear', args: '' })
  await $.classic.SessionStart({ source: 'clear' })
  await clock.advance(5_000)
  await $.command.run({ command: 'clear', args: '' })
  expect(calls.filter(c => c.tool === 'CronCreate')).toHaveLength(1)
})

test('an id that only shows in another job is not ours: the job is gone and the next /clear arms again', () => {
  const list = { text: '', result: [{ id: '1a2b3c4d', prompt: KEEPALIVE }] }
  expect(ours(list, '1a2b3c4d')).toBe(true)
  expect(ours({ text: '', result: [{ id: 'ffff0000', prompt: '빌드 1a2b3c4d 다시 보기' }] }, '1a2b3c4d')).toBe(false)
  expect(ours({ text: `ffff0000 — 0 9 * * * (recurring): 빌드 1a2b3c4d 다시 보기\n9999aaaa — 1 2 3 4 * (one-shot): ${KEEPALIVE}`, result: '' }, '1a2b3c4d')).toBe(false)
})

test('an entry that names the id with no prompt shown may still be ours: the id is kept', () => {
  expect(ours({ text: '', result: [{ id: '1a2b3c4d' }] }, '1a2b3c4d')).toBe(true)
  expect(ours({ text: '1a2b3c4d one-shot', result: '' }, '1a2b3c4d')).toBe(true)
  expect(ours({ text: `1812532b — 37 11 24 1 * (one-shot) [session-only], next run Jan 24 11:37am: ${KEEPALIVE}`, result: '' }, '1812532b')).toBe(true)
  expect(ours({ text: 'No scheduled jobs.', result: '' }, '1a2b3c4d')).toBe(false)
})
