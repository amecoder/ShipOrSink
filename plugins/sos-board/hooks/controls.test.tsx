import { expect, test } from 'claude-code/testing'
import { replyFor } from './log'
import { optionsFrom } from './options'
import { limitAt } from './slider'
import { BLOCK, LINE, NOON, PANE, finish, sosSettings, start, submit, texts, world } from './world'
import type { Opts } from './world'

const PLAN = `${LINE}\n\n내가 이해한 대로라면 패널을 다시 그리는 일이야.\n\n이대로 진행할까?\n\n열린 작업: 없음`
const TWO = `${BLOCK.split('\n\n열린 작업')[0]}\n\n2. 색도 정해야 해.\n\n고를 수 있는 건 아래와 같아.\n- 파랑\n- 초록\n\n내 추천은 "파랑"이야.\n- 잘 보여.`
const button = (ui: any, key: string) => ui.find({ type: 'Button', key })

// ---- answering from the pane ----

test('a decision shows its options under 지금, the recommended one filled', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, BLOCK)
  const ui = await $.ui.mount(PANE)
  const all = await texts(ui)
  for (const part of ['정해 줘', '상자가 좁아. 뺄지 정해야 해.', '답을 기다리는 중']) expect(all).toContain(part)
  expect((await button(ui, 'answer:0')).props.variant).toBe('primary')
  expect((await button(ui, 'answer:1')).props.variant).not.toBe('primary')
  expect(await button(ui, 'answer:2')).toBeUndefined()
  await ui.unmount()
})

test('a press sends the answer as the person, keeps one decision and takes the buttons away', async ($: any, on: any) => {
  const opts: Opts = { sent: [] }
  world(on, opts)
  await start($)
  await finish($, BLOCK)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'answer:0' })
  expect(opts.sent!.map(s => s.text)).toEqual(['추천대로'])
  expect(opts.sent![0]!.origin).toMatchObject({ kind: 'plugin', asUser: true })
  expect(await button(ui, 'answer:0')).toBeUndefined()
  await submit($, '응') // the next words answer nothing: the question is closed
  await ui.press({ key: 'now' })
  const all = await texts(ui)
  expect(all).toContain('결정  1')
  expect(all).toContain('다른 안: 그대로 두기')
  await ui.unmount()
})

test('another option is sent by its name', async ($: any, on: any) => {
  const opts: Opts = { sent: [] }
  world(on, opts)
  await start($)
  await finish($, BLOCK)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'answer:1' })
  expect(opts.sent!.map(s => s.text)).toEqual(['「그대로 두기」로 하자'])
  await ui.press({ key: 'now' })
  expect(await texts(ui)).toContain('다른 안: 개수 상자 빼기')
  await ui.unmount()
})

test('a plan has one button; several decisions at once have one for all the picks', async ($: any, on: any) => {
  const opts: Opts = { sent: [] }
  world(on, opts)
  await start($)
  await finish($, TWO)
  let ui = await $.ui.mount(PANE)
  expect(await button(ui, 'answer:1')).toBeUndefined()
  await ui.press({ key: 'answer:0' })
  await ui.unmount()
  await finish($, PLAN)
  ui = await $.ui.mount(PANE)
  expect(await button(ui, 'answer:1')).toBeUndefined()
  await ui.press({ key: 'answer:0' })
  expect(opts.sent!.map(s => s.text)).toEqual(['추천대로', '이대로 진행'])
  await ui.press({ key: 'now' })
  expect(await texts(ui)).toContain('결정  3')
  await ui.unmount()
})

test('a refused answer brings the buttons back and keeps no decision', async ($: any, on: any) => {
  const opts: Opts = { drop: 'no', toasts: [] }
  world(on, opts)
  await start($)
  await finish($, BLOCK)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'answer:0' })
  expect(await button(ui, 'answer:0')).toBeDefined()
  expect(opts.toasts).toHaveLength(1)
  await ui.press({ key: 'now' })
  expect(await texts(ui)).toContain('결정  0')
  await ui.unmount()
})

test('no buttons while a turn runs', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, BLOCK)
  await $.turn.start({ text: '응', turnId: 't2' })
  const ui = await $.ui.mount(PANE)
  expect(await button(ui, 'answer:0')).toBeUndefined()
  await ui.unmount()
})

test('a recommendation shorter than its option is a button of its own', () => {
  const ask = { kind: 'pick' as const, about: '', options: ['개수 상자 빼기 (숫자는 제목에)', '그대로 두기'], pick: '개수 상자 빼기', why: [] }
  expect(replyFor([ask])).toEqual([
    { label: '개수 상자 빼기', text: '추천대로', isPick: true },
    { label: '개수 상자 빼기 (숫자는 제목에)', text: '「개수 상자 빼기 (숫자는 제목에)」로 하자', isPick: false },
    { label: '그대로 두기', text: '「그대로 두기」로 하자', isPick: false },
  ])
})

// ---- every decision ----

