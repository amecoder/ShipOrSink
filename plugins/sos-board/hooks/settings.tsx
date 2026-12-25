// The settings screen and the screen of every decision.
import type { EngineInterface } from 'claude-code'
import type { Options } from '../types'
import type { Kit } from './kit'
import { BLUE, GRAY, RED, day, pieces } from './kit'
import { allDecisions } from './log'
import { SECTIONS } from './options'
import type { Row } from './options'
import { setSos } from './sos'

const DECISIONS_SHOWN = 100
const CONFIRM = 'confirm:danger_guard'

const switchSvg = (isOn: boolean) =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="34" height="20" viewBox="0 0 34 20"><rect width="34" height="20" rx="10" fill="${isOn ? BLUE : GRAY}"/><circle cx="${isOn ? 24 : 10}" cy="10" r="8" fill="#fff"/></svg>`

export function everyDecision($: EngineInterface, k: Kit) {
  const { Box, Text, small, back, decisionRow } = pieces($, k)
  const all = allDecisions(k.log)
  const shown = all.slice(0, DECISIONS_SHOWN)
  const days = [...new Set(shown.map(d => day(d.decision.at)))]
  return (
    <Box flexDirection="column" gap="lg" padding={1}>
      {back()}
      <Text size="heading" weight="semibold">{'결정 모아 보기'}</Text>
      {all.length === 0 ? small('아직 적힌 결정이 없어') : null}
      {days.map(name => (
        <Box flexDirection="column" gap="sm">
          <Text size="footnote" dimColor tabular>{name}</Text>
          {shown.map((d, i) => (day(d.decision.at) === name ? decisionRow(d.decision, `decision:${d.decision.at}:${i}`, d.task) : null))}
        </Box>
      ))}
      {all.length > shown.length ? small(`그 앞의 ${all.length - shown.length}개는 줄였어`) : null}
    </Box>
  )
}

export function settings($: EngineInterface, k: Kit, held: Options) {
  const { e, isTerminal } = k
  const { Box, Text, Button, small, back } = pieces($, k)
  const knob = (isOn: boolean) => {
    if (e.surface === 'terminal') return <Text color={isOn ? BLUE : GRAY}>{isOn ? '[켬]' : '[끔]'}</Text>
    const { Svg } = $.ui.resolve(e)
    return <Svg source={switchSvg(isOn)} alt={isOn ? '켬' : '끔'} width={34} height={20} />
  }
  const settingRow = (r: Row) => {
    if (r.kind === 'choice') {
      return (
        <Box flexDirection="column" gap="xs">
          <Text>{r.title}</Text>
          <Box flexDirection="row" gap="xs">
            {r.values.map(v => (
              <Button key={`set:${r.field}:${v.value}`} label={v.label} variant={held[r.field] === v.value ? 'primary' : 'secondary'}
                onPress={async () => { if (held[r.field] !== v.value) await setSos($, r.field, v.value) }} />
            ))}
          </Box>
        </Box>
      )
    }
    const isOn = held[r.field]
    const press = () => (r.field === 'danger_guard' && isOn ? k.flip(CONFIRM) : setSos($, r.field, !isOn))
    return (
      <Button key={`set:${r.field}`} plain label={`${r.title} ${isOn ? '켜짐' : '꺼짐'}`} onPress={press}>
        <Box flexDirection="row" gap={1} alignItems="center" width="100%">
          <Box flexDirection="column" flexGrow={1} flexShrink={1}>
            <Text>{r.title}</Text>
            <Text size="footnote" dimColor>{r.about}</Text>
          </Box>
          <Box flexShrink={0}>{knob(isOn)}</Box>
        </Box>
      </Button>
    )
  }
  const confirmCard = () => (
    <Box flexDirection="row" gap={1} width="100%">
      <Box flexShrink={0} width={isTerminal ? 1 : 0.4} backgroundColor={RED} />
      <Box flexDirection="column" gap="sm" flexGrow={1} flexShrink={1}>
        <Text>{'위험 명령 가드를 끌까?'}</Text>
        {small('홈 폴더 삭제 같은 명령을 막지 않게 돼. 이미 열린 다른 창에서는 계속 막아.')}
        <Box flexDirection="row" gap="xs">
          <Button key="danger:keep" variant="primary" label="그대로 켜 두기" onPress={() => k.flip(CONFIRM)} />
          <Button key="danger:off" label="끄기" onPress={async () => { await k.flip(CONFIRM); await setSos($, 'danger_guard', false) }} />
        </Box>
      </Box>
    </Box>
  )
  return (
    <Box flexDirection="column" gap="lg" padding={1}>
      {back()}
      <Box flexDirection="column" gap="xs">
        <Text size="heading" weight="semibold">{'설정'}</Text>
        {small('이 컴퓨터의 모든 창에 적용돼')}
      </Box>
      {SECTIONS.map(section => (
        <Box flexDirection="column" gap="md">
          {small(section.title)}
          {section.rows.map(r => settingRow(r))}
        </Box>
      ))}
      {k.screen.opened.includes(CONFIRM) && held.danger_guard ? confirmCard() : null}
    </Box>
  )
}
