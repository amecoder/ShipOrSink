// How the work board looks: a list that answers "what now, what is mine, how far is the rest", and a screen per task
// with what was decided (docs/specs/2026-12-20_작업-현황-패널-디자인.md). Color goes on bars and marks, never on words,
// and every color comes with a mark of its own.
import { atom, read, update } from 'claude-code'
import type { EngineInterface, On } from 'claude-code'
import type { Board, Decision, Gauge, Group, Options, Saved, Screen, Task } from '../types'
import type { Level } from './board'
import { EMPTY_BOARD, gaugeLevel, isMine, sameTask } from './board'
import { FIRST_GROUPS, LIST, PANE } from './first'
import { changeLog } from './keep'
import { notShown } from './handoff'
import { EMPTY_LOG, allDecisions, docsIn, entryFor, pressed, recordAnswer, replyFor } from './log'
import type { Reply } from './log'
import { SECTIONS } from './options'
import type { Row } from './options'
import { HIGHEST, LOWEST, isLimit, stepped } from './slider'
import { readSos, setLimit, setSos } from './sos'

// The same values panel.tsx writes (see the note there).
const boardAtom = atom({ plugin: 'sos-board', key: 'board' } as const, EMPTY_BOARD, { shape: 'board-2' })
const gaugeAtom = atom({ plugin: 'sos-board', key: 'gauge' } as const, null as Gauge | null, { shape: 'gauge-3' })
const logAtom = atom({ plugin: 'sos-board', key: 'log' } as const, EMPTY_LOG, { shape: 'log-1' })
const groupsAtom = atom({ plugin: 'sos-board', key: 'groups' } as const, FIRST_GROUPS, { shape: 'groups-2' })
const runningAtom = atom({ plugin: 'sos-board', key: 'running' } as const, false)
const screenAtom = atom({ plugin: 'sos-board', key: 'screen' } as const, LIST, { shape: 'screen-2' })
const optionsAtom = atom({ plugin: 'sos-board', key: 'options' } as const, null as Options | null, { shape: 'options-1' })
const savedAtom = atom({ plugin: 'sos-board', key: 'saved' } as const, [] as Saved[], { shape: 'saved-1' })

// Middle tones that read on a light and on a dark background.
const BLUE = '#3b82f6'
const ORANGE = '#e8710a'
const GREEN = '#2da44e'
const RED = '#e5484d'
const GRAY = '#8b949e'
const BAR: Record<Level, string> = { ok: GRAY, near: ORANGE, over: RED }

const MINE_SHOWN = 3
const DONE_SHOWN = 8
const DECISIONS_SHOWN = 100
const STEP = 5
const CONFIRM = 'confirm:danger_guard'
export const GROUPS_KEY = 'groups'

