// What the first screen shows before anything is pressed: the three state marks and the "정해 줘" card.
// They hold the behaviour #98 shipped, so splitting view.tsx (T0) cannot change it unseen.
import { expect, test } from 'claude-code/testing'
import { ASK, BLOCK, LINE, PANE, finish, reply, start, texts, world } from './world'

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
