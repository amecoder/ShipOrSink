import { atom, update } from 'claude-code'
import type { EngineInterface } from 'claude-code'
import type { Last } from '../types'

const lastAtom = atom({ plugin: 'sos-continue', key: 'last' } as const, null as Last | null)

export async function putLast($: EngineInterface, said: Omit<Last, 'at'>): Promise<void> {
  const at = await $.clock.now()
  await update($, lastAtom, () => ({ at, ...said }))
}
