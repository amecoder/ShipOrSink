// The one thing that moves on the board: a mark (a dot while a turn runs, a ? while a decision waits) that fades out and back. Drawn on the surface
// itself, so no hook runs per frame; it rests where the person asked for less motion or looks at another window.
import type { ClientModule } from 'claude-code'

const FRAME_MS = 125
const FRAMES = 16 // 16 frames of 125ms: a breath of two seconds
const FAINTEST = 0.25

type Props = { color: string; mark: string; isTerminal: boolean }

// 1 at the first frame, FAINTEST half way, back to 1.
export const strength = (frame: number) => FAINTEST + (1 - FAINTEST) * (0.5 + 0.5 * Math.cos((2 * Math.PI * frame) / FRAMES))
const alpha = (value: number) => Math.round(value * 255).toString(16).padStart(2, '0')

const Pulse: ClientModule<Props, number> = ({ color, mark, isTerminal }, surface) => {
  const { Text } = surface.elements
  if (surface.state === undefined) {
    let frame = 0
    surface.setState(0)
    surface.every(FRAME_MS, () => {
      if (!surface.isWindowFocused || surface.isMotionReduced) return
      frame = (frame + 1) % FRAMES
      surface.setState(frame)
    })
  }
  const shown = surface.isMotionReduced ? 1 : strength(surface.state ?? 0)
  // A terminal has no see-through color: it draws the faint half dim.
  if (isTerminal) return <Text color={color} dimColor={shown < 0.6}>{mark}</Text>
  return <Text color={`${color}${alpha(shown)}`}>{mark}</Text>
}

export default Pulse
