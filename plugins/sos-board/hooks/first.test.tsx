// What the first screen shows before anything is pressed: the three state marks and the "정해 줘" card.
// They hold the behaviour #98 shipped, so splitting view.tsx (T0) cannot change it unseen.
import { expect, test } from 'claude-code/testing'
import { EMPTY_BOARD, afterReply, hasAnswered } from './board'
import { ABOUT } from './explain'
import { ASK, BLOCK, LINE, PANE, finish, reply, sosSettings, start, texts, world } from './world'

const pulses = async (ui: any) => (await ui.findAll({ type: 'Client' })).filter((c: any) => String(c.key).startsWith('pulse'))
const dots = async (ui: any) => (await ui.findAll({ type: 'Text' })).filter((t: any) => t.text === '●')
const button = (ui: any, key: string) => ui.find({ type: 'Button', key })

test('TC-001-1 the three states differ in color and shape', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, reply([ASK]))
  let ui = await $.ui.mount(PANE)
  expect(await pulses(ui)).toHaveLength(0)
  const rest = await dots(ui)
  expect(rest.length).toBeGreaterThan(0)
  for (const t of rest) expect(t.props.color).toBe('#8b949e')
  await ui.unmount()
  await finish($, BLOCK)
  ui = await $.ui.mount(PANE)
  const asking = await pulses(ui)
  expect(asking).toHaveLength(2)
  for (const c of asking) expect(c.props.props).toEqual({ color: '#e8710a', mark: '?', isTerminal: false })
  await ui.unmount()
  await $.turn.start({ text: '응', turnId: 't2' })
  ui = await $.ui.mount(PANE)
  const running = await pulses(ui)
  expect(running).toHaveLength(1)
  expect(running[0].props.props).toEqual({ color: '#3b82f6', mark: '●', isTerminal: false })
  await ui.unmount()
})

test('TC-001-2 surfaces without a client module draw a still mark', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, reply([ASK]))
  await $.turn.start({ text: '응', turnId: 't2' })
  for (const surface of ['mobile', 'vscode']) {
    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await ui.findAll({ type: 'Client' })).toHaveLength(0)
    expect((await dots(ui)).length).toBeGreaterThan(0)
    await ui.unmount()
  }
})

test('TC-002-1 a decision block asks with a button per option', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, BLOCK)
  const ui = await $.ui.mount(PANE)
  expect(await texts(ui)).toContain('정해 줘')
  expect((await button(ui, 'answer:0')).props.variant).toBe('primary')
  expect((await button(ui, 'answer:1')).props.variant).not.toBe('primary')
  expect(await button(ui, 'answer:2')).toBeUndefined()
  await ui.unmount()
})

test('TC-002-2 a plan that asks to go on has one button', async ($: any, on: any) => {
  world(on)
  await start($)
  const plan = `${LINE}\n\n내가 이해한 대로라면 패널을 나누는 거야.\n\n이대로 진행할까?`
  await finish($, plan)
  const ui = await $.ui.mount(PANE)
  expect(await texts(ui)).toContain('정해 줘')
  expect(await button(ui, 'answer:0')).toBeDefined()
  expect(await button(ui, 'answer:1')).toBeUndefined()
  await ui.unmount()
})

test('TC-002-3 a reply closing on a question asks with no buttons', async ($: any, on: any) => {
  world(on)
  await start($)
  const closing = reply([ASK]).replace('본문이야.', '두 가지 길이 있어.\n\n어느 쪽이 좋아?\n\n상태: 커밋 ✗')
  await finish($, closing)
  const ui = await $.ui.mount(PANE)
  const all = await texts(ui)
  expect(all).toContain('정해 줘')
  expect(all).toContain('어느 쪽이 좋아?')
  expect(await button(ui, 'answer:0')).toBeUndefined()
  await ui.unmount()
})

test('TC-002-4 a question mark in a task line or a fence asks nothing', async ($: any, on: any) => {
  world(on)
  await start($)
  const quiet = reply(['지금 — 이걸 할까? 다시 보기 (사용자)']).replace('본문이야.', '본문이야.\n\n```\nwhy?\n```')
  await finish($, quiet)
  const ui = await $.ui.mount(PANE)
  expect(await texts(ui)).not.toContain('정해 줘')
  await ui.unmount()
})

