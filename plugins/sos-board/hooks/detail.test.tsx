// A task's own screen: the keyword fields as headed rows, and 진행·완료 buttons that send the person's words to
// this conversation (SPEC AC-20 to AC-24).
import { expect, test } from 'claude-code/testing'
import { LINE, PANE, finish, start, texts, world } from './world'

const GO = '로그인 오류 고치는 PR 올리기'
const PULL = '맥에서 pull 하고 설정 다시 읽기'
const MODEL = '메인 모델을 Opus 5.6으로 올릴지 정하기'
// SPEC AC-04's list: three items, the third with three keyword lines under it.
const SAMPLE = `${LINE}

본문이야.

열린 작업 (이 세션)
  1. 지금 — ${GO} (진행 중)
  2. 지금 — ${PULL} (사용자)
  3. 지금 — ${MODEL} (결정 대기)
     정할 것: 5.6으로 올릴지 / 추천: 올린다 — 같은 값에 성능이 높아
     왜: 다른 세션이 새 모델 출시를 알렸어
     뒤: 2번 · 같은 일: 세션 57bc559d 1번`
const listOf = (lines: string[]) => `${LINE}\n\n본문이야.\n\n열린 작업 (이 세션)\n${lines.join('\n')}`

const button = (ui: any, key: string) => ui.find({ type: 'Button', key })
const textList = async (ui: any) => (await ui.findAll({ type: 'Text' })).map((t: any) => String(t.text))
// Opens a task's screen by its row, wherever the row is listed.
const open = async (ui: any, name: string, from = 'task') => {
  const row = (await ui.findAll({ type: 'Button' })).find((b: any) => String(b.key).startsWith(`${from}:`) && String(b.key).endsWith(`:${name}`))
  expect(row).toBeDefined()
  await ui.press({ key: row.key })
}
const mounted = async ($: any, on: any, answer: string, opts: any = {}) => {
  world(on, opts)
  await start($)
  await finish($, answer)
  return $.ui.mount(PANE)
}

test('TC-020-1 the task screen shows 정할 것, 내 추천 and 왜 in that order', async ($: any, on: any) => {
  const ui = await mounted($, on, SAMPLE)
  await open(ui, MODEL)
  const lines = await textList(ui)
  const at = (t: string) => lines.findIndex((l: string) => l === t || l.startsWith(`${t}  `))
  const order = [MODEL, '정할 것', '5.6으로 올릴지', '내 추천', '올린다 — 같은 값에 성능이 높아', '왜', '다른 세션이 새 모델 출시를 알렸어', '결정']
  for (const t of order) expect(at(t)).toBeGreaterThan(-1)
  expect(order.map(at)).toEqual([...order.map(at)].sort((a, b) => a - b))
  await ui.unmount()
})

test('TC-020-1 the fields come between the status line and 지금 상태', async ($: any, on: any) => {
  const ui = await mounted($, on, listOf([
    '  1. 지금 — 로그인 오류 고치기 (결정 대기) — 서버 로그부터 볼게',
    '     정할 것: 고칠 순서 / 추천: 로그부터 — 원인이 보여',
    '     왜: 어제 오류가 늘었어',
  ]))
  await open(ui, '로그인 오류 고치기')
  const lines = await textList(ui)
  const at = (t: string) => lines.findIndex((l: string) => l === t || l.startsWith(`${t}  `))
  const order = ['로그인 오류 고치기', '결정 대기 · 지금', '정할 것', '내 추천', '왜', '지금 상태', '서버 로그부터 볼게', '결정']
  for (const t of order) expect(at(t)).toBeGreaterThan(-1)
  expect(order.map(at)).toEqual([...order.map(at)].sort((a, b) => a - b))
  // The buttons stand under the fields, above 지금 상태: walk the drawn tree in order.
  const order2 = (await ui.findAll({})).map((n: any) => (n.type === 'Button' ? `button:${n.key}` : n.type === 'Text' ? String(n.text) : ''))
  // Only the 결정 heading carries a count ("결정  N"); every other entry must match exactly.
  const seq = ['어제 오류가 늘었어', 'button:act:go', 'button:act:done', '지금 상태', '결정'].map(t => order2.findIndex((o: string) => o === t || (t === '결정' && o.startsWith(`${t}  `))))
  for (const i of seq) expect(i).toBeGreaterThan(-1)
  expect(seq).toEqual([...seq].sort((a, b) => a - b))
  await ui.unmount()
})