const day = (at: number) => {
  const d = new Date(at)
  return `${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

type Mark = { mark: string; color: string }
const markOf = (task: Task): Mark =>
  task.state === '결정 대기' ? { mark: '?', color: ORANGE }
  : isMine(task) ? { mark: '!', color: ORANGE }
  : task.state === '진행 중' ? { mark: '▸', color: BLUE }
  : { mark: '○', color: GRAY }

async function fold($: EngineInterface, group: Group) {
  const groups = await read($, groupsAtom)
  const next = { ...groups, [group]: !groups[group] }
  await update($, groupsAtom, () => next)
  await $.store.set(GROUPS_KEY, next)
}

async function show($: EngineInterface, at: Screen['at'], task = '') {
  if (at === 'settings') await readSos($)
  await update($, screenAtom, () => ({ at, task, opened: [] }))
}

async function flip($: EngineInterface, id: string) {
  await update($, screenAtom, s => ({ ...s, opened: s.opened.includes(id) ? s.opened.filter(o => o !== id) : [...s.opened, id] }))
}

// Sends a button's words as the person's answer and keeps the decision here: the module's own prompt.submit hook
// takes no words a plugin sent.
async function sendAnswer($: EngineInterface, reply: Reply) {
  const { text } = reply
  const { asks, context } = await read($, boardAtom)
  if (asks.length === 0) return // a second press
  await update($, boardAtom, b => ({ ...b, asks: [] }))
  const refused = await submitted($, text)
  if (refused !== null) {
    await update($, boardAtom, (b): Board => (b.asks.length === 0 ? { ...b, asks } : b))
    $.ui.toast(`답을 보내지 못했어: ${refused}`)
    return
  }
  const decisions = pressed(asks, reply, await $.clock.now())
  if (context !== null && decisions.length > 0) await changeLog($, log => recordAnswer(log, context.task, decisions))
}

// Why the prompt did not enter; null once it has.
async function submitted($: EngineInterface, text: string): Promise<string | null> {
  try {
    return (await $.prompt.submit({ text, asUser: true, consent: `작업 현황 패널에서 「${text}」 버튼을 눌렀다` })).drop ?? null
  } catch (error) {
    return String(error)
  }
}

const switchSvg = (isOn: boolean) =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="34" height="20" viewBox="0 0 34 20"><rect width="34" height="20" rx="10" fill="${isOn ? BLUE : GRAY}"/><circle cx="${isOn ? 24 : 10}" cy="10" r="8" fill="#fff"/></svg>`

export function registerView(on: On) {
  // Let go of the knob: what a surface module posts is checked before it is saved.
  on('ui.message', { component: 'Pane', requestId: PANE }, async ($, e, next) => {
    const limit = (e.data as { limit?: unknown } | null)?.limit
    if (e.element === 'limit' && isLimit(limit)) await setLimit($, limit)
    return next(e)
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button } = $.ui.resolve(e)
    const board = await read($, boardAtom)
    const gauge = await read($, gaugeAtom)
    const log = await read($, logAtom)
    const groups = await read($, groupsAtom)
    const screen = await read($, screenAtom)
    const options = await read($, optionsAtom)
    const isRunning = await read($, runningAtom)
    // What ended sessions saved and this session does not list yet (hooks/handoff.ts).
    const saved = notShown(await read($, savedAtom), board.tasks)
    const savedTasks = saved.flatMap(s => s.tasks)
    const isTerminal = e.surface === 'terminal'
    const { context, steps } = board

    // ---- pieces ----

    const small = (text: string) => <Text size="footnote" dimColor>{text}</Text>
    // Three states: running is a blue dot that blinks, waiting for a decision an orange ? that blinks, resting a gray dot.
    const markOn = (key: string, color: string, glyph: string, isMoving: boolean) => {
      if (!isMoving || (e.surface !== 'desktop' && e.surface !== 'terminal')) return <Text color={color} weight={glyph === '?' ? 'bold' : undefined}>{glyph}</Text>
      const { Client } = $.ui.resolve(e)
      return <Client key={key} module="./pulse.tsx" width={1} height={1} props={{ color, mark: glyph, isTerminal }} />
    }
    const dot = () => (isRunning ? markOn('pulse', BLUE, '●', true) : isAsked ? markOn('pulse', ORANGE, '?', true) : markOn('pulse', GRAY, '●', false))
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
    const group = (name: Group, title: string, count: number | null, rows: () => any) => (
      <Box flexDirection="column" gap="xs">
        {header(`group:${name}`, title, count, groups[name], () => fold($, name))}
        {groups[name] ? rows() : null}
      </Box>
    )
    const part = (name: string, title: string, count: number | null, rows: () => any) => {
      const isOpen = screen.opened.includes(name)
      return (
        <Box flexDirection="column" gap="xs">
          {header(`part:${name}`, title, count, isOpen, () => flip($, name))}
          {isOpen ? rows() : null}
        </Box>
      )
    }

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
          {level === 'over' ? <Text size="footnote">{`▲ 기준 ${limit}%를 넘었어. 이 일만 끝내고 /clear`}</Text> : null}
        </Box>
      )
    }

    // ---- the list ----

    const ended = steps.filter(s => s.status === 'completed').map(s => s.content)
    const current = steps.find(s => s.status === 'in_progress')
    const upcoming = steps.find(s => s.status === 'pending')

    const isAsked = board.asks.length > 0 && !isRunning

    const answerCard = () => {
      const about = board.asks.length === 1 ? board.asks[0]?.about ?? '' : `정할 것 ${board.asks.length}개를 한 번에 물었어`
      return (
        <Box flexDirection="row" gap={1} width="100%">
          <Box flexShrink={0} width={isTerminal ? 1 : 0.4} backgroundColor={ORANGE} />
          <Box flexDirection="column" gap="sm" flexGrow={1} flexShrink={1}>
            {row(markOn('pulse-ask', ORANGE, '?', true), small('정해 줘'))}
            {about === '' ? null : <Text maxLines={4}>{about}</Text>}
            {replyFor(board.asks).map((r, i) => (
              <Button key={`answer:${i}`} variant={r.isPick ? 'primary' : 'secondary'} label={r.isPick && board.asks[0]?.kind === 'pick' && board.asks.length === 1 ? `${r.label} · 추천` : r.label} onPress={() => sendAnswer($, r)} />
            ))}
          </Box>
        </Box>
      )
    }
    const link = (at: 'decisions' | 'settings', title: string) => (
      <Button key={`open:${at}`} plain label={title} onPress={() => show($, at)}>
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
              <Button key="now" plain label={`지금 하는 일: ${context.task}`} onPress={() => show($, 'task', context.task)}>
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
    // `from` keeps a saved task's key apart from this session's; taskRow takes no third argument, so `.map(taskRow)` holds.
    const keyedRow = (from: string, t: Task, i: number) => {
      const { mark, color } = markOf(t)
      return (
        <Button key={`${from}:${i}:${t.text}`} plain label={t.text} onPress={() => show($, 'task', t.text)}>
          {row(<Text color={color} weight="bold">{mark}</Text>, <Text maxLines={2}>{t.text}</Text>, <Text dimColor>{'›'}</Text>)}
        </Button>
      )
    }
    const taskRow = (t: Task, i: number) => keyedRow('task', t, i)
    const list = () => {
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
          {isEmpty ? small('작업 답이 오면 여기에 지금 하는 일을 보여 줄게') : group('now', '지금', null, nowRows)}
          {isAsked ? answerCard() : null}
          {mine.length === 0 ? null : group('mine', '내 차례', mine.length, () => (
            <Box flexDirection="column" gap="sm">
              {(isAll ? mine : mine.slice(0, MINE_SHOWN)).map(taskRow)}
              {hidden <= 0 ? null : (
                <Button key="mine:more" plain dimColor onPress={() => flip($, 'mine')}>{isAll ? '줄이기' : `${hidden}개 더 보기`}</Button>
              )}
            </Box>
          ))}
          {later.length === 0 ? null : group('later', '예정', later.length, () => (
            <Box flexDirection="column" gap="sm">{later.map((t, i) => taskRow(t, mine.length + i))}</Box>
          ))}
          {savedTasks.length === 0 ? null : group('saved', '저장된 열린 작업', savedTasks.length, () => (
            <Box flexDirection="column" gap="md">
              {saved.map(list => (
                <Box flexDirection="column" gap="sm">
                  {list.label === '' ? null : small(list.label)}
                  {list.tasks.map(t => keyedRow('saved', t, savedTasks.indexOf(t)))}
                </Box>
              ))}
            </Box>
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
          </Box>
        </Box>
      )
    }

    // ---- one task ----

    const back = () => <Button key="back" plain onPress={() => show($, 'list')}>{'‹ 목록'}</Button>
    // On a task's screen the row starts with its day; on the screen of all, days are headings and the row ends with its task.
    const decisionRow = (d: Decision, id: string, task?: string) => {
      const isOpen = screen.opened.includes(id)
      const isPlan = d.choice === '계획대로 진행하기'
      return (
        <Button key={id} plain label={`${day(d.at)} ${d.choice} ${isOpen ? '이유 접기' : '이유 보기'}`} onPress={() => flip($, id)}>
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
    const detail = (name: string) => {
      const isNow = context !== null && context.task === name
      const listed = board.tasks.find(t => t.text === name) ?? board.tasks.find(t => sameTask(t.text, name))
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

    // ---- every decision ----

    const everyDecision = () => {
      const all = allDecisions(log)
      const shown = all.slice(0, DECISIONS_SHOWN)
      const days = [...new Set(shown.map(d => day(d.decision.at)))]
      return (
        <Box flexDirection="column" gap="lg" padding={1}>
          {back()}
          <Text size="heading" weight="semibold">{'결정 모아 보기'}</Text>
          {all.length === 0 ? small('아직 적힌 결정이 없어') : null}
          {days.map(name => (
            <Box flexDirection="column" gap="sm">
              <Text size="footnote" dimColor tabular>{name}</Text>
              {shown.map((d, i) => (day(d.decision.at) === name ? decisionRow(d.decision, `decision:${d.decision.at}:${i}`, d.task) : null))}
            </Box>
          ))}
          {all.length > shown.length ? small(`그 앞의 ${all.length - shown.length}개는 줄였어`) : null}
        </Box>
      )
    }

    // ---- settings ----

    const knob = (isOn: boolean) => {
      if (e.surface === 'terminal') return <Text color={isOn ? BLUE : GRAY}>{isOn ? '[켬]' : '[끔]'}</Text>
      const { Svg } = $.ui.resolve(e)
      return <Svg source={switchSvg(isOn)} alt={isOn ? '켬' : '끔'} width={34} height={20} />
    }
    const settingRow = (r: Row, held: Options) => {
      if (r.kind === 'choice') {
        return (
          <Box flexDirection="column" gap="xs">
            <Text>{r.title}</Text>
            <Box flexDirection="row" gap="xs">
              {r.values.map(v => (
                <Button key={`set:${r.field}:${v.value}`} label={v.label} variant={held[r.field] === v.value ? 'primary' : 'secondary'}
                  onPress={async () => { if (held[r.field] !== v.value) await setSos($, r.field, v.value) }} />
              ))}
            </Box>
          </Box>
        )
      }
      const isOn = held[r.field]
      const press = () => (r.field === 'danger_guard' && isOn ? flip($, CONFIRM) : setSos($, r.field, !isOn))
      return (
        <Button key={`set:${r.field}`} plain label={`${r.title} ${isOn ? '켜짐' : '꺼짐'}`} onPress={press}>
          <Box flexDirection="row" gap={1} alignItems="center" width="100%">
            <Box flexDirection="column" flexGrow={1} flexShrink={1}>
              <Text>{r.title}</Text>
              <Text size="footnote" dimColor>{r.about}</Text>
            </Box>
            <Box flexShrink={0}>{knob(isOn)}</Box>
          </Box>
        </Button>
      )
    }
    const confirmCard = () => (
      <Box flexDirection="row" gap={1} width="100%">
        <Box flexShrink={0} width={isTerminal ? 1 : 0.4} backgroundColor={RED} />
        <Box flexDirection="column" gap="sm" flexGrow={1} flexShrink={1}>
          <Text>{'위험 명령 가드를 끌까?'}</Text>
          {small('홈 폴더 삭제 같은 명령을 막지 않게 돼. 이미 열린 다른 창에서는 계속 막아.')}
          <Box flexDirection="row" gap="xs">
            <Button key="danger:keep" variant="primary" label="그대로 켜 두기" onPress={() => flip($, CONFIRM)} />
            <Button key="danger:off" label="끄기" onPress={async () => { await flip($, CONFIRM); await setSos($, 'danger_guard', false) }} />
          </Box>
        </Box>
      </Box>
    )
    const settings = (held: Options) => (
      <Box flexDirection="column" gap="lg" padding={1}>
        {back()}
        <Box flexDirection="column" gap="xs">
          <Text size="heading" weight="semibold">{'설정'}</Text>
          {small('이 컴퓨터의 모든 창에 적용돼')}
        </Box>
        {SECTIONS.map(part => (
          <Box flexDirection="column" gap="md">
            {small(part.title)}
            {part.rows.map(r => settingRow(r, held))}
          </Box>
        ))}
        {screen.opened.includes(CONFIRM) && held.danger_guard ? confirmCard() : null}
      </Box>
    )

    if (screen.at === 'task') return detail(screen.task)
    if (screen.at === 'decisions') return everyDecision()
    return screen.at === 'settings' && options !== null ? settings(options) : list()
  })
}
