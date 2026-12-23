import { expect, test } from 'claude-code/testing'
import { blocks, marksToBold, newer, staleNotice, stripControlMarks, MARK_RULES, VERSION } from './marks'
import { runs, splitOpenTasks } from './text'

const msg = (text: string) => ({
  plugin: 'sos-marks', component: 'AssistantMessage', requestId: 'm1', surface: 'terminal',
  props: { text, isFirstOfReply: true },
}) as const

const engine = (on: any) =>
  on('ui.render', ($: any, e: any) => {
    const { Text } = $.ui.resolve(e)
    return <Text>{`engine:${e.props.text}`}</Text>
  })

// find matches text by inclusion, so pick the element whose own text is exactly the run.
const exact = async (ui: any, text: string) =>
  (await ui.findAll({ type: 'Text', text })).find((t: any) => t.text === text)

// The form the rules teach (0.8.0): one dollar pair and only commands the mobile app reads; it shows \\(..\\) and
// \\footnotesize as raw symbols. The desktop app takes $..$ as math only up to 60 characters between the dollars.
// 0.10.0 drops \\textsf from the taught form: it cost 9 of those 60 characters, so the phrase limit was 24.
const mark = (head: string) => (t: string) => '$\\' + head + '{\\textbf{' + t + '}}$'
const good = mark('color{green}')
const bad = mark('color{red}')
const concept = mark('color{purple}')
const core = (t: string) => '$\\colorbox{gold}{\\text{' + t + '}}$'
const between = (m: string) => m.length - 2

// The installed list as $.fs.read answers it; compose reads it to tell a window that runs an older module.
const installed = (on: any, version: string | Error) => {
  on('env.get', (_$: any, e: any) => ({ value: e.name === 'HOME' ? '/home/me' : undefined }) as any)
  on('fs.read', (_$: any, e: any) => {
    if (version instanceof Error) throw version
    expect(e.path).toBe('/home/me/.claude/plugins/installed_plugins.json')
    return { value: JSON.stringify({ version: 2, plugins: { 'sos-marks@shiporsink': [{ version }] } }) } as any
  })
}

const compose = (traits: string[]) => ({
  model: 'claude-opus-5-5', promptModel: 'claude-opus-5-5', surfaces: ['terminal'], tools: [],
  outputStyle: null, traits, sections: [],
}) as any

test('a reply without marks is drawn by the engine untouched', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(msg('그냥 답변\n\n---\n\n표 아래'))
  expect((await ui.find({ type: 'Text' }))?.text).toBe('engine:그냥 답변\n\n---\n\n표 아래')
  await ui.unmount()
})

test('inline runs split bold and code', () => {
  expect(runs('a **b** `c` d')).toEqual([
    { kind: 'plain', text: 'a ' }, { kind: 'bold', text: 'b' }, { kind: 'plain', text: ' ' },
    { kind: 'code', text: 'c' }, { kind: 'plain', text: ' d' },
  ])
})

test('marks: concept, good and bad runs; engine text gets bold instead', () => {
  expect(runs(concept('캐시') + ' 는 ' + good('통과') + ' 했고 ' + bad('위험') + ' 이 남았어').map(r => r.kind)).toEqual(['concept', 'plain', 'good', 'plain', 'bad', 'plain'])
  expect(marksToBold(concept('캐시') + ' ' + good('통과') + ' `a==b` ')).toBe('**캐시** **통과** `a==b` ')
  expect(marksToBold('```\n' + bad('old') + '\n```')).toBe('```\n' + bad('old') + '\n```')
})

// Retired forms the desktop app cannot color (or that differ from the one form) are no longer marks.
test('retired marks are left as written', () => {
  const old = ['==캐시==', '{+통과+}', '{-위험-}', String.raw`$\underline{\text{캐시}}$`, String.raw`$\footnotesize\color{orange}{\textsf{\textbf{위험}}}$`]
  for (const t of old) {
    expect(runs('a ' + t).every(r => r.kind === 'plain')).toBe(true)
    expect(marksToBold(t)).toBe(t)
    expect(blocks('x ' + t)[0].marked).toBe(false)
  }
})

