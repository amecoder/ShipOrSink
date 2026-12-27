import { expect, test } from 'claude-code/testing'
import { parseTasks } from './board'

// The list of SPEC AC-04: three items, the third with three keyword lines under it.
const SAMPLE = `본문이야.

열린 작업 (이 세션)
  1. 지금 — 로그인 오류 고치는 PR 올리기 (진행 중)
  2. 지금 — 맥에서 pull 하고 설정 다시 읽기 (사용자)
  3. 지금 — 메인 모델을 Opus 5.6으로 올릴지 정하기 (결정 대기)
     정할 것: 5.6으로 올릴지 / 추천: 올린다 — 같은 값에 성능이 높아
     왜: 다른 세션이 새 모델 출시를 알렸어
     뒤: 2번 · 같은 일: 세션 57bc559d 1번`

const THIRD = {
  when: '지금', text: '메인 모델을 Opus 5.6으로 올릴지 정하기', state: '결정 대기', note: '',
  ask: '5.6으로 올릴지', pick: '올린다 — 같은 값에 성능이 높아', why: '다른 세션이 새 모델 출시를 알렸어',
  after: [{ session: '', number: 2 }], same: [{ session: '57bc559d', number: 1 }],
}

// The example block the output style teaches (plugins/sos/output-styles/beginner-friendly.md); every line of it
// must stay here word for word (tests/test-board-task-map.sh AC-08).
const STYLE_EXAMPLE = `열린 작업 (이 세션)
  3. 지금 — 메인 모델을 Opus 5.6으로 올릴지 정하기 (결정 대기)
     정할 것: 5.6으로 올릴지 / 추천: 올린다 — 같은 값에 성능이 높아
     왜: 다른 세션이 새 모델 출시를 알렸어
     뒤: 2번 · 같은 일: 세션 57bc559d 1번`

// The output style's first example list: one line a task, no keyword lines.
const STYLE_FIRST = `열린 작업 (이 세션)
  1. 지금 — 새 스킬 3개 슬래시 전용 여부 (결정 대기)
  2. 지금 — 로그인 오류 고치기 (진행 중) — \`/clear\` 뒤에 시작, 계획 docs/plans/login-fix.md
  3. 지금 — 맥에서 pull 하고 설정 다시 읽기 (사용자)
  4. 12-15 10:00 — 재질문 비율 다시 재기 (예정)
  5. PR 머지 뒤 — 오류율 다시 재기 (예정) — 측정 방법 docs/plans/error-rate.md
  6. 날짜 없음 — 서버 로그 보관 기간 다시 보기 (보류)`

// One waiting item with the given lines indented under it.
const under = (...lines: string[]) =>
  `열린 작업 (이 세션)\n  1. 지금 — 모델을 올릴지 정하기 (결정 대기)\n${lines.map(l => `     ${l}`).join('\n')}`
const first = (text: string) => parseTasks(text)?.[0]

test('TC-004-1 keyword lines under an item become its fields', () => {
  expect(parseTasks(SAMPLE)?.[2]).toEqual(THIRD)
})

test('TC-004-2 keyword lines are no tasks and leave the names alone', () => {
  const tasks = parseTasks(SAMPLE) ?? []
  expect(tasks).toHaveLength(3)
  for (const t of tasks) {
    expect(t.text).not.toContain('정할 것')
    expect(t.text).not.toContain('왜')
    expect(t.note).not.toContain('추천')
  }
})

test('TC-005-1 one keyword a line in any order reads the same', () => {
  const t = first(under('왜: 다른 세션이 새 모델 출시를 알렸어', '추천: 올린다 — 같은 값에 성능이 높아', '정할 것: 5.6으로 올릴지'))
  expect([t?.ask, t?.pick, t?.why]).toEqual([THIRD.ask, THIRD.pick, THIRD.why])
})

test('TC-005-2 a separator inside a value splits only before a keyword', () => {
  const t = first(under('정할 것: A안 / B안 가운데 하나 / 추천: A안 · 빠르다'))
  expect(t?.ask).toBe('A안 / B안 가운데 하나')
  expect(t?.pick).toBe('A안 · 빠르다')
})

test('TC-005-3 a keyword written twice is joined', () => {
  const t = first(under('왜: 출시를 알렸어', '왜: 값이 같아', '뒤: 1번', '뒤: 2번'))
  expect(t?.why).toBe('출시를 알렸어 값이 같아')
  expect(t?.after).toEqual([{ session: '', number: 1 }, { session: '', number: 2 }])
})

test('TC-005-4 a wrapped line goes on from the keyword before it', () => {
  const t = first(under('왜: 첫 줄', '둘째 줄'))
  expect(t?.why).toBe('첫 줄 둘째 줄')
  expect(t?.text).toBe('모델을 올릴지 정하기')
})

test('TC-005-5 refs name an item of this list or of another session', () => {
  expect(first(under('뒤: 1번, 세션 57bc559d 2번 3번'))?.after).toEqual([
    { session: '', number: 1 }, { session: '57bc559d', number: 2 }, { session: '', number: 3 },
  ])
})

