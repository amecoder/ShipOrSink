// The task map screen draws the map: one drawing on the desktop, a fixed-width tree elsewhere (SPEC AC-28 to AC-30).
import { expect, test } from 'claude-code/testing'
import { LINE, PANE, finish, start, world } from './world'

const LEGEND = '? 결정 대기  ! 내가 할 일  ▸ 진행 중  ○ 기다림  ✓ 끝남 · ── 적힌 연결  ┄┄ 짐작'
// AC-29's sample as a reply and a HANDOFF.md: four tasks here, two sessions saved.
const ANSWER = `${LINE}

본문이야.

열린 작업 (이 세션)
  1. 지금 — 로그인 오류 고치는 PR 올리기 (진행 중) — 계획은 docs/plans/login-fix.md
  2. 지금 — 맥에서 pull 하고 설정 다시 읽기 (사용자)
  3. 지금 — 메인 모델을 Opus 5.6으로 올릴지 정하기 (결정 대기)
     정할 것: 5.6으로 올릴지 / 추천: 올린다 — 같은 값에 성능이 높아
     왜: 다른 세션이 새 모델 출시를 알렸어
     뒤: 2번 · 같은 일: 세션 57bc559d 1번
  4. PR 머지 뒤 — 오류율 다시 재기 (예정)`
const section = (id: string, saved: string, items: string[], done = '') => `<!-- open-tasks:session id=${id} saved=${saved} -->
### 세션 ${id.slice(0, 8)} · 저장

열린 작업 (이 세션)
${items.map((t, i) => `  ${i + 1}. ${t}`).join('\n')}${done}`
const handoffOf = (...sessions: string[]) => `# HANDOFF\n\n<!-- open-tasks:start -->\n\n${sessions.join('\n\n')}\n\n<!-- open-tasks:end -->\n`
const HANDOFF = handoffOf(
  section('57bc559d-1111-2222-3333-444455556666', '2026-12-23T18:20:00+09:00', [
    '지금 — 새 모델 Opus 5.6 출시 확인하고 메인 모델 올릴지 정하기 (결정 대기)',
    '날짜 없음 — 로그인 오류 계획 다시 보기 (보류) — docs/plans/login-fix.md',
  ], '\n\n끝난 일 (이 세션) 3\n  - 리눅스에서 pull 뒤 import 하기\n  - 설정 백업 스크립트 고치기\n  - 릴리스 노트 쓰기'),
  section('9a1c02ef-1111-2222-3333-444455556666', '2026-12-20T00:21:00+09:00', ['날짜 없음 — 서버 로그 보관 기간 다시 보기 (보류)']),
)
// handoff null: no HANDOFF.md at all. answer null: no reply yet.
const onMap = async ($: any, on: any, surface = 'desktop', handoff: string | null = HANDOFF, answer: string | null = ANSWER) => {
  world(on, handoff === null ? {} : { handoff })
  await start($)
  if (answer !== null) await finish($, answer)
  const ui = await $.ui.mount({ ...PANE, surface })
  await openMap(ui)
  return ui
}
// The screen a press opened stays open for the next mount.
const openMap = async (ui: any) => { if (await ui.find({ type: 'Button', key: 'open:map' })) await ui.press({ key: 'open:map' }) }
const textList = async (ui: any) => (await ui.findAll({ type: 'Text' })).map((t: any) => String(t.text))

test('TC-028-7 the desktop draws one drawing with the tree as its alt and a legend above', async ($: any, on: any) => {
  const ui = await onMap($, on)
  const svgs = await ui.findAll({ type: 'Svg' })
  expect(svgs).toHaveLength(1)
  const alt = String(svgs[0].props.alt)
  expect(alt.split('\n')[0]).toBe('이 대화 · 열린 일 4개')
  expect(alt).toContain('└┄ ○ 4. 오류율 다시 재기 (짐작: PR 머지 뒤)')
  expect(alt).toContain('세션 57bc559d · 12-23 18:20 저장 · 5개 중 3개 완료')
  expect(String(svgs[0].props.source)).toContain('<svg')
  expect(await textList(ui)).toContain(LEGEND)
  await ui.unmount()
})

test('TC-029-5 the terminal draws the tree in a fixed-width box', async ($: any, on: any) => {
  const ui = await onMap($, on, 'terminal')
  expect(await ui.findAll({ type: 'Svg' })).toHaveLength(0)
  const mono = (await ui.findAll({ type: 'Box' })).find((b: any) => b.props?.mono === true)
  expect(mono).toBeDefined()
  const lines = (mono.children ?? []).map((c: any) => (c.children ?? []).join(''))
  expect(lines[0]).toBe('이 대화 · 열린 일 4개')
  expect(lines).toContain('   └─ ? 3. 메인 모델을 Opus 5.6으로 올릴지 정하기')
  expect(await textList(ui)).toContain(LEGEND)
  await ui.unmount()
})

test('TC-029-6 mobile and the editor take the tree', async ($: any, on: any) => {
  world(on, { handoff: HANDOFF })
  await start($)
  await finish($, ANSWER)
  for (const surface of ['mobile', 'vscode']) {
    const ui = await $.ui.mount({ ...PANE, surface })
    await openMap(ui)
    expect(await ui.findAll({ type: 'Svg' })).toHaveLength(0)
    expect(await textList(ui)).toContain('이 대화 · 열린 일 4개')
    await ui.unmount()
  }
})

const pasts = (n: number) => handoffOf(...Array.from({ length: n }, (_, i) =>
  section(`${i}000000${i}-1111-2222-3333-444455556666`, '2026-12-20T10:00:00+09:00', [`지금 — ${i + 1}번째 대화의 일 (보류)`])))

test('TC-030-3 six past conversations are drawn and nothing is said to be left out', async ($: any, on: any) => {
  const ui = await onMap($, on, 'terminal', pasts(6))
  expect((await textList(ui)).some((t: string) => t.includes('줄였어'))).toBe(false)
  expect((await textList(ui)).filter((t: string) => /^세션 \d{8} .* · 끝난 일 기록 없음$/.test(t))).toHaveLength(6)
  await ui.unmount()
})

test('TC-030-3 a seventh past conversation is said to be left out and stays in the list', async ($: any, on: any) => {
  const ui = await onMap($, on, 'terminal', pasts(7))
  const all = await textList(ui)
  expect(all).toContain('그 앞의 지난 대화 1개는 줄였어')
  expect(all.filter((t: string) => /^세션 \d{8} .* · 끝난 일 기록 없음$/.test(t))).toHaveLength(6)
  const rows = (await ui.findAll({ type: 'Button' })).map((b: any) => String(b.key))
  expect(rows.some((k: string) => k.endsWith(':7번째 대화의 일'))).toBe(true)
  await ui.unmount()
})

test('TC-030-4 with nothing to draw the map says so', async ($: any, on: any) => {
  const ui = await onMap($, on, 'desktop', null, null)
  expect(await textList(ui)).toContain('아직 그릴 일이 없어')
  expect(await ui.findAll({ type: 'Svg' })).toHaveLength(0)
  await ui.unmount()
})