test('the mark rules are added to the system prompt', async ($, on) => {
  installed(on, VERSION)
  on('prompt.compose', () => ({ sections: [{ id: 'intro', text: 'hi', scope: 'shared' }] }) as any)
  const r: any = await $.prompt.compose(compose([]))
  expect(r.sections.map((s: any) => s.id)).toEqual(['intro', 'sos-marks:marks'])
})

test('marks are not added for headless runs', async ($, on) => {
  installed(on, '99.0.0')
  on('prompt.compose', () => ({ sections: [{ id: 'intro', text: 'hi', scope: 'shared' }] }) as any)
  const r: any = await $.prompt.compose(compose(['print']))
  expect(r.sections.map((s: any) => s.id)).toEqual(['intro'])
})

test('the mark rules cover only the three highlight marks', () => {
  expect(MARK_RULES).toContain('긍정 결과')
  expect(MARK_RULES).not.toContain('읽음 확인')
  expect(MARK_RULES).not.toContain('{?}')
  expect(MARK_RULES).not.toContain('{!}')
})

test('blocks: paragraphs split outside fences; marks in code, fences or tables do not count', () => {
  const body = '첫 ' + good('통과') + ' 문단\n둘째 줄\n\n그냥 문단\n\n```\n' + bad('diff') + '\n\n줄\n```\n\n`' + good('code') + '` 만\n\n| a | ' + good('b') + ' |'
  expect(blocks(body)).toEqual([
    { marked: true, text: '첫 ' + good('통과') + ' 문단\n둘째 줄' },
    { marked: false, text: '그냥 문단' },
    { marked: false, text: '```\n' + bad('diff') + '\n\n줄\n```' },
    { marked: false, text: '`' + good('code') + '` 만' },
    { marked: false, text: '| a | ' + good('b') + ' |' },
  ])
})

test('blocks: a loose or nested list stays one block', () => {
  expect(blocks('- a ' + good('ok') + '\n\n- b\n\n    - c\n\n끝').map(b => b.text)).toEqual(['- a ' + good('ok') + '\n\n- b\n\n    - c', '끝'])
  expect(blocks('1. a\n\n2. b ' + concept('x'))[0]).toEqual({ marked: true, text: '1. a\n\n2. b ' + concept('x') })
})

test('body marks are colored; plain paragraphs stay markdown; the reply bullet is kept', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(msg('결론은 ' + good('만들 수 있어') + ', 단 ' + bad('위험') + ' 이 있어.\n\n- **표:** 그냥 목록'))
  expect(await ui.find({ type: 'Text', text: /^engine:/ })).toBeUndefined()
  expect((await exact(ui, '만들 수 있어'))?.props.color).toBe('#7ee787')
  expect((await exact(ui, '위험'))?.props.color).toBe('#ff7b72')
  expect(await ui.find({ type: 'Text', text: '⏺ ' })).toBeDefined()
  expect((await ui.find({ type: 'Markdown' }))?.props.text).toBe('- **표:** 그냥 목록')
  await ui.unmount()
})

test('unmarked paragraphs beside marked ones lose their braces too; list items hang', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(msg('결론 ' + good('됐어') + '\n\n| a |\n|---|\n| ' + good('빠름') + ' |\n\n- **항목:** ' + concept('긴') + ' 설명'))
  expect((await ui.find({ type: 'Markdown' }))?.props.text).toBe('| a |\n|---|\n| **빠름** |')
  expect(await exact(ui, '- ')).toBeDefined()
  expect((await exact(ui, '긴'))?.props.color).toBe('#b392f0')
  await ui.unmount()
})

test('an old insight block is drawn as plain body, never folded', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(msg('본문 ' + good('됐어') + '\n\n---\n\n**내가 정한 것**\n\n없음'))
  expect(await ui.find({ type: 'Text', text: /점검 블록 접힘/ })).toBeUndefined()
  expect((await ui.find({ type: 'Markdown', text: /내가 정한 것/ }))).toBeDefined()
  await ui.unmount()
})

