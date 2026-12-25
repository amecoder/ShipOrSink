// The blinking mark on its own: a fake surface stands in for the client, so the frames can be stepped by hand.
import { expect, test } from 'claude-code/testing'
import Pulse from './pulse'

type Fake = { surface: any; ticks: (() => void)[]; states: number[] }
const fake = (look: { isWindowFocused: boolean; isMotionReduced: boolean; state?: number }): Fake => {
  const ticks: (() => void)[] = []
  const states: number[] = []
  const Text = (props: any) => props
  const surface = {
    elements: { Text },
    state: look.state,
    isWindowFocused: look.isWindowFocused,
    isMotionReduced: look.isMotionReduced,
    setState: (s: number) => { states.push(s) },
    every: (_ms: number, f: () => void) => { ticks.push(f) },
  }
  return { surface, ticks, states }
}
const colorOf = (drawn: any) => drawn?.props?.color ?? drawn?.color

test('TC-001-3 the pulse holds its frame without window focus', () => {
  const f = fake({ isWindowFocused: false, isMotionReduced: false })
  Pulse({ color: '#3b82f6', mark: '●', isTerminal: false }, f.surface)
  for (let i = 0; i < 3; i++) for (const tick of f.ticks) tick()
  expect(f.states).toEqual([0])
})

test('TC-001-4 reduced motion draws full strength and holds the frame', () => {
  const f = fake({ isWindowFocused: true, isMotionReduced: true, state: 8 })
  const drawn = Pulse({ color: '#3b82f6', mark: '●', isTerminal: false }, f.surface)
  expect(colorOf(drawn)).toBe('#3b82f6ff')
  for (let i = 0; i < 3; i++) for (const tick of f.ticks) tick()
  expect(f.states).toEqual([])
})
