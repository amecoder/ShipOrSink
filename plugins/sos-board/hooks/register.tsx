import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'
import { parseTasks, usePersonWords, wordsFrom } from './board'
import { useOwnWords } from './log'
import { hideBoard, registerBoard, showBoard, startBoard } from './panel'
import { runs, splitOpenTasks } from './text'

const FOLD = '#8b949e'

// Whether the "열린 작업" list under a reply is shown. The list lives in the work board pane (panel.tsx); only where
// no pane can be placed does /fold show and hide it under every reply.
const expanded = atom({ plugin: 'sos-board', key: 'expanded' } as const, false)

// /fold: open the pane or close it, or unfold the list where there is no pane.
const toggle = async ($: EngineInterface): Promise<string> => {
  if (await read($, expanded)) {
    await update($, expanded, () => false)
    return '열린 작업 목록을 접었어. 다시 /fold 를 치면 열려'
  }
  if (await hideBoard($)) return '작업 현황 패널을 닫았어. 다시 /fold 를 치면 열려'
  if (await showBoard($)) return '작업 현황 패널을 열었어. 다시 /fold 를 치면 닫혀'
  await update($, expanded, () => true)
  return '여기는 패널을 띄울 수 없어서 열린 작업 목록을 펼쳤어. 다시 /fold 를 치면 접혀'
}

export const register: Register = (on, options) => {
  usePersonWords(wordsFrom(options?.person_words)) // a plugin loaded inline, as in tests, gets no options
  useOwnWords(options?.keep_own_words === true)
  registerBoard(on)

  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'fold', description: '작업 현황 패널을 열거나 닫는다 (패널이 없는 화면에서는 열린 작업 목록을 펼치거나 접는다)', immediate: true })
    await startBoard($)
    return next(e)
  }).catch(($, e, next) => next(e)) // a failed registration must not stop the session

  on('command.run', { command: 'fold' }, async $ => ({ text: await toggle($) }))

  // The open tasks list is this mod's: it is taken off the reply and folded to one line, and the rest of the reply
  // goes on to the plugin beneath (sos-marks colors it) or to the engine, so the two mods draw it in either order.
  on('ui.render', { component: 'AssistantMessage' }, async ($, e, next) => {
    if (e.props.isSummary) return next(e)
    const tasks = splitOpenTasks(e.props.text)
    const listed = parseTasks(e.props.text)
    if (tasks === null || listed === null) return next(e) // a list the pane cannot read stays
    const { Box, Text, Button } = $.ui.resolve(e)
    const body = tasks.body === '' ? null : await next({ ...e, props: { ...e.props, text: tasks.body } })
    const open = await read($, expanded)
    // Marks in an unfolded item are drawn bold: their colors are sos-marks', which draws the body alone.
    const item = (l: string, k: number) => (
      <Text key={`t${k}`}>{runs(l).map((r, j) => (r.kind === 'plain' ? r.text : <Text key={`r${j}`} bold>{r.text}</Text>))}</Text>
    )

    return (
      <Box flexDirection="column">
        {body}
        <Box flexDirection="column" marginTop={body === null ? 0 : 1} paddingLeft={2}>
          {open ? (
            <>
              <Text bold>{tasks.heading}</Text>
              {tasks.items.map(item)}
              <Text color={FOLD}>{'▾ /fold 로 접기'}</Text>
            </>
          ) : e.surface === 'desktop' ? (
            <Button key="open-tasks" plain dimColor onPress={async () => { await showBoard($) }}>
              {`▸ 열린 작업 ${listed.length}개 · 패널에서 보기`}
            </Button>
          ) : (
            <Text color={FOLD}>{`▸ 열린 작업 ${listed.length}개 접힘 · /fold 로 보기`}</Text>
          )}
        </Box>
      </Box>
    )
  })
}
