import { expect, test } from 'claude-code/testing'
import { LINE, PANE, start, texts, world } from './world'

// A reply whose list has three tasks over six lines: the third carries three keyword lines (SPEC AC-04).
const KEYED = `${LINE}

본문이야.

열린 작업 (이 세션)
  1. 지금 — 로그인 오류 고치는 PR 올리기 (진행 중)
  2. 지금 — 맥에서 pull 하고 설정 다시 읽기 (사용자)
  3. 지금 — 메인 모델을 Opus 5.6으로 올릴지 정하기 (결정 대기)
     정할 것: 5.6으로 올릴지 / 추천: 올린다 — 같은 값에 성능이 높아
     왜: 다른 세션이 새 모델 출시를 알렸어
     뒤: 2번 · 같은 일: 세션 57bc559d 1번`
const MSG = { plugin: 'sos-board', component: 'AssistantMessage', requestId: 'm1', props: { text: KEYED, isFirstOfReply: true } } as const

test('TC-006-5 a board stored before keyword lines is drawn', async ($: any, on: any) => {
  const old = (text: string, state: string) => ({ when: '지금', text, state, note: '' })
  const board = {
    context: { place: '맥 · my-app', task: '작업 현황 패널', now: '설계 정리 끝', next: '' },
    earlier: [], steps: [], finished: [], dropped: [], asks: [],
    tasks: [old('예전에 저장한 첫 일', '결정 대기'), old('예전에 저장한 둘째 일', '사용자')],
  }
  world(on, { store: { 'board:s1': { shape: 'board-2', board } } })
  await start($)
  const ui = await $.ui.mount(PANE)
  const all = await texts(ui)
  expect(all).toContain('예전에 저장한 첫 일')
  expect(all).toContain('예전에 저장한 둘째 일')
  await ui.unmount()
})

test('TC-007-1 the folded line counts tasks on the desktop', async ($: any, on: any) => {
  world(on)
  await start($)
  const ui = await $.ui.mount({ ...MSG, surface: 'desktop' })
  expect(await ui.find({ type: 'Button', text: /^▸ 열린 작업 3개 · 패널에서 보기$/ })).toBeDefined()
  await ui.unmount()
})

test('TC-007-2 the folded line counts tasks where no pane is placed', async ($: any, on: any) => {
  world(on, { placed: false })
  await start($)
  const ui = await $.ui.mount({ ...MSG, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /^▸ 열린 작업 3개 접힘 · \/fold 로 보기$/ })).toBeDefined()
  await ui.unmount()
})

test('TC-007-3 the unfolded list shows keyword lines as written', async ($: any, on: any) => {
  world(on, { placed: false })
  await start($)
  expect((await $.command.run({ command: 'fold', args: '' })).text).toContain('펼쳤어')
  const ui = await $.ui.mount({ ...MSG, surface: 'terminal' })
  const all = await texts(ui)
  expect(all).toContain('정할 것: 5.6으로 올릴지 / 추천: 올린다 — 같은 값에 성능이 높아')
  expect(all).toContain('뒤: 2번 · 같은 일: 세션 57bc559d 1번')
  await ui.unmount()
})