test('TC-020-2 a field that was not written draws no heading', async ($: any, on: any) => {
  const ui = await mounted($, on, listOf([
    '  1. 지금 — 추천만 있는 일 (결정 대기)',
    '     추천: 그대로 둔다',
    `  2. 지금 — ${PULL} (사용자)`,
  ]))
  await open(ui, '추천만 있는 일')
  let lines = await textList(ui)
  expect(lines).toContain('내 추천')
  expect(lines).toContain('그대로 둔다')
  expect(lines).not.toContain('정할 것')
  expect(lines).not.toContain('왜')
  await ui.press({ key: 'back' })
  await open(ui, PULL)
  lines = await textList(ui)
  for (const t of ['정할 것', '내 추천', '왜']) expect(lines).not.toContain(t)
  await ui.unmount()
})

test("TC-020-3 a document named in 왜 is listed with the task's documents", async ($: any, on: any) => {
  const ui = await mounted($, on, listOf([
    '  1. 지금 — 로그인 오류 고치기 (사용자)',
    '     왜: 계획은 docs/plans/login-fix.md 에 있어',
  ]))
  await open(ui, '로그인 오류 고치기')
  await ui.press({ key: 'part:docs' })
  expect(await textList(ui)).toContain('docs/plans/login-fix.md')
  await ui.unmount()
})

test('TC-021-1 진행 on an open task asks to go on with it now', async ($: any, on: any) => {
  const sent: any[] = []
  const ui = await mounted($, on, SAMPLE, { sent })
  await open(ui, PULL)
  await ui.press({ key: 'act:go' })
  expect(sent.map(s => s.text)).toEqual([`「${PULL}」 지금 진행해`])
  await ui.unmount()
})

test('TC-021-2 진행 on a waiting decision asks for the question now', async ($: any, on: any) => {
  const sent: any[] = []
  const ui = await mounted($, on, SAMPLE, { sent })
  await open(ui, MODEL)
  await ui.press({ key: 'act:go' })
  expect(sent.map(s => s.text)).toEqual([`「${MODEL}」 정할 것을 지금 물어봐`])
  await ui.unmount()
})

test('TC-021-3 완료 asks to close the task', async ($: any, on: any) => {
  const sent: any[] = []
  const ui = await mounted($, on, SAMPLE, { sent })
  await open(ui, MODEL)
  await ui.press({ key: 'act:done' })
  expect(sent.map(s => s.text)).toEqual([`「${MODEL}」 완료로 처리해`])
  await ui.unmount()
})

test('TC-021-4 the words go once, as the person', async ($: any, on: any) => {
  const sent: any[] = []
  const ui = await mounted($, on, SAMPLE, { sent })
  await open(ui, PULL)
  expect((await button(ui, 'act:go')).props.label).toBe('진행')
  expect((await button(ui, 'act:done')).props.label).toBe('완료')
  await ui.press({ key: 'act:go' })
  expect(sent).toHaveLength(1)
  expect(sent[0].origin).toMatchObject({ kind: 'plugin', asUser: true })
  await ui.unmount()
})

test('TC-021-5 a task that is in no list has no buttons', async ($: any, on: any) => {
  const ui = await mounted($, on, SAMPLE)
  await open(ui, PULL)
  // The next reply leaves the task out: it was done or closed.
  await finish($, listOf([`  1. 지금 — ${GO} (진행 중)`]))
  expect(await textList(ui)).toContain('목록에서 빠짐')
  expect(await button(ui, 'act:go')).toBeUndefined()
  expect(await button(ui, 'act:done')).toBeUndefined()
  // The task in hand (the context line) is in no open-task list here.
  await ui.press({ key: 'back' })
  await ui.press({ key: 'now' })
  expect(await button(ui, 'act:go')).toBeUndefined()
  expect(await button(ui, 'act:done')).toBeUndefined()
  await ui.unmount()
})

test('TC-021-6 the name goes as written inside the quotes', async ($: any, on: any) => {
  const sent: any[] = []
  const ui = await mounted($, on, listOf(['  1. 지금 — 「초안」 고치기 (사용자)']), { sent })
  await open(ui, '「초안」 고치기')
  await ui.press({ key: 'act:go' })
  expect(sent.map(s => s.text)).toEqual(['「「초안」 고치기」 지금 진행해'])
  await ui.unmount()
})