test('trailing {?} and {!} lines from older sessions are not drawn', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(msg('질문이야\n\n{?}'))
  expect((await ui.find({ type: 'Text' }))?.text).toBe('engine:질문이야')
  await ui.unmount()
  expect(stripControlMarks('a\n\n상태: x\n\n{!}')).toBe('a\n\n상태: x')
  // An example in the body stays.
  expect(stripControlMarks('설명\n\n{!}\n\n이건 예시였어\n\n끝')).toBe('설명\n\n{!}\n\n이건 예시였어\n\n끝')
  expect(stripControlMarks('```\n{?}\n```')).toBe('```\n{?}\n```')
})

test('no prompt gate', async ($, on) => {
  on('prompt.submit', (_$: any, e: any) => ({ text: e.text }))
  const p: any = await $.prompt.submit({ text: '다음 질문', origin: { kind: 'composer' } } as any)
  expect(p).toEqual({ text: '다음 질문' })
})

const TASKS = '본문이야.\n\n상태: 커밋 ✓\n\n열린 작업 (이 세션)\n  1. 새 스킬 이름 정하기 (결정 대기)\n  2. 맥 pull·import (사용자)'

test('splitOpenTasks: takes the last list outside fences, keeps the rest', () => {
  expect(splitOpenTasks(TASKS)).toEqual({
    body: '본문이야.\n\n상태: 커밋 ✓',
    heading: '열린 작업 (이 세션)',
    items: ['  1. 새 스킬 이름 정하기 (결정 대기)', '  2. 맥 pull·import (사용자)'],
  })
  expect(splitOpenTasks('예시:\n```\n열린 작업 (이 세션)\n  1. a (예정)\n```')).toBeNull()
  expect(splitOpenTasks('다 끝났어.\n\n열린 작업: 없음')).toBeNull()
  expect(splitOpenTasks('열린 작업 (이 세션)\n\n그냥 문장')).toBeNull()
})

test('a reply without marks goes beneath whole, its open tasks list included', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(msg(TASKS))
  expect((await ui.find({ type: 'Text' }))?.text).toBe(`engine:${TASKS}`)
  await ui.unmount()
})

test('a marked body is colored here; the open tasks list goes beneath as written', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(msg('결론은 ' + good('됐어') + '.\n\n' + TASKS))
  expect((await exact(ui, '됐어'))?.props.color).toBe('#7ee787')
  expect((await ui.findAll({ type: 'Markdown' })).map((m: any) => m.props.text)).toEqual(['본문이야.', '상태: 커밋 ✓'])
  const beneath = (await ui.findAll({ type: 'Text', text: /^engine:/ })).map((t: any) => t.text)
  expect(beneath).toEqual(['engine:열린 작업 (이 세션)\n  1. 새 스킬 이름 정하기 (결정 대기)\n  2. 맥 pull·import (사용자)'])
  await ui.unmount()
})

test('marks inside the list reach beneath as bold, not as math', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(msg('결론은 ' + good('됐어') + '.\n\n열린 작업 (이 세션)\n  1. ' + bad('막힘') + ' 풀기 (사용자)'))
  const beneath = (await ui.findAll({ type: 'Text', text: /^engine:/ })).map((t: any) => t.text)
  expect(beneath).toEqual(['engine:열린 작업 (이 세션)\n  1. **막힘** 풀기 (사용자)'])
  await ui.unmount()
})

// Math marks: the desktop app draws KaTeX color, so the marks are written as math and the terminal parses them.
test('math marks: green, red and purple parse as good, bad and concept, escapes undone', () => {
  const t = String.raw`$\color{mediumpurple}{\text{캐시}}$ 는 $\color{green}{\text{40\% 통과}}$ 고 $\color{red}{\text{위험}}$`
  expect(runs(t).filter(r => r.kind !== 'plain')).toEqual([
    { kind: 'concept', text: '캐시' }, { kind: 'good', text: '40% 통과' }, { kind: 'bad', text: '위험' },
  ])
})

