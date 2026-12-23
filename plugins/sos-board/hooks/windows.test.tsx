// Two windows on one repository write one log: neither write may undo the other.
import { expect, test } from 'claude-code/testing'
import { BLOCK, LINE, PANE, finish, start, submit, texts, world } from './world'

const LOG = { key: 'log:/repo' }

test('a write made from an older log is made again from what the other wrote', async ($: any, on: any) => {
  // Once armed, the first write's read is held back until the other write has landed, as two windows can do.
  let isArmed = false
  let wasHeld = false
  let landed = () => {}
  const other = new Promise<void>(resolve => { landed = resolve })
  on('store.get', LOG, async (_: any, e: any, next: any) => {
    const read = await next(e)
    if (!isArmed || wasHeld) return read
    wasHeld = true
    await other
    return read
  })
  on('store.set', LOG, async (_: any, e: any, next: any) => {
    const wrote = await next(e)
    if (wasHeld) landed()
    return wrote
  })
  world(on)
  await start($)
  await finish($, BLOCK)
  isArmed = true
  // The decision's write and the reply's write overlap.
  await Promise.all([submit($, '응'), finish($, LINE.replace('설계 정리 끝', '시험 끝'))])
  expect(wasHeld).toBe(true)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'now' })
  const all = await texts(ui)
  expect(all).toContain('결정  1')
  expect(all).toContain('지나온 과정  2')
  await ui.unmount()
})
