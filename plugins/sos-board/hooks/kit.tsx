// The pieces every screen of the work board is built from. view.tsx reads the values (an atom is read only in the
// file that declares it) and hands them over as a Kit; the screens (list.tsx, detail.tsx, settings.tsx) use no atom.
// The engine handle $ goes beside the Kit, never inside it: the engine takes $ only as an argument or in a closure.
// Color goes on bars and marks, never on words, and every color comes with a mark of its own.
import type { EngineInterface } from 'claude-code'
import type { Board, ClearLine, Decision, Gauge, Group, Groups, Log, Options, Saved, Screen, Task, Work } from '../types'
import type { Level } from './board'
import { isMine } from './board'
import type { About } from './explain'
import { explainer } from './explain'
import type { Reply } from './log'

// Middle tones that read on a light and on a dark background.
export const BLUE = '#3b82f6'
export const ORANGE = '#e8710a'
export const GREEN = '#2da44e'
export const RED = '#e5484d'
export const GRAY = '#8b949e'
export const BAR: Record<Level, string> = { ok: GRAY, near: ORANGE, over: RED }

export type Kit = {
  e: any // the ui.render event
  board: Board
  gauge: Gauge | null
  clear: ClearLine | null // null: nothing clears by itself here
  work: Work
  log: Log
  groups: Groups
  screen: Screen
  options: Options | null
  isRunning: boolean
  isAsked: boolean // a reply asked and no turn runs
  isTerminal: boolean
  past: Saved[] // what other sessions saved: the map link's count
  saved: Saved[] // what ended sessions saved and this session does not list yet
  savedTasks: Task[]
  last: Saved | null // what the last conversation left, until this one has a reply (SPEC AC-14)
  show: (at: Screen['at'], task?: string, from?: 'saved') => Promise<void>
  flip: (id: string) => Promise<void>
  fold: (group: Group) => Promise<void>
  answer: (reply: Reply) => Promise<void>
  send: (text: string) => Promise<void> // a task button's words, as the person's (view.tsx)
}

