// The highlight marks Claude writes (see MARK_RULES), grouped so a reply can be drawn in color.
import type { RunKind } from './text'
import { MATH, MATH_GROUPS, fenced, runs, unescape } from './text'

export type Block = { marked: boolean; text: string }

const COLORED: RunKind[] = ['concept', 'good', 'bad', 'core', 'rule']
const ITEM = /^\s*([-*+]|\d+[.)])\s/

type Group = { lines: string[]; fence: boolean }

// Paragraphs of a reply, a fence kept whole. A paragraph is marked when it holds a mark the
// engine's markdown cannot color; fences and tables stay markdown, so their marks are left as written.
export function blocks(body: string): Block[] {
  const lines = body.split('\n')
  const inFence = fenced(lines)
  const groups: Group[] = []
  let cur: Group | null = null
  lines.forEach((l, i) => {
    if (!inFence[i] && l.trim() === '') {
      cur = null
      return
    }
    if (cur === null) {
      cur = { lines: [], fence: false }
      groups.push(cur)
    }
    cur.lines.push(l)
    if (inFence[i]) cur.fence = true
  })
  // A list or an indented line after a blank line continues the block above, so a loose or nested list stays whole.
  const merged = groups.reduce<Group[]>((out, g) => {
    const prev = out[out.length - 1]
    const continues = prev !== undefined && (/^\s/.test(g.lines[0]) || (ITEM.test(g.lines[0]) && prev.lines.some(l => ITEM.test(l))))
    if (!continues) return [...out, g]
    return [...out.slice(0, -1), { lines: [...prev.lines, '', ...g.lines], fence: prev.fence || g.fence }]
  }, [])
  return merged.map(g => {
    const text = g.lines.join('\n')
    const table = g.lines.some(l => l.trim().startsWith('|'))
    const marked = !g.fence && !table && runs(text).some(r => COLORED.includes(r.kind))
    return { marked, text }
  })
}

// The engine's markdown cannot color, so in text it draws the marks become bold and the math goes.
// Fenced code and inline code are left alone.
export function marksToBold(text: string): string {
  const lines = text.split('\n')
  const inFence = fenced(lines)
  return lines
    .map((line, i) =>
      inFence[i]
        ? line
        : line.replace(
            new RegExp('(`+[^`\\n]+`+)|' + MATH, 'g'),
            (_all, code, ...rest) =>
              code !== undefined ? code : `**${unescape(rest.slice(0, MATH_GROUPS).find(t => t !== undefined))}**`,
          ),
    )
    .join('\n')
}

// Sessions started under the retired insight-color mod may still end a reply with a `{?}` or `{!}` line.
// Only such a line among the last two non-empty lines outside a fence is dropped; a body example stays.
const CONTROL = new Set(['{?}', '{!}'])
export function stripControlMarks(text: string): string {
  const lines = text.split('\n')
  const inFence = fenced(lines)
  const tail: number[] = []
  for (let i = lines.length - 1; i >= 0 && tail.length < 2; i--) if (lines[i].trim() !== '') tail.push(i)
  const drop = new Set(tail.filter(i => !inFence[i] && CONTROL.has(lines[i].trim())))
  if (drop.size === 0) return text
  return lines.filter((_, i) => !drop.has(i)).join('\n').replace(/\n{3,}/g, '\n\n').trimEnd()
}

