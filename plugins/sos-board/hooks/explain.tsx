// What the four titles of the board mean, said once: a tooltip on the desktop, an ⓘ that unfolds the same
// sentence on every other surface (SPEC AC-18, AC-19). The sentence lives here alone, so the surfaces cannot drift.
import type { EngineInterface } from 'claude-code'
import type { Kit } from './kit'

export const ABOUT = {
  ask: '지금 답을 기다리는 일이야. 버튼을 누르거나 대화에 답을 쓰면 이어서 진행해.',
  mine: '이 대화에서 나온 일 가운데 내가 정하거나 직접 해야 하는 일이야. 누르면 자세히 보고 진행이나 완료를 시킬 수 있어.',
  now: 'Claude 가 지금 하고 있는 일이야. 참고로 보면 돼.',
  map: '지난 대화들이 남긴 일과 일 사이의 연결이야. 참고로 보면 되고, 이어 갈 일은 눌러서 이 대화로 보낼 수 있어.',
} as const
export type About = keyof typeof ABOUT

const TITLES: Record<About, string> = { ask: '정해 줘', mine: '이 대화에서 내가 할 일', now: '지금', map: '작업 지도' }

// explained(name, title) draws the title with its sentence. On the desktop the sentence is a hidden box beside the
// title that shows while the pointer is on it and pushes no row; it sits outside a title Button, which cannot hold
// a box with a hover display. Elsewhere an ⓘ beside the title unfolds the sentence under it; it only flips
// `info:<name>` in the screen's opened list, so no group folds and the screen stays, and leaving the screen folds it.
export function explainer($: EngineInterface, k: Kit) {
  const { Box, Text, Button } = $.ui.resolve(k.e)
  return (name: About, title: any) => {
    const sentence = ABOUT[name]
    if (k.e.surface === 'desktop') {
      return (
        <Box key={`tip:${name}`} flexDirection="column" width="100%">
          {title}
          <Box position="absolute" top={1.5} left={0} right={0} display="none" hover={{ display: 'flex' }} borderStyle="round" backgroundColor="userMessageBackground" padding={1}>
            <Text size="footnote">{sentence}</Text>
          </Box>
        </Box>
      )
    }
    const id = `info:${name}`
    const isOpen = k.screen.opened.includes(id)
    return (
      <Box flexDirection="column" gap="xs" width="100%">
        <Box flexDirection="row" gap={1} alignItems="center" width="100%">
          <Box flexGrow={1} flexShrink={1}>{title}</Box>
          <Button key={id} plain label={`${TITLES[name]} 설명 ${isOpen ? '접기' : '보기'}`} onPress={() => k.flip(id)}>
            <Text dimColor>{'ⓘ'}</Text>
          </Button>
        </Box>
        {isOpen ? <Text size="footnote" dimColor>{sentence}</Text> : null}
      </Box>
    )
  }
}