test('every decision of the repository is listed by day, the latest first, with its task', async ($: any, on: any) => {
  const d = (at: number, choice: string) => ({ at, about: '왜냐하면', choice, others: [], why: ['이유야'], isOwnWords: false })
  const entry = (name: string, decisions: any[]) => ({ name, startedAt: 1, past: [], docs: [], decisions })
  const DAY = 86_400_000
  const log = { entries: [entry('하나', [d(NOON - DAY, '먼저 것'), d(NOON, '나중 것')]), entry('둘', [d(NOON - 1000, '가운데 것')])], origins: [] }
  world(on, { store: { 'log:/repo': { shape: 'log-1', log } } })
  await start($)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'open:decisions' })
  const all = await texts(ui)
  const order = ['12-20', '나중 것', '가운데 것', '12-19', '먼저 것'].map(t => all.indexOf(t))
  expect(order.every((at, i) => at >= 0 && (i === 0 || at > order[i - 1]!))).toBe(true)
  for (const part of ['하나', '둘']) expect(all).toContain(part)
  expect(all).not.toContain('이유야')
  await ui.press({ key: `decision:${NOON}:0` })
  expect(await texts(ui)).toContain('이유야')
  await ui.press({ key: 'back' })
  expect(await button(ui, 'open:decisions')).toBeDefined()
  await ui.unmount()
})

// ---- the limit slider ----

test('a place on the bar is a limit in steps of five between 10 and 90', () => {
  expect([-5, 0, 19.9, 20.4, 22, 25, 50].map(x => limitAt(x, 50))).toEqual([10, 10, 40, 40, 45, 50, 90])
  expect(limitAt(3, 0)).toBeNull() // before the first layout
})

test('dragging moves only the drawing; letting go saves the limit', async ($: any, on: any) => {
  const opts: Opts = { set: [], percent: 45 }
  world(on, opts)
  await start($)
  const ui = await $.ui.mount(PANE)
  await ui.resize({ columns: 50, rows: 2, in: 'limit' })
  const at = (type: 'down' | 'move' | 'up', x: number) => ui.pointer({ type, x, y: 1, button: 'left', in: 'limit' })
  await at('down', 20)
  await at('move', 24)
  expect(opts.set).toEqual([])
  expect(JSON.stringify(await ui.drawn({ in: 'limit' }))).toContain('50%')
  await at('move', 29)
  await at('up', 29)
  expect(opts.set).toEqual([{ key: 'sos.context_guard_pct', value: 60 }])
  expect(await texts(ui)).not.toContain('넘었어')
  await ui.unmount()
})

test('a limit the engine refuses goes back to the one that stands', async ($: any, on: any) => {
  const opts: Opts = { set: [], deny: 'locked', toasts: [] }
  world(on, opts)
  await start($)
  const ui = await $.ui.mount(PANE)
  await ui.resize({ columns: 50, rows: 2, in: 'limit' })
  await ui.pointer({ type: 'down', x: 30, y: 1, button: 'left', in: 'limit' })
  await ui.pointer({ type: 'up', x: 30, y: 1, button: 'left', in: 'limit' })
  expect(opts.toasts).toHaveLength(1)
  expect(JSON.stringify(await ui.drawn({ in: 'limit' }))).toContain('기준 40%')
  await ui.unmount()
})

test('what is posted is checked: no limit outside the steps is saved', async ($: any, on: any) => {
  const opts: Opts = { set: [] }
  world(on, opts)
  await start($)
  const ui = await $.ui.mount(PANE)
  for (const data of [{ limit: 95 }, { limit: 41 }, { limit: '50' }, {}, null]) await ui.post(data, { in: 'limit' })
  expect(opts.set).toEqual([])
  await ui.unmount()
})

test('where nothing can be dragged, − and + move the limit by five', async ($: any, on: any) => {
  const opts: Opts = { set: [] }
  world(on, opts)
  await start($)
  const ui = await $.ui.mount({ ...PANE, surface: 'mobile' })
  await ui.press({ key: 'limit:up' })
  await ui.press({ key: 'limit:down' })
  await ui.press({ key: 'limit:down' })
  expect(opts.set!.map(s => s.value)).toEqual([45, 40, 35])
  await ui.unmount()
})

// ---- the settings screen ----

test('options read as sos reads them: on unless turned off, unknown words the default', () => {
  expect(optionsFrom(sosSettings({}))).toMatchObject({ restate_gate: true, danger_guard: true, decision_mode: 'one', grill_mode: 'batch' })
  expect(optionsFrom(sosSettings({ restate_gate: false, danger_guard: 'off', decision_mode: 'BATCH', grill_mode: 'x' })))
    .toMatchObject({ restate_gate: false, danger_guard: false, decision_mode: 'batch', grill_mode: 'batch' })
  expect(optionsFrom(JSON.stringify({ enabledPlugins: {} }))).toBeNull()
  expect(optionsFrom('{')).toBeNull()
})