test('TC-005-6 a ref that reads as none and an empty value leave no field', () => {
  const t = first(under('뒤: 머지 뒤에', '같은 일: 세션 zz 1번', '정할 것:'))
  expect(t).toBeDefined()
  expect(Object.keys(t ?? {})).toEqual(['when', 'text', 'state', 'note'])
})

test('TC-005-7 marks in a value are taken off', () => {
  expect(first(under('추천: **올린다** — `5.6` 으로'))?.pick).toBe('올린다 — 5.6 으로')
})

test('TC-005-8 a keyword on the numbered line is part of the name', () => {
  const t = first('열린 작업 (이 세션)\n  1. 지금 — 새 결함을 넣을지. 추천: 미루기 (결정 대기)')
  expect(t?.text).toBe('새 결함을 넣을지. 추천: 미루기')
  expect(Object.keys(t ?? {})).not.toContain('pick')
})

test('TC-006-1 an item without keyword lines has the four fields alone', () => {
  const tasks = parseTasks(STYLE_FIRST) ?? []
  expect(tasks).toHaveLength(6)
  for (const t of tasks) expect(Object.keys(t)).toEqual(['when', 'text', 'state', 'note'])
})

test('TC-006-2 a line with no keyword goes on from the name as before', () => {
  expect(parseTasks('열린 작업 (이 세션)\n  1. 지금 — 긴 이름\n     이어지는 이름 (사용자)')).toEqual([
    { when: '지금', text: '긴 이름 이어지는 이름', state: '사용자', note: '' },
  ])
})

test('TC-006-3 none and no numbered item read as before', () => {
  expect(parseTasks('본문\n\n열린 작업: 없음')).toEqual([])
  expect(parseTasks('본문\n\n열린 작업 (이 세션)\n그냥 글')).toBeNull()
})

test('TC-008-2 the output style\'s example reads to the fields it teaches', () => {
  const tasks = parseTasks(STYLE_EXAMPLE) ?? []
  expect(tasks).toHaveLength(1)
  const t = tasks[0]
  expect([t?.ask, t?.pick, t?.why, t?.after, t?.same]).toEqual([THIRD.ask, THIRD.pick, THIRD.why, THIRD.after, THIRD.same])
})

// Review of PR #106: a ref is a whole word, and each keyword line is read for refs on its own.
test('a ref is a whole word: 12번째 and v3번 name nothing', () => {
  expect(first(under('뒤: 12번째, v3번, 4번'))?.after).toEqual([{ session: '', number: 4 }])
})

test('a session ref left unfinished on one line takes no number from the next', () => {
  expect(first(under('뒤: 세션 abcd', '뒤: 2번'))?.after).toEqual([{ session: '', number: 2 }])
})

test('a comma ends a session ref: what follows it is read on its own', () => {
  const after = (line: string) => first(under(line))?.after
  expect(after('뒤: 세션, 2번, 3번')).toEqual([{ session: '', number: 2 }, { session: '', number: 3 }])
  expect(after('뒤: 세션 abcd, 2번')).toEqual([{ session: '', number: 2 }])
  expect(after('뒤: 세션 abcd, 세션 beef 2번')).toEqual([{ session: 'beef', number: 2 }])
})

// 완료 측정 설계 (docs/features/2026-12-26_measure-design, AC-12): five measure keywords become fields too.
test('MC-012-1 the measure keyword lines become fields', () => {
  const t = first(under(
    '가설: 세 줄을 넣으면 빠진 답이 알림을 받는다',
    '기준선: `bash tests/x.sh` → FAIL 3',
    '판정: FAIL=0 이면 채택',
    '결과: FAIL 3 → 0, 채택',
    '측정 문서: docs/features/2026-12-26_x/MEASURE.md',
  ))
  expect(t?.hypo).toBe('세 줄을 넣으면 빠진 답이 알림을 받는다')
  expect(t?.base).toBe('bash tests/x.sh → FAIL 3')
  expect(t?.rule).toBe('FAIL=0 이면 채택')
  expect(t?.result).toBe('FAIL 3 → 0, 채택')
  expect(t?.doc).toBe('docs/features/2026-12-26_x/MEASURE.md')
  expect(t?.text).toBe('모델을 올릴지 정하기')
})

test('MC-012-2 measure keywords split and wrap like the others', () => {
  // a wrapped line goes on from the last keyword of the line above
  const t = first(under('가설: 빨라진다 / 추천: 바꾼다 · 판정: 2초 미만', '  이어지는 판정 글'))
  expect(t?.hypo).toBe('빨라진다')
  expect(t?.pick).toBe('바꾼다')
  expect(t?.rule).toBe('2초 미만 이어지는 판정 글')
})

test('MC-012-3 the old keywords read as before', () => {
  expect(parseTasks(SAMPLE)?.[2]).toEqual(THIRD)
})
