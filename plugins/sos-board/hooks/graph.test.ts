// The task map's data, tree and drawing (SPEC AC-25 to AC-30). The sample is AC-29's: this conversation's four
// tasks, session 57bc559d with two open and three done, session 9a1c02ef with one open and no done record.
import { expect, test } from 'claude-code/testing'
import type { Saved, Task } from '../types'
import { isMine } from './board'
import { mapOf, progressOf, treeText } from './graph'
import { layout, mapSvg } from './mapsvg'

const DOC = 'docs/plans/login-fix.md'
const task = (text: string, state: string, more: Partial<Task> = {}): Task => ({ when: '지금', text, state, note: '', ...more })
const NOW: Task[] = [
  task('로그인 오류 고치는 PR 올리기', '진행 중', { note: `계획은 ${DOC}` }),
  task('맥에서 pull 하고 설정 다시 읽기', '사용자'),
  task('메인 모델을 Opus 5.6으로 올릴지 정하기', '결정 대기', {
    ask: '5.6으로 올릴지', pick: '올린다 — 같은 값에 성능이 높아', why: '다른 세션이 새 모델 출시를 알렸어',
    after: [{ session: '', number: 2 }], same: [{ session: '57bc559d', number: 1 }],
  }),
  task('오류율 다시 재기', '예정', { when: 'PR 머지 뒤' }),
]
const A = '57bc559d-1111-2222-3333-444455556666'
const B = '9a1c02ef-1111-2222-3333-444455556666'
const PAST: Saved[] = [
  {
    label: '세션 57bc559d · 12-23 18:20 저장', id: A,
    tasks: [task('새 모델 Opus 5.6 출시 확인하고 메인 모델 올릴지 정하기', '결정 대기'), task('로그인 오류 계획 다시 보기', '보류', { note: DOC })],
    done: { count: 3, names: ['리눅스에서 pull 뒤 import 하기', '설정 백업 스크립트 고치기', '릴리스 노트 쓰기'] },
  },
  { label: '세션 9a1c02ef · 12-20 00:21 저장', id: B, tasks: [task('서버 로그 보관 기간 다시 보기', '보류')] },
]
const sample = () => mapOf(NOW, PAST, isMine)
const list = (...tasks: Task[]) => mapOf(tasks, [], isMine)
const pairsOf = (m: ReturnType<typeof mapOf>) => m.edges.map(e => `${e.from}>${e.to}`)

const TREE = `이 대화 · 열린 일 4개
├─ ▸ 1. 로그인 오류 고치는 PR 올리기
│  ┄┄ 같은 문서(짐작): 세션 57bc559d 2번 · docs/plans/login-fix.md
│  └┄ ○ 4. 오류율 다시 재기 (짐작: PR 머지 뒤)
└─ ! 2. 맥에서 pull 하고 설정 다시 읽기
   └─ ? 3. 메인 모델을 Opus 5.6으로 올릴지 정하기
      ── 같은 일: 세션 57bc559d 1번

세션 57bc559d · 12-23 18:20 저장 · 5개 중 3개 완료
├─ ? 1. 새 모델 Opus 5.6 출시 확인하고 메인 모델 올릴지 정하기
├─ ○ 2. 로그인 오류 계획 다시 보기
├─ ✓ 리눅스에서 pull 뒤 import 하기
├─ ✓ 설정 백업 스크립트 고치기
└─ ✓ 릴리스 노트 쓰기

세션 9a1c02ef · 12-20 00:21 저장 · 열린 일 1개 · 끝난 일 기록 없음
└─ ○ 1. 서버 로그 보관 기간 다시 보기`

test('TC-025-1 the map has this conversation first, then the past ones as saved', () => {
  const m = sample()
  expect(m.groups.map(g => g.key)).toEqual(['now', A, B])
  expect(m.groups[0]?.title).toBe('이 대화 · 열린 일 4개')
})

test('TC-025-2 a section with a done record says how many of all are done', () => {
  expect(progressOf(PAST[0] as Saved)).toBe('세션 57bc559d · 12-23 18:20 저장 · 5개 중 3개 완료')
})

