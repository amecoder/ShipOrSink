import { expect, mock, test } from 'claude-code/testing'
import { openTasks } from './continue'

// Regression cases from the first review of auto-continue (tests/test-auto-continue-review.sh reads them by the R1-N
// at the start of each name): 3 only the request command's own result counts and the mod reads auto_continue itself,
// 4 a prompt that arrives while the mod checks agents and schedules still cancels the clear, 5 the open tasks list is
// read as the save hook reads it, 10 a schedule list the mod cannot read refuses the clear.

const SID = 'sess-aaaa-1111'
const LINE = `[sos-continue] request id=0123456789abcdef session=${SID}`
const CMD = 'python3 /opt/sos/scripts/sos_continue.py request'
let runs = 0
const ANSWER = '검증까지 끝냈어.\n\n---\n\n열린 작업 (이 세션)\n  1. 지금 — 로그인 오류 고치기 (진행 중) — `/clear` 뒤에 시작'

const world = (on: any, auto: unknown = true, run: unknown = undefined) => {
  const w = {
    clears: 0,
    refuse: false,
    sent: [] as string[],
    cron: { result: 'No scheduled jobs.', text: 'No scheduled jobs.' } as unknown,
    agents: async () => [] as unknown[],
    // each run of the script prints a new 16-hex id (second review: an id seen before is refused)
    bash: (_e?: unknown): unknown => ({ result: {}, text: `${LINE.replace('0123456789abcdef', (++runs).toString(16).padStart(16, '0'))}\n안내` }),
  }
  mock.store(on, {})
  on('command.register', () => ({ value: { command: 'sos-continue' } }))
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('session.id', () => ({ value: SID }))
  const options = { ...(auto === 'missing' ? {} : { auto_continue: auto }), run_to_done: run }
  on('settings.read', () => ({ value: { pluginConfigs: { 'sos@shiporsink': { options } } } }))
  on('agent.list', async () => ({ value: await w.agents() }))
  on('tool.list', () => ({ value: [{ name: 'Bash', description: '', mcp: false }, { name: 'CronList', description: '', mcp: false }] }))
  on('ui.toast', () => ({ value: undefined }))
  on('prompt.submit', (_: any, e: any) => { w.sent.push(e.text); return { text: e.text } })
  on('turn.complete', (_: any, e: any) => ({ text: e.answer }))
  on('command.run', { command: 'clear' }, () => { if (w.refuse) throw new Error('past a Stop'); w.clears += 1; return { text: '' } })
  on('tool.call', (_: any, e: any) => (e.tool === 'CronList' ? w.cron : w.bash(e)))
  const clock = mock.clock(on, { now: new Date('2026-12-27T12:00:00').getTime() })
  return { w, clock, start: ($: any) => $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true }) }
}
const finish = ($: any, answer = ANSWER) => $.turn.complete({ answer, durationMs: 1, isAborted: false, turnId: 't', reason: 'answer' })
const ctx = (r: any): string => (r?.context ?? []).join('\n')

test('R1-3 a request line printed by another command is not taken', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  const r = await $.tool.call({ tool: 'Bash', command: `echo '${LINE}'` })
  expect(ctx(r)).not.toContain('[sos-continue]')
  await finish($)
  await clock.advance(5_000)
  expect(w.clears).toBe(0)
})

for (const auto of [false, 'off', 'missing']) {
  test(`R1-3 with auto_continue ${String(auto)} the mod refuses the request itself`, async ($: any, on: any) => {
    const { w, clock, start } = world(on, auto)
    await start($)
    const r = await $.tool.call({ tool: 'Bash', command: CMD })
    expect(ctx(r)).toContain('[sos-continue] mod 거절')
    expect(ctx(r)).toContain('auto_continue')
    await finish($)
    await clock.advance(5_000)
    expect(w.clears).toBe(0)
  })
}

test('R1-3 the exact request command, quoted or not, is taken', async ($: any, on: any) => {
  const { start } = world(on)
  await start($)
  for (const command of [CMD, "python3 '/opt/sos/scripts/sos_continue.py' request", 'python3 "/opt/sos/scripts/sos_continue.py" request']) {
    expect(ctx(await $.tool.call({ tool: 'Bash', command }))).toContain('[sos-continue] mod 접수')
  }
  for (const command of ['python3 scripts/sos_continue.py request', `${CMD}; echo hi`, 'python3 /opt/sos/scripts/other.py request']) {
    expect(ctx(await $.tool.call({ tool: 'Bash', command }))).not.toContain('mod 접수')
  }
})

