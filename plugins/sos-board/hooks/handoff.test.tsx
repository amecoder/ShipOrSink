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
  const all = await texts(ui)
  expect(all.split('sos mod 작업 이어 가기').length - 1).toBe(1)
  expect(all).toContain('리눅스에서 git pull 뒤 import 하기')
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
    { label: '세션 aaaa1111 · 12-22 14:54 저장', tasks: [
      { when: '지금', text: 'sos mod 작업 이어 가기', state: '진행 중', note: '/clear 뒤에 시작' },
      { when: '지금', text: '리눅스에서 git pull 뒤 import 하기', state: '사용자', note: '' },
    ] },
    { label: '세션 bbbb2222 · 12-20 00:38 저장', tasks: [{ when: '날짜 없음', text: '옛 목록의 일 그대로 두기', state: '보류', note: '' }] },
  ])
})
