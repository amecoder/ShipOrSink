import { expect, test } from 'claude-code/testing'
import { EMPTY_BOARD, afterClear, afterReply, applyPlan, gaugeLevel, isMine, parseContext, parseTasks, sameTask, usePersonWords, wordsFrom } from './board'
import { limitFrom } from './options'
import { ASK, BLOCK, LATER, LINE, NOON, PANE, finish, reply, start, submit, texts, usage, world } from './world'

test('the context line splits into task, position and next', () => {
  expect(parseContext(reply([ASK]))).toEqual({ place: '맥 · my-app', task: '작업 현황 패널', now: '설계 정리 끝', next: '사용자 승인' })
  expect(parseContext('▶ [맥 · a] 작업: 이름만')).toEqual({ place: '맥 · a', task: '이름만', now: '', next: '' })
  expect(parseContext('▶ [맥 · a] 작업: `x.py` 고치기 — $\\color{green}{\\textbf{통과}}$ (남은 것: 함수(f) 보기)')).toEqual({ place: '맥 · a', task: 'x.py 고치기', now: '통과', next: '함수(f) 보기' })
  expect(parseContext('그냥 답')).toBeNull()
  expect(parseContext('```\n' + LINE + '\n```')).toBeNull()
})

test('open tasks parse into when, text, state and note', () => {
  expect(parseTasks(reply([ASK, LATER]))).toEqual([
    { when: '지금', text: '패널을 만들지 정하기', state: '결정 대기', note: '' },
    { when: '12-26', text: '스킬 3개의 사용 횟수 다시 세기', state: '예정', note: 'docs/a.md' },
  ])
  expect(parseTasks('본문\n\n열린 작업: 없음')).toEqual([])
  expect(parseTasks('목록 없는 답')).toBeNull()
})

test('a task that leaves the list is dropped, a reworded one is the same', () => {
  const first = afterReply(EMPTY_BOARD, reply([ASK, LATER]))
  expect(first.dropped).toEqual([])
  const second = afterReply(first, reply(['지금 — 작업 현황 패널을 만들지 정하기 (결정 대기)']))
  expect(second.dropped).toEqual(['스킬 3개의 사용 횟수 다시 세기'])
  expect(second.tasks).toHaveLength(1)
  const back = afterReply(second, reply([ASK, LATER]))
  expect(back.dropped).toEqual([])
  expect(sameTask('맥 도구 판 올리기', '리눅스 주간 리서치 보기')).toBe(false)
})

test('a reply without a list or a context line keeps what stood', () => {
  const first = afterReply(EMPTY_BOARD, reply([ASK]))
  expect(afterReply(first, '짧은 답이야.')).toEqual(first)
})

test('a new task keeps the earlier names, three at most', () => {
  const at = (n: string) => `▶ [맥 · a] 작업: ${n} — 함`
  const b = ['하나', '둘', '둘', '셋', '넷', '다섯'].reduce((s, n) => afterReply(s, at(n)), EMPTY_BOARD)
  expect(b.context?.task).toBe('다섯')
  expect(b.earlier).toEqual(['넷', '셋', '둘'])
})

const plan = { items: [{ content: '읽기', status: 'in_progress' }, { content: '쓰기', status: 'pending' }, { content: '확인', status: 'pending' }] }

test('plan calls move the steps: items, advance, done and start', () => {
  const a = applyPlan(EMPTY_BOARD, plan)
  expect(a.steps.map(s => s.status)).toEqual(['in_progress', 'pending', 'pending'])
  const b = applyPlan(a, { advance: true })
  expect(b.steps.map(s => s.status)).toEqual(['completed', 'in_progress', 'pending'])
  const c = applyPlan(b, { done: [2], start: 3 })
  expect(c.steps.map(s => s.status)).toEqual(['completed', 'completed', 'in_progress'])
  // A new plan keeps what the old one finished.
  const d = applyPlan(c, { items: [{ content: '새 일', status: 'in_progress' }] })
  expect(d.finished).toEqual(['읽기', '쓰기'])
  expect(applyPlan(a, { items: 'x' } as any)).toEqual(a)
})

