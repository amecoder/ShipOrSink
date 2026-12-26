// The four titles explain themselves: a tooltip on the desktop, an ⓘ that unfolds the same sentence elsewhere
// (SPEC AC-18, AC-19).
import { expect, test } from 'claude-code/testing'
import { BLOCK, PANE, finish, start, texts, world } from './world'

const ABOUT = {
  ask: '지금 답을 기다리는 일이야. 버튼을 누르거나 대화에 답을 쓰면 이어서 진행해.',
  mine: '이 대화에서 나온 일 가운데 내가 정하거나 직접 해야 하는 일이야. 누르면 자세히 보고 진행이나 완료를 시킬 수 있어.',
  now: 'Claude 가 지금 하고 있는 일이야. 참고로 보면 돼.',
  map: '지난 대화들이 남긴 일과 일 사이의 연결이야. 참고로 보면 되고, 이어 갈 일은 눌러서 이 대화로 보낼 수 있어.',
} as const
const NAMES = ['ask', 'mine', 'now', 'map'] as const
const MINE = '맥에서 pull 하고 설정 다시 읽기'
// A reply that asks, with one task of mine besides the decision: every title the four sentences explain is drawn.
const ASKING = BLOCK.replace(/\n {2}2\. .*$/, `\n  2. 지금 — ${MINE} (사용자)`)

// Every string under a node, in drawing order.
const words = (node: any): string[] =>
  typeof node === 'string' ? [node] : (node?.children ?? []).flatMap((c: any) => words(c))
const button = (ui: any, key: string) => ui.find({ type: 'Button', key })
const boxes = async (ui: any) => ui.findAll({ type: 'Box' })
const tip = async (ui: any, name: string) => (await boxes(ui)).find((b: any) => b.key === `tip:${name}`)
// The box a sentence lives in: the innermost box whose words are that sentence alone.
const holder = (node: any, sentence: string): any => {
  for (const c of node?.children ?? []) {
    const found = typeof c === 'string' ? null : holder(c, sentence)
    if (found !== null) return found
  }
  return node?.type === 'Box' && words(node).join('') === sentence ? node : null
}
const mount = async ($: any, on: any, surface = 'desktop') => {
  world(on)
  await start($)
  await finish($, ASKING)
  return $.ui.mount({ ...PANE, surface })
}

test('TC-018-1 the desktop holds the four sentences under their titles', async ($: any, on: any) => {
  const ui = await mount($, on)
  for (const name of NAMES.filter(n => n !== 'map')) {
    const box = await tip(ui, name)
    expect(box).toBeDefined()
    expect(words(box).join('')).toContain(ABOUT[name])
  }
  const link = await tip(ui, 'map')
  expect(link).toBeDefined()
  expect(words(link).join('')).toContain(ABOUT.map)
  expect(words(link).join('')).toContain('작업 지도 · 지난 대화')
  await ui.unmount()
})

test('TC-018-2 a sentence is hidden until the pointer is on its title and moves no row', async ($: any, on: any) => {
  const ui = await mount($, on)
  for (const name of NAMES) {
    const box = holder(await tip(ui, name), ABOUT[name])
    expect(box).not.toBeNull()
    expect(box.props.display).toBe('none')
    // The engine keeps a Box's hover style beside its props.
    expect(box.hover?.display).toBe('flex')
    expect(box.props.position).toBe('absolute')
  }
  await ui.unmount()
})

test('TC-018-3 the desktop has no ⓘ button', async ($: any, on: any) => {
  const ui = await mount($, on)
  const infos = (await ui.findAll({ type: 'Button' })).filter((b: any) => String(b.key).startsWith('info:'))
  expect(infos).toHaveLength(0)
  expect(await texts(ui)).not.toContain('ⓘ')
  await ui.unmount()
})

test("TC-018-4 the map screen's title carries the map's sentence", async ($: any, on: any) => {
  const ui = await mount($, on)
  await ui.press({ key: 'open:map' })
  const box = await tip(ui, 'map')
  expect(box).toBeDefined()
  expect(words(box)).toContain('작업 지도')
  expect(words(box).join('')).toContain(ABOUT.map)
  expect(holder(box, ABOUT.map)?.props.display).toBe('none')
  await ui.unmount()
})

