// The sos settings the pane shows, read again each time: /config and other windows change the same file.
import { atom, update } from 'claude-code'
import type { EngineInterface } from 'claude-code'
import type { Gauge, Options } from '../types'
import type { Choice, Switch } from './options'
import { limitFrom, optionsFrom } from './options'

// The same values view.tsx reads (see the note in panel.tsx).
const gaugeAtom = atom({ plugin: 'sos-board', key: 'gauge' } as const, null as Gauge | null, { shape: 'gauge-3' })
const optionsAtom = atom({ plugin: 'sos-board', key: 'options' } as const, null as Options | null, { shape: 'options-1' })

async function settings($: EngineInterface): Promise<string> {
  try {
    const dir = (await $.env.get('CLAUDE_CONFIG_DIR')) ?? `${await $.env.get('HOME')}/.claude`
    return String(await $.fs.read(`${dir}/settings.json`))
  } catch (error) {
    $.ui.log(`sos-board: sos settings not read: ${String(error)}`, { to: 'debug' })
    return ''
  }
}

// The usage beside the limit that stands; `percent` undefined: the surface does not say.
export async function measure($: EngineInterface, percent: number | undefined): Promise<void> {
  const text = await settings($)
  await update($, optionsAtom, () => optionsFrom(text))
  await update($, gaugeAtom, (g): Gauge | null =>
    percent === undefined ? null : { percent, limit: limitFrom(text), tries: g?.tries ?? 0 })
}

export async function readSos($: EngineInterface): Promise<void> {
  const text = await settings($)
  await update($, optionsAtom, () => optionsFrom(text))
  await update($, gaugeAtom, g => (g === null ? null : { ...g, limit: limitFrom(text) }))
}

// Saves what the person pressed, as /config does, and draws what then stands.
export async function setSos($: EngineInterface, field: Switch | Choice | 'context_guard_pct', value: boolean | string | number): Promise<void> {
  try {
    const { deny } = await $.config.set({ key: `sos.${field}`, value })
    if (deny !== undefined) $.ui.toast(`설정을 바꾸지 못했어: ${deny}`)
  } catch (error) {
    $.ui.toast(`설정을 바꾸지 못했어: ${String(error)}`)
  }
  await readSos($)
}

export async function setLimit($: EngineInterface, value: number): Promise<void> {
  await setSos($, 'context_guard_pct', value)
  await update($, gaugeAtom, g => (g === null ? null : { ...g, tries: g.tries + 1 }))
}
