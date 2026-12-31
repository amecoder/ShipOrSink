import { expect, mock, test } from 'claude-code/testing'

// What the mod puts out for the work board (docs/features/2027-01-01_board-running, AC-01 and AC-02): the last thing
// that came of a request to clear, and why it did not clear.

const SID = 'sess-aaaa-1111'
const CMD = 'python3 /opt/sos/scripts/sos_continue.py request'
const LIST = '열린 작업 (이 세션)\n  1. 지금 — 로그인 오류 고치기 (진행 중) — `/clear` 뒤에 시작'
let runs = 0

const world = (on: any, surface = 'desktop') => {
  const w = { put: [] as any[], refuse: false }
  mock.store(on, {})
  on('command.register', () => ({ value: { command: 'sos-continue' } }))
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('classic.SessionStart', () => ({}))
  on('session.id', () => ({ value: SID }))
  on('env.get', () => ({ value: undefined }))
  on('settings.read', () => ({ value: { pluginConfigs: { 'sos@shiporsink': { options: { auto_continue: true } } } } }))
  on('agent.list', () => ({ value: [] }))
  on('tool.list', () => ({ value: [{ name: 'Bash', description: '', mcp: false }] }))
  on('ui.toast', () => ({ value: undefined }))
  on('prompt.submit', (_: any, e: any) => ({ text: e.text }))
  on('turn.complete', (_: any, e: any) => ({ text: e.answer }))
  on('command.run', { command: 'clear' }, () => { if (w.refuse) throw new Error('past a Stop'); return { text: '' } })
  on('tool.call', () => ({ result: {}, text: `[sos-continue] request id=${(++runs).toString(16).padStart(16, '0')} session=${SID}` }))
  on('state.set', { key: 'last' }, (_: any, e: any, next: any) => { w.put.push(e.value); return next(e) })
  const clock = mock.clock(on, { now: new Date('2027-01-01T12:00:00').getTime() })
  return { w, clock, start: ($: any) => $.session.start({ cwd: '/', surface, isInteractive: true }) }
}
const bash = ($: any, command = CMD) => $.tool.call({ tool: 'Bash', command })
const finish = ($: any, answer = LIST) => $.turn.complete({ answer, durationMs: 1, isAborted: false, turnId: 't', reason: 'answer' })
const last = (w: { put: any[] }) => w.put[w.put.length - 1]

test('BR-02 the mod says it is there, and whether this is the app', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  expect(last(w)).toMatchObject({ event: 'ready', why: null, isApp: true })
})

test('BR-02 in a terminal it says so', async ($: any, on: any) => {
  const { w, start } = world(on, 'terminal')
  await start($)
  expect(last(w)).toMatchObject({ event: 'ready', isApp: false })
})

test('BR-02 taken, then cleared', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await bash($)
  expect(last(w)).toMatchObject({ event: 'accept', why: null })
  await finish($)
  await clock.advance(5_000)
  expect(last(w)).toMatchObject({ event: 'clear', why: null, at: expect.any(Number) })
})

test('BR-02 skipped: the reason', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  await bash($)
  await finish($, '목록이 없는 답')
  expect(last(w)).toMatchObject({ event: 'skip', why: '답 끝에 열린 작업 목록이 없다' })
})

test('BR-02 cancelled by new words, and refused', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  await bash($)
  await $.prompt.submit({ text: '잠깐', wait: false })
  expect(last(w)).toMatchObject({ event: 'cancel', why: '새 글이 들어왔다' })
})

test('BR-02 a clear that would not run', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  w.refuse = true
  await start($)
  await bash($)
  await finish($)
  await clock.advance(5_000)
  expect(last(w)).toMatchObject({ event: 'clear-refused', why: '비우기가 실행되지 않았다' })
})

test('BR-02 a combined command is a failure only the second time', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  await bash($, `${CMD}; echo hi`)
  expect(last(w).event).toBe('ready')
  await bash($, `${CMD}; echo hi`)
  expect(last(w)).toMatchObject({ event: 'retry', why: '요청 명령에 받을 수 없는 기호나 다른 명령이 들어 있다' })
})

test('BR-02 a new conversation starts clean', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  await bash($)
  await finish($, '목록이 없는 답')
  await $.classic.SessionStart({ hook_event_name: 'SessionStart', session_id: SID, transcript_path: '/t', cwd: '/', source: 'clear' })
  expect(last(w)).toMatchObject({ event: 'ready', why: null })
})

test('BR-02 a request heard twice does not tell a failure while the first still stands', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await bash($)
  runs -= 1 // the same id again
  await bash($)
  expect(last(w)).toMatchObject({ event: 'accept', why: null })
  await finish($)
  await clock.advance(5_000)
  expect(last(w)).toMatchObject({ event: 'clear' })
})