test('TC-021-5 the task in hand named as a saved task takes neither its buttons nor its fields', async ($: any, on: any) => {
  const held = '패널 색을 바꿀지 정하기'
  const ui = await mounted($, on, listOf([`  1. 지금 — ${GO} (진행 중)`]).replace(LINE, `▶ [맥 · my-app] 작업: ${held} — 시작 (남은 것: 확인)`), { handoff: PAST })
  await ui.press({ key: 'now' })
  expect(await button(ui, 'act:go')).toBeUndefined()
  expect(await button(ui, 'act:done')).toBeUndefined()
  for (const t of ['정할 것', '내 추천', '색을 바꿀지']) expect(await textList(ui)).not.toContain(t)
  // Opened from the map, the saved task is itself: its fields and buttons are there.
  await ui.press({ key: 'back' })
  await ui.press({ key: 'open:map' })
  await open(ui, held, 'saved')
  expect(await button(ui, 'act:go')).toBeDefined()
  expect(await textList(ui)).toContain('색을 바꿀지')
  await ui.unmount()
})

const NOTE = '답하는 중이야. 끝나면 버튼을 누를 수 있어'

test('TC-022-1 while a turn runs the buttons give way to a note', async ($: any, on: any) => {
  const sent: any[] = []
  world(on, { sent })
  await start($)
  await finish($, SAMPLE)
  await $.turn.start({ text: '응', turnId: 't2' })
  const ui = await $.ui.mount(PANE)
  await open(ui, PULL)
  expect(await button(ui, 'act:go')).toBeUndefined()
  expect(await button(ui, 'act:done')).toBeUndefined()
  expect(await texts(ui)).toContain(NOTE)
  expect(sent).toHaveLength(0)
  await ui.unmount()
})

test('TC-022-2 the buttons are back when the turn ends', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, SAMPLE)
  await $.turn.start({ text: '응', turnId: 't2' })
  const ui = await $.ui.mount(PANE)
  await open(ui, PULL)
  await finish($, SAMPLE)
  expect(await button(ui, 'act:go')).toBeDefined()
  expect(await button(ui, 'act:done')).toBeDefined()
  expect(await texts(ui)).not.toContain(NOTE)
  await ui.unmount()
})

test('TC-022-3 a second press right after the first sends nothing', async ($: any, on: any) => {
  const sent: any[] = []
  const ui = await mounted($, on, SAMPLE, { sent })
  await open(ui, PULL)
  await ui.press({ key: 'act:go' })
  expect(await button(ui, 'act:go')).toBeUndefined()
  expect(await button(ui, 'act:done')).toBeUndefined()
  expect(sent).toHaveLength(1)
  await ui.unmount()
})

test('TC-022-3 two presses at once send once', async ($: any, on: any) => {
  const sent: any[] = []
  const ui = await mounted($, on, SAMPLE, { sent })
  await open(ui, PULL)
  // Neither press waits for the other; the second may find the button gone, and nothing else may go wrong.
  const gone = (error: unknown) => { if (!String(error).includes('no Button')) throw error }
  await Promise.all([ui.press({ key: 'act:go' }), ui.press({ key: 'act:go' })].map(p => p.catch(gone)))
  expect(sent).toHaveLength(1)
  await ui.unmount()
})

test('TC-023-1 a refused prompt is told and the buttons stay', async ($: any, on: any) => {
  const toasts: string[] = []
  const sent: any[] = []
  const opts: any = { toasts, sent, drop: 'no' }
  const ui = await mounted($, on, SAMPLE, opts)
  await open(ui, PULL)
  await ui.press({ key: 'act:go' })
  expect(toasts).toContain('보내지 못했어: no')
  expect(await button(ui, 'act:go')).toBeDefined()
  expect(await button(ui, 'act:done')).toBeDefined()
  // The next press goes: the refusal left nothing held.
  opts.drop = undefined
  await ui.press({ key: 'act:go' })
  expect(sent.map(s => s.text)).toEqual(['「맥에서 pull 하고 설정 다시 읽기」 지금 진행해', '「맥에서 pull 하고 설정 다시 읽기」 지금 진행해'])
  expect(await button(ui, 'act:go')).toBeUndefined()
  await ui.unmount()
})

test('TC-023-2 a thrown submit is told the same way', async ($: any, on: any) => {
  const toasts: string[] = []
  const ui = await mounted($, on, SAMPLE, { toasts, raise: 'boom' })
  await open(ui, PULL)
  await ui.press({ key: 'act:done' })
  expect(toasts.some(t => t.startsWith('보내지 못했어: '))).toBe(true)
  expect(await button(ui, 'act:go')).toBeDefined()
  expect(await button(ui, 'act:done')).toBeDefined()
  expect(await textList(ui)).toContain(PULL)
  await ui.unmount()
})