test('math marks become bold for the engine and mark their paragraph', () => {
  expect(marksToBold(String.raw`a $\color{green}{\text{통과}}$ b`)).toBe('a **통과** b')
  expect(blocks(String.raw`x $\color{red}{\text{실패}}$`)[0].marked).toBe(true)
  expect(runs('price $5 and $6').every(r => r.kind === 'plain')).toBe(true)
})

// The app draws math about 1.2x the body size, so marks start with \footnotesize; concept is purple, not a faint underline.
test('sized math marks parse; purple is a concept; the rules teach the sized form', () => {
  const t = String.raw`$\footnotesize\color{mediumpurple}{\text{캐시}}$ $\footnotesize\color{green}{\text{통과}}$ $\footnotesize\color{red}{\text{위험}}$`
  expect(runs(t).filter(r => r.kind !== 'plain')).toEqual([
    { kind: 'concept', text: '캐시' }, { kind: 'good', text: '통과' }, { kind: 'bad', text: '위험' },
  ])
  expect(marksToBold(String.raw`a $\footnotesize\color{green}{\text{통과}}$`)).toBe('a **통과**')
  expect(MARK_RULES).toContain(String.raw`$\color{purple}{\textbf{단어}}$`)
  expect(MARK_RULES).toContain(String.raw`$\color{red}{\textbf{구절}}$`)
})

// KaTeX draws \text in its serif face; \textsf is the sans face closest to the app's body text.
test('sans math marks still parse; the rules no longer teach \\textsf (0.10.0)', () => {
  const t = String.raw`$\footnotesize\color{green}{\textsf{20\% 통과}}$ $\footnotesize\color{mediumpurple}{\textsf{캐시}}$`
  expect(runs(t).filter(r => r.kind !== 'plain')).toEqual([{ kind: 'good', text: '20% 통과' }, { kind: 'concept', text: '캐시' }])
  expect(MARK_RULES).not.toContain(String.raw`\textsf`)
})

// Bold inside the math so the app shows colored marks bold; a legendary "core" tier on a gold box, once per reply.
test('bold math marks and the gold core box parse', () => {
  const t = String.raw`$\footnotesize\colorbox{gold}{\textsf{\textbf{지금 /reload 해 줘}}}$ 그리고 $\footnotesize\color{green}{\textsf{\textbf{20\% 통과}}}$`
  expect(runs(t).filter(r => r.kind !== 'plain')).toEqual([{ kind: 'core', text: '지금 /reload 해 줘' }, { kind: 'good', text: '20% 통과' }])
  expect(marksToBold(String.raw`a $\footnotesize\colorbox{gold}{\textsf{\textbf{핵심}}}$`)).toBe('a **핵심**')
  expect(blocks(String.raw`x $\footnotesize\colorbox{gold}{\textsf{\textbf{핵심}}}$`)[0].marked).toBe(true)
})

test('the rules teach bold marks and a single gold core per reply', () => {
  expect(MARK_RULES).toContain(String.raw`$\color{green}{\textbf{구절}}$`)
  expect(MARK_RULES).toContain(String.raw`$\colorbox{gold}{\text{핵심}}$`)
  expect(MARK_RULES).toContain('한 답에 한 번')
})

// The desktop app shows a mark with a straight double quote in its phrase as raw symbols (2026-12-04 screen test).
// The terminal still parses it, so only the rules forbid it.
// A caret broke the same way (0.10.3); KaTeX allows ^ only in math, not inside \text.
test('the rules forbid a straight double quote and a caret in a phrase and teach 「」 (0.10.3)', () => {
  expect(MARK_RULES).toContain(String.raw`{ } $ \ " ^ 와 백틱`)
  expect(MARK_RULES).toContain('「」')
  expect(runs(String.raw`$\color{red}{\textbf{"인용"이 빠져}}$`)).toEqual([{ kind: 'bad', text: '"인용"이 빠져' }])
  expect(runs(String.raw`$\color{green}{\textbf{2^10 바이트}}$`)).toEqual([{ kind: 'good', text: '2^10 바이트' }])
})