test('TC-002-5 nothing is asked while a turn runs', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, BLOCK)
  await $.turn.start({ text: '다른 얘기', turnId: 't2' })
  const ui = await $.ui.mount(PANE)
  expect(await texts(ui)).not.toContain('정해 줘')
  await ui.unmount()
})

// ---- T3: the first screen holds this conversation alone; the past goes to the map screen ----

const MINE_A = '지금 — 맥에서 설정 다시 읽기 (사용자)'
const MOD = '지금 — sos mod 작업 이어 가기 (진행 중) — `/clear` 뒤에 시작'
const PULL = '지금 — 리눅스에서 `git pull` 뒤 import 하기 (사용자)'
const OLD = '날짜 없음 — 옛 목록의 일 그대로 두기 (보류)'
const sessionOf = (id: string, items: string[]) => `<!-- open-tasks:session id=${id} saved=2026-12-22T14:54:56+09:00 -->
### 세션 ${id.slice(0, 8)} · 저장

열린 작업 (이 세션)
${items.map((t, i) => `  ${i + 1}. ${t}`).join('\n')}`
const handoffOf = (...sessions: string[]) => `# HANDOFF\n\n<!-- open-tasks:start -->\n\n${sessions.join('\n\n')}\n\n<!-- open-tasks:end -->\n`
const AAAA = 'aaaa1111-1111-2222-3333-444455556666'
const BBBB = 'bbbb2222-1111-2222-3333-444455556666'
const TWO = handoffOf(sessionOf(AAAA, [MOD, PULL]), sessionOf(BBBB, [OLD]))
const textList = async (ui: any) => (await ui.findAll({ type: 'Text' })).map((t: any) => String(t.text))
const openMap = async (ui: any) => { if (await button(ui, 'open:map')) await ui.press({ key: 'open:map' }) }
const mineOf = (n: number) => Array.from({ length: n }, (_, i) => `지금 — 내 일 ${i + 1}번 하기 (사용자)`)

test('TC-013-1 what is mine is titled 이 대화에서 내가 할 일 with its count', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, reply([ASK, MINE_A, '12-30 — 나중 일 (예정)']))
  const ui = await $.ui.mount(PANE)
  expect(await texts(ui)).toContain('이 대화에서 내가 할 일  2')
  await ui.unmount()
})

test('TC-013-2 three of mine show and a fourth waits behind a press', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, reply(mineOf(3)))
  let ui = await $.ui.mount(PANE)
  expect(await texts(ui)).not.toContain('더 보기')
  await ui.unmount()
  await finish($, reply(mineOf(4)))
  ui = await $.ui.mount(PANE)
  expect(await texts(ui)).not.toContain('내 일 4번 하기')
  expect(await texts(ui)).toContain('1개 더 보기')
  await ui.press({ key: 'mine:more' })
  expect(await texts(ui)).toContain('내 일 4번 하기')
  await ui.unmount()
})

test('TC-013-3 with nothing of mine there is no such group', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, reply(['12-30 — 나중 일 (예정)']))
  const ui = await $.ui.mount(PANE)
  expect(await texts(ui)).not.toContain('이 대화에서 내가 할 일')
  await ui.unmount()
})

test('TC-013-4 the old title is gone and person_words count as mine', { options: { person_words: '팀장' } }, async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, reply([ASK, MINE_A, '12-30 — 나중 일 (예정)', '지금 — 보고서 검토 (팀장)']))
  const ui = await $.ui.mount(PANE)
  const all = await texts(ui)
  expect(all).not.toContain('내 차례')
  expect(all).toContain('이 대화에서 내가 할 일  3')
  await ui.unmount()
})

test('TC-014-1 the first screen holds this conversation\'s tasks alone', async ($: any, on: any) => {
  world(on, { handoff: TWO })
  await start($)
  await finish($, reply([ASK]))
  const ui = await $.ui.mount(PANE)
  const all = await texts(ui)
  for (const word of ['저장된 열린 작업', 'sos mod 작업 이어 가기', '세션 aaaa1111']) expect(all).not.toContain(word)
  await ui.unmount()
})

