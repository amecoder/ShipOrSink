// The context bar with a knob at the usage where sos asks for /clear. Dragging moves only this drawing; letting go
// posts the limit, and the hooks module saves it (view.tsx).
import type { ClientModule } from 'claude-code'

const STEP = 5
export const LOWEST = 10
export const HIGHEST = 90
export const isLimit = (value: unknown): value is number =>
  typeof value === 'number' && value % STEP === 0 && value >= LOWEST && value <= HIGHEST
export const stepped = (value: number) => Math.min(HIGHEST, Math.max(LOWEST, Math.round(value / STEP) * STEP))

// The limit under a place on the bar; null before the bar has a width.
export const limitAt = (x: number, columns: number): number | null => (columns <= 0 ? null : stepped((x / columns) * 100))

const NEAR = 0.8 // as board.ts gaugeLevel: a surface module loads by itself
type Colors = { ok: string; near: string; over: string }
// `tries` counts the limits the hooks module has answered, so a refused one lets go of the knob too.
type Props = { percent: number; limit: number; tries: number; colors: Colors; isTerminal: boolean }
type Held = { value: number; tries: number }

const Slider: ClientModule<Props, Held> = ({ percent, limit, tries, colors, isTerminal }, surface) => {
  const { Box, Text } = surface.elements
  const held = surface.state
  const shown = held !== undefined && held.tries === tries ? held.value : limit
  surface.onPointer(e => {
    if (e.button !== 'left' || e.type === 'enter' || e.type === 'leave') return
    const value = limitAt(e.fine?.x ?? e.x + 0.5, surface.columns)
    if (value === null) return
    surface.setState({ value, tries })
    if (e.type === 'up') surface.post({ limit: value })
  })
  const color = percent >= shown ? colors.over : percent >= shown * NEAR ? colors.near : colors.ok
  const height = isTerminal ? 1 : 0.25
  return (
    <Box flexDirection="column" width="100%">
      <Box flexDirection="row" justifyContent="space-between" width="100%">
        <Text size="footnote" dimColor>{`컨텍스트 ${percent}%`}</Text>
        <Text size="footnote">{`/clear 기준 ${shown}%`}</Text>
      </Box>
      <Box width="100%" height={1} flexDirection="column" justifyContent="center">
        <Box width="100%" height={height} backgroundColor={isTerminal ? 'userMessageBackground' : 'promptBorder'}>
          <Box width={`${Math.min(100, Math.max(0, Math.round(percent)))}%`} height={height} backgroundColor={color} />
        </Box>
        <Box position="absolute" top={0} left={Math.max(0, (shown / 100) * surface.columns - 0.5)}>
          <Text>{'●'}</Text>
        </Box>
      </Box>
    </Box>
  )
}

export default Slider