// # broke even when escaped (0.10.4), so the rules stop teaching \# and forbid # outright.
test('the rules escape % & _ and forbid # in a phrase (0.10.4)', () => {
  expect(MARK_RULES).toContain(String.raw`% & _ 는 \% 처럼 앞에 \ 를 붙인다`)
  expect(MARK_RULES).toContain('# 은 앞에 \\ 를 붙여도 그려지지 않으니 쓰지 않는다')
  expect(MARK_RULES).not.toContain('% & # _')
})

test('the core run is drawn bold on a gold background in the terminal', async ($, on) => {
  on('ui.render', ($: any, e: any) => { const { Text } = $.ui.resolve(e); return <Text>{e.props.text}</Text> })
  const ui = await $.ui.mount({
    plugin: 'sos-marks', component: 'AssistantMessage', requestId: 'm1', surface: 'terminal',
    props: { text: String.raw`앞 $\footnotesize\colorbox{gold}{\textsf{\textbf{핵심}}}$ 뒤`, isFirstOfReply: true },
  } as const)
  const core = (await ui.findAll({ type: 'Text' })).find((t: any) => t.text.trim() === '핵심')
  expect(core?.props.bold).toBe(true)
  expect(core?.props.backgroundColor).toBe('#e3b341')
  await ui.unmount()
})

// Desktop: headings take the body's size and weight bold, so a reply's type does not jump; colors stay the app's.
test('session start sends a desktop type style with headings at the body size', async ($, on) => {
  const sets: any[] = []
  on('theme.set', (_$: any, e: any) => { sets.push(e); return { value: { isDrawn: true } } as any })
  on('command.register', () => ({ value: undefined }) as any)
  on('session.start', (_$: any, e: any) => e)
  await $.session.start({ cwd: '/tmp' } as any)
  expect(sets).toHaveLength(1)
  const { style, colors } = sets[0]
  expect(colors).toBeUndefined()
  expect(style.Heading.fontSize).toBe(style.Text.fontSize)
  expect(style.Heading.lineHeight).toBe(style.Text.lineHeight)
  expect(style.Heading.fontWeight).toBe('bold')
})

test('a refused theme does not stop the session', async ($, on) => {
  on('theme.set', () => { throw new Error('old build') })
  const logs: string[] = []
  on('ui.log', (_$: any, e: any) => { logs.push(String(e.text ?? e)); return { value: undefined } as any })
  on('session.start', (_$: any, e: any) => ({ cwd: e.cwd }))
  const r: any = await $.session.start({ cwd: '/tmp' } as any)
  expect(r).toEqual({ cwd: '/tmp' })
  expect(logs.join(' ')).toContain('desktop type style not set')
})

// The desktop app draws no mark whose phrase mixes Hangul and Latin words (checked 2026-11-27, W1-W4).
// 2026-11-27: the app's own guard explained all 26 reported cases; "mixed Hangul and Latin" explained 22.
test('paren math marks parse like the dollar form; plain \\(math\\) is left alone', () => {
  const t = String.raw`\(\footnotesize\colorbox{gold}{\textsf{\textbf{이해한 방식 네 가지 확인}}}\) 과 \(\footnotesize\color{mediumpurple}{\textsf{\textbf{앞 단계}}}\)(설명) \(\footnotesize\color{green}{\textsf{\textbf{80\% 통과}}}\) \(\footnotesize\color{red}{\textsf{\textbf{위험}}}\)`
  expect(runs(t).filter(r => r.kind !== 'plain')).toEqual([
    { kind: 'core', text: '이해한 방식 네 가지 확인' }, { kind: 'concept', text: '앞 단계' },
    { kind: 'good', text: '80% 통과' }, { kind: 'bad', text: '위험' },
  ])
  expect(marksToBold(String.raw`a \(\footnotesize\color{green}{\textsf{\textbf{통과}}}\) b`)).toBe('a **통과** b')
  expect(blocks(String.raw`x \(\footnotesize\color{red}{\textsf{\textbf{실패}}}\)`)[0].marked).toBe(true)
  expect(runs(String.raw`식 \(a+b\) 는 그대로`).every(r => r.kind === 'plain')).toBe(true)
})

