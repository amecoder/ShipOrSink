// Whether the "열린 작업" list under a reply is shown where no pane can be placed (/fold).
export type Expanded = boolean

// The work board pane (hooks/board.ts).
export type Context = { place: string; task: string; now: string; next: string }
export type Step = { content: string; status: 'pending' | 'in_progress' | 'completed' }
// An item a keyword line points at: `N번` of the same list (session ''), or `세션 <id> N번` of another session's list.
export type Ref = { session: string; number: number }
// The keyword lines under an item (`정할 것`·`추천`·`왜`·`뒤`·`같은 일`) add these; an item without them has none.
export type Task = {
  when: string; text: string; state: string; note: string
  ask?: string; pick?: string; why?: string; after?: Ref[]; same?: Ref[]
  // measure fields (docs/features/2026-12-26_measure-design): 가설, 기준선, 판정, 결과, 측정 문서
  hypo?: string; base?: string; rule?: string; result?: string; doc?: string
}
export type Board = {
  context: Context | null
  earlier: string[] // names of the tasks before this one, newest first
  steps: Step[]
  finished: string[] // steps that plans before this one completed
  tasks: Task[]
  dropped: string[] // tasks that left the list: done or closed, the reply does not say which
  asks: Ask[] // what the last reply left for the person to decide
  answered?: boolean // whether a reply ended in this conversation; missing in a board kept before the field (hasAnswered)
}
// The open tasks saved in the project's HANDOFF.md, one list per ended session (hooks/handoff.ts).
// What a session's 「끝난 일 (이 세션) N」 block says: how many it finished, and the names it lists.
export type Done = { count: number; names: string[] }
// label: '' and no id for the older single-list block; done only where the section has the block.
export type Saved = { label: string; id?: string; tasks: Task[]; done?: Done }
export type Gauge = { percent: number; limit: number | null; tries: number } // tries: limits the slider asked for
// The sos options of the settings screen (hooks/options.ts).
export type Options = {
  restate_gate: boolean; cycle_suggest: boolean; decision_shape: boolean; confusion_watch: boolean
  merge_docs_reminder: boolean; danger_guard: boolean; decision_mode: string; grill_mode: string
  run_to_done: boolean; keep_on_clear: boolean; auto_continue: boolean
}

// What runs in this session (hooks/running.ts). Times are milliseconds since the epoch.
export type RunningAgent = { id: string; title: string; type: string; status: string; startedAt: number; tokens: number; changedAt: number }
export type Listing = { id: string; title: string; kind: string }
// past: agents that ended badly and were shown; listedAt: when jobs and crons were handed over; now: the last read.
// isUnread: the last read failed, so the agents held are not drawn until one succeeds.
export type Work = { agents: RunningAgent[]; isUnread: boolean; past: string[]; jobs: Listing[]; crons: Listing[]; listedAt: number | null; now: number }
export type WorkRow = { id: string; title: string; mark: 'live' | 'bad' | 'job' | 'later'; about: string; warning: string }
// What sos-continue puts out (its types/index.d.ts), and the line drawn from it (hooks/clearline.ts).
export type Clear = { at: number; event: string; why: string | null; isApp: boolean }
export type ClearLine = { kind: 'calm' | 'coming' | 'failed'; text: string; sub: string; isForAll: boolean }

// What was decided and how each task went, per repository (hooks/log.ts). Times are milliseconds since the epoch.
export type Ask = { kind: 'pick' | 'plan' | 'question'; about: string; options: string[]; pick: string; why: string[] }
export type Decision = { at: number; about: string; choice: string; others: string[]; why: string[]; isOwnWords: boolean }
export type Entry = { name: string; startedAt: number; past: { at: number; now: string }[]; docs: string[]; decisions: Decision[] }
export type Log = { entries: Entry[]; origins: { text: string; from: string }[] } // entries: the latest first

// What the person opened in the pane. `groups` outlives the conversation; the rest starts over with it.
export type Group = 'now' | 'work' | 'mine' | 'later' | 'last' | 'saved' | 'done'
export type Groups = Record<Group, boolean>
// from: 'saved' when a task's screen was opened from the saved list (the map), so it reads as saved; no key otherwise.
export type Screen = { at: 'list' | 'task' | 'map' | 'decisions' | 'settings'; task: string; opened: string[]; from?: 'saved' } // task: '' but on its own screen

declare module 'claude-code' {
  interface PluginState {
    'sos-board': { expanded: Expanded; board: Shaped<Board>; gauge: Shaped<Gauge | null>; saved: Shaped<Saved[]>; log: Shaped<Log>; groups: Shaped<Groups>; screen: Shaped<Screen>; options: Shaped<Options | null>; running: boolean; work: Shaped<Work> }
    // sos-continue's own value, read and never written here; missing where that mod is not installed.
    'sos-continue': { last: Clear | null }
  }
}