test('/clear keeps the context and open tasks and empties the rest', () => {
  const full = { ...applyPlan(afterReply(afterReply(EMPTY_BOARD, reply([ASK, LATER])), reply([ASK])), plan), finished: ['옛 일'] }
  const b = afterClear(full)
  expect(b.context).toEqual(full.context)
  expect(b.tasks).toEqual(full.tasks)
  expect([b.steps, b.finished, b.dropped]).toEqual([[], [], []])
})

test('the gauge is near its limit from 32% and over it from 40% of a 40% limit', () => {
  expect([31, 32, 39, 40].map(p => gaugeLevel(p, 40))).toEqual(['ok', 'near', 'near', 'over'])
  expect(gaugeLevel(99, null)).toBe('ok')
})

test('the limit is the sos option, 40 when unset, none when off or unreadable', () => {
  const s = (options?: unknown, on = true) => JSON.stringify({ enabledPlugins: { 'sos@shiporsink': on }, pluginConfigs: { 'sos@shiporsink': { options } } })
  expect(limitFrom(s({}))).toBe(40)
  expect(limitFrom(s({ context_guard_pct: 55 }))).toBe(55)
  expect(limitFrom(s({ context_guard_pct: '30' }))).toBe(30)
  expect(limitFrom(s({ context_guard_pct: 0 }))).toBeNull()
  expect(limitFrom(s({}, false))).toBeNull()
  expect(limitFrom('{broken')).toBeNull()
})

// ---- the mod over the engine's events ----

const PLAN_TOOL = 'mcp__ccd_turn__update_plan'

test('the list shows what is now and mine, and folds the rest', async ($: any, on: any) => {
  world(on)
  on('tool.call', () => ({ result: {} }))
  await start($)
  await $.tool.call({ tool: PLAN_TOOL, ...plan })
  await $.tool.call({ tool: PLAN_TOOL, advance: true })
  await finish($, reply([LATER, ASK]), { reason: 'aborted', isAborted: true })
  const ui = await $.ui.mount(PANE)
  expect(JSON.stringify(await ui.drawn({ in: 'limit' }))).toContain('컨텍스트 10%')
  const all = await texts(ui)
  for (const part of ['작업 현황 패널', '쓰기 · 2/3', '다음: 확인', '이 대화에서 내가 할 일  1', '패널을 만들지 정하기', '예정  1', '완료  1']) expect(all).toContain(part)
  // What can wait is folded, and the list leaves dates, states and documents to the task's own screen.
  for (const part of ['읽기', '스킬 3개의', '결정 대기', '12-26', 'docs/a.md']) expect(all).not.toContain(part)
  await ui.press({ key: 'group:later' })
  await ui.press({ key: 'group:done' })
  const opened = await texts(ui)
  expect(opened).toContain('스킬 3개의 사용 횟수 다시 세기')
  expect(opened).toContain('읽기')
  await ui.unmount()
})

test('a refused or a subagent plan call changes nothing', async ($: any, on: any) => {
  world(on)
  on('tool.call', (_: any, e: any) => (e.agentId ? { result: {} } : { deny: 'locked' }))
  await start($)
  await $.tool.call({ tool: PLAN_TOOL, ...plan })
  await $.tool.call({ tool: PLAN_TOOL, ...plan, agentId: 'a1' })
  const ui = await $.ui.mount(PANE)
  expect(await texts(ui)).not.toContain('읽기')
  await ui.unmount()
})

test('a normal end finishes the last step; a subagent reply is not read', async ($: any, on: any) => {
  world(on)
  on('tool.call', () => ({ result: {} }))
  await start($)
  await $.tool.call({ tool: PLAN_TOOL, items: [{ content: '하나뿐', status: 'in_progress' }] })
  await finish($, LINE, { agentId: 'a1' })
  let ui = await $.ui.mount(PANE)
  expect(await texts(ui)).not.toContain('설계 정리 끝')
  expect(await texts(ui)).not.toContain('✓ 하나뿐')
  await ui.unmount()
  await finish($, LINE)
  ui = await $.ui.mount(PANE)
  await ui.press({ key: 'group:done' })
  expect(await ui.find({ type: 'Text', text: /✓/ })).toBeDefined()
  await ui.unmount()
})