export const MARK_RULES = [
  '# 강조 표시 (sos-marks mod)',
  '사용자에게 보내는 답변에서 아래 네 가지 표시를 쓴다. 터미널과 데스크톱 앱에서 색 글씨로 바뀌고, 모바일 앱에서는 기호 없이 글자로 보인다. 게임 아이템 등급처럼 위로 갈수록 드물게 쓴다.',
  String.raw`- 핵심(전설 등급) $\colorbox{gold}{\text{핵심}}$ : 금색 상자. 한 답에 한 번만, 사용자가 꼭 알아야 할 결론이나 지금 해야 할 일 하나에만. 짧게 쓴다.`,
  String.raw`- 개념 $\color{purple}{\textbf{단어}}$ : 이 답변을 이해하는 데 꼭 필요한 개념 단어. 처음 나올 때 한 번만, 한 단락에 1~2개.`,
  String.raw`- 긍정 $\color{green}{\textbf{구절}}$ : 긍정 결과·판정. 예: $\color{green}{\textbf{테스트 7개 통과}}$.`,
  String.raw`- 부정 $\color{red}{\textbf{구절}}$ : 부정 결과·판정·위험. 예: $\color{red}{\textbf{확인하지 못했어}}$.`,
  String.raw`표시는 달러 기호 한 쌍으로 감싸고 위 모양 그대로 쓴다. \( \) 나 달러 두 쌍으로 감싸지 않고, 크기 명령이나 다른 명령을 더하지 않는다. 모바일 앱이 읽지 못해 기호가 그대로 보인다.`,
  '구절은 띄어쓰기를 포함해 색 표시는 32자, 핵심은 34자 이내로 쓴다. 데스크톱 앱은 달러 사이가 60자를 넘으면 그리지 못한다. 길면 핵심 몇 마디만 표시하고 나머지는 표시 밖에 둔다.',
  String.raw`여는 달러 앞은 띄어 쓴다. 줄이나 목록 항목의 맨 앞에서는 바로 시작한다. 닫는 달러 바로 뒤에는 띄어쓰기, 한글, 마침표, 쉼표, 물음표, 느낌표만 둔다. 괄호, 따옴표, 인라인 코드는 한 칸 띄우고 쓴다. 예: 테스트가 $\color{green}{\textbf{모두 통과}}$했어.`,
  String.raw`구절 안에는 { } $ \ " ^ 와 백틱을 쓰지 않는다. 곧은 큰따옴표나 ^ 가 들어가면 데스크톱 앱이 그리지 못한다. 말을 인용할 때는 「」 낫표를 쓰고, 거듭제곱 같은 표현은 표시 밖에 쓴다. % & _ 는 \% 처럼 앞에 \ 를 붙인다. # 은 앞에 \ 를 붙여도 그려지지 않으니 쓰지 않는다. 예: PR 291. 표시 하나는 한 줄 안에서 끝낸다.`,
  '표시는 짧은 구절에만 하고 문장 전체에 두르지 않는다. 코드 블록, 인라인 코드, 명령어, 파일 경로, 표 안에는 쓰지 않는다.',
  '굵은 글씨 **와 겹쳐 쓰지 않는다. 서브에이전트·도구에 보내는 글과 파일 내용에는 쓰지 않는다.',
  '답 끝 「열린 작업」 목록 위 가로줄은 --- 대신 아래 줄을 글자 그대로 한 줄로 쓰고, 위아래를 빈 줄로 띄운다. 터미널과 데스크톱 앱에서 주황 줄로 보인다. 다른 곳에는 쓰지 않는다.',
  String.raw`$\color{orange}{\text{━━━━━━━━━━━━━━━━━━━━}}$`,
].join('\n')

// The version this module was loaded as; .claude-plugin/plugin.json states the same one (tests/test-mods.sh).
export const VERSION = '0.14.0'

const parts = (v: string) => (/^\d+(\.\d+)*$/.test(v) ? v.split('.').map(Number) : null)

// Whether version a is later than b; anything that is not dotted numbers is never later.
export function newer(a: string, b: string): boolean {
  const x = parts(a)
  const y = parts(b)
  if (x === null || y === null) return false
  for (let i = 0; i < Math.max(x.length, y.length); i++) {
    const d = (x[i] ?? 0) - (y[i] ?? 0)
    if (d !== 0) return d > 0
  }
  return false
}

// /clear starts a new conversation in the same process and never reloads a plugin, so a window opened before an
// update keeps the rules it loaded. The window cannot reload itself; it asks the person to.
// /reload-plugins alone is not enough: the rules section is composed once per conversation, so the running
// conversation keeps the old text until the next /clear.
export const staleNotice = (loaded: string, installed: string) =>
  [
    '# sos-marks 갱신 알림',
    `이 창은 sos-marks ${loaded} 규칙으로 떠 있고, 설치된 버전은 ${installed} 이다. 새 표시 규칙은 /reload-plugins 를 친 다음 /clear 를 해야 이 창에 적용된다.`,
    '이 대화에서 아직 알리지 않았으면 답 첫머리에 한 줄로 사용자에게 /reload-plugins 를 치고 이어서 /clear 를 해 달라고 알린다. 한 번 알렸으면 다시 알리지 않는다.',
  ].join('\n')
