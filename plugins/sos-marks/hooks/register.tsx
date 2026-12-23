import type { Register } from 'claude-code'
import type { Run } from './text'
import { runs, splitOpenTasks, tasksText } from './text'
import { MARK_RULES, VERSION, blocks, marksToBold, newer, staleNotice, stripControlMarks } from './marks'

// Palette tuned for a dark terminal background.
// Bold: near white. Code: soft blue. Concept: purple. Good: green. Bad: red. Core: dark on a gold box. Marks are bold.
// Rule: the orange line above the open tasks list.
const BOLD = '#f5f0eb'
const CONCEPT = '#b392f0'
const CODE = '#79c0ff'
const GOOD = '#7ee787'
const BAD = '#ff7b72'
const CORE_BG = '#e3b341'
const CORE_FG = '#1b1b1b'
const RULE = '#f0883e'

// Desktop app: headings at the body's size, bold, so a reply's type does not jump. Font and colors stay the app's;
// code blocks always keep the app's look.
const TYPE_STYLE = {
  Text: { fontSize: 14, lineHeight: 22 },
  Heading: { fontSize: 14, lineHeight: 22, fontWeight: 'bold' },
} as const

// The version `claude plugin update` last installed, from the list every window shares.
const INSTALL_KEY = 'sos-marks@shiporsink'
const installedVersion = async ($: { env: { get(name: string): Promise<string | undefined> }; fs: { read(path: string): Promise<unknown> } }) => {
  const dir = (await $.env.get('CLAUDE_CONFIG_DIR')) ?? `${await $.env.get('HOME')}/.claude`
  const list = JSON.parse(String(await $.fs.read(`${dir}/plugins/installed_plugins.json`)))
  const version: unknown = list?.plugins?.[INSTALL_KEY]?.[0]?.version
  return typeof version === 'string' ? version : undefined
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    try {
      await $.theme.set({ style: TYPE_STYLE })
    } catch (error) {
      $.ui.log(`sos-marks: desktop type style not set: ${String(error)}`) // an older build refuses style
    }
    return next(e)
  }).catch(($, e, next) => next(e)) // a failed style must not stop the session

  // Headless, SDK and teammate runs draw nothing, so the marks would only leak into their text.
  on('prompt.compose', async ($, e, next) => {
    const r = await next(e)
    if (e.traits.some(t => t === 'print' || t === 'sdk-preset' || t === 'teammate' || t === 'bare')) return r
    const marks = { id: 'sos-marks:marks', text: MARK_RULES, scope: 'session' as const }
    // A notice only: a list that cannot be read must not stop the prompt, so the reason goes to the debug log.
    const installed = await installedVersion($).catch(error => {
      $.ui.log(`sos-marks: installed version not read: ${String(error)}`, { to: 'debug' })
      return undefined
    })
    if (installed === undefined || !newer(installed, VERSION)) return { sections: [...r.sections, marks] }
    return { sections: [...r.sections, marks, { id: 'sos-marks:stale', text: staleNotice(VERSION, installed), scope: 'session' as const }] }
  })

  // The body is colored here. The open tasks list is not this mod's: it goes on, as written, to the plugin beneath
  // (sos-board folds it) or to the engine, so the two mods draw the same reply in either order.
  on('ui.render', { component: 'AssistantMessage' }, async ($, e, next) => {
    if (e.props.isSummary) return next(e)
    const text = stripControlMarks(e.props.text)
    const tasks = splitOpenTasks(text)
    const body = tasks === null ? text : tasks.body
    const bs = blocks(body)
    // A reply with no marks in its body is the engine's own, list and all.
    if (!bs.some(b => b.marked)) return next({ ...e, props: { ...e.props, text: marksToBold(text) } })
    const { Box, Text, Markdown } = $.ui.resolve(e)

    const run = (r: Run, j: number) =>
      r.kind === 'plain' ? r.text
      : r.kind === 'bold' ? <Text key={`r${j}`} color={BOLD} bold>{r.text}</Text>
      : r.kind === 'code' ? <Text key={`r${j}`} color={CODE}>{r.text}</Text>
      : r.kind === 'concept' ? <Text key={`r${j}`} color={CONCEPT} bold>{r.text}</Text>
      : r.kind === 'good' ? <Text key={`r${j}`} color={GOOD} bold>{r.text}</Text>
      : r.kind === 'core' ? <Text key={`r${j}`} color={CORE_FG} backgroundColor={CORE_BG} bold>{` ${r.text} `}</Text>
      : r.kind === 'rule' ? <Text key={`r${j}`} color={RULE}>{r.text}</Text>
      : <Text key={`r${j}`} color={BAD} bold>{r.text}</Text>

    const line = (l: string, k: number) => {
      const head = l.match(/^#{1,6}\s+(.*)$/)
      const item = l.match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/)
      if (l.trim() === '') return <Text key={`l${k}`}>{' '}</Text>
      if (head) return <Text key={`l${k}`} bold>{runs(head[1]).map(run)}</Text>
      // A list item keeps its marker apart, so a wrapped line hangs under the text.
      if (item) {
        return (
          <Box key={`l${k}`} flexDirection="row" paddingLeft={item[1].length}>
            <Box flexShrink={0}><Text>{`${item[2]} `}</Text></Box>
            <Text>{runs(item[3]).map(run)}</Text>
          </Box>
        )
      }
      return <Text key={`l${k}`}>{runs(l).map(run)}</Text>
    }

    // The engine's markdown cannot color: marked paragraphs are drawn as colored lines, the rest as markdown.
    const drawn = (
      <Box flexDirection="row">
        <Box width={2} flexShrink={0}>
          <Text>{e.props.isFirstOfReply ? '⏺ ' : '  '}</Text>
        </Box>
        <Box flexDirection="column" flexGrow={1}>
          {bs.map((b, i) => (
            <Box key={`b${i}`} flexDirection="column">
              {i > 0 ? <Text>{' '}</Text> : null}
              {b.marked ? b.text.split('\n').map(line) : <Markdown text={marksToBold(b.text)} />}
            </Box>
          ))}
        </Box>
      </Box>
    )
    if (tasks === null) return drawn
    const list = await next({ ...e, props: { ...e.props, text: marksToBold(tasksText(tasks)), isFirstOfReply: false } })
    return (
      <Box flexDirection="column">
        {drawn}
        {list}
      </Box>
    )
  })
}