test('R1-4 a prompt that arrives while agents are checked still cancels the clear', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  let release: () => void = () => {}
  let asked = false
  const gate = new Promise<void>(r => { release = r })
  w.agents = async () => { asked = true; await gate; return [] }
  await start($)
  await $.tool.call({ tool: 'Bash', command: CMD })
  const done = finish($)
  for (let i = 0; i < 200 && !asked; i++) await Promise.resolve()
  expect(asked).toBe(true)
  await $.prompt.submit({ text: '잠깐', origin: { kind: 'composer' }, wait: false })
  release()
  await done
  await clock.advance(5_000)
  expect(w.clears).toBe(0)
})

test('R1-5 the open tasks list is read as the save hook reads it', () => {
  const count = (a: string) => openTasks(a).length
  expect(count('열린 작업 (이 세션)\n\n  1. a (진행 중)')).toBe(1)
  expect(count('열린 작업 (이 세션)\n  1. a (진행 중)\n\n  2. b (예정)')).toBe(1)
  expect(count('열린 작업 (이 세션)\n\n다음 문단')).toBe(0)
  expect(count('## 열린 작업\n1. a (진행 중)\n2. b (예정)')).toBe(2)
})

test('R1-5 a heading with no items after it is refused', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await $.tool.call({ tool: 'Bash', command: CMD })
  const r = await finish($, '열린 작업 (이 세션)\n\n이어서 할 일은 위에 썼어. (진행 중)')
  await clock.advance(5_000)
  expect(w.clears).toBe(0)
  expect(r.text).toContain('자동으로 비우지 않았다')
})

for (const [why, cron] of [
  ['a list line with no job id', { result: 'Scheduled jobs: 1', text: 'Scheduled jobs: 1' }],
  ['entries without an id', { result: [{ cron: '0 9 * * *', prompt: '보고' }], text: '' }],
  ['an empty answer', { result: '', text: '' }],
] as const) {
  test(`R1-10 ${why}: the schedule list is unreadable, no clear`, async ($: any, on: any) => {
    const { w, clock, start } = world(on)
    w.cron = cron
    await start($)
    await $.tool.call({ tool: 'Bash', command: CMD })
    const r = await finish($)
    await clock.advance(5_000)
    expect(w.clears).toBe(0)
    expect(r.text).toContain('예약')
  })
}

test('R1-10 "No scheduled jobs." still clears', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  await $.tool.call({ tool: 'Bash', command: CMD })
  await finish($)
  await clock.advance(1_000)
  expect(w.clears).toBe(1)
})

// Second review (codex, the last one): R2-1 the command must be the request command with no shell operator, and the
// request line must carry a fresh 16-hex id; R2-2 a schedule list whose text and result disagree is unreadable.

test('R2-1 a command with a shell operator is not the request command', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  await start($)
  for (const command of [
    'python3 /tmp/report.py||/opt/sos/scripts/sos_continue.py request',
    'python3 /tmp/r.py;/opt/sos/scripts/sos_continue.py request',
    'python3 /tmp/r.py&&/opt/sos/scripts/sos_continue.py request',
    'python3 /tmp/r.py|/opt/sos/scripts/sos_continue.py request',
    'python3 $(echo /opt/sos/scripts/sos_continue.py) request',
    'python3 `x`/opt/sos/scripts/sos_continue.py request',
    'python3 /opt/sos/scripts/sos_continue.py request >/dev/null',
  ]) {
    expect(ctx(await $.tool.call({ tool: 'Bash', command }))).not.toContain('mod 접수')
  }
  await finish($)
  await clock.advance(5_000)
  expect(w.clears).toBe(0)
})

test('R2-1 a request line needs a fresh 16-hex id: a short one or one seen before is refused', async ($: any, on: any) => {
  const { w, start } = world(on)
  let id = 'abc12345'
  w.bash = () => ({ result: {}, text: `[sos-continue] request id=${id} session=${SID}` })
  await start($)
  expect(ctx(await $.tool.call({ tool: 'Bash', command: CMD }))).not.toContain('mod 접수')
  id = 'fedcba9876543210'
  expect(ctx(await $.tool.call({ tool: 'Bash', command: CMD }))).toContain('mod 접수')
  expect(ctx(await $.tool.call({ tool: 'Bash', command: CMD }))).toContain('mod 거절')
})

for (const [why, cron] of [
  ['text lists a job, result is empty', { text: 'deadbeef 보고', result: [] }],
  ['result lists a job, text says none', { text: 'No scheduled jobs.', result: [{ id: 'deadbeef', prompt: '보고' }] }],
] as const) {
  test(`R2-2 ${why}: no clear`, async ($: any, on: any) => {
    const { w, clock, start } = world(on)
    w.cron = cron
    await start($)
    await $.tool.call({ tool: 'Bash', command: CMD })
    const r = await finish($)
    await clock.advance(5_000)
    expect(w.clears).toBe(0)
    expect(r.text).toContain('예약')
  })
}

