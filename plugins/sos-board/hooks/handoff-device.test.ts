import { expect, test } from 'claude-code/testing'
import { parseSaved } from './handoff'

// TC-004-4 (docs/features/2026-12-27_auto-continue): the save hook marks each section with the device that saved
// it; the board reads the mark into the section's label and keeps reading sections without one as before.
const handoff = (...sections: string[]) => `# HANDOFF\n\n<!-- open-tasks:start -->\n\n${sections.join('\n\n')}\n\n<!-- open-tasks:end -->\n`
const task = '열린 작업 (이 세션)\n  1. 지금 — 일 하기 (진행 중)'

test('TC-004-4 a device mark shows in the label; a section without one reads as before', () => {
  const saved = parseSaved(handoff(
    `<!-- open-tasks:session id=aaaa1111-2222 saved=2026-12-22T14:54:56+09:00 device=linux -->\n${task}`,
    `<!-- open-tasks:session id=bbbb2222-3333 saved=2026-12-21T09:00:00+09:00 device=mac -->\n${task}`,
    `<!-- open-tasks:session id=cccc3333-4444 saved=2026-12-20T09:00:00+09:00 device=boxa -->\n${task}`,
    `<!-- open-tasks:session id=dddd4444-5555 saved=2026-12-19T09:00:00+09:00 -->\n${task}`,
  ))
  expect(saved.map(s => s.label)).toEqual([
    '세션 aaaa1111 · 리눅스 · 12-22 14:54 저장',
    '세션 bbbb2222 · 맥 · 12-21 09:00 저장',
    '세션 cccc3333 · boxa · 12-20 09:00 저장',
    '세션 dddd4444 · 12-19 09:00 저장',
  ])
})