test('the gauge follows session.measure and says what to do over the limit', async ($: any, on: any) => {
  world(on)
  await start($)
  const at = async (p: number) => {
    await $.session.measure({ context: usage(p), rateLimits: [], changed: ['context'] })
    const ui = await $.ui.mount(PANE)
    const color = JSON.stringify(await ui.drawn({ in: 'limit' })).match(/#[0-9a-f]{6}/)?.[0]
    const out = { color, all: await texts(ui) }
    await ui.unmount()
    return out
  }
  const [calm, near, over] = [await at(31), await at(32), await at(40)]
  expect(new Set([calm.color, near.color, over.color]).size).toBe(3)
  expect(calm.all).not.toContain('기준')
  expect(near.all).toContain('기준 40%에 가까워')
  expect(over.all).toContain('기준 40%를 넘었어. 이 일만 끝내고 /clear')
})

test('unreadable settings leave the usage without a limit', async ($: any, on: any) => {
  world(on, { settings: new Error('EACCES'), percent: 50 })
  await start($)
  const ui = await $.ui.mount(PANE)
  const all = await texts(ui)
  expect(all).toContain('50%')
  expect(all).not.toContain('기준')
  await ui.unmount()
})

test('/clear keeps the context and tasks in the pane and empties the gauge', async ($: any, on: any) => {
  world(on, { percent: 45 })
  on('tool.call', () => ({ result: {} }))
  await start($)
  await $.tool.call({ tool: PLAN_TOOL, ...plan })
  await finish($, reply([ASK]), { reason: 'aborted', isAborted: true })
  await $.session.end({ reason: 'clear', sessionId: 's1', resume: {} })
  const ui = await $.ui.mount(PANE)
  const all = await texts(ui)
  expect(all).toContain('설계 정리 끝')
  expect(all).toContain('패널을 만들지 정하기')
  expect(all).not.toContain('읽기')
  expect(all).not.toContain('45%')
  await ui.unmount()
})

test('a session opened again draws its board from the store', async ($: any, on: any) => {
  const board = afterReply(EMPTY_BOARD, reply([ASK]))
  world(on, { store: { 'board:s1': { shape: 'board-2', board } } })
  await start($)
  const ui = await $.ui.mount(PANE)
  expect(await texts(ui)).toContain('설계 정리 끝')
  await ui.unmount()
})

test('a board stored in another shape is not drawn', async ($: any, on: any) => {
  world(on, { store: { 'board:s1': { shape: 'old', board: { context: 3 } } } })
  await start($)
  const ui = await $.ui.mount(PANE)
  expect(await texts(ui)).toContain('작업 답이 오면')
  await ui.unmount()
})

const MSG = { plugin: 'sos-board', component: 'AssistantMessage', requestId: 'm1', props: { text: reply([ASK]), isFirstOfReply: true } } as const
const engine = (on: any) => on('ui.render', ($: any, e: any) => { const { Text } = $.ui.resolve(e); return <Text>{`engine:${e.props.text}`}</Text> })

test('/fold opens and closes the pane', async ($: any, on: any) => {
  const open = world(on)
  await start($)
  expect((await $.command.run({ command: 'fold', args: '' })).text).toContain('열었어')
  expect(open.has('work-board')).toBe(true)
  expect((await $.command.run({ command: 'fold', args: '' })).text).toContain('닫았어')
  expect(open.has('work-board')).toBe(false)
})

test('where no pane can be placed /fold unfolds the list as before', async ($: any, on: any) => {
  const open = world(on, { placed: false })
  engine(on)
  await start($)
  expect((await $.command.run({ command: 'fold', args: '' })).text).toContain('펼쳤어')
  expect(open.size).toBe(0)
  const ui = await $.ui.mount({ ...MSG, surface: 'terminal' })
  expect(await texts(ui)).toContain('패널을 만들지 정하기')
  await ui.unmount()
  expect((await $.command.run({ command: 'fold', args: '' })).text).toContain('접었어')
})

test('the desktop reply keeps one line that opens the pane', async ($: any, on: any) => {
  const open = world(on)
  engine(on)
  await start($)
  const ui = await $.ui.mount({ ...MSG, surface: 'desktop' })
  const button = await ui.find({ type: 'Button', text: /열린 작업 1개 · 패널에서 보기/ })
  expect(button).toBeDefined()
  await ui.press({ key: 'open-tasks' })
  expect(open.has('work-board')).toBe(true)
  await ui.unmount()
})

// The kit cannot answer session.load, so the way back is tested through session.start, which calls the same restore.
test('leaving for another session empties the board; coming back brings it', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, reply([ASK]))
  await $.session.end({ reason: 'resume', sessionId: 's1', resume: {} })
  let ui = await $.ui.mount(PANE)
  expect(await texts(ui)).not.toContain('설계 정리 끝')
  await ui.unmount()
  await start($)
  ui = await $.ui.mount(PANE)
  expect(await texts(ui)).toContain('설계 정리 끝')
  await ui.unmount()
})