const LAST = '직전 대화가 남긴 일'
const clear = ($: any) => $.session.end({ reason: 'clear', sessionId: 's1', resume: {} })

// Turned over by D-28 (2026-12-26): before the first reply the last conversation's tasks are on the first screen.
test('TC-014-2 before the first reply the first screen shows what the last conversation left', async ($: any, on: any) => {
  world(on, { handoff: TWO })
  await start($)
  const ui = await $.ui.mount(PANE)
  const all = await texts(ui)
  for (const word of [`${LAST}  2`, '세션 aaaa1111 · 12-22 14:54 저장', 'sos mod 작업 이어 가기', '리눅스에서 git pull 뒤 import 하기', '작업 답이 오면']) expect(all).toContain(word)
  for (const word of ['저장된 열린 작업', '세션 bbbb2222', '옛 목록의 일 그대로 두기']) expect(all).not.toContain(word)
  await ui.unmount()
})

test('TC-014-3 a reply with no list ends it too', async ($: any, on: any) => {
  world(on, { handoff: TWO })
  await start($)
  await finish($, '안녕, 무엇을 할까')
  const ui = await $.ui.mount(PANE)
  const all = await texts(ui)
  for (const word of [LAST, 'sos mod 작업 이어 가기', '세션 aaaa1111']) expect(all).not.toContain(word)
  await ui.unmount()
})

test('TC-014-4 with no past section the screen is as before', async ($: any, on: any) => {
  const opts: any = {}
  world(on, opts)
  for (const handoff of [undefined, handoffOf(sessionOf('s1', [MOD]))]) {
    opts.handoff = handoff
    await start($)
    const ui = await $.ui.mount(PANE)
    const all = await texts(ui)
    expect(all).not.toContain(LAST)
    expect(all).not.toContain('sos mod 작업 이어 가기')
    expect(all).toContain('작업 답이 오면')
    await ui.unmount()
  }
})

test('TC-014-5 a task the clear carried over is drawn once', async ($: any, on: any) => {
  const opts: any = {}
  world(on, opts)
  await start($)
  await finish($, reply([PULL]))
  await clear($)
  for (const [items, isShown] of [[[PULL, MOD], true], [[PULL], false]] as const) {
    opts.handoff = handoffOf(sessionOf(AAAA, [...items]), sessionOf(BBBB, [OLD]))
    await start($)
    const ui = await $.ui.mount(PANE)
    const all = await texts(ui)
    expect(all.split('리눅스에서 git pull 뒤 import 하기').length - 1).toBe(1)
    expect(all.includes(`${LAST}  1`)).toBe(isShown)
    expect(all.includes('sos mod 작업 이어 가기')).toBe(isShown)
    expect(all).not.toContain('옛 목록의 일 그대로 두기')
    await ui.unmount()
  }
})

test('TC-014-6 a list saved after the start still comes up', async ($: any, on: any) => {
  const opts: any = { handoff: handoffOf(sessionOf(BBBB, [OLD])) }
  world(on, opts)
  await start($)
  await opts.clock.advance(1000)
  opts.handoff = TWO
  await opts.clock.advance(1000)
  const ui = await $.ui.mount(PANE)
  const all = await texts(ui)
  expect(all).toContain('sos mod 작업 이어 가기')
  expect(all).not.toContain('옛 목록의 일 그대로 두기')
  await ui.unmount()
})

test('TC-014-7 the reading again stops', async ($: any, on: any) => {
  const opts: any = { handoff: TWO }
  world(on, opts)
  await start($)
  const first = opts.reads
  await opts.clock.advance(60_000)
  expect(opts.reads - first).toBe(15)
  // A second start while the first still reads again takes its place: one read per period, not two.
  await start($)
  await start($)
  const twice = opts.reads
  await opts.clock.advance(2000)
  expect(opts.reads - twice).toBe(1)
  await finish($, reply([ASK]))
  const answered = opts.reads
  await opts.clock.advance(60_000)
  expect(opts.reads).toBe(answered)
})

