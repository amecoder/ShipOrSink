// The task map screen: what other conversations left, kept off the first screen so that screen holds this
// conversation alone (SPEC AC-14, AC-17), drawn as a graph on the desktop and as a tree elsewhere (AC-25 to AC-30),
// with the list of saved open tasks under it.
import type { EngineInterface } from 'claude-code'
import { isMine } from './board'
import { isBlank, mapOf, treeText } from './graph'
import type { Kit } from './kit'
import { pieces } from './kit'
import { mapSvg } from './mapsvg'

export const LEGEND = '? 결정 대기  ! 내가 할 일  ▸ 진행 중  ○ 기다림  ✓ 끝남 · ── 적힌 연결  ┄┄ 짐작'

export function taskMap($: EngineInterface, k: Kit) {
  const { e, board, past, saved, savedTasks } = k
  const { Box, Text, explained, small, group, keyedRow, back } = pieces($, k)
  const map = mapOf(board.tasks, past, isMine)
  const drawing = () => {
    if (isBlank(map)) return small('아직 그릴 일이 없어')
    const tree = treeText(map)
    const { Svg } = $.ui.resolve(e)
    const svg = e.surface === 'desktop' && Svg !== undefined ? mapSvg(map) : ''
    // Past the engine's size limit mapSvg gives '' and the tree stands in (ERR-02).
    if (svg !== '') return <Svg source={svg} alt={tree.join('\n')} width={360} />
    return (
      <Box mono flexDirection="column">
        {tree.map(line => <Text>{line}</Text>)}
      </Box>
    )
  }
  return (
    <Box flexDirection="column" gap="lg" padding={1}>
      {back()}
      {explained('map', <Text size="heading" weight="semibold">{'작업 지도'}</Text>)}
      <Box flexDirection="column" gap="sm">
        {small(LEGEND)}
        {drawing()}
        {map.cut > 0 ? small(`그 앞의 지난 대화 ${map.cut}개는 줄였어`) : null}
      </Box>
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