// 0.8.0: the mobile app shows \(..\), $$..$$ and size commands as raw symbols, so the rules teach one dollar pair
// and no size command (screen tests 2026-11-27, five rounds on the phone and the desktop app).
test('the rules teach the dollar form the mobile app reads', () => {
  expect(MARK_RULES).toContain('달러 기호 한 쌍')
  expect(MARK_RULES).not.toContain(String.raw`\(\color`)
  expect(MARK_RULES).not.toContain(String.raw`\(\footnotesize`)
  expect(MARK_RULES).not.toContain(String.raw`\footnotesize\color`)
  expect(MARK_RULES).not.toContain('mediumpurple')
  expect(MARK_RULES).not.toContain('섞지 않는다')
})

// The dollar form has the app's limits back: 60 characters between the dollars, and what may sit beside them.
test('the rules carry the limits of the dollar form', () => {
  expect(MARK_RULES).toContain('32자')
  expect(MARK_RULES).toContain('34자')
  expect(MARK_RULES).toContain('60자')
  expect(MARK_RULES).toContain('여는 달러 앞')
  expect(MARK_RULES).toContain('닫는 달러 바로 뒤')
})

test('the taught marks parse: purple concept and a plain-text gold core', () => {
  const t = core('지금 /reload 해 줘') + ' 과 ' + concept('앞 단계') + ' ' + good(String.raw`80\% 통과`) + ' ' + bad('위험')
  expect(runs(t).filter(r => r.kind !== 'plain')).toEqual([
    { kind: 'core', text: '지금 /reload 해 줘' }, { kind: 'concept', text: '앞 단계' },
    { kind: 'good', text: '80% 통과' }, { kind: 'bad', text: '위험' },
  ])
  expect(marksToBold('a ' + concept('캐시') + ' b ' + core('핵심'))).toBe('a **캐시** b **핵심**')
  expect(blocks('x ' + concept('캐시'))[0]?.marked).toBe(true)
})

// 0.10.0: without \textsf a phrase of 32 characters parses, and so does the phrase a user reported broken under
// the old sized form (72 characters between the dollars then, 50 in the taught form).
test('a 32-character phrase in the taught form parses', () => {
  const long = '가'.repeat(32)
  expect(runs(good(long)).filter(r => r.kind !== 'plain')).toEqual([{ kind: 'good', text: long }])
  const reported = '증권사 API 없이 12-02에 시작할 수 있어'
  expect(between(good(reported))).toBe(50)
  expect(runs(good(reported)).filter(r => r.kind !== 'plain')).toEqual([{ kind: 'good', text: reported }])
})

// The limits the rules state leave every taught form inside the app's 60 characters.
test('the taught forms fit the desktop limit at the lengths the rules allow', () => {
  for (const m of [good, bad, concept]) expect(between(m('가'.repeat(32)))).toBeLessThanOrEqual(60)
  expect(between(concept('가'.repeat(32)))).toBe(57)  // purple is the longest color name
  expect(between(core('가'.repeat(34)))).toBeLessThanOrEqual(60)
  // The reported phrase: 75 characters under the 0.5.0 form, drawn by neither app.
  expect(between(core('이 게시판을 수집기와 지난 공고에 넣을지 정해 줘'))).toBe(51)
})

// /clear never reloads a plugin, so a window opened before an update keeps teaching the old marks.
test('a newer installed version adds a reload notice to the prompt', async ($, on) => {
  installed(on, '99.0.0')
  on('prompt.compose', () => ({ sections: [{ id: 'intro', text: 'hi', scope: 'shared' }] }) as any)
  const r: any = await $.prompt.compose(compose([]))
  expect(r.sections.map((s: any) => s.id)).toEqual(['intro', 'sos-marks:marks', 'sos-marks:stale'])
  const text = r.sections[2].text
  expect(text).toBe(staleNotice(VERSION, '99.0.0'))
  expect(text).toContain('/reload-plugins')
  // Measured 2026-11-27: after /reload-plugins the running conversation kept the old rules for 53 minutes;
  // the new rules reached the prompt only at the next /clear. The notice must ask for both, in that order.
  expect(text).toMatch(/\/reload-plugins[^\n]*\/clear/)
  expect(text).toContain(VERSION)
  expect(text).toContain('99.0.0')
})

