import { expect, mock, test } from 'claude-code/testing'

// Regression cases from the first review of /sos-clear (docs/features/2026-12-28_sos-clear/STATE.md).

const world = (on: any, beforeDelete?: () => Promise<void>) => {
  const w = { clears: 0, toasts: [] as string[], failRegister: false, failLog: false, names: [] as string[], hold: null as Promise<void> | null }
  if (beforeDelete) {
    const kept = new Map<string, unknown>()
    on('store.get', (_: any, e: any) => ({ value: kept.get(e.key) }))
    on('store.set', (_: any, e: any) => { kept.set(e.key, e.value); return { value: undefined } })
    on('store.delete', async (_: any, e: any) => { await beforeDelete(); kept.delete(e.key); return { value: undefined } })
  } else mock.store(on, {})
  on('command.register', (_: any, e: any) => {
    if (w.failRegister && e.name === 'sos-clear') throw new Error('name taken')
    if (w.failLog && e.name === 'sos-continue') throw new Error('name taken')
    w.names.push(e.name)
    return { value: { command: e.name } }
  })
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('session.id', () => ({ value: 'sess-1' }))
  on('ui.toast', (_: any, e: any) => { w.toasts.push(String(e?.text ?? e)); return { value: undefined } })
  on('prompt.submit', (_: any, e: any) => ({ text: e.text }))
  on('classic.SessionStart', () => ({}))
  on('command.run', { command: 'clear' }, async () => { w.clears += 1; if (w.hold) await w.hold; return { text: '' } })
  const clock = mock.clock(on, { now: new Date('2026-12-28T12:00:00').getTime() })
  return { w, clock, start: ($: any) => $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true }) }
}
const type = ($: any) => $.command.run({ command: 'sos-clear', args: '' })

test('SCR-1 a prompt that only begins with the command name still cancels', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await type($)
  await $.prompt.submit({ text: '/sos-clear 사용법을 알려 줘', origin: { kind: 'composer' }, wait: false })
  await clock.advance(5_000)
  expect(w.clears).toBe(0)
  expect(w.toasts).toHaveLength(1)
})

test('SCR-2 typed again while the first clear is still running it clears once', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  let release: () => void = () => {}
  w.hold = new Promise<void>(r => { release = r })
  await type($)
  await clock.advance(600)
  expect(w.clears).toBe(1)
  await type($)
  await clock.advance(5_000)
  release()
  expect(w.clears).toBe(1)
})

for (const source of ['clear', 'resume']) {
  test(`SCR-3 a conversation swapped by ${source} during the wait is not cleared`, async ($: any, on: any) => {
    const { w, clock, start } = world(on)
    await start($)
    await type($)
    await $.classic.SessionStart({ source })
    await clock.advance(5_000)
    expect(w.clears).toBe(0)
  })
}

test('SCR-3 a clear whose run never answers does not block the next conversation', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  w.hold = new Promise<void>(() => {})
  await type($)
  await clock.advance(600)
  await $.classic.SessionStart({ source: 'clear' })
  w.hold = null
  await type($)
  await clock.advance(5_000)
  expect(w.clears).toBe(2)
})

test('SCR-4 no notice when the command could not be registered', async ($: any, on: any) => {
  const { w, start } = world(on)
  w.failRegister = true
  await start($)
  const r = await $.classic.SessionStart({ source: 'startup' })
  expect(r.additionalContext ?? []).toEqual([])
})

test('SCR-2 a refused clear that was typed over does not leave the command stuck', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  let refuse: (e: Error) => void = () => {}
  w.hold = new Promise<void>((_, no) => { refuse = no })
  await type($)
  await clock.advance(600)
  await type($)
  await clock.advance(5_000)
  refuse(new Error('past a Stop'))
  await clock.advance(5_000)
  w.hold = null
  await type($)
  await clock.advance(5_000)
  expect(w.clears).toBe(2)
})

// Second review: the narrow races around a running clear and a swapped conversation.

test('SCR-5 typed while a clear runs, which then ends before the wait is over, it clears once', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  let release: () => void = () => {}
  w.hold = new Promise<void>(r => { release = r })
  await type($)
  await clock.advance(600)
  await type($)
  release()
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
})

test('SCR-6 a conversation swapped while the command is still being taken is not cleared', async ($: any, on: any) => {
  let release: () => void = () => {}
  let asked: () => void = () => {}
  const reached = new Promise<void>(r => { asked = r })
  const gate = new Promise<void>(r => { release = r })
  const { w, clock, start } = world(on, async () => { asked(); await gate })
  await start($)
  const typed = type($)
  await reached
  await $.classic.SessionStart({ source: 'resume' })
  release()
  await typed
  await clock.advance(5_000)
  expect(w.clears).toBe(0)
})

test('SCR-7 the command and its notice are there when the log command is refused', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  w.failLog = true
  await start($)
  expect(w.names).toContain('sos-clear')
  const r = await $.classic.SessionStart({ source: 'startup' })
  expect(r.additionalContext).toHaveLength(1)
  await type($)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
})

// Third review: a store that fails must not make the command say one thing and do another.
test('SCR-8 the clear goes on as said when the store refuses the tidy-up', async ($: any, on: any) => {
  const { w, clock, start } = world(on, async () => { throw new Error('store is read-only') })
  await start($)
  expect((await type($)).text).toContain('비울게')
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
  expect(w.toasts).toEqual([])
})
