// The sos options the pane shows and changes, read from settings.json as the sos hooks read them. Pure functions.
import type { Options } from '../types'

export const SOS = 'sos@shiporsink'
const DEFAULT_LIMIT = 40 // sos context-guard.sh: unset means 40, anything but 1..95 turns the guard off
const MAX_LIMIT = 95
const OFF = ['false', '0', 'no', 'off'] // what the sos hooks take for off
const ON = ['true', '1', 'yes', 'on'] // and for on, where the option starts off

export type Switch = 'restate_gate' | 'cycle_suggest' | 'decision_shape' | 'confusion_watch' | 'merge_docs_reminder' | 'danger_guard' | StartsOff
type StartsOff = 'run_to_done' | 'keep_on_clear' | 'auto_continue'
export type Choice = 'decision_mode' | 'grill_mode'
const STARTS_OFF: StartsOff[] = ['run_to_done', 'keep_on_clear', 'auto_continue']
const SWITCHES: Exclude<Switch, StartsOff>[] = ['restate_gate', 'cycle_suggest', 'decision_shape', 'confusion_watch', 'merge_docs_reminder', 'danger_guard']
const DECISION_MODES = ['one', 'batch']
const GRILL_MODES = ['batch', 'one', 'doc']

// The rows of the settings screen, in order.
export type Row =
  | { kind: 'switch'; field: Switch; title: string; about: string }
  | { kind: 'choice'; field: Choice; title: string; values: { value: string; label: string }[] }
export const SECTIONS: { title: string; rows: Row[] }[] = [
  {
    title: '진행 방식',
    rows: [
      { kind: 'switch', field: 'restate_gate', title: '되짚기 장치', about: '승인하기 전에는 읽기만 해' },
      { kind: 'switch', field: 'cycle_suggest', title: '개발 사이클 제안', about: '큰 기능이면 /sos:cycle 을 권해' },
      { kind: 'switch', field: 'run_to_done', title: '승인된 일은 끝까지', about: '승인하면 문서에 적힌 데까지 묻지 않고 해' },
      { kind: 'switch', field: 'auto_continue', title: '대화가 차면 스스로 비우기', about: '승인 문서가 없는 일도 비우고 이어 가' },
      { kind: 'switch', field: 'keep_on_clear', title: '/clear 때 세션 켜 두기', about: '앱에서 비워도 저절로 이어 가' },
      { kind: 'choice', field: 'decision_mode', title: '정할 것 묻기', values: [{ value: 'one', label: '하나씩' }, { value: 'batch', label: '한 번에' }] },
      { kind: 'choice', field: 'grill_mode', title: '캐묻기', values: [{ value: 'batch', label: '한 번에' }, { value: 'one', label: '하나씩' }, { value: 'doc', label: '문서로' }] },
    ],
  },
  {
    title: '답과 기록',
    rows: [
      { kind: 'switch', field: 'decision_shape', title: '정할 것 묶음 검사', about: '선택지나 추천이 빠지면 알려' },
      { kind: 'switch', field: 'confusion_watch', title: '어렵다는 말 감지', about: '어렵다고 하면 쉽게 다시 설명해' },
      { kind: 'switch', field: 'merge_docs_reminder', title: '머지 뒤 기록 알림', about: 'HANDOFF 와 CHANGELOG 를 챙겨' },
    ],
  },
  { title: '안전', rows: [{ kind: 'switch', field: 'danger_guard', title: '위험 명령 가드', about: '되돌리기 어려운 명령을 막아' }] },
]

// sos's own options in the text of settings.json; null when sos is off or the text cannot be read.
function stored(settings: string): Record<string, unknown> | null {
  try {
    const s = JSON.parse(settings)
    return s?.enabledPlugins?.[SOS] === true ? s?.pluginConfigs?.[SOS]?.options ?? {} : null
  } catch {
    return null // the pane then shows the usage with no limit and no settings
  }
}

// The usage at which sos asks for /clear; null when it never does.
export function limitFrom(settings: string): number | null {
  const options = stored(settings)
  if (options === null) return null
  const raw = String(options.context_guard_pct ?? DEFAULT_LIMIT)
  const limit = /^\d{1,3}$/.test(raw) ? Number(raw) : 0
  return limit >= 1 && limit <= MAX_LIMIT ? limit : null
}

const word = (value: unknown) => String(value ?? '').trim().toLowerCase()
const oneOf = (value: unknown, words: string[]) => (words.includes(word(value)) ? word(value) : words[0] ?? '')

export function optionsFrom(settings: string): Options | null {
  const options = stored(settings)
  if (options === null) return null
  const on = Object.fromEntries([
    ...SWITCHES.map(field => [field, !OFF.includes(word(options[field]))]),
    ...STARTS_OFF.map(field => [field, ON.includes(word(options[field]))]),
  ]) as Record<Switch, boolean>
  return { ...on, decision_mode: oneOf(options.decision_mode, DECISION_MODES), grill_mode: oneOf(options.grill_mode, GRILL_MODES) }
}
