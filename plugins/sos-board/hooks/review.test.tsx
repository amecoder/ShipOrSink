// Cases the review of the first public version found: an option, a task or a list read as another one.
import { expect, test } from 'claude-code/testing'
import { EMPTY_BOARD, afterReply, parseTasks, sameTask } from './board'
import { notShown } from './handoff'
import { answer, parseAsks, replyFor, useOwnWords } from './log'
import { splitOpenTasks } from './text'
import { LINE, PANE, finish, start, texts, world } from './world'


const asks = (options: string[], pick: string) =>
  parseAsks(['지울지 정해야 해.', '', '고를 수 있는 건 아래와 같아.', ...options.map(o => `- ${o}`), '', `내 추천은 "${pick}"야.`, '- 이유'].join('\n'))
const task = (text: string) => ({ when: '지금', text, state: '진행 중', note: '' })

test('a recommendation that could be two options is a button of its own', () => {
  const buttons = replyFor(asks(['배포 지금', '배포 내일'], '배포'))
  expect(buttons.filter(b => b.isPick).map(b => b.label)).toEqual(['배포'])
  expect(buttons.map(b => b.label)).toEqual(['배포', '배포 지금', '배포 내일'])
})

test('words that name no option are kept only where the person turned that on', () => {
  const asked = asks(['삭제', '두기'], '두기')
  expect(answer(asked, '다른 질문인데 연락처 확인해 줘', 1)).toEqual([])
  useOwnWords(true)
  expect(answer(asked, '반만 지우자', 1).map(d => [d.choice, d.isOwnWords])).toEqual([['반만 지우자', true]])
  useOwnWords(false)
})

test('tasks that differ in a number or a Latin word are two tasks', () => {
  expect(sameTask('운영 서버 1 배포', '운영 서버 2 배포')).toBe(false)
  expect(sameTask('개발 서버 배포', '운영 서버 배포')).toBe(false)
  expect(sameTask('결제 서버를 staging 에 배포하고 확인하기', '결제 서버를 prod 에 배포하고 확인하기')).toBe(false)
  expect(sameTask('로그인 오류 원인 찾기', '로그인 오류의 원인 찾기')).toBe(true)
  const saved = [{ label: '', tasks: [task('운영 서버 2 배포')] }]
  expect(notShown(saved, [task('운영 서버 1 배포')])).toEqual(saved)
})

test('a list with no numbered item is no list: the board keeps its tasks', () => {
  const bullets = '열린 작업\n  - 로그인 오류 확인\n  - 배포 결과 확인'
  expect(parseTasks(bullets)).toBe(null)
  const board = { ...EMPTY_BOARD, tasks: [task('하던 일')] }
  expect(afterReply(board, bullets).tasks.map(t => t.text)).toEqual(['하던 일'])
  expect(afterReply(board, '열린 작업: 없음').tasks).toEqual([])
})

test('taking the list off leaves blank lines inside code as written', () => {
  const code = '```python\nprint("""a\n\n\nb""")\n```'
  expect(splitOpenTasks(`${code}\n\n열린 작업 (이 세션)\n  1. 보기 (예정)\n\n\n끝`)?.body).toBe(`${code}\n\n끝`)
})

test('a recommendation against an option, or one that only looks like it, is a button of its own', () => {
  for (const [options, pick] of [
    [['운영 서버 배포하기', '보류'], '운영 서버 배포 안 하기'],
    [['삭제', '두기'], '삭제하지 않기'],
    [['배포 안 하기', '보류'], '배포'],
    [['배포 (하지 않기)', '보류'], '배포'],
    [['배포 (안 함)', '보류'], '배포 (지금 실행)'],
    [['배포 (테스트 서버)', '보류'], '배포 (운영 서버)'],
    [['삭제', '삭제 취소'], '삭제 취소하기'],
  ] as [string[], string][]) {
    const buttons = replyFor(asks(options, pick))
    expect(buttons.map(b => b.label)).toEqual([pick, ...options])
    expect(buttons.filter(b => b.text === '추천대로').map(b => b.label)).toEqual([pick])
  }
})

test('an option named with 취소 in it is a choice, not a refusal', () => {
  const asked = asks(['배포 취소', '배포 진행'], '배포 진행')
  expect(answer(asked, '배포 취소로 하자', 1).map(d => d.choice)).toEqual(['배포 취소'])
  expect(answer(asked, '배포 진행 말고 다른 거', 1)).toEqual([])
  expect(answer(asked, '배포 진행하지 않기', 1)).toEqual([])
  expect(answer(asked, '잘못된 배포 취소로 하자', 1).map(d => d.choice)).toEqual(['배포 취소'])
  for (const no of ['배포 진행 못 하겠어', '배포 진행은 못 합니다', '배포 진행 못 했어', '배포 진행은 못해']) expect(answer(asked, no, 1)).toEqual([])
})

test('a pressed button is kept as the option it shows', async ($: any, on: any) => {
  world(on)
  await start($)
  await finish($, `${LINE}

배포할지 정해야 해.

고를 수 있는 건 아래와 같아.
- 배포 취소
- 취소 말고 보류

내 추천은 "배포 진행"이야.
- 검증이 끝났어.`)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'answer:2' })
  await ui.press({ key: 'open:decisions' })
  const all = await texts(ui)
  expect(all).toContain('취소 말고 보류')
  expect(all).toContain('다른 안: 배포 취소')
  await ui.unmount()
})

test('an indented code block under the list keeps its indent', () => {
  expect(splitOpenTasks('설명\n\n열린 작업\n  1. 확인\n\n    print(123)')?.body).toBe('설명\n\n    print(123)')
})
