import { expect, test } from 'claude-code/testing'
import { notShown, parseSaved } from './handoff'
import { ASK, PANE, finish, reply, start, texts, world } from './world'

// The block a session-end hook writes (one section per session).
const handoff = (sessions: string[]) => `# HANDOFF

<!-- open-tasks:start -->
## 직전 세션 열린 작업 — 세션이 끝날 때 자동 저장 (세션별 · 새로 저장한 목록이 위)

${sessions.join('\n\n')}

<!-- open-tasks:end -->

## Current State
> 본문의 1. 같은 번호 줄은 목록이 아니다
`
const session = (id: string, saved: string, items: string[]) => `<!-- open-tasks:session id=${id} saved=${saved} -->
### 세션 ${id.slice(0, 8)} · 2026-12-22 11:26 에 쓴 목록 · 2026-12-22 14:54 저장 (닫힘: other)

열린 작업 (이 세션)
${items.map((t, i) => `  ${i + 1}. ${t}`).join('\n')}`
const MOD = '지금 — sos mod 작업 이어 가기 (진행 중) — `/clear` 뒤에 시작'
const PULL = '지금 — 리눅스에서 `git pull` 뒤 import 하기 (사용자)'
const OLD = '날짜 없음 — 옛 목록의 일 그대로 두기 (보류)'
const TWO = handoff([
  session('aaaa1111-1111-2222-3333-444455556666', '2026-12-22T14:54:56+09:00', [MOD, PULL]),
  session('bbbb2222-1111-2222-3333-444455556666', '2026-12-20T00:38:00+09:00', [OLD]),
])

test('the saved block splits per session, labelled by session and save time', () => {
  const saved = parseSaved(TWO)
  expect(saved.map(s => s.label)).toEqual(['세션 aaaa1111 · 12-22 14:54 저장', '세션 bbbb2222 · 12-20 00:38 저장'])
  expect(saved[0]?.tasks).toEqual([
    { when: '지금', text: 'sos mod 작업 이어 가기', state: '진행 중', note: '/clear 뒤에 시작' },
    { when: '지금', text: '리눅스에서 git pull 뒤 import 하기', state: '사용자', note: '' },
  ])
  expect(saved[1]?.tasks.map(t => t.state)).toEqual(['보류'])
})

test('nothing outside the markers is read, and an empty or missing block is no list', () => {
  expect(parseSaved('# HANDOFF\n\n열린 작업 (이 세션)\n  1. 표식 밖 (진행 중)')).toEqual([])
  expect(parseSaved(handoff([session('bbbbbbbb-1', '2026-12-21T09:00:00+09:00', [])]).replace('열린 작업 (이 세션)\n', '열린 작업: 없음\n'))).toEqual([])
  expect(parseSaved('<!-- open-tasks:start -->\n열린 작업 (이 세션)\n  1. 끝 표식이 없다 (진행 중)')).toEqual([])
})

test('a block of the older single-list form is one list without a session label', () => {
  const old = '<!-- open-tasks:start -->\n### 직전 세션 열린 작업 — /clear 시점 자동 저장\n\n열린 작업 (이 세션)\n  1. 예전 모양 (결정 대기)\n<!-- open-tasks:end -->'
  expect(parseSaved(old)).toEqual([{ label: '', tasks: [{ when: '', text: '예전 모양', state: '결정 대기', note: '' }] }])
})

test('a saved task this session already lists, or an earlier session repeats, is shown once', () => {
  const saved = parseSaved(handoff([
    session('aaaa1111-1', '2026-12-22T14:54:56+09:00', [MOD, PULL]),
    session('bbbb2222-1', '2026-12-20T00:38:00+09:00', [PULL, OLD]),
  ]))
  const now = [{ when: '지금', text: 'sos mod 작업을 이어 가기', state: '진행 중', note: '' }]
  const shown = notShown(saved, now)
  expect(shown.map(s => s.tasks.map(t => t.text))).toEqual([['리눅스에서 git pull 뒤 import 하기'], ['옛 목록의 일 그대로 두기']])
  expect(notShown(parseSaved(handoff([session('cc-1', '2026-12-22T10:00:00+09:00', [MOD])])), now)).toEqual([])
})

test('a fresh session shows the saved tasks before any reply (an app clear without /clear)', async ($: any, on: any) => {
  world(on, { handoff: TWO })
  await start($)
  const ui = await $.ui.mount(PANE)
  expect(await texts(ui)).toContain('작업 지도 · 지난 대화 2개')
  await ui.press({ key: 'open:map' })
  const all = await texts(ui)
  expect(all).toContain('저장된 열린 작업')
  expect(all).toContain('sos mod 작업 이어 가기')
  expect(all).toContain('세션 aaaa1111 · 12-22 14:54 저장')
  expect(all).toContain('옛 목록의 일 그대로 두기')
  await ui.unmount()
})