test('TC-014-8 /fold reads the list again and a task opens as saved', async ($: any, on: any) => {
  const opts: any = {}
  world(on, opts)
  await start($)
  opts.handoff = TWO
  await $.command.run({ command: 'fold', args: '' })
  const ui = await $.ui.mount(PANE)
  expect(await texts(ui)).toContain(`${LAST}  2`)
  await ui.press({ key: 'saved:0:sos mod 작업 이어 가기' })
  expect(await texts(ui)).toContain('HANDOFF 에 저장됨')
  await ui.press({ key: 'back' })
  expect(await texts(ui)).toContain(`${LAST}  2`)
  await ui.unmount()
})

test('TC-014-9 a board kept before this field counts as answered', async ($: any, on: any) => {
  const { answered: _, ...old } = afterReply(EMPTY_BOARD, reply([ASK])) as any
  expect([old, { ...old, tasks: [] }, { ...old, context: null }, { ...old, context: null, tasks: [] }].map(hasAnswered)).toEqual([true, true, true, false])
  world(on, { handoff: TWO, store: { 'board:s1': { shape: 'board-2', board: old } } })
  await start($)
  await finish($, '', { reason: 'aborted', isAborted: true }) // a turn stopped before any words takes nothing back
  const ui = await $.ui.mount(PANE)
  const all = await texts(ui)
  expect(all).toContain('패널을 만들지 정하기')
  expect(all).not.toContain(LAST)
  await ui.unmount()
})

test('TC-014-10 a slow read never puts an older list back', async ($: any, on: any) => {
  const opts: any = { handoff: handoffOf(sessionOf(BBBB, [OLD])) }
  world(on, opts)
  await start($)
  opts.hold = 3000
  await opts.clock.advance(2000) // this read holds the old list until 5s
  opts.hold = undefined
  opts.handoff = TWO
  await opts.clock.advance(2000)
  await opts.clock.advance(1500)
  const ui = await $.ui.mount(PANE)
  const all = await texts(ui)
  expect(all).toContain('sos mod 작업 이어 가기')
  expect(all).not.toContain('옛 목록의 일 그대로 두기')
  await ui.unmount()
})

test('TC-015-1 the first screen runs from what waits for an answer down to the map link', async ($: any, on: any) => {
  world(on, { settings: sosSettings({ restate_gate: false, context_guard_pct: 0 }), handoff: handoffOf(sessionOf(AAAA, [OLD])) })
  on('tool.call', () => ({ result: {} }))
  await start($)
  await $.tool.call({ tool: 'mcp__ccd_turn__update_plan', items: [{ content: '읽기', status: 'in_progress' }, { content: '쓰기', status: 'pending' }] })
  await $.tool.call({ tool: 'mcp__ccd_turn__update_plan', advance: true })
  await finish($, BLOCK.replace(`  1. ${ASK}`, `  1. ${MINE_A}`))
  const ui = await $.ui.mount(PANE)
  // A title's sentence (explain.tsx) is in the tree on the desktop, hidden until the pointer is on it: it is no row.
  const lines = (await textList(ui)).filter(t => !(Object.values(ABOUT) as string[]).includes(t))
  const at = (head: string) => lines.findIndex(t => t.startsWith(head))
  const order = ['컨텍스트', '되짚기 꺼짐', '정해 줘', '이 대화에서 내가 할 일', '지금', '예정', '완료', '결정 모아 보기', '설정', '작업 지도 · 지난 대화 1개']
  for (const head of order) expect(at(head)).toBeGreaterThan(-1)
  expect(order.map(at)).toEqual([...order.map(at)].sort((a, b) => a - b))
  await ui.unmount()
})

test('TC-015-2 the empty note stands where 지금 would', async ($: any, on: any) => {
  world(on)
  await start($)
  const ui = await $.ui.mount(PANE)
  const lines = await textList(ui)
  const note = lines.findIndex(t => t.startsWith('작업 답이 오면 여기에 지금 하는 일을 보여 줄게'))
  expect(note).toBeGreaterThan(-1)
  expect(note).toBeLessThan(lines.findIndex(t => t.startsWith('결정 모아 보기')))
  await ui.unmount()
})