test('TC-019-1 other surfaces have an ⓘ beside each title, folded at first', async ($: any, on: any) => {
  const ui = await mount($, on, 'terminal')
  for (const name of NAMES) {
    const b = await button(ui, `info:${name}`)
    expect(b).toBeDefined()
    expect(words(b).join('')).toBe('ⓘ')
  }
  const all = await texts(ui)
  for (const name of NAMES) expect(all).not.toContain(ABOUT[name])
  expect(await tip(ui, 'mine')).toBeUndefined()
  await ui.unmount()
})

test('TC-019-2 a press unfolds the sentence under its title and one more folds it', async ($: any, on: any) => {
  const ui = await mount($, on, 'terminal')
  await ui.press({ key: 'info:mine' })
  const lines = (await texts(ui)).split('\n')
  const title = lines.findIndex((l: string) => l.startsWith('이 대화에서 내가 할 일'))
  const sentence = lines.indexOf(ABOUT.mine)
  const first = lines.findIndex((l: string) => l.includes('패널을 만들지 정하기') || l.includes(MINE))
  expect(title).toBeGreaterThanOrEqual(0)
  expect(sentence).toBeGreaterThan(title)
  expect(first).toBeGreaterThan(sentence)
  await ui.press({ key: 'info:mine' })
  expect(await texts(ui)).not.toContain(ABOUT.mine)
  await ui.unmount()
})

test('TC-019-3 the sentences are the same on every surface', async ($: any, on: any) => {
  let ui = await mount($, on)
  const desktop = await Promise.all(NAMES.map(async name => words(holder(await tip(ui, name), ABOUT[name])).join('')))
  await ui.unmount()
  ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  for (const name of NAMES) await ui.press({ key: `info:${name}` })
  const all = (await texts(ui)).split('\n')
  const terminal = NAMES.map(n => all.find((l: string) => l === ABOUT[n]) ?? '')
  expect(terminal).toEqual(desktop)
  expect(desktop).toEqual(NAMES.map(n => ABOUT[n]))
  await ui.unmount()
})

test('TC-019-4 the ⓘ folds no group and opens no screen', async ($: any, on: any) => {
  const ui = await mount($, on, 'terminal')
  await ui.press({ key: 'info:mine' })
  const all = await texts(ui)
  expect(all).toContain(MINE)
  expect(await button(ui, 'open:decisions')).toBeDefined()
  // A folded group stays folded: the sentence unfolds and the tasks stay hidden.
  await ui.press({ key: 'info:mine' })
  await ui.press({ key: 'group:mine' })
  await ui.press({ key: 'info:mine' })
  const folded = await texts(ui)
  expect(folded).toContain(ABOUT.mine)
  expect(folded).not.toContain(MINE)
  await ui.unmount()
})

test('TC-019-5 leaving the screen folds the sentence', async ($: any, on: any) => {
  const ui = await mount($, on, 'terminal')
  await ui.press({ key: 'info:now' })
  expect(await texts(ui)).toContain(ABOUT.now)
  await ui.press({ key: 'open:decisions' })
  await ui.press({ key: 'back' })
  expect(await texts(ui)).not.toContain(ABOUT.now)
  // The map link and the map screen's title share info:map: opening either screen folds it.
  await ui.press({ key: 'info:map' })
  expect(await texts(ui)).toContain(ABOUT.map)
  await ui.press({ key: 'open:map' })
  expect(await texts(ui)).not.toContain(ABOUT.map)
  await ui.press({ key: 'info:map' })
  expect(await texts(ui)).toContain(ABOUT.map)
  await ui.press({ key: 'back' })
  expect(await texts(ui)).not.toContain(ABOUT.map)
  await ui.unmount()
})

test('TC-019-6 mobile and the editor take the ⓘ', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, ASKING)
  for (const surface of ['mobile', 'vscode']) {
    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await button(ui, 'info:mine')).toBeDefined()
    expect(await tip(ui, 'mine')).toBeUndefined()
    await ui.unmount()
  }
})