test('once a reply lists a saved task, the pane shows it with this session only', async ($: any, on: any) => {
  world(on, { handoff: TWO })
  await start($)
  await finish($, reply(['지금 — sos mod 작업 이어 가기 (결정 대기)', ASK]))
  const ui = await $.ui.mount(PANE)
  const first = await texts(ui)
  expect(first.split('sos mod 작업 이어 가기').length - 1).toBe(1)
  expect(first).not.toContain('리눅스에서 git pull 뒤 import 하기')
  await ui.press({ key: 'open:map' })
  const map = await texts(ui)
  expect(map).not.toContain('sos mod 작업 이어 가기')
  expect(map).toContain('리눅스에서 git pull 뒤 import 하기')
  await ui.unmount()
})

test('the saved list is read again as a turn starts, so a /clear shows what the ending session saved', async ($: any, on: any) => {
  const opts: any = { handoff: handoff([session('dd-1', '2026-12-22T09:00:00+09:00', [OLD])]) }
  world(on, opts)
  await start($)
  opts.handoff = TWO
  await $.session.end({ reason: 'clear', sessionId: 's1', resume: {} })
  await $.turn.start({ text: '이어서', turnId: 't2' })
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'open:map' })
  expect(await texts(ui)).toContain('sos mod 작업 이어 가기')
  await ui.unmount()
})

test('a project without HANDOFF.md draws no saved group and nothing breaks', async ($: any, on: any) => {
  world(on)
  await start($)
  const ui = await $.ui.mount(PANE)
  const all = await texts(ui)
  expect(all).not.toContain('저장된 열린 작업')
  expect(all).toContain('작업 답이 오면')
  await ui.unmount()
})

test('the saved group folds, and a saved task opens on its own screen as saved', async ($: any, on: any) => {
  world(on, { handoff: TWO })
  await start($)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'open:map' })
  await ui.press({ key: 'group:saved' })
  expect(await texts(ui)).not.toContain('sos mod 작업 이어 가기')
  await ui.press({ key: 'group:saved' })
  await ui.press({ key: 'saved:0:sos mod 작업 이어 가기' })
  const all = await texts(ui)
  expect(all).toContain('HANDOFF 에 저장됨')
  expect(all).not.toContain('목록에서 빠짐')
  await ui.unmount()
})

test('TC-006-4 older saved blocks read to the same values', () => {
  const single = '<!-- open-tasks:start -->\n## 직전 세션 열린 작업\n\n열린 작업 (이 세션)\n  1. 예전 모양 (결정 대기)\n\n<!-- open-tasks:end -->'
  expect(parseSaved(single)).toEqual([{ label: '', tasks: [{ when: '', text: '예전 모양', state: '결정 대기', note: '' }] }])
  expect(parseSaved(TWO)).toEqual([
    { label: '세션 aaaa1111 · 12-22 14:54 저장', id: 'aaaa1111-1111-2222-3333-444455556666', tasks: [
      { when: '지금', text: 'sos mod 작업 이어 가기', state: '진행 중', note: '/clear 뒤에 시작' },
      { when: '지금', text: '리눅스에서 git pull 뒤 import 하기', state: '사용자', note: '' },
    ] },
    { label: '세션 bbbb2222 · 12-20 00:38 저장', id: 'bbbb2222-1111-2222-3333-444455556666', tasks: [{ when: '날짜 없음', text: '옛 목록의 일 그대로 두기', state: '보류', note: '' }] },
  ])
})

// The example block of plugins/sos-board/HANDOFF-FORMAT.md, word for word (tests/test-board-task-map.sh AC-12).
const FORMAT_EXAMPLE = `<!-- open-tasks:start -->
## 직전 세션 열린 작업 — 세션이 끝날 때 자동 저장 (세션별 · 새로 저장한 목록이 위)

<!-- open-tasks:session id=aaaa1111-1111-2222-3333-444455556666 saved=2026-12-22T14:54:56+09:00 -->
### 세션 aaaa1111 · 2026-12-22 11:26 에 쓴 목록 · 2026-12-22 14:54 저장 (닫힘: other)

열린 작업 (이 세션)
  1. 지금 — 로그인 오류 고치는 PR 올리기 (진행 중)
  2. 지금 — 메인 모델을 올릴지 정하기 (결정 대기)
     정할 것: 올릴지 / 추천: 올린다 — 같은 값에 성능이 높아

끝난 일 (이 세션) 3
  - 리눅스에서 pull 뒤 import 하기

<!-- open-tasks:session id=bbbb2222-1111-2222-3333-444455556666 saved=2026-12-20T00:38:00+09:00 -->
### 세션 bbbb2222 · 2026-12-20 00:21 에 쓴 목록 · 2026-12-20 00:38 저장 (/clear)

열린 작업 (이 세션)
  1. 날짜 없음 — 서버 로그 보관 기간 다시 보기 (보류)

<!-- open-tasks:end -->`

