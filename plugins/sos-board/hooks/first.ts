// How the work board pane starts out.
import type { Groups, Screen } from '../types'

export const PANE = 'work-board'

// What waits for the person, and what an ended session left, is open at first; what can wait is folded.
export const FIRST_GROUPS: Groups = { now: true, work: true, mine: true, later: false, last: true, saved: true, done: false }
export const LIST: Screen = { at: 'list', task: '', opened: [] }
