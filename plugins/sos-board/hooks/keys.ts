// Keyword lines: indented lines under an open-task item that start with a keyword (`정할 것:`, `추천:`, `왜:`,
// `뒤:`, `같은 일:`, and the measure ones `가설:`, `기준선:`, `판정:`, `결과:`, `측정 문서:`) and become fields of that item. The numbered line keeps the form hooks read; anything else
// indented under it goes on from the name, as it did before keyword lines (SPEC AC-04 to AC-06).
import type { Ref, Task } from '../types'
import { runs } from './text'

// Words as the person reads them: marks, bold, inline code and link targets taken off.
export const plain = (text: string) =>
  runs(text).map(r => r.text).join('').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1').replace(/`/g, '').trim()

type Field = 'ask' | 'pick' | 'why' | 'after' | 'same' | 'hypo' | 'base' | 'rule' | 'result' | 'doc'
// The measure keywords (docs/features/2026-12-26_measure-design): no bare `측정`, the answer's own `측정:` line stays text.
const KEYWORDS: Record<string, Field> = {
  '정할 것': 'ask', '추천': 'pick', '왜': 'why', '뒤': 'after', '같은 일': 'same',
  '가설': 'hypo', '기준선': 'base', '판정': 'rule', '결과': 'result', '측정 문서': 'doc',
}
const NAMES = Object.keys(KEYWORDS).join('|')
const OPENS = new RegExp(`^(?:${NAMES}):`)
const PAIR = new RegExp(`^(${NAMES}):\\s*(.*)$`)
// ` / ` and ` · ` part two keywords only when a keyword follows; inside a value they are its own words.
const SPLIT = new RegExp(`\\s[/·]\\s(?=(?:${NAMES}):)`)
const NUMBER = /^(\d+)번$/
const SESSION_ID = /^[0-9a-f]{4,}$/i

// One numbered item: the name as the numbered line and its wrapped lines give it, and the keyword values in order.
export type Item = { head: string; keys: [Field, string][] }

const pairsOf = (line: string): [Field, string][] =>
  line.split(SPLIT).flatMap(part => {
    const m = part.match(PAIR)
    const field = m ? KEYWORDS[m[1] ?? ''] : undefined
    return field === undefined ? [] : [[field, m?.[2] ?? ''] as [Field, string]]
  })

// The list lines grouped into items; lines before the first numbered one belong to none.
export function groupItems(lines: string[], numbered: RegExp): Item[] {
  return lines.reduce<Item[]>((out, l) => {
    const text = l.match(numbered)?.[1]
    if (text !== undefined) return [...out, { head: text, keys: [] }]
    const last = out[out.length - 1]
    if (last === undefined) return out
    const line = l.trim()
    if (OPENS.test(line)) return [...out.slice(0, -1), { ...last, keys: [...last.keys, ...pairsOf(line)] }]
    const lastKey = last.keys[last.keys.length - 1]
    // A wrapped line goes on from the keyword before it; with no keyword yet, from the name.
    const next: Item = lastKey === undefined
      ? { ...last, head: `${last.head} ${line}` }
      : { ...last, keys: [...last.keys.slice(0, -1), [lastKey[0], `${lastKey[1]} ${line}`]] }
    return [...out.slice(0, -1), next]
  }, [])
}

// Refs are whole words: `N번`, or `세션 <id> N번` as three words. A comma ends a ref, so the value is read part by
// part; within a part `세션` takes up to two words after it, so `세션 zz 1번` names nothing rather than this list's
// 1번. Any other word is dropped.
function refsOf(text: string): Ref[] {
  const read = (words: string[]): Ref[] => {
    const [word, ...rest] = words
    if (word === undefined) return []
    if (word === '세션') {
      const [id = '', n = ''] = rest
      const num = n.match(NUMBER)?.[1]
      const ref: Ref[] = SESSION_ID.test(id) && num !== undefined ? [{ session: id, number: Number(num) }] : []
      return [...ref, ...read(rest.slice(2))]
    }
    const num = word.match(NUMBER)?.[1]
    return [...(num === undefined ? [] : [{ session: '', number: Number(num) }]), ...read(rest)]
  }
  return text.split(',').flatMap(part => read(part.split(/\s+/).filter(w => w !== '')))
}

// The fields an item's keyword values give: a keyword written twice is joined, an empty one leaves no field.
export function fieldsOf(keys: [Field, string][]): Partial<Task> {
  const joined = (field: Field) => plain(keys.filter(([f, v]) => f === field && v.trim() !== '').map(([, v]) => v).join(' '))
  const texts = (['ask', 'pick', 'why', 'hypo', 'base', 'rule', 'result', 'doc'] as const).flatMap(f => (joined(f) === '' ? [] : [[f, joined(f)]]))
  // Each keyword line is read for refs on its own: a ref left unfinished on one line takes nothing from the next.
  const refs = (['after', 'same'] as const).flatMap(f => {
    const found = keys.filter(([k]) => k === f).flatMap(([, v]) => refsOf(plain(v)))
    return found.length === 0 ? [] : [[f, found]]
  })
  return Object.fromEntries([...texts, ...refs])
}
