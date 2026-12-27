import { expect, mock, test } from 'claude-code/testing'
import { KEEPALIVE, cronAhead, jobId } from './probe'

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
