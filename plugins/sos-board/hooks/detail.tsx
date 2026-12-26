// A task's own screen: where it stands, what was decided, how it went and the documents it touched.
import type { EngineInterface } from 'claude-code'
import { sameTask } from './board'
import type { Kit } from './kit'
import { GRAY, day, markOf, pieces } from './kit'
import { docsIn, entryFor } from './log'

export function detail($: EngineInterface, k: Kit, name: string) {
  const { board, log, isRunning, savedTasks } = k
  const { Box, Text, small, dot, row, part, back, decisionRow } = pieces($, k)
  const { context } = board
  // Opened from the saved list, the screen is that saved task's even when the task in hand has the same name.
  const isFromSaved = k.screen.from === 'saved' && savedTasks.some(t => t.text === name)
  const isNow = !isFromSaved && context !== null && context.task === name
  const listed = isFromSaved ? undefined : board.tasks.find(t => t.text === name) ?? board.tasks.find(t => sameTask(t.text, name))
  const isSaved = listed === undefined && savedTasks.some(t => t.text === name)
  const task = listed ?? savedTasks.find(t => t.text === name)
  const entry = entryFor(log, name)
  const isOwn = entry === null || entry.name === name || sameTask(entry.name, name)
  const { mark, color } = task === undefined ? { mark: '–', color: GRAY } : markOf(task)
  const began = isOwn && entry !== null ? ` · ${day(entry.startedAt)} 시작` : ''
  const status = isNow
    ? `${isRunning ? '진행 중' : board.asks.length > 0 ? '답을 기다리는 중' : '쉬는 중'}${began}`
    : `${task === undefined ? '목록에서 빠짐' : [task.state, task.when, isSaved ? 'HANDOFF 에 저장됨' : ''].filter(p => p !== '').join(' · ')}${began}`
  const about = isNow
    ? [context.now, context.next === '' ? '' : `다음: ${context.next}`].filter(p => p !== '')
    : task === undefined || task.note === '' ? [] : [task.note]
  const decisions = [...(entry?.decisions ?? [])].reverse()
  const past = [...(entry?.past ?? [])].reverse()
  const docs = [...new Set([...docsIn(task?.note ?? ''), ...[...(entry?.docs ?? [])].reverse()])]
  return (
    <Box flexDirection="column" gap="lg" padding={1}>
      {back()}
      <Box flexDirection="column" gap="xs">
        <Text size="heading" weight="semibold">{name}</Text>
        {row(isNow ? dot() : <Text color={color} weight="bold">{mark}</Text>, <Text size="footnote" dimColor>{status}</Text>)}
        {isOwn ? null : small(`「${entry?.name ?? ''}」 작업에서 나온 일`)}
      </Box>
      {about.length === 0 ? null : (
        <Box flexDirection="column" gap="xs">
          <Text weight="semibold">{'지금 상태'}</Text>
          {about.map(line => <Text>{line}</Text>)}
        </Box>
      )}
      <Box flexDirection="column" gap="sm">
        <Text weight="semibold">{'결정'}<Text dimColor weight="regular">{`  ${decisions.length}`}</Text></Text>
        {decisions.length === 0 ? small('아직 적힌 결정이 없어') : decisions.map((d, i) => decisionRow(d, `decision:${d.at}:${i}`))}
      </Box>
      {past.length === 0 ? null : part('past', '지나온 과정', past.length, () => past.map(p => (
        <Box flexDirection="row" gap={1}>
          <Box flexShrink={0}><Text size="footnote" dimColor tabular>{day(p.at)}</Text></Box>
          <Box flexShrink={1} flexGrow={1}><Text size="footnote">{p.now}</Text></Box>
        </Box>
      )))}
      {docs.length === 0 ? null : part('docs', '관련 문서', docs.length, () => docs.map(d => <Text size="footnote">{d}</Text>))}
    </Box>
  )
}