test('TC-015-3 what the last conversation left stands above 지금', async ($: any, on: any) => {
  const opts: any = {}
  world(on, opts)
  await start($)
  await finish($, reply([MINE_A]))
  await clear($)
  opts.handoff = TWO
  await start($)
  const ui = await $.ui.mount(PANE)
  const lines = (await textList(ui)).filter(t => !(Object.values(ABOUT) as string[]).includes(t))
  const order = ['이 대화에서 내가 할 일', LAST, '지금'].map(head => lines.findIndex(t => t.startsWith(head)))
  expect(order[0]).toBeGreaterThan(-1)
  expect(order).toEqual([...order].sort((x, y) => x - y))
  await ui.unmount()
})

test('TC-016-1 the last row links to the map with the count of past conversations', async ($: any, on: any) => {
  world(on, { handoff: TWO })
  await start($)
  await finish($, reply([ASK]))
  const ui = await $.ui.mount(PANE)
  const buttons = await ui.findAll({ type: 'Button' })
  expect(buttons[buttons.length - 1]?.key).toBe('open:map')
  const lines = await textList(ui)
  const at = lines.findIndex(t => t === '작업 지도 · 지난 대화 2개')
  expect(at).toBeGreaterThan(-1)
  expect(lines[at + 1]).toBe('›')
  await ui.unmount()
})

test('TC-016-2 without a handoff file the link counts none', async ($: any, on: any) => {
  world(on)
  await start($)
  const ui = await $.ui.mount(PANE)
  expect(await texts(ui)).toContain('작업 지도 · 지난 대화 0개')
  await ui.unmount()
})

test('TC-016-3 this conversation\'s own section is not a past one, an older block is one', async ($: any, on: any) => {
  const opts: any = { handoff: handoffOf(sessionOf('s1', [MOD]), sessionOf(BBBB, [OLD])) }
  world(on, opts)
  await start($)
  let ui = await $.ui.mount(PANE)
  expect(await texts(ui)).toContain('작업 지도 · 지난 대화 1개')
  await ui.unmount()
  opts.handoff = '<!-- open-tasks:start -->\n열린 작업 (이 세션)\n  1. 예전 모양 (결정 대기)\n<!-- open-tasks:end -->'
  await $.turn.start({ text: '다시', turnId: 't2' })
  ui = await $.ui.mount(PANE)
  expect(await texts(ui)).toContain('작업 지도 · 지난 대화 1개')
  await ui.press({ key: 'open:map' })
  expect(await texts(ui)).toContain('예전 모양')
  await ui.unmount()
})

test('TC-016-4 a press opens the map and one more leads back', async ($: any, on: any) => {
  world(on, { handoff: TWO })
  await start($)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'open:map' })
  let all = await texts(ui)
  expect(all).toContain('작업 지도')
  expect(all).toContain('‹ 목록')
  await ui.press({ key: 'back' })
  all = await texts(ui)
  expect(all).toContain('결정 모아 보기')
  await ui.unmount()
})

test('TC-016-5 the link is there before any reply', async ($: any, on: any) => {
  world(on)
  await start($)
  const ui = await $.ui.mount(PANE)
  expect(await button(ui, 'open:map')).toBeDefined()
  await ui.unmount()
})

test('TC-017-1 the map screen lists the saved open tasks once each under their session', async ($: any, on: any) => {
  world(on, { handoff: handoffOf(sessionOf(AAAA, [MOD, PULL]), sessionOf(BBBB, [PULL, OLD])) })
  await start($)
  await finish($, reply(['지금 — sos mod 작업 이어 가기 (결정 대기)']))
  const ui = await $.ui.mount(PANE)
  await openMap(ui)
  const all = await texts(ui)
  expect(all).toContain('저장된 열린 작업  2')
  expect(all).toContain('세션 aaaa1111')
  expect(all).toContain('세션 bbbb2222')
  expect(all.split('리눅스에서 git pull 뒤 import 하기').length - 1).toBe(1)
  expect(all).not.toContain('sos mod 작업 이어 가기')
  // The newer section keeps the repeated task: it sits between the two labels.
  const [a, t, b] = ['세션 aaaa1111', '리눅스에서 git pull 뒤 import 하기', '세션 bbbb2222'].map(w => all.indexOf(w))
  expect(a < (t ?? 0) && (t ?? 0) < (b ?? 0)).toBe(true)
  await ui.unmount()
})