export const day = (at: number) => {
  const d = new Date(at)
  return `${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

type Mark = { mark: string; color: string }
export const markOf = (task: Task): Mark =>
  task.state === '결정 대기' ? { mark: '?', color: ORANGE }
  : isMine(task) ? { mark: '!', color: ORANGE }
  : task.state === '진행 중' ? { mark: '▸', color: BLUE }
  : { mark: '○', color: GRAY }

// Why the prompt did not enter; null once it has.
export async function submitted($: EngineInterface, text: string): Promise<string | null> {
  try {
    return (await $.prompt.submit({ text, asUser: true, consent: `작업 현황 패널에서 「${text}」 버튼을 눌렀다` })).drop ?? null
  } catch (error) {
    return String(error)
  }
}

export function pieces($: EngineInterface, k: Kit) {
  const { e, isTerminal } = k
  const { Box, Text, Button } = $.ui.resolve(e)
  const explained = explainer($, k)

  const small = (text: string) => <Text size="footnote" dimColor>{text}</Text>
  // Three states: running is a blue dot that blinks, waiting for a decision an orange ? that blinks, resting a gray dot.
  const markOn = (key: string, color: string, glyph: string, isMoving: boolean) => {
    if (!isMoving || (e.surface !== 'desktop' && e.surface !== 'terminal')) return <Text color={color} weight={glyph === '?' ? 'bold' : undefined}>{glyph}</Text>
    const { Client } = $.ui.resolve(e)
    return <Client key={key} module="./pulse.tsx" width={1} height={1} props={{ color, mark: glyph, isTerminal }} />
  }
  const dot = () => (k.isRunning ? markOn('pulse', BLUE, '●', true) : k.isAsked ? markOn('pulse', ORANGE, '?', true) : markOn('pulse', GRAY, '●', false))
  // The mark keeps a column of its own, so a wrapped name hangs under its words.
  const row = (mark: any, words: any, end: any = null) => (
    <Box flexDirection="row" gap={1} width="100%">
      <Box flexShrink={0} width={1}>{mark}</Box>
      <Box flexDirection="column" flexGrow={1} flexShrink={1}>{words}</Box>
      {end === null ? null : <Box flexShrink={0}>{end}</Box>}
    </Box>
  )
  const arrow = (isOpen: boolean) => <Text dimColor>{isOpen ? '▾' : '▸'}</Text>
  // A row that folds what is under it.
  const header = (key: string, title: string, count: number | null, isOpen: boolean, onPress: () => Promise<void>) => (
    <Button key={key} plain label={`${title}${count === null ? '' : ` ${count}`} ${isOpen ? '접기' : '펼치기'}`} onPress={onPress}>
      <Box flexDirection="row" justifyContent="space-between" width="100%">
        <Text weight="semibold">{title}{count === null ? '' : <Text dimColor weight="regular">{`  ${count}`}</Text>}</Text>
        {arrow(isOpen)}
      </Box>
    </Button>
  )
  // `about` names the sentence that explains the title (explain.tsx).
  const group = (name: Group, title: string, count: number | null, rows: () => any, about?: About) => {
    const head = header(`group:${name}`, title, count, k.groups[name], () => k.fold(name))
    return (
      <Box flexDirection="column" gap="xs">
        {about === undefined ? head : explained(about, head)}
        {k.groups[name] ? rows() : null}
      </Box>
    )
  }
  const part = (name: string, title: string, count: number | null, rows: () => any) => {
    const isOpen = k.screen.opened.includes(name)
    return (
      <Box flexDirection="column" gap="xs">
        {header(`part:${name}`, title, count, isOpen, () => k.flip(name))}
        {isOpen ? rows() : null}
      </Box>
    )
  }
  // `from` keeps a saved task's key apart from this session's.
  const keyedRow = (from: string, t: Task, i: number) => {
    const { mark, color } = markOf(t)
    return (
      <Button key={`${from}:${i}:${t.text}`} plain label={t.text} onPress={() => k.show('task', t.text, from === 'saved' ? 'saved' : undefined)}>
        {row(<Text color={color} weight="bold">{mark}</Text>, <Text maxLines={2}>{t.text}</Text>, <Text dimColor>{'›'}</Text>)}
      </Button>
    )
  }
  const back = () => <Button key="back" plain label="‹ 목록" onPress={() => k.show('list')}><Text>{'‹ 목록'}</Text></Button>
  // On a task's screen the row starts with its day; on the screen of all, days are headings and the row ends with its task.
  const decisionRow = (d: Decision, id: string, task?: string) => {
    const isOpen = k.screen.opened.includes(id)
    const isPlan = d.choice === '계획대로 진행하기'
    return (
      <Button key={id} plain label={`${day(d.at)} ${d.choice} ${isOpen ? '이유 접기' : '이유 보기'}`} onPress={() => k.flip(id)}>
        <Box flexDirection="row" gap={1} width="100%">
          {task === undefined ? <Box flexShrink={0}><Text size="footnote" dimColor tabular>{day(d.at)}</Text></Box> : null}
          <Box flexDirection="column" gap="xs" flexGrow={1} flexShrink={1}>
            {isOpen ? <Text>{d.isOwnWords ? `「${d.choice}」` : d.choice}</Text> : <Text maxLines={2}>{d.isOwnWords ? `「${d.choice}」` : d.choice}</Text>}
            {isPlan && !isOpen && d.about !== '' ? <Text size="footnote" dimColor maxLines={2}>{d.about}</Text> : null}
            {d.others.length === 0 ? null : <Text size="footnote" dimColor>{`다른 안: ${d.others.join(', ')}`}</Text>}
            {isOpen && d.about !== '' ? <Text size="footnote">{d.about}</Text> : null}
            {isOpen ? d.why.map(w => <Text size="footnote">{`· ${w}`}</Text>) : null}
            {task === undefined ? null : <Text size="footnote" dimColor maxLines={1}>{`└ ${task}`}</Text>}
          </Box>
          <Box flexShrink={0}>{arrow(isOpen)}</Box>
        </Box>
      </Button>
    )
  }
  return { Box, Text, Button, explained, small, markOn, dot, row, arrow, header, group, part, keyedRow, back, decisionRow }
}
