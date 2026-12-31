// The work board's first screen: this conversation alone, from what waits for an answer down to the link to the
// task map, where what other conversations saved is (map.tsx; SPEC AC-13 to AC-16). Until this conversation has a
// reply, what the last one left is here too, so a clear does not look like lost tasks (AC-14).
import type { EngineInterface } from 'claude-code'
import type { Task, WorkRow } from '../types'
import { gaugeLevel, isMine } from './board'
import type { Kit } from './kit'
import { BAR, BLUE, GRAY, GREEN, ORANGE, pieces } from './kit'
import { replyFor } from './log'
import { workRows } from './running'
import { HIGHEST, LOWEST, stepped } from './slider'
import { setLimit } from './sos'

const MINE_SHOWN = 3
const DONE_SHOWN = 8
const STEP = 5

export function list($: EngineInterface, k: Kit) {
  const { e, board, gauge, screen, options, isTerminal, isAsked, past, last } = k
  const { Box, Text, Button, explained, small, markOn, dot, row, group, keyedRow } = pieces($, k)
  const { context, steps } = board
  const ended = steps.filter(s => s.status === 'completed').map(s => s.content)
  const current = steps.find(s => s.status === 'in_progress')
  const upcoming = steps.find(s => s.status === 'pending')

  const gaugeRows = () => {
    if (gauge === null) return null
    const { percent, limit, tries } = gauge
    const level = gaugeLevel(percent, limit)
    const height = isTerminal ? 1 : 0.25
    const bar = () => (
      <Box flexDirection="column" gap="xs">
        {small(`컨텍스트 ${percent}%`)}
        <Box width="100%" height={height} backgroundColor={isTerminal ? 'userMessageBackground' : 'promptBorder'}>
          <Box width={`${Math.min(100, Math.max(0, Math.round(percent)))}%`} height={height} backgroundColor={BAR[level]} />
        </Box>
      </Box>
    )
    const slider = () => {
      if (e.surface !== 'desktop' && e.surface !== 'terminal') return bar()
      const { Client } = $.ui.resolve(e)
      const colors = { ok: BAR.ok, near: BAR.near, over: BAR.over }
      return <Client key="limit" module="./slider.tsx" width="100%" height={2} props={{ percent, limit: limit ?? 0, tries, colors, isTerminal }} />
    }
    // Where nothing can be dragged; a terminal may have no mouse.
    const buttons = (at: number) => e.surface === 'desktop' ? null : (
      <Box flexDirection="row" gap="sm" alignItems="center">
        {small(`/clear 기준 ${at}%`)}
        <Button key="limit:down" label="−" onPress={() => setLimit($, Math.max(LOWEST, stepped(at) - STEP))} />
        <Button key="limit:up" label="+" onPress={() => setLimit($, Math.min(HIGHEST, stepped(at) + STEP))} />
      </Box>
    )
    return (
      <Box flexDirection="column" gap="xs">
        {limit === null ? bar() : slider()}
        {limit === null ? null : buttons(limit)}
        {level === 'near' ? small(`▲ 기준 ${limit}%에 가까워`) : null}
        {clearRow()}
        {level === 'over' && k.clear?.isForAll !== true ? <Text size="footnote">{`▲ 기준 ${limit}%를 넘었어. 이 일만 끝내고 /clear`}</Text> : null}
      </Box>
    )
  }

  const clearRow = () => {
    if (k.clear === null) return null
    const { kind, text, sub } = k.clear
    if (kind === 'calm') return small(text)
    const mark = kind === 'failed' ? <Text color={ORANGE} weight="bold">{'!'}</Text> : <Text color={BLUE}>{'✓'}</Text>
    return row(mark, <Box flexDirection="column"><Text maxLines={3}>{text}</Text>{small(sub)}</Box>)
  }

  const MARKS: Record<WorkRow['mark'], [string, string]> = { live: ['●', BLUE], bad: ['!', ORANGE], job: ['▸', BLUE], later: ['○', GRAY] }
  const workRow = (r: WorkRow) => {
    const [glyph, color] = MARKS[r.mark]
    return (
      <Box key={`work:${r.id}`} width="100%">
        {row(<Text color={color} weight={r.mark === 'bad' ? 'bold' : undefined}>{glyph}</Text>, (
          <Box flexDirection="column">
            <Text maxLines={2}>{r.title}</Text>
            {r.about === '' ? null : small(r.about)}
            {r.warning === '' ? null : <Text size="footnote">{r.warning}</Text>}
          </Box>
        ))}
      </Box>
    )
  }
  const work = workRows(k.work)
  const workCount = work.agents.length + work.listed.length

  const answerCard = () => {
    const about = board.asks.length === 1 ? board.asks[0]?.about ?? '' : `정할 것 ${board.asks.length}개를 한 번에 물었어`
    return (
      <Box flexDirection="row" gap={1} width="100%">
        <Box flexShrink={0} width={isTerminal ? 1 : 0.4} backgroundColor={ORANGE} />
        <Box flexDirection="column" gap="sm" flexGrow={1} flexShrink={1}>
          {explained('ask', row(markOn('pulse-ask', ORANGE, '?', true), small('정해 줘')))}
          {about === '' ? null : <Text maxLines={4}>{about}</Text>}
          {replyFor(board.asks).map((r, i) => (
            <Button key={`answer:${i}`} variant={r.isPick ? 'primary' : 'secondary'} label={r.isPick && board.asks[0]?.kind === 'pick' && board.asks.length === 1 ? `${r.label} · 추천` : r.label} onPress={() => k.answer(r)} />
          ))}
        </Box>
      </Box>
    )
  }
  const link = (at: 'decisions' | 'settings' | 'map', title: string) => (
    <Button key={`open:${at}`} plain label={title} onPress={() => k.show(at)}>
      <Box flexDirection="row" justifyContent="space-between" width="100%"><Text>{title}</Text><Text dimColor>{'›'}</Text></Box>
    </Button>
  )

  const nowRows = () => {
    const at = steps.length === 0 ? '' : ` · ${Math.min(steps.length, ended.length + 1)}/${steps.length}`
    const doing = isAsked ? '답을 기다리는 중' : current === undefined ? context?.now ?? '' : `${current.content}${at}`
    const next = upcoming?.content ?? context?.next ?? ''
    return (
      <Box flexDirection="row" gap={1} width="100%">
        <Box flexShrink={0} width={isTerminal ? 1 : 0.4} backgroundColor={BLUE} />
        <Box flexDirection="column" gap="xs" flexGrow={1} flexShrink={1}>
          {context === null ? null : (
            <Button key="now" plain label={`지금 하는 일: ${context.task}`} onPress={() => k.show('task', context.task)}>
              <Box width="100%"><Text size="heading" weight="semibold" maxLines={3}>{context.task}</Text></Box>
            </Button>
          )}
          {/* Outside the Button: a card holds no Client, and the dot is one. */}
          {doing === '' ? null : row(dot(), <Text maxLines={2}>{doing}</Text>)}
          {next === '' ? null : <Text size="footnote" dimColor maxLines={2}>{`다음: ${next}`}</Text>}
        </Box>
      </Box>
    )
  }

  // taskRow takes no third argument, so `.map(taskRow)` holds.
  const taskRow = (t: Task, i: number) => keyedRow('task', t, i)
  const mine = board.tasks.filter(isMine)
  const rest = board.tasks.filter(t => !isMine(t))
  const later = [...rest.filter(t => t.state === '진행 중'), ...rest.filter(t => t.state !== '진행 중')]
  const finished = [...board.finished, ...ended]
  const isAll = screen.opened.includes('mine')
  const hidden = mine.length - MINE_SHOWN
  const isEmpty = context === null && steps.length === 0
  return (
    <Box flexDirection="column" gap="lg" padding={1}>
      {gaugeRows()}
      {options?.restate_gate === false ? row(<Text color={ORANGE} weight="bold">{'!'}</Text>, small('되짚기 꺼짐')) : null}
      {isAsked ? answerCard() : null}
      {mine.length === 0 ? null : group('mine', '이 대화에서 내가 할 일', mine.length, () => (
        <Box flexDirection="column" gap="sm">
          {(isAll ? mine : mine.slice(0, MINE_SHOWN)).map(taskRow)}
          {hidden <= 0 ? null : (
            <Button key="mine:more" plain label={isAll ? '줄이기' : `${hidden}개 더 보기`} onPress={() => k.flip('mine')}>
              <Text dimColor>{isAll ? '줄이기' : `${hidden}개 더 보기`}</Text>
            </Button>
          )}
        </Box>
      ), 'mine')}
      {last === null ? null : group('last', '직전 대화가 남긴 일', last.tasks.length, () => (
        <Box flexDirection="column" gap="sm">
          {last.label === '' ? null : small(last.label)}
          {last.tasks.map((t, i) => keyedRow('saved', t, i))}
        </Box>
      ))}
      {isEmpty ? small('작업 답이 오면 여기에 지금 하는 일을 보여 줄게') : group('now', '지금', null, nowRows, 'now')}
      {workCount === 0 ? null : group('work', '돌고 있는 일', workCount, () => (
        <Box flexDirection="column" gap="sm">
          {work.agents.map(r => workRow(r))}
          {work.listed.length === 0 ? null : small(work.since)}
          {work.listed.map(r => workRow(r))}
        </Box>
      ))}
      {later.length === 0 ? null : group('later', '예정', later.length, () => (
        <Box flexDirection="column" gap="sm">{later.map((t, i) => taskRow(t, mine.length + i))}</Box>
      ))}
      {finished.length + board.dropped.length === 0 ? null : group('done', '완료', finished.length + board.dropped.length, () => (
        <Box flexDirection="column" gap="xs">
          {finished.length > DONE_SHOWN ? small(`앞의 ${finished.length - DONE_SHOWN}개는 줄였어`) : null}
          {finished.slice(-DONE_SHOWN).map(name => row(<Text color={GREEN}>{'✓'}</Text>, <Text maxLines={2}>{name}</Text>))}
          {board.dropped.length === 0 ? null : small('목록에서 빠짐')}
          {board.dropped.slice(-DONE_SHOWN).map(name => row(<Text dimColor>{'–'}</Text>, <Text dimColor maxLines={2}>{name}</Text>))}
        </Box>
      ))}
      <Box flexDirection="column" gap="md">
        {isTerminal ? null : <Box width="100%" height={0.06} backgroundColor="promptBorder" />}
        {link('decisions', '결정 모아 보기')}
        {options === null ? null : link('settings', '설정')}
        {explained('map', link('map', `작업 지도 · 지난 대화 ${past.length}개`))}
      </Box>
    </Box>
  )
}