// ---- the task screen and what was decided (0.12.0) ----

test('one press leads from the list to what was decided, one more leads back', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, BLOCK)
  await submit($, '응')
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'now' })
  const all = await texts(ui)
  for (const part of ['12-20', '개수 상자 빼기', '다른 안: 그대로 두기', '결정  1', '설계 정리 끝', '12-20 시작']) expect(all).toContain(part)
  expect(all).not.toContain('글자가 먼저야')
  await ui.press({ key: `decision:${NOON}:0` })
  expect(await texts(ui)).toContain('글자가 먼저야')
  await ui.press({ key: 'back' })
  expect(await texts(ui)).toContain('이 대화에서 내가 할 일')
  await ui.unmount()
})

test('an open task shows its state, documents and the decisions of the task it came from', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, BLOCK)
  await submit($, '응')
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'group:later' })
  await ui.press({ key: 'task:1:스킬 3개의 사용 횟수 다시 세기' })
  await ui.press({ key: 'part:docs' })
  const all = await texts(ui)
  for (const part of ['예정 · 12-26', 'docs/a.md', '「작업 현황 패널」 작업에서 나온 일', '개수 상자 빼기']) expect(all).toContain(part)
  await ui.unmount()
})

test('only the next words of the person answer, and once', { options: { keep_own_words: true } }, async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, BLOCK)
  await submit($, '응', { origin: { kind: 'task-notification' } })
  await submit($, '/fold', { command: { name: 'fold' } })
  await submit($, '응', { isMeta: true })
  await submit($, '반만 남겨 줘')
  await submit($, '응')
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'now' })
  const all = await texts(ui)
  expect(all).toContain('결정  1')
  expect(all).toContain('「반만 남겨 줘」')
  await ui.unmount()
})

test('decisions and folded groups outlive the conversation; another repository has its own', async ($: any, on: any) => {
  const opts = { root: '/one' }
  world(on, opts)
  await start($)
  await finish($, BLOCK)
  await submit($, '응')
  let ui = await $.ui.mount(PANE)
  await ui.press({ key: 'group:mine' })
  await ui.unmount()
  await $.session.end({ reason: 'clear', sessionId: 's1', resume: {} })
  await start($)
  ui = await $.ui.mount(PANE)
  expect(await texts(ui)).not.toContain('패널을 만들지 정하기')
  await ui.press({ key: 'now' })
  expect(await texts(ui)).toContain('결정  1')
  await ui.press({ key: 'back' })
  await ui.unmount()
  opts.root = '/two'
  await start($)
  ui = await $.ui.mount(PANE)
  await ui.press({ key: 'now' })
  expect(await texts(ui)).toContain('결정  0')
  await ui.unmount()
})

test('the dot moves only while a turn runs', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, reply([ASK]))
  const moving = async (surface: string) => {
    const ui = await $.ui.mount({ ...PANE, surface })
    const found = await ui.find({ type: 'Client', key: 'pulse' })
    await ui.unmount()
    return found !== undefined
  }
  expect(await moving('desktop')).toBe(false)
  await $.turn.start({ text: '응', turnId: 't2' })
  expect([await moving('desktop'), await moving('terminal'), await moving('mobile')]).toEqual([true, true, false])
  await finish($, reply([ASK]))
  expect(await moving('desktop')).toBe(false)
})

