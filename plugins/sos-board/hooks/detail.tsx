// A task's own screen: where it stands, what was decided, how it went and the documents it touched.
import type { EngineInterface } from 'claude-code'
import type { Task } from '../types'
import { sameTask } from './board'
import type { Kit } from './kit'
import { GRAY, day, markOf, pieces } from './kit'
import { docsIn, entryFor } from './log'

export const goText = (t: Task) => (t.state === '결정 대기' ? `「${t.text}」 정할 것을 지금 물어봐` : `「${t.text}」 지금 진행해`)
export const doneText = (t: Task) => `「${t.text}」 완료로 처리해`

export function detail($: EngineInterface, k: Kit, name: string) {
  const { board, log, isRunning, savedTasks } = k
  const { Box, Text, Button, small, dot, row, part, back, decisionRow } = pieces($, k)
  const { context } = board
  // Opened from the saved list, the screen is that saved task's even when the task in hand has the same name.
  const isFromSaved = k.screen.from === 'saved' && savedTasks.some(t => t.text === name)
  const isNow = !isFromSaved && context !== null && context.task === name
  const listed = isFromSaved ? undefined : board.tasks.find(t => t.text === name) ?? board.tasks.find(t => sameTask(t.text, name))
  const isSaved = listed === undefined && savedTasks.some(t => t.text === name)
  // The task in hand that no list holds is no saved task of the same name: it takes neither its fields nor buttons.
  const task = listed ?? (isNow ? undefined : savedTasks.find(t => t.text === name))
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
  const docs = [...new Set([...docsIn(`${task?.note ?? ''} ${task?.why ?? ''}`), ...[...(entry?.docs ?? [])].reverse()])]
  // The keyword lines of the task (keys.ts), each under its heading; a field not written draws nothing.
  const fields = ([
    ['정할 것', task?.ask], ['내 추천', task?.pick], ['왜', task?.why],
    ['가설', task?.hypo], ['기준선', task?.base], ['판정', task?.rule], ['결과', task?.result], ['측정 문서', task?.doc],
  ] as const).filter(([, v]) => v !== undefined && v !== '')
  // A task of a list, this conversation's or a saved one, can be sent on; the task in hand alone or a dropped one not.
  const actions = () => {
    if (task === undefined) return null
    if (isRunning) return small('답하는 중이야. 끝나면 버튼을 누를 수 있어')
    return (
      <Box flexDirection="row" gap="sm">
        <Button key="act:go" variant="primary" label="진행" onPress={() => k.send(goText(task))} />
        <Button key="act:done" variant="secondary" label="완료" onPress={() => k.send(doneText(task))} />
      </Box>
    )
  }
  return (
    <Box flexDirection="column" gap="lg" padding={1}>
      {back()}
      <Box flexDirection="column" gap="xs">
        <Text size="heading" weight="semibold">{name}</Text>
        {row(isNow ? dot() : <Text color={color} weight="bold">{mark}</Text>, <Text size="footnote" dimColor>{status}</Text>)}
        {isOwn ? null : small(`「${entry?.name ?? ''}」 작업에서 나온 일`)}
      </Box>
      {fields.map(([title, value]) => (
        <Box flexDirection="column" gap="xs">
          <Text weight="semibold">{title}</Text>
          <Text>{value}</Text>
        </Box>
      ))}
      {actions()}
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