// One session section whose body is the given lines.
const section = (...lines: string[]) =>
  handoff([`<!-- open-tasks:session id=cccc3333-1 saved=2026-12-23T10:00:00+09:00 -->\n${lines.join('\n')}`])
const LIST = ['열린 작업 (이 세션)', '  1. 지금 — 첫 일 (진행 중)', '  2. 지금 — 둘째 일 (사용자)']
const only = (text: string) => parseSaved(text)[0]

test('TC-010-1 each session section keeps its whole id', () => {
  const saved = parseSaved(TWO)
  expect(saved.map(s => s.id)).toEqual(['aaaa1111-1111-2222-3333-444455556666', 'bbbb2222-1111-2222-3333-444455556666'])
  expect(saved.map(s => s.label)).toEqual(['세션 aaaa1111 · 12-22 14:54 저장', '세션 bbbb2222 · 12-20 00:38 저장'])
})

test('TC-010-2 the older single-list block has no id', () => {
  const saved = parseSaved('<!-- open-tasks:start -->\n열린 작업 (이 세션)\n  1. 예전 모양 (결정 대기)\n<!-- open-tasks:end -->')
  expect(saved).toHaveLength(1)
  expect('id' in (saved[0] ?? {})).toBe(false)
})

test('TC-011-1 the done block reads to a count and names', () => {
  expect(only(section(...LIST, '', '끝난 일 (이 세션) 3', '  - 리눅스에서 pull 뒤 import 하기'))?.done)
    .toEqual({ count: 3, names: ['리눅스에서 pull 뒤 import 하기'] })
})

test('TC-011-2 without a number the names are counted', () => {
  expect(only(section(...LIST, '', '끝난 일 (이 세션)', '  - 하나', '  - 둘'))?.done?.count).toBe(2)
})

test('TC-011-3 more names than the number counts the names', () => {
  expect(only(section(...LIST, '', '끝난 일 (이 세션) 1', '  - 하나', '  - 둘'))?.done?.count).toBe(2)
})

test('TC-011-4 a record of none is not a missing record', () => {
  expect(only(section(...LIST, '', '끝난 일 (이 세션) 0'))?.done).toEqual({ count: 0, names: [] })
  expect('done' in (only(section(...LIST)) ?? {})).toBe(false)
})

test('TC-011-5 the done block\'s lines are never open tasks', () => {
  const right = only(section(...LIST, '끝난 일 (이 세션) 1', '  - 끝낸 일'))
  const above = only(section('끝난 일 (이 세션) 1', '  - 끝낸 일', '', ...LIST))
  for (const s of [right, above]) {
    expect(s?.tasks.map(t => t.text)).toEqual(['첫 일', '둘째 일'])
    expect(JSON.stringify(s?.tasks)).not.toContain('끝낸 일')
    expect(s?.done?.names).toEqual(['끝낸 일'])
  }
})

test('TC-011-6 a section with done tasks alone is kept', () => {
  const s = only(section('열린 작업: 없음', '', '끝난 일 (이 세션) 3', '  - 하나'))
  expect(s?.tasks).toEqual([])
  expect(s?.done?.count).toBe(3)
})

test('TC-011-7 a section with nothing is left out as before', () => {
  expect(parseSaved(section('열린 작업: 없음'))).toEqual([])
})

test('TC-011-8 a heading with no number after it is no done block', () => {
  const s = only(section(...LIST, '', '끝난 일 (이 세션) 많음', '  - 하나'))
  expect('done' in (s ?? {})).toBe(false)
})

test('TC-012-2 the format note\'s example reads to the values it states', () => {
  const saved = parseSaved(FORMAT_EXAMPLE)
  expect(saved).toHaveLength(2)
  expect(saved.map(s => s.tasks.length)).toEqual([2, 1])
  expect(saved[0]?.done?.count).toBe(3)
  expect('done' in (saved[1] ?? {})).toBe(false)
})

// Review of PR #107: the done block belongs to session sections; the older block reads its lines as before.
test('the older single-list block keeps a done-looking line in the name', () => {
  const old = '<!-- open-tasks:start -->\n열린 작업 (이 세션)\n  1. 확인할 문구\n     끝난 일 (이 세션) 3\n<!-- open-tasks:end -->'
  expect(parseSaved(old)).toEqual([{ label: '', tasks: [{ when: '', text: '확인할 문구 끝난 일 (이 세션) 3', state: '', note: '' }] }])
})
