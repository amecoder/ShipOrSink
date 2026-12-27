// One row of the probe's log: when it happened (local time), which event, and what the event said.
export type Entry = { at: string; event: string; [key: string]: unknown }