// A past conversation's section in HANDOFF.md, its decision carrying keyword lines.
const PAST = `# HANDOFF

<!-- open-tasks:start -->

<!-- open-tasks:session id=57bc559d-1111-2222-3333-444455556666 saved=2026-12-23T18:20:00+09:00 -->
### 세션 57bc559d · 저장

열린 작업 (이 세션)
  1. 지금 — 리눅스에서 설정 옮기기 (진행 중)
  2. 지금 — 패널 색을 바꿀지 정하기 (결정 대기)
     정할 것: 색을 바꿀지 / 추천: 그대로 둔다 — 두 화면에서 읽혀
     왜: 어두운 화면에서 흐리다는 말이 있었어

<!-- open-tasks:end -->
`
const pastMounted = async ($: any, on: any, opts: any = {}) => {
  const ui = await mounted($, on, listOf([`  1. 지금 — ${GO} (진행 중)`]), { handoff: PAST, ...opts })
  await ui.press({ key: 'open:map' })
  return ui
}

test("TC-024-1 a past conversation's task shows the same fields", async ($: any, on: any) => {
  const ui = await pastMounted($, on)
  await open(ui, '패널 색을 바꿀지 정하기', 'saved')
  const lines = await textList(ui)
  for (const t of ['정할 것', '색을 바꿀지', '내 추천', '그대로 둔다 — 두 화면에서 읽혀', '왜', '어두운 화면에서 흐리다는 말이 있었어']) expect(lines).toContain(t)
  await ui.unmount()
})

test('TC-024-2 its buttons send the same words to this conversation', async ($: any, on: any) => {
  const sent: any[] = []
  const ui = await pastMounted($, on, { sent })
  await open(ui, '리눅스에서 설정 옮기기', 'saved')
  await ui.press({ key: 'act:go' })
  await finish($, listOf([`  1. 지금 — ${GO} (진행 중)`]))
  await ui.press({ key: 'back' })
  await ui.press({ key: 'open:map' })
  await open(ui, '패널 색을 바꿀지 정하기', 'saved')
  await ui.press({ key: 'act:go' })
  await finish($, listOf([`  1. 지금 — ${GO} (진행 중)`]))
  await ui.press({ key: 'act:done' })
  expect(sent.map(s => s.text)).toEqual([
    '「리눅스에서 설정 옮기기」 지금 진행해',
    '「패널 색을 바꿀지 정하기」 정할 것을 지금 물어봐',
    '「패널 색을 바꿀지 정하기」 완료로 처리해',
  ])
  await ui.unmount()
})

test('TC-024-3 it is marked as saved in the handoff file', async ($: any, on: any) => {
  const ui = await pastMounted($, on)
  await open(ui, '패널 색을 바꿀지 정하기', 'saved')
  expect((await textList(ui)).some((l: string) => l.includes('HANDOFF 에 저장됨'))).toBe(true)
  await ui.unmount()
})

// 완료 측정 설계 (docs/features/2026-12-26_measure-design, AC-13): the measure fields follow 왜, only when written.
test('MC-013-1 the measure fields follow 왜 in order', async ($: any, on: any) => {
  const ui = await mounted($, on, listOf([
    '  1. 지금 — 검사 속도 올리기 (결정 대기)',
    '     정할 것: 캐시를 쓸지 / 추천: 쓴다 — 두 배 빨라',
    '     왜: 머지가 느려',
    '     가설: 캐시를 쓰면 검사가 절반이 된다',
    '     기준선: `bash x.sh` → 120초',
    '     판정: 60초 이하면 채택',
    '     결과: 120초 → 55초, 채택',
    '     측정 문서: docs/features/2026-12-27_cache/MEASURE.md',
  ]))
  await open(ui, '검사 속도 올리기')
  const lines = await textList(ui)
  const at = (t: string) => lines.findIndex((l: string) => l === t)
  const order = ['정할 것', '내 추천', '왜', '가설', '기준선', '판정', '결과', '측정 문서']
  for (const t of order) expect(at(t)).toBeGreaterThan(-1)
  expect(order.map(at)).toEqual([...order.map(at)].sort((a, b) => a - b))
  expect(lines).toContain('120초 → 55초, 채택')
  await ui.unmount()
})

test('MC-013-2 a measure field not written draws no heading', async ($: any, on: any) => {
  const ui = await mounted($, on, listOf([
    '  1. 지금 — 가설만 있는 일 (결정 대기)',
    '     가설: 빨라진다',
  ]))
  await open(ui, '가설만 있는 일')
  const lines = await textList(ui)
  expect(lines).toContain('가설')
  for (const t of ['기준선', '판정', '결과', '측정 문서']) expect(lines).not.toContain(t)
  await ui.unmount()
})