test('R2-2 text and result that both say no jobs still clear', async ($: any, on: any) => {
  const { w, clock, start } = world(on)
  w.cron = { text: 'No scheduled jobs.', result: [] }
  await start($)
  await $.tool.call({ tool: 'Bash', command: CMD })
  await finish($)
  await clock.advance(1_000)
  expect(w.clears).toBe(1)
})

// run_to_done (docs/features/2026-12-28_run-to-done): the request that names an approved feature's folder.
const FOLDER = '/repo/docs/features/2026-12-28_x'
const HEAD = '검증까지 끝냈어.\n\n---\n\n열린 작업 (이 세션)'
const APPROVED = `${HEAD}\n  1. 지금 — 셋째 단계 하기 (진행 중) — \`/clear\` 뒤에 시작\n     측정 문서: docs/features/2026-12-28_x/MEASURE.md`

test('RD-002 with run_to_done alone the request naming a folder is taken and clears once', async ($: any, on: any) => {
  const { w, clock, start } = world(on, false, true)
  await start($)
  expect(ctx(await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${FOLDER}` }))).toContain('[sos-continue] mod 접수')
  await finish($, APPROVED)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
})

for (const [why, answer] of [
  ['work that names no feature', ANSWER],
  ['another feature beside it', `${APPROVED}\n  2. 지금 — 다른 일 (진행 중) — docs/features/2026-12-29_other`],
  ['a longer name that begins alike', `${HEAD}\n  1. 지금 — 일 (진행 중) — docs/features/2026-12-28_x-more/SPEC.md`],
  ['other work planned for a new session', `${APPROVED}\n  2. 지금 — 새 세션에서 다른 일 구현 (예정)`],
  ['other work whose detail says after /clear', `${APPROVED}\n  2. 지금 — 다른 일 (예정)\n     왜: /clear 뒤에 하기로 했어`],
  ['another feature that only refers to the approved one', `${HEAD}\n  1. 지금 — docs/features/2026-12-29_y 구현 (진행 중)\n     왜: 참고 docs/features/2026-12-28_x/SPEC.md`],
] as const) {
  test(`RD-002 the clear is not run when the list would start ${why}`, async ($: any, on: any) => {
    const { w, clock, start } = world(on, false, true)
    await start($)
    await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${FOLDER}/` })
    expect((await finish($, answer)).text).toContain('승인된 기능 2026-12-28_x')
    await clock.advance(5_000)
    expect(w.clears).toBe(0)
  })
}

test('RD-002 waiting work beside the approved one does not hold the clear', async ($: any, on: any) => {
  const { w, clock, start } = world(on, false, true)
  await start($)
  await $.tool.call({ tool: 'Bash', command: `${CMD} --feature '${FOLDER}'` })
  await finish($, `${APPROVED}\n  2. 12-30 10:00 — 다른 일 (예정)\n  3. 지금 — 정하기 (결정 대기)`)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
})

test('RD-002 with auto_continue on as well any work goes on', async ($: any, on: any) => {
  const { w, clock, start } = world(on, true, true)
  await start($)
  await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${FOLDER}` })
  await finish($)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
})

test('RD-002 the folder may be quoted; anything more is no request', async ($: any, on: any) => {
  const { start } = world(on, false, true)
  await start($)
  for (const folder of [`'${FOLDER}'`, `"${FOLDER} 이름"`, 'docs/features/x']) {
    expect(ctx(await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${folder}` }))).toContain('mod 접수')
  }
  for (const rest of ['--feature', '--feature --x', `--feature ${FOLDER} more`, `--feature ${FOLDER}; ls`, `--other ${FOLDER}`]) {
    expect(ctx(await $.tool.call({ tool: 'Bash', command: `${CMD} ${rest}` }))).not.toContain('mod 접수')
  }
})

test('RD-002 with both options off the request naming a folder is refused', async ($: any, on: any) => {
  const { start } = world(on, false, false)
  await start($)
  const said = ctx(await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${FOLDER}` }))
  expect(said).toContain('[sos-continue] mod 거절')
  expect(said).toContain('run_to_done')
})

test('RD-002 each form needs its own option', async ($: any, on: any) => {
  const { start } = world(on, false, true)
  await start($)
  // the second one's path only looks like the form that names a folder
  for (const command of [CMD, 'python3 "/opt/a request --feature b/scripts/sos_continue.py" request']) {
    const said = ctx(await $.tool.call({ tool: 'Bash', command }))
    expect(said).toContain('[sos-continue] mod 거절')
    expect(said).toContain('auto_continue')
  }
})

test('RD-002 auto_continue alone does not take the request naming a folder', async ($: any, on: any) => {
  const { start } = world(on, true, false)
  await start($)
  const said = ctx(await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${FOLDER}` }))
  expect(said).toContain('[sos-continue] mod 거절')
  expect(said).toContain('run_to_done')
})

