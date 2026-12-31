// The line under the usage bar: whether sos clears this conversation by itself, and why it did not (docs/features/
// 2027-01-01_board-running, AC-01 to AC-03). Pure: view.tsx reads what sos-continue put out and hands it over.
import type { Clear, ClearLine, Options } from '../types'

// What another plugin holds is checked, not trusted to have this shape.
export function clearFrom(value: unknown): Clear | null {
  const v = value as Partial<Clear> | null | undefined
  if (typeof v !== 'object' || v === null || typeof v.at !== 'number' || typeof v.event !== 'string') return null
  return { at: v.at, event: v.event, why: typeof v.why === 'string' ? v.why : null, isApp: v.isApp === true }
}

export const clock = (at: number): string => {
  const d = new Date(at)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

// null: nothing clears by itself here, so nothing is drawn. isForAll: false when only approved work clears itself, so
// the advice to clear by hand stays.
export function clearLine(options: Options | null, clear: Clear | null, percent: number, limit: number | null): ClearLine | null {
  if (options === null || clear === null || limit === null || !clear.isApp) return null
  if (!options.auto_continue && !options.run_to_done) return null
  const isForAll = options.auto_continue
  const isOver = percent >= limit
  if (clear.why !== null) {
    const next = isOver && isForAll ? ' · 이 일이 끝나면 다시 비울 차례' : ''
    return { kind: 'failed', text: `비우지 못함: ${clear.why}`, sub: `${clock(clear.at)}${next}`, isForAll }
  }
  if (clear.event === 'accept') return { kind: 'coming', text: '답이 끝나면 비울게', sub: '저장한 열린 작업으로 이어 가', isForAll }
  const whose = isForAll ? '' : '승인된 일이면 '
  return { kind: 'calm', text: isOver ? `${whose}이 일이 끝나면 비울 차례` : `${whose}${limit}%에서 스스로 비워`, sub: '', isForAll }
}