test('an older or unreadable installed version adds no notice', async ($, on) => {
  installed(on, '0.0.1')
  on('prompt.compose', () => ({ sections: [{ id: 'intro', text: 'hi', scope: 'shared' }] }) as any)
  const r: any = await $.prompt.compose(compose([]))
  expect(r.sections.map((s: any) => s.id)).toEqual(['intro', 'sos-marks:marks'])
})

test('a failed read of the installed list adds no notice and does not stop the prompt', async ($, on) => {
  installed(on, new Error('EACCES'))
  on('ui.log', () => ({ value: undefined }) as any)
  on('prompt.compose', () => ({ sections: [{ id: 'intro', text: 'hi', scope: 'shared' }] }) as any)
  const r: any = await $.prompt.compose(compose([]))
  expect(r.sections.map((s: any) => s.id)).toEqual(['intro', 'sos-marks:marks'])
})

// The line above the open tasks list (0.9.0): the desktop app draws --- in its own gray and takes no color for it,
// so the rules teach a row of box characters in the one math form every screen reads.
const DIVIDER = String.raw`$\color{orange}{\text{━━━━━━━━━━━━━━━━━━━━}}$`

test('the divider line parses as a rule run and marks its paragraph; orange words stay retired', () => {
  expect(runs(DIVIDER)).toEqual([{ kind: 'rule', text: '━'.repeat(20) }])
  expect(blocks('본문\n\n' + DIVIDER + '\n\n끝')[1]).toEqual({ marked: true, text: DIVIDER })
  expect(runs(String.raw`$\color{orange}{\text{위험}}$`).every(r => r.kind === 'plain')).toBe(true)
})

test('the divider is drawn as an orange line in the terminal, above the list it hands beneath', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(msg('본문이야.\n\n' + DIVIDER + '\n\n열린 작업 (이 세션)\n  1. 할 일 (사용자)'))
  // The line's own Text wraps the run's Text, and both read as the same characters: the run carries the color.
  const drawn = (await ui.findAll({ type: 'Text', text: '━'.repeat(20) })).filter((t: any) => t.text === '━'.repeat(20))
  expect(drawn.some((t: any) => t.props.color === '#f0883e')).toBe(true)
  expect(await ui.find({ type: 'Text', text: /\\color/ })).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: /^engine:열린 작업 \(이 세션\)/ })).toBeDefined()
  await ui.unmount()
})

test('the rules teach the divider above the open tasks list, inside the desktop limit', () => {
  expect(MARK_RULES).toContain(DIVIDER)
  expect(MARK_RULES).toContain('열린 작업')
  expect(between(DIVIDER)).toBeLessThanOrEqual(60)
})

// VERSION against plugin.json is checked by tests/test-mods.sh: a hooks module cannot read a manifest.
test('versions compare by number', () => {
  expect(newer('0.10.0', '0.9.9')).toBe(true)
  expect(newer('0.8.0', '0.8.0')).toBe(false)
  expect(newer('0.7.0', '0.8.0')).toBe(false)
  expect(newer('not a version', '0.8.0')).toBe(false)
  expect(VERSION).toMatch(/^\d+\.\d+\.\d+$/)
})

test('marks inside a tilde fence, or one that never closes, stay as written', () => {
  const mark = String.raw`$\color{red}{\textbf{실패}}$`
  for (const t of [`~~~latex\n${mark}\n~~~`, `\`\`\`latex\n${mark}`]) expect(marksToBold(t)).toBe(t)
  expect(marksToBold(`~~~\n${mark}\n~~~\n${mark}`)).toBe(`~~~\n${mark}\n~~~\n**실패**`)
})
