import { expect, test } from 'claude-code/testing'
import { parseTasks } from './board'
import { EMPTY_LOG, answer, docsIn, entryFor, isApproval, parseAsks, recordAnswer, recordReply, useOwnWords } from './log'

const BLOCK = [
  '▶ [맥 · a] 작업: 패널 — 조사 끝 (남은 것: 정하기)',
  '',
  '개수 상자가 자리를 차지해. 그래서 뺄지 정해야 해.',
  '',
  '고를 수 있는 건 아래와 같아.',
  '- 개수 상자 빼기',
  '- 그대로 두기',
  '',
  '내 추천은 "개수 상자 빼기"야.',
  '- 좁은 폭에서 글자가 먼저야.',
  '- 숫자는 제목에 있어.',
  '',
  '다른 걸 고르면 이래.',
  '- 그대로 두기: 장점은 바꿀 게 없어. 단점은 좁아.',
  '',
  '열린 작업 (이 세션)',
  '  1. 지금 — 개수 상자를 뺄지 정하기 (결정 대기)',
].join('\n')
const PLAN = '▶ [맥 · a] 작업: 패널 — 기획 끝\n\n내가 이해한 대로라면 패널을 다시 그리는 일이야.\n\n이대로 진행할까?\n\n열린 작업: 없음'

test('a decision block gives its question, options, pick and reasons', () => {
  expect(parseAsks(BLOCK)).toEqual([{
    kind: 'pick',
    about: '개수 상자가 자리를 차지해. 그래서 뺄지 정해야 해.',
    options: ['개수 상자 빼기', '그대로 두기'],
    pick: '개수 상자 빼기',
    why: ['좁은 폭에서 글자가 먼저야.', '숫자는 제목에 있어.'],
  }])
})

test('a block inside a fence, or a plain reply, asks nothing', () => {
  expect(parseAsks('```\n' + BLOCK + '\n```')).toEqual([])
  expect(parseAsks('다 했어.')).toEqual([])
  expect(parseAsks('아까 「이대로 진행할까?」라고 물었어.\n\n하나\n\n둘\n\n셋\n\n넷\n\n다섯\n\n여섯')).toEqual([])
})

test('a plan that ends in 이대로 진행할까 is asked with what was understood', () => {
  expect(parseAsks(PLAN)).toEqual([{ kind: 'plan', about: '내가 이해한 대로라면 패널을 다시 그리는 일이야.', options: [], pick: '', why: [] }])
})

test('a reply whose last line ends in a question mark asks once, with no options', () => {
  const ask = (text: string) => parseAsks(text)
  expect(ask('▶ [맥 · a] 작업: 패널 — 조사 끝\n\n두 길이 있어.\n\n어느 쪽으로 갈까?\n\n---\n\n열린 작업 (이 세션)\n  1. 지금 — 길 정하기 (결정 대기)'))
    .toEqual([{ kind: 'question', about: '어느 쪽으로 갈까?', options: [], pick: '', why: [] }])
  // The status line and the open tasks list do not count as the last line.
  expect(ask('설명이야.\n\n어느 쪽이야?\n\n상태: 커밋 ✗')).toHaveLength(1)
  expect(answer(ask('어느 쪽이야?'), '응', 5)).toEqual([])
  expect(ask('**어느 쪽이야?**')).toHaveLength(1)
})

test('a question mark in an open task line or inside a fence asks nothing', () => {
  expect(parseAsks('끝냈어.\n\n열린 작업 (이 세션)\n  1. 지금 — 이 길로 갈지 정하기? (결정 대기)')).toEqual([])
  expect(parseAsks('이렇게 써.\n\n```\n어느 쪽이야?\n```')).toEqual([])
  expect(parseAsks('끝냈어.\n\n열린 작업: 없음?')).toEqual([])
})