test('TC-025-3 a record of none done says 0 of the open ones', () => {
  const s: Saved = { label: '세션 57bc559d · 12-23 18:20 저장', id: A, tasks: [task('하나', '보류'), task('둘', '보류')], done: { count: 0, names: [] } }
  expect(progressOf(s)).toBe('세션 57bc559d · 12-23 18:20 저장 · 2개 중 0개 완료')
})

test('TC-025-4 a section without a record says so, not 0 done', () => {
  const title = progressOf(PAST[1] as Saved)
  expect(title).toBe('세션 9a1c02ef · 12-20 00:21 저장 · 열린 일 1개 · 끝난 일 기록 없음')
  expect(title).not.toContain('완료')
})

test('TC-025-5 the older block is titled 지난 대화', () => {
  const m = mapOf([], [{ label: '', tasks: [task('옛 일', '보류')] }], isMine)
  expect(m.groups[1]?.title).toBe('지난 대화 · 열린 일 1개 · 끝난 일 기록 없음')
})

test('TC-025-6 a group holds every open task of its list, numbered in order', () => {
  const same = [task('같은 이름의 일', '보류'), task('둘째 일', '보류'), task('셋째 일', '보류')]
  const m = mapOf(same, [{ label: '세션 57bc559d', id: A, tasks: same }], isMine)
  for (const g of m.groups) expect(g.nodes.map(n => n.no)).toEqual([1, 2, 3])
})

test('TC-026-1 뒤 with a number links from that item of the same list', () => {
  const m = list(task('하나', '보류'), task('둘', '보류'), task('셋', '보류', { after: [{ session: '', number: 2 }] }))
  expect(m.edges).toEqual([{ from: 'now:1', to: 'now:2', kind: 'after', isGuess: false, hint: '' }])
})

test("TC-026-2 뒤 with a session links from that session's item", () => {
  const m = mapOf([task('하나', '보류', { after: [{ session: '57bc559d', number: 2 }] })], PAST, isMine)
  expect(m.edges.filter(e => e.kind === 'after' && !e.isGuess)).toEqual([{ from: `${A}:1`, to: 'now:0', kind: 'after', isGuess: false, hint: '' }])
})

test("TC-026-3 같은 일 links the task with the other session's item", () => {
  expect(sample().edges).toContainEqual({ from: 'now:2', to: `${A}:0`, kind: 'same', isGuess: false, hint: '' })
})

test('TC-026-4 a mark that points nowhere draws nothing', () => {
  const m = mapOf([
    task('하나', '보류', { after: [{ session: '', number: 1 }] }),
    task('둘', '보류', { after: [{ session: 'ffff0000', number: 1 }, { session: '', number: 9 }] }),
  ], PAST, isMine)
  expect(m.edges).toHaveLength(0)
})

test("TC-026-5 an id's first letters that fit two sections take the newer", () => {
  const newer = '57bc559d-aaaa-2222-3333-444455556666'
  const older = '57bc559d-bbbb-2222-3333-444455556666'
  const m = mapOf([task('하나', '보류', { same: [{ session: '57bc559d', number: 1 }] })], [
    { label: '세션 57bc559d', id: newer, tasks: [task('위', '보류')] },
    { label: '세션 57bc559d', id: older, tasks: [task('아래', '보류')] },
  ], isMine)
  expect(m.edges.map(e => e.to)).toEqual([`${newer}:0`])
})

test('TC-026-6 two tasks that wait for each other share one line', () => {
  const m = list(task('하나', '보류', { after: [{ session: '', number: 2 }] }), task('둘', '보류', { after: [{ session: '', number: 1 }] }))
  expect(m.edges).toHaveLength(1)
})

test('TC-027-1 a condition names the task it waits for by its Latin words and numbers', () => {
  const m = list(task('로그인 오류 고치는 PR 올리기', '진행 중'), task('오류율 다시 재기', '예정', { when: 'PR 머지 뒤' }))
  expect(m.edges).toEqual([{ from: 'now:0', to: 'now:1', kind: 'after', isGuess: true, hint: 'PR 머지 뒤' }])
})

test('TC-027-2 a condition of Hangul words alone needs every word', () => {
  const m = list(task('설계 문서 승인 받기', '진행 중'), task('구현 시작하기', '예정', { when: '설계 승인 뒤' }), task('설계 고치기', '보류'))
  expect(pairsOf(m)).toEqual(['now:0>now:1'])
})

