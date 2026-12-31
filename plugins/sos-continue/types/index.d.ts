// What the sos-continue mod puts out for others to draw (sos-board reads it): the last thing that came of a request
// to clear this conversation. why: null unless the clear did not come. isApp: false where it never clears by itself.
export type Last = { at: number; event: string; why: string | null; isApp: boolean }

declare module 'claude-code' {
  interface PluginState {
    'sos-continue': { last: Last | null }
  }
}
