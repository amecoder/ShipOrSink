// The task map screen: what other conversations left, kept off the first screen so that screen holds this
// conversation alone (SPEC AC-14, AC-17). It holds the title and the list of saved open tasks the first screen
// used to carry; the drawing of the map is T6's (DESIGN.md).
import type { EngineInterface } from 'claude-code'
import type { Kit } from './kit'
import { pieces } from './kit'

export function taskMap($: EngineInterface, k: Kit) {
  const { saved, savedTasks } = k
  const { Box, Text, explained, small, group, keyedRow, back } = pieces($, k)
  return (
    <Box flexDirection="column" gap="lg" padding={1}>
      {back()}
      {explained('map', <Text size="heading" weight="semibold">{'작업 지도'}</Text>)}
      {savedTasks.length === 0 ? small('지난 대화가 저장한 일이 없어') : group('saved', '저장된 열린 작업', savedTasks.length, () => (
        <Box flexDirection="column" gap="md">
          {saved.map(one => (
            <Box flexDirection="column" gap="sm">
              {one.label === '' ? null : small(one.label)}
              {one.tasks.map(t => keyedRow('saved', t, savedTasks.indexOf(t)))}
            </Box>
          ))}
        </Box>
      ))}
    </Box>
  )
}