test('TC-027-3 of several the nearest above is taken, then the nearest below', () => {
  const above = list(task('PR 하나', '보류'), task('PR 둘', '보류'), task('재기', '예정', { when: 'PR 머지 뒤' }))
  expect(pairsOf(above)).toEqual(['now:1>now:2'])
  const below = list(task('재기', '예정', { when: 'PR 머지 뒤' }), task('다른 일', '보류'), task('PR 올리기', '보류'))
  expect(pairsOf(below)).toEqual(['now:2>now:0'])
})

test('TC-027-4 two tasks that name one document are linked across groups', () => {
  const docs = sample().edges.filter(e => e.kind === 'doc')
  expect(docs).toEqual([{ from: 'now:0', to: `${A}:1`, kind: 'doc', isGuess: true, hint: DOC }])
})

test('TC-027-5 three tasks on one document link as neighbours', () => {
  const m = list(task('가', '보류', { note: DOC }), task('나', '보류', { note: DOC }), task('다', '보류', { why: DOC }))
  expect(pairsOf(m)).toEqual(['now:0>now:1', 'now:1>now:2'])
})

test('TC-027-6 the same session alone draws no line', () => {
  expect(list(task('가', '보류'), task('나', '보류'), task('다', '보류')).edges).toHaveLength(0)
})

test('TC-027-7 nothing is guessed where a line is written', () => {
  const written = list(task('PR 올리기', '보류'), task('다른 일', '보류'), task('재기', '예정', { when: 'PR 머지 뒤', after: [{ session: '', number: 2 }] }))
  expect(written.edges).toEqual([{ from: 'now:1', to: 'now:2', kind: 'after', isGuess: false, hint: '' }])
  const both = list(task('가', '보류', { note: DOC }), task('나', '보류', { note: DOC, after: [{ session: '', number: 1 }] }))
  expect(both.edges).toHaveLength(1)
  expect(both.edges[0]?.kind).toBe('after')
})

test('TC-027-8 a date, 지금 and 날짜 없음 are no condition', () => {
  const whens = ['지금', '12-26', '2027-01-05', '12-20 이후', '날짜 없음', '']
  const m = list(task('12 26 정리', '보류'), ...whens.map((when, i) => task(`일 ${i}`, '예정', { when })))
  expect(m.edges.filter(e => e.isGuess)).toHaveLength(0)
})

test("TC-028-1 every open task is a card in its state's color with a mark of its own", () => {
  const svg = mapSvg(sample())
  expect(svg.match(/<rect /g)).toHaveLength(7)
  for (const color of ['#3b82f6', '#e8710a', '#8b949e']) expect(svg).toContain(`stroke="${color}"`)
  expect(svg).toContain('fill="none" stroke="#8b949e"')
  for (const mark of ['?', '!', '▸']) expect(svg).toContain(`>${mark}</text>`)
  expect(svg).not.toContain('릴리스 노트')
})

test('TC-028-2 written lines are solid, guessed ones dashed, 뒤 has an arrowhead', () => {
  const paths = mapSvg(sample()).match(/<path [^>]*>/g) ?? []
  expect(paths).toHaveLength(4)
  expect(paths.filter(p => p.includes('stroke-dasharray'))).toHaveLength(2)
  expect(paths.filter(p => p.includes('marker-end'))).toHaveLength(2)
})

test('TC-028-3 the summary lines and the card tags are written in the drawing', () => {
  const svg = mapSvg(sample())
  for (const g of sample().groups) expect(svg).toContain(`>${g.title}</text>`)
  expect(svg).toContain('>이 대화 · 3</text>')
  expect(svg).toContain('>57bc559d · 1</text>')
})

test('TC-028-4 a name is cut after 12 letters', () => {
  const twelve = '가나다라마바사아자차카타'
  const svg = mapSvg(list(task(twelve, '보류', { note: DOC }), task(`${twelve}파`, '보류', { note: DOC })))
  expect(svg).toContain(`>${twelve}</text>`)
  expect(svg).toContain(`>${twelve}…</text>`)
  expect(svg).not.toContain(`${twelve}파`)
})