test('approving words alone approve', () => {
  for (const t of ['응', 'dmd', 'ㅇㅇ', '추천대로', '추천 대로 해줘', '이대로 진행', '응 진행해줘.', 'OK', '그래!']) expect([t, isApproval(t)]).toEqual([t, true])
  for (const t of ['', '안 돼', '추천대로 하되 색은 빼', '디자인도 검토해봐', '진행하지 마', '해', '하지 말자']) expect([t, isApproval(t)]).toEqual([t, false])
})

test('an answer is the pick, a named option or the words themselves', () => {
  const asks = parseAsks(BLOCK)
  expect(answer(asks, '응', 5)).toEqual([{ at: 5, about: asks[0]!.about, choice: '개수 상자 빼기', others: ['그대로 두기'], why: asks[0]!.why, isOwnWords: false }])
  expect(answer(asks, '그대로 두기로 하자', 5)).toMatchObject([{ choice: '그대로 두기', others: ['개수 상자 빼기'], why: [], isOwnWords: false }])
  useOwnWords(true)
  expect(answer(asks, '반만 남겨 줘', 5)).toMatchObject([{ choice: '반만 남겨 줘', others: ['개수 상자 빼기', '그대로 두기'], isOwnWords: true }])
  // Naming an option to turn it down does not choose it.
  expect(answer(asks, '그대로 두기 말고 줄여 줘', 5)).toMatchObject([{ choice: '그대로 두기 말고 줄여 줘', isOwnWords: true }])
  useOwnWords(false)
})

test('a plan is a decision only when it is approved', () => {
  expect(answer(parseAsks(PLAN), '응', 5)).toMatchObject([{ choice: '계획대로 진행하기', about: '내가 이해한 대로라면 패널을 다시 그리는 일이야.' }])
  expect(answer(parseAsks(PLAN), '디자인도 검토해봐', 5)).toEqual([])
})

test('the log keeps when a task began, where it went, its documents and decisions', () => {
  const said = (now: string, at: number, body = '') => (log: typeof EMPTY_LOG) =>
    recordReply(log, { task: '패널', now, reply: `${body}\n`, tasks: null, at })
  let log = said('조사', 1, '`docs/a.md` 와 [계획](docs/b.md)')(EMPTY_LOG)
  log = said('조사', 2)(log)
  log = said('구현', 3, '`docs/a.md`')(log)
  log = recordAnswer(log, '패널', answer(parseAsks(BLOCK), '응', 4))
  const one = entryFor(log, '패널')!
  expect(one.startedAt).toBe(1)
  expect(one.past).toEqual([{ at: 1, now: '조사' }, { at: 3, now: '구현' }])
  expect(one.docs).toEqual(['docs/b.md', 'docs/a.md'])
  expect(one.decisions).toHaveLength(1)
  expect(docsIn('https://a.b/c.md 는 빼고 docs/ㄱ_나.md 만')).toEqual(['docs/ㄱ_나.md'])
})

test('an open task leads to the task it first came up in', () => {
  const list = (reply: string) => parseTasks(reply)
  let log = recordReply(EMPTY_LOG, { task: '패널', now: '', reply: BLOCK, tasks: list(BLOCK), at: 1 })
  log = recordReply(log, { task: '다른 일', now: '', reply: BLOCK, tasks: list(BLOCK), at: 2 })
  expect(entryFor(log, '개수 상자를 뺄지 정하기')?.name).toBe('패널')
  expect(entryFor(log, '전혀 모르는 주제')).toBeNull()
})

test('the log stays bounded, the latest tasks kept', () => {
  let log = EMPTY_LOG
  const names = Array.from({ length: 60 }, (_, i) => String.fromCodePoint(0xac00 + i * 97, 0xac00 + i * 101, 0xac00 + i * 103))
  names.forEach((task, at) => { log = recordReply(log, { task, now: '', reply: '', tasks: null, at }) })
  expect(log.entries).toHaveLength(40)
  expect(log.entries[0]!.name).toBe(names[59]!)
})
