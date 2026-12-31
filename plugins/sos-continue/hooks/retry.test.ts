import { expect, mock, test } from 'claude-code/testing'

// A request run together with something else is not taken (review.test.ts R2-1), but no longer in silence: the mod asks
// for the command alone (docs/features/2026-12-27_auto-continue, D41). The shapes are those seen in real conversations.

const SID = 'sess-aaaa-1111'
const CMD = 'python3 /opt/sos/scripts/sos_continue.py request'
const RETRY = '[sos-continue] mod 재시도'
const TOOK = '[sos-continue] mod 접수'
const ANSWER = '검증까지 끝냈어.\n\n---\n\n열린 작업 (이 세션)\n  1. 지금 — 로그인 오류 고치기 (진행 중) — `/clear` 뒤에 시작'
let runs = 0

const world = (on: any) => {
  const w = { clears: 0, sid: SID, isError: false, before: '' }
  mock.store(on, {})
  on('command.register', () => ({ value: { command: 'sos-continue' } }))
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('session.id', () => ({ value: SID }))
  on('env.get', () => ({ value: undefined }))
  on('settings.read', () => ({ value: { pluginConfigs: { 'sos@shiporsink': { options: { auto_continue: true, run_to_done: true } } } } }))
  on('agent.list', () => ({ value: [] }))
  on('tool.list', () => ({ value: [{ name: 'Bash', description: '', mcp: false }] }))
  on('ui.toast', () => ({ value: undefined }))
  on('prompt.submit', (_: any, e: any) => ({ text: e.text }))
  on('turn.complete', (_: any, e: any) => ({ text: e.answer }))
  on('command.run', { command: 'clear' }, () => { w.clears += 1; return { text: '' } })
  on('tool.call', () => ({
    result: {}, isError: w.isError,
    text: `앞 명령의 출력\n${w.before}[sos-continue] request id=${(++runs).toString(16).padStart(16, '0')} session=${w.sid}\n안내\nexit 0`,
  }))
  const clock = mock.clock(on, { now: new Date('2026-12-31T12:00:00').getTime() })
  return { w, clock, start: ($: any) => $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true }) }
}
const bash = ($: any, command: string, extra: Record<string, unknown> = {}) => $.tool.call({ tool: 'Bash', command, ...extra })
const finish = ($: any) => $.turn.complete({ answer: ANSWER, durationMs: 10, isAborted: false, turnId: 't1', reason: 'answer' })
const ctx = (r: any): string => (r?.context ?? []).join('\n')

for (const command of [
  `${CMD}; echo "exit $?"`,
  'python3 "/opt/sos/scripts/sos_continue.py" request; echo "exit $?"',
  `pgrep -af "vite.*5299" | head -3; ${CMD}`,
  `cd /work/app; date; stat -c '%y %n' a.ts; ${CMD}`,
  'python3 ~/.claude/plugins/sos/scripts/sos_continue.py request',
  `${CMD} 2>&1`,
  `python3\t/opt/sos/scripts/sos_continue.py request; echo ok`,
  `timeout 60 ${CMD}`,
  `env ${CMD}`,
  `${CMD}; echo "<<"`,
  `${CMD} --feature /work/docs/features/x; echo done`,
]) {
  test(`D41 asks for the command alone, and clears nothing: ${command}`, async ($: any, on: any) => {
    const { w, clock, start } = world(on)
    await start($)
    const said = ctx(await bash($, command))
    expect(said).toContain(RETRY)
    expect(said).not.toContain(TOOK)
    await finish($)
    await clock.advance(5_000)
    expect(w.clears).toBe(0)
  })
}

test('D41 the command run alone after that is taken and clears once', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  expect(ctx(await bash($, `${CMD}; echo hi`))).toContain(RETRY)
  expect(ctx(await bash($, CMD))).toContain(TOOK)
  await finish($)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
})

test('D41 a later command that fails does not hide the request', async ($: any, on: any) => {
  const { w, start } = world(on)
  w.isError = true
  await start($)
  expect(ctx(await bash($, `${CMD}; false`))).toContain(RETRY)
})

test('D41 text that only shows a request line asks for nothing', async ($: any, on: any) => {
  const { w, start } = world(on)
  await start($)
  expect(ctx(await bash($, 'cat notes.txt'))).toBe('')
  expect(ctx(await bash($, 'grep -n "sos_continue.py request" log.txt'))).toBe('')
  // review of PR 157: the words of a command, quoted or echoed, ran nothing
  expect(ctx(await bash($, `printf '${CMD}\\n[sos-continue] request'`))).toBe('')
  expect(ctx(await bash($, `printf "x\n${CMD}\n"`))).toBe('')
  expect(ctx(await bash($, `echo ${CMD}`))).toBe('')
  expect(ctx(await bash($, `cat <<EOF\n${CMD}\nEOF`))).toBe('')
  expect(ctx(await bash($, `cat <<'EOF'\n${CMD}\nEOF`))).toBe('')
  expect(ctx(await bash($, `${CMD}; echo hi`, { agentId: 'a1' }))).toBe('')
  w.sid = 'other-session'
  expect(ctx(await bash($, `${CMD}; echo hi`))).toBe('')
})

test('D41 another session\'s line printed first does not hide this one', async ($: any, on: any) => {
  const { w, start } = world(on)
  w.before = '[sos-continue] request id=ffffffffffffffff session=other-session\n'
  await start($)
  expect(ctx(await bash($, `cat old.log; ${CMD}`))).toContain(RETRY)
})

test('D41 asked once a turn: a command that can never be taken is refused the second time', async ($: any, on: any) => {
  const { start } = world(on)
  await start($)
  const command = `${CMD} --feature '/work/app (copy)/docs/features/x'`
  expect(ctx(await bash($, command))).toContain(RETRY)
  expect(ctx(await bash($, command))).toContain('[sos-continue] mod 거절')
  await finish($)
  expect(ctx(await bash($, command))).toContain(RETRY)
})