test('TC-028-5 marks that would break the drawing are escaped', () => {
  const svg = mapSvg(list(task('a<b & "c">', '보류')))
  expect(svg).toContain('a&lt;b &amp; &quot;c&quot;&gt;')
  expect(svg).not.toContain('a<b')
})

test("TC-028-6 the fullest map fits the drawing's size limit", () => {
  const eight = Array.from({ length: 8 }, (_, i) => task(`아주 긴 이름을 가진 일 ${i}번 — 끝까지 다 쓰기`, i % 2 === 0 ? '진행 중' : '결정 대기', { note: DOC }))
  const past = Array.from({ length: 6 }, (_, n): Saved => ({
    label: `세션 ${n}0000000 · 12-2${n} 10:00 저장`, id: `${n}0000000-1111-2222-3333-444455556666`, tasks: eight,
    done: { count: 3, names: ['끝 하나', '끝 둘', '끝 셋'] },
  }))
  const svg = mapSvg(mapOf(eight, past, isMine))
  expect(svg).not.toBe('')
  expect(svg.length).toBeLessThanOrEqual(131072)
})

test('TC-028-8 only 뒤 sets the layer, a same-task or same-doc card sits on its partner\'s layer', () => {
  const { places, lone } = layout(sample())
  const rowOf = (id: string) => places.find(p => p.id === id)?.y
  const top = rowOf('now:0')
  expect(rowOf('now:1')).toBe(top)
  const second = rowOf('now:2') ?? 0
  expect(second).toBeGreaterThan(top ?? 0)
  expect(rowOf('now:3')).toBe(second)
  // 57bc559d 2번 shares a document with 1번 (layer 0) and lands on layer 0's next row; 1번 is 3번's same task.
  expect(rowOf(`${A}:1`)).toBeGreaterThan(top ?? 0)
  expect(rowOf(`${A}:1`)).toBeLessThan(second)
  expect(rowOf(`${A}:0`)).toBeGreaterThan(second)
  expect(lone.map(p => p.id)).toEqual([`${B}:0`])
})

test('TC-028-9 a layer is ordered under its partners, two cards a row, a lone card centred', () => {
  const { places } = layout(sample())
  const at = (id: string) => places.find(p => p.id === id)
  expect(at('now:0')?.x).toBe(16)
  expect(at('now:1')?.x).toBe(188)
  expect(at('now:3')?.x).toBe(16)
  expect(at('now:2')?.x).toBe(188)
  expect(at('now:3')?.y).toBe(at('now:2')?.y)
  expect(at(`${A}:0`)?.x).toBe(102)
  expect(at(`${A}:1`)?.x).toBe(102)
})

test('TC-028-10 a ring of 뒤 still lays out', () => {
  const m = list(task('하나', '보류', { after: [{ session: '', number: 2 }] }), task('둘', '보류', { after: [{ session: '', number: 1 }] }))
  const { places } = layout(m)
  expect(places).toHaveLength(2)
  expect(new Set(places.map(p => p.y)).size).toBe(2)
})

test('TC-028-11 lines go under the cards and unlinked tasks get their own place', () => {
  const svg = mapSvg(sample())
  expect(svg.lastIndexOf('<path ')).toBeLessThan(svg.indexOf('<rect '))
  expect(svg).toContain('>연결 없는 일</text>')
})

test("TC-029-1 the tree reads as the spec's example, line for line", () => {
  expect(treeText(sample())).toEqual(TREE.split('\n'))
})

test('TC-029-2 a second 뒤 and one into another group are written as a line', () => {
  const two = treeText(list(task('하나', '보류'), task('둘', '보류'), task('셋', '보류', { after: [{ session: '', number: 1 }, { session: '', number: 2 }] })))
  expect(two).toEqual(['이 대화 · 열린 일 3개', '├─ ○ 1. 하나', '│  └─ ○ 3. 셋', '│     ── 뒤: 2번', '└─ ○ 2. 둘'])
  const across = treeText(mapOf([task('하나', '보류', { after: [{ session: '57bc559d', number: 2 }] })], PAST, isMine))
  expect(across.slice(0, 3)).toEqual(['이 대화 · 열린 일 1개', '└─ ○ 1. 하나', '   ── 뒤: 세션 57bc559d 2번'])
})