test('TC-017-2 the saved list folds and stays folded', async ($: any, on: any) => {
  world(on, { handoff: TWO })
  await start($)
  let ui = await $.ui.mount(PANE)
  await openMap(ui)
  await ui.press({ key: 'group:saved' })
  expect(await texts(ui)).not.toContain('sos mod 작업 이어 가기')
  await ui.unmount()
  ui = await $.ui.mount(PANE)
  await openMap(ui)
  expect(await texts(ui)).not.toContain('sos mod 작업 이어 가기')
  await ui.press({ key: 'group:saved' })
  expect(await texts(ui)).toContain('sos mod 작업 이어 가기')
  await ui.unmount()
})

test('TC-017-3 a saved task opens on its own screen as saved', async ($: any, on: any) => {
  world(on, { handoff: TWO })
  await start($)
  const ui = await $.ui.mount(PANE)
  await openMap(ui)
  await ui.press({ key: 'saved:0:sos mod 작업 이어 가기' })
  const all = await texts(ui)
  expect(all).toContain('HANDOFF 에 저장됨')
  expect(all).not.toContain('목록에서 빠짐')
  await ui.unmount()
})

test('TC-017-4 with nothing saved the map says so', async ($: any, on: any) => {
  world(on)
  await start($)
  const ui = await $.ui.mount(PANE)
  await openMap(ui)
  const all = await texts(ui)
  expect(all).toContain('지난 대화가 저장한 일이 없어')
  expect(all).not.toContain('저장된 열린 작업')
  await ui.unmount()
})

test('TC-017-5 the saved list is read again as a turn starts', async ($: any, on: any) => {
  const opts: any = { handoff: handoffOf(sessionOf('dddd4444-1', [OLD])) }
  world(on, opts)
  await start($)
  opts.handoff = TWO
  await $.session.end({ reason: 'clear', sessionId: 's1', resume: {} })
  await $.turn.start({ text: '이어서', turnId: 't2' })
  const ui = await $.ui.mount(PANE)
  await openMap(ui)
  expect(await texts(ui)).toContain('sos mod 작업 이어 가기')
  await ui.unmount()
})

// Review of PR #108: the fold of the saved list outlives the conversation, and a saved task keeps its saved state
// even when its name is the name of the task in hand.
test('TC-017-2 the saved list stays folded in the next conversation', async ($: any, on: any) => {
  world(on, { handoff: TWO })
  await start($)
  let ui = await $.ui.mount(PANE)
  await openMap(ui)
  await ui.press({ key: 'group:saved' })
  await ui.unmount()
  await $.session.end({ reason: 'clear', sessionId: 's1', resume: {} })
  await start($)
  ui = await $.ui.mount(PANE)
  await openMap(ui)
  // The list is there and folded, not missing: its title stands, and a press shows the task again.
  expect(await texts(ui)).toContain('저장된 열린 작업  3')
  expect(await texts(ui)).not.toContain('sos mod 작업 이어 가기')
  await ui.press({ key: 'group:saved' })
  expect(await texts(ui)).toContain('sos mod 작업 이어 가기')
  await ui.unmount()
})

test('TC-017-3 a saved task named as the task in hand opens as saved', async ($: any, on: any) => {
  world(on, { handoff: TWO })
  await start($)
  await finish($, reply([ASK], '▶ [맥 · my-app] 작업: sos mod 작업 이어 가기 — 시작 (남은 것: 확인)'))
  const ui = await $.ui.mount(PANE)
  await openMap(ui)
  await ui.press({ key: 'saved:0:sos mod 작업 이어 가기' })
  expect(await texts(ui)).toContain('HANDOFF 에 저장됨')
  await ui.unmount()
})