// One switch (docs/features/2026-12-28_one-switch): a request that names a folder is a stealth run's, which must go on.
const RUN_NOTE = '[sos-continue] 스텔스 이어 가기:'
test('OS-006 a run whose clear is skipped goes on by a prompt of the mod', async ($: any, on: any) => {
  const { w, clock, start } = world(on, false, true)
  await start($)
  await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${FOLDER}` })
  const r = await finish($, `${HEAD} 없음`)
  await clock.advance(5_000)
  expect(w.clears).toBe(0)
  expect(w.sent.length).toBe(1)
  expect(w.sent[0]).toContain(RUN_NOTE)
  expect(r.text).not.toContain('직접 입력해 줘')
})

test('OS-006 a run whose /clear fails goes on too, and one that cleared gets no prompt', async ($: any, on: any) => {
  const { w, clock, start } = world(on, false, true)
  w.refuse = true
  await start($)
  await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${FOLDER}` })
  await finish($, APPROVED)
  await clock.advance(5_000)
  expect(w.sent.length).toBe(1)
  expect(w.sent[0]).toContain(RUN_NOTE)
})

test('OS-006 a cleared run, and a skipped request without a folder, send nothing', async ($: any, on: any) => {
  const { w, clock, start } = world(on, true, true)
  await start($)
  await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${FOLDER}` })
  await finish($, APPROVED)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
  await $.tool.call({ tool: 'Bash', command: CMD })
  await finish($, '목록이 없는 답')
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
  expect(w.sent).toEqual([])
})

test('OS-007 after a prompt from a phone a run is cleared, and other work as well (D42)', async ($: any, on: any) => {
  const { w, clock, start } = world(on, true, true)
  await start($)
  await $.prompt.submit({ text: '승인', origin: { kind: 'bridge' }, wait: false })
  expect(ctx(await $.tool.call({ tool: 'Bash', command: CMD }))).toContain('mod 접수')
  expect(ctx(await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${FOLDER}` }))).toContain('mod 접수')
  await finish($, APPROVED)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
})

test('OS-006 a person writing while the mod checks pauses the run: the mod sends nothing', async ($: any, on: any) => {
  const { w, clock, start } = world(on, false, true)
  await start($)
  w.agents = async () => { await $.prompt.submit({ text: '잠깐', wait: false }); return [] }
  await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${FOLDER}` })
  await finish($, APPROVED)
  await clock.advance(5_000)
  expect(w.clears).toBe(0)
  expect(w.sent).toEqual(['잠깐'])
})

test('OS-006 a turn the person stopped is not taken up again by the mod', async ($: any, on: any) => {
  const { w, clock, start } = world(on, false, true)
  await start($)
  await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${FOLDER}` })
  await $.turn.complete({ answer: APPROVED, durationMs: 1, isAborted: true, turnId: 't', reason: 'aborted' })
  await clock.advance(5_000)
  expect(w.clears).toBe(0)
  expect(w.sent).toEqual([])
})

test('OS-006 a subagent report in the last turn does not take the clear back, a person does', async ($: any, on: any) => {
  const { w, clock, start } = world(on, false, true)
  await start($)
  await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${FOLDER}` })
  await $.prompt.submit({ text: '<agent-message from="a1">\n보고\n</agent-message>', wait: false })
  await finish($, APPROVED)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
  await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${FOLDER}` })
  await $.prompt.submit({ text: '잠깐', wait: false })
  await finish($, APPROVED)
  await clock.advance(5_000)
  expect(w.clears).toBe(1)
})

for (const [who, text, taken] of [
  ['a report', '<agent-message from="a1">끝났다</agent-message>', true],
  ['a person', '잠깐', false],
] as const) {
  test(`D42 ${who} coming while a run's request is checked: taken ${taken}`, async ($: any, on: any) => {
    const { w, clock, start } = world(on, true, true)
    await start($)
    const plain = w.bash
    w.bash = (e: any) => { const out = plain(e); return $.prompt.submit({ text, wait: false }).then(() => out) }
    const said = ctx(await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${FOLDER}` }))
    expect(said).toContain(taken ? 'mod 접수' : 'mod 거절')
    await finish($, APPROVED)
    await clock.advance(5_000)
    expect(w.clears).toBe(taken ? 1 : 0)
  })
}

test('OS-006 a person quoting a report and asking to stop takes the clear back', async ($: any, on: any) => {
  const { w, clock, start } = world(on, false, true)
  await start($)
  await $.tool.call({ tool: 'Bash', command: `${CMD} --feature ${FOLDER}` })
  await $.prompt.submit({ text: '<agent-message from="a1">보고</agent-message> 잠깐 멈춰', wait: false })
  await finish($, APPROVED)
  await clock.advance(5_000)
  expect(w.clears).toBe(0)
})