test('TC-029-3 tasks that wait in a ring are each written once', () => {
  const ring = treeText(list(
    task('하나', '보류', { after: [{ session: '', number: 2 }] }),
    task('둘', '보류', { after: [{ session: '', number: 3 }] }),
    task('셋', '보류', { after: [{ session: '', number: 1 }] }),
  ))
  for (const name of ['1. 하나', '2. 둘', '3. 셋']) expect(ring.filter(l => l.includes(name))).toHaveLength(1)
})

test('TC-029-4 a link across groups is written once', () => {
  const tree = treeText(sample())
  expect(tree.filter(l => l.includes('같은 일:'))).toHaveLength(1)
  const doc = tree.filter(l => l.includes('같은 문서(짐작):'))
  expect(doc).toHaveLength(1)
  expect(tree.indexOf(doc[0] ?? '')).toBeLessThan(tree.indexOf('세션 57bc559d · 12-23 18:20 저장 · 5개 중 3개 완료'))
})

test('TC-030-1 three done names show and the rest are counted', () => {
  const m = mapOf([], [{ label: '세션 57bc559d', id: A, tasks: [], done: { count: 5, names: ['가', '나', '다', '라'] } }], isMine)
  const done = treeText(m).filter(l => l.includes('✓'))
  expect(done).toEqual(['├─ ✓ 가', '├─ ✓ 나', '├─ ✓ 다', '└─ ✓ 외 2개'])
})

test('TC-030-2 the count line appears only when names are missing', () => {
  const of = (count: number, names: string[]) =>
    treeText(mapOf([], [{ label: '세션 57bc559d', id: A, tasks: [], done: { count, names } }], isMine)).filter(l => l.includes('✓'))
  expect(of(3, ['가', '나', '다']).some(l => l.includes('외'))).toBe(false)
  expect(of(3, ['가'])).toEqual(['├─ ✓ 가', '└─ ✓ 외 2개'])
})

test('TC-029-7 two tasks that wait for each other keep one line and neither hangs under the other (EC-04)', () => {
  const m = list(task('하나', '보류', { after: [{ session: '', number: 2 }] }), task('둘', '보류', { after: [{ session: '', number: 1 }] }))
  expect(m.edges).toHaveLength(1)
  expect(treeText(m)).toEqual(['이 대화 · 열린 일 2개', '├─ ○ 1. 하나', '│  ── 뒤: 2번', '└─ ○ 2. 둘', '   ── 뒤: 1번'])
})

test('TC-029-8 a link into the older single-list block names its task by number', () => {
  const old: Saved[] = [{ label: '', tasks: [task('옛 일', '보류', { note: 'docs/a.md' }), task('옛 둘', '보류')] }]
  const tree = treeText(mapOf([task('지금 일', '보류', { note: 'docs/a.md', after: [{ session: '', number: 1 }] })], old, isMine))
  expect(tree.slice(0, 3)).toEqual(['이 대화 · 열린 일 1개', '└─ ○ 1. 지금 일', '   ┄┄ 같은 문서(짐작): 지난 대화 1번 · docs/a.md'])
  const inOld = treeText(mapOf([], [{ label: '', tasks: [task('옛 일', '보류'), task('옛 둘', '보류', { after: [{ session: '', number: 1 }] })] }], isMine))
  expect(inOld).toContain('└─ ○ 1. 옛 일')
  expect(inOld).toContain('   └─ ○ 2. 옛 둘')
})

test('TC-029-9 a guess against a written 뒤 the other way is dropped, and two guesses make no pair', () => {
  const mixed = list(task('검토', '보류', { after: [{ session: '', number: 2 }] }), task('배포', '보류', { when: '검토 뒤' }))
  expect(mixed.edges.map(e => e.isMutual ?? false)).toEqual([false])
  expect(treeText(mixed)).toEqual(['이 대화 · 열린 일 2개', '└─ ○ 2. 배포', '   └─ ○ 1. 검토'])
  const guesses = list(task('검토', '보류', { when: '배포 뒤' }), task('배포', '보류', { when: '검토 뒤' }))
  expect(guesses.edges.every(e => e.isGuess && !e.isMutual)).toBe(true)
  expect(treeText(guesses).filter(l => l.includes('── 뒤'))).toHaveLength(0)
})