test('the three states differ in color and shape: running blue dot, asking orange ?, resting gray dot', async ($: any, on: any) => {
  world(on)
  await start($)
  const pane = async (surface = 'desktop') => $.ui.mount({ ...PANE, surface })
  const pulses = async (ui: any) => (await ui.findAll({ type: 'Client' })).filter((c: any) => String(c.key).startsWith('pulse'))
  // Resting: a gray dot that stays still and uses no moving module.
  await finish($, reply([ASK]))
  let ui = await pane()
  expect(await pulses(ui)).toHaveLength(0)
  const rest = (await ui.findAll({ type: 'Text' })).filter((t: any) => t.text === '●')
  expect(rest.length).toBeGreaterThan(0)
  for (const t of rest) expect(t.props.color).toBe('#8b949e')
  await ui.unmount()
  // Asking: both marks, in the card on top and in the "정해 줘" card, are an orange ? that blinks.
  await finish($, BLOCK)
  ui = await pane()
  const asking = await pulses(ui)
  expect(asking).toHaveLength(2)
  for (const c of asking) expect(c.props.props).toEqual({ color: '#e8710a', mark: '?', isTerminal: false })
  await ui.unmount()
  // Running: the blue dot blinks.
  await $.turn.start({ text: '응', turnId: 't2' })
  ui = await pane()
  const running = await pulses(ui)
  expect(running).toHaveLength(1)
  expect(running[0].props.props).toEqual({ color: '#3b82f6', mark: '●', isTerminal: false })
  await ui.unmount()
})

test('a reply ending in a question asks with no buttons', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, reply([ASK]).replace('본문이야.', '두 가지 길이 있어.\n\n어느 쪽으로 갈까?'))
  const ui = await $.ui.mount(PANE)
  const all = await texts(ui)
  expect(all).toContain('정해 줘')
  expect(all).toContain('어느 쪽으로 갈까?')
  expect(await ui.find({ type: 'Button', key: 'answer:0' })).toBeUndefined()
  await ui.unmount()
})

test('three of mine show at first, the rest on a press', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, reply(['사과 사기', '편지 쓰기', '방 청소하기', '책 반납하기'].map(t => `지금 — ${t} (사용자)`)))
  const ui = await $.ui.mount(PANE)
  expect(await texts(ui)).not.toContain('책 반납하기')
  await ui.press({ key: 'mine:more' })
  expect(await texts(ui)).toContain('책 반납하기')
  await ui.unmount()
})

// ---- sos-board as a mod of its own (0.11.0) ----

test('only 결정 대기 and 사용자 are mine; person_words adds words read as a state and as mine', () => {
  const task = () => parseTasks(reply(['지금 — 사과 사기 (팀장)']))?.[0]
  expect(task()?.state).toBe('')
  expect(wordsFrom('팀장, 예정 ,, ')).toEqual(['팀장'])
  expect(wordsFrom(undefined)).toEqual([])
  usePersonWords(['팀장'])
  expect(task()?.state).toBe('팀장')
  expect(isMine(task()!)).toBe(true)
  usePersonWords([])
  expect(isMine({ when: '', text: 'a', state: '사용자', note: '' })).toBe(true)
  expect(isMine({ when: '', text: 'a', state: '예정', note: '' })).toBe(false)
})

test('the person_words option reaches the pane', { options: { person_words: '팀장' } }, async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, reply(['지금 — 사과 사기 (팀장)', '12-30 — 편지 쓰기 (예정)']))
  const ui = await $.ui.mount(PANE)
  const shown = await texts(ui)
  expect(shown).toContain('사과 사기')
  expect(shown).not.toContain('사과 사기 (팀장)')
  await ui.unmount()
})

test('the list is taken off the reply and folded; the rest goes beneath without it', async ($: any, on: any) => {
  world(on)
  engine(on)
  await start($)
  const ui = await $.ui.mount({ ...MSG, surface: 'terminal' })
  const beneath = (await ui.findAll({ type: 'Text', text: /^engine:/ })).map((t: any) => t.text)
  expect(beneath).toEqual([`engine:${LINE}\n\n본문이야.`])
  expect(await ui.find({ type: 'Text', text: /열린 작업 1개 접힘 · \/fold 로 보기/ })).toBeDefined()
  expect(await texts(ui)).not.toContain('패널을 만들지 정하기')
  await ui.unmount()
})

test('a reply that is the list alone sends nothing beneath', async ($: any, on: any) => {
  world(on)
  engine(on)
  await start($)
  const ui = await $.ui.mount({ ...MSG, surface: 'terminal', props: { text: '열린 작업 (이 세션)\n  1. 할 일 (사용자)', isFirstOfReply: false } })
  expect(await ui.find({ type: 'Text', text: /^engine:/ })).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: /열린 작업 1개 접힘/ })).toBeDefined()
  await ui.unmount()
})