test('a switch and a choice are saved as pressed, and drawn as saved', async ($: any, on: any) => {
  const opts: Opts = { set: [] }
  world(on, opts)
  await start($)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'open:settings' })
  await ui.press({ key: 'set:cycle_suggest' })
  await ui.press({ key: 'set:decision_mode:batch' })
  expect(opts.set).toEqual([{ key: 'sos.cycle_suggest', value: false }, { key: 'sos.decision_mode', value: 'batch' }])
  expect((await button(ui, 'set:cycle_suggest')).props.label).toContain('꺼짐')
  expect((await button(ui, 'set:decision_mode:batch')).props.variant).toBe('primary')
  await ui.press({ key: 'set:decision_mode:batch' }) // already so
  expect(opts.set).toHaveLength(2)
  await ui.unmount()
})

test('RD-001 the two options that start off are off unless turned on', () => {
  expect(optionsFrom(sosSettings({}))).toMatchObject({ run_to_done: false, keep_on_clear: false })
  expect(optionsFrom(sosSettings({ run_to_done: true, keep_on_clear: 'ON' }))).toMatchObject({ run_to_done: true, keep_on_clear: true })
  expect(optionsFrom(sosSettings({ run_to_done: 'x', keep_on_clear: false }))).toMatchObject({ run_to_done: false, keep_on_clear: false })
})

test('RD-001 the switches for approved work and for /clear are saved as pressed', async ($: any, on: any) => {
  const opts: Opts = { set: [] }
  world(on, opts)
  await start($)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'open:settings' })
  const all = await texts(ui)
  expect(all).toContain('승인된 일은 끝까지')
  expect(all).toContain('/clear 때 세션 켜 두기')
  for (const field of ['run_to_done', 'keep_on_clear']) {
    expect((await button(ui, `set:${field}`)).props.label).toContain('꺼짐')
    await ui.press({ key: `set:${field}` })
    expect((await button(ui, `set:${field}`)).props.label).toContain('켜짐')
    await ui.press({ key: `set:${field}` })
  }
  expect(opts.set).toEqual([
    { key: 'sos.run_to_done', value: true }, { key: 'sos.run_to_done', value: false },
    { key: 'sos.keep_on_clear', value: true }, { key: 'sos.keep_on_clear', value: false },
  ])
  await ui.unmount()
})

test('OS-008 auto_continue is a switch of its own, off unless turned on, and stealth has none', async ($: any, on: any) => {
  expect(optionsFrom(sosSettings({}))).toMatchObject({ auto_continue: false })
  expect(optionsFrom(sosSettings({ auto_continue: true }))).toMatchObject({ auto_continue: true })
  const opts: Opts = { set: [] }
  world(on, opts)
  await start($)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'open:settings' })
  const all = await texts(ui)
  expect(all).toContain('대화가 차면 스스로 비우기')
  expect(all).toContain('승인하면 문서에 적힌 데까지 묻지 않고 해')
  expect(all).not.toContain('스텔스')
  await ui.press({ key: 'set:auto_continue' })
  await ui.press({ key: 'set:auto_continue' })
  expect(opts.set).toEqual([{ key: 'sos.auto_continue', value: true }, { key: 'sos.auto_continue', value: false }])
  await ui.unmount()
})

test('the danger guard is turned off only after a second press; on needs one', async ($: any, on: any) => {
  const opts: Opts = { set: [] }
  world(on, opts)
  await start($)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'open:settings' })
  await ui.press({ key: 'set:danger_guard' })
  expect(opts.set).toEqual([])
  expect(await texts(ui)).toContain('위험 명령 가드를 끌까?')
  await ui.press({ key: 'danger:keep' })
  expect(opts.set).toEqual([])
  expect(await texts(ui)).not.toContain('끌까?')
  await ui.press({ key: 'set:danger_guard' })
  await ui.press({ key: 'danger:off' })
  await ui.press({ key: 'set:danger_guard' })
  expect(opts.set!.map(s => s.value)).toEqual([false, true])
  await ui.unmount()
})

test('the question about the danger guard does not wait on another screen', async ($: any, on: any) => {
  world(on)
  await start($)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'open:settings' })
  await ui.press({ key: 'set:danger_guard' })
  await ui.press({ key: 'back' })
  await ui.press({ key: 'open:settings' })
  expect(await texts(ui)).not.toContain('끌까?')
  await ui.unmount()
})

test('the list says when the restate gate is off, and has no settings without sos', async ($: any, on: any) => {
  const opts: Opts = { settings: sosSettings({ restate_gate: false }) }
  world(on, opts)
  await start($)
  let ui = await $.ui.mount(PANE)
  expect(await texts(ui)).toContain('되짚기 꺼짐')
  await ui.unmount()
  opts.settings = JSON.stringify({ enabledPlugins: {} })
  await start($)
  ui = await $.ui.mount(PANE)
  expect(await texts(ui)).not.toContain('되짚기 꺼짐')
  expect(await button(ui, 'open:settings')).toBeUndefined()
  await ui.unmount()
})
