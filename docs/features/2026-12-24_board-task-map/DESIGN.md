---
type: design
project: ShipOrSink
date: 2026-12-24
status: approved
approved_by: 사용자 (2026-12-24 대화 승인, 초안 Fable 5.2)
---

# 작업 현황 패널 확장 — 작업 지도·열린 작업 열쇠말 (TDD 설계)

`SPEC.md` 의 AC-01~AC-34 를 어떻게 만들지 적는다. 테스트 케이스 표는 `TC.md`, 완료 판정은 `done.sh` 다.

## 아키텍처

읽기(순수 함수) → 값(atom) → 그리기(화면 파일) 세 층이다. 지금 구조에 파일만 더한다. 그림은 따로 그리지 않았다. 아래 표가 흐름 전체다.

| 층 | 파일 | 하는 일 | 엔진 호출 |
|---|---|---|---|
| 읽기 | `keys.ts` (새) | 열쇠말 줄 → 필드 | 없음 |
| 읽기 | `board.ts` | 답 → 맥락·열린 일. 열쇠말 줄을 `keys.ts` 에 넘긴다 | 없음 |
| 읽기 | `handoff.ts` | `HANDOFF.md` → 세션 절(id, 열린 일, 끝난 일) | 없음 |
| 계산 | `graph.ts` (새) | 묶음·마디·연결·나무 글 | 없음 |
| 계산 | `mapsvg.ts` (새) | 묶음·연결 → SVG 문자열 | 없음 |
| 값 | `panel.tsx` | 이벤트마다 값을 고친다(지금과 같다) | 있음 |
| 그리기 | `view.tsx` | 값을 읽어 `Kit` 을 만들고 화면을 고른다 | 읽기만 |
| 그리기 | `kit.tsx` (새) | 공통 조각: 색, 표시, 줄, 접는 제목 | 없음 |
| 그리기 | `explain.tsx` (새) | 설명: 툴팁 상자, ⓘ 버튼, 네 문장 | 없음 |
| 그리기 | `list.tsx` (새) | 첫 화면 | 없음 |
| 그리기 | `detail.tsx` (새) | 상세 화면, 진행·완료 버튼 | `prompt.submit` |
| 그리기 | `map.tsx` (새) | 작업 지도 화면 | 없음 |
| 그리기 | `settings.tsx` (새) | 설정 화면과 결정 모아 보기(옮기기만) | 지금과 같다 |

파일은 모두 `plugins/sos-board/hooks/` 에 나란히 둔다. `Client` 조각의 경로(`./pulse.tsx`, `./slider.tsx`)는 쓰는 파일 기준의 글자 그대로여야 해서 하위 폴더를 만들지 않는다.

값(atom)은 `view.tsx` 한 곳에서 읽고, 화면 함수에는 읽은 값을 넘긴다. 엔진의 검사가 「값은 선언한 파일에서만 읽는다」를 보기 때문이다. 화면 파일은 값을 고칠 때만 자기 파일에 같은 값을 선언한다(`panel.tsx`·`keep.ts` 가 지금 그렇게 한다).

## 인터페이스 정의

### 타입 (`types/index.d.ts`)

```ts
// Where a 뒤 or 같은 일 mark points: an item of the same list (session ''), or of another session's saved list.
export type Ref = { session: string; number: number } // session: the id's first letters as written; number: 1-based
export type Task = {
  when: string; text: string; state: string; note: string
  ask?: string; pick?: string; why?: string; after?: Ref[]; same?: Ref[] // keyword lines; absent when not written
}
export type Done = { count: number; names: string[] } // the 끝난 일 block of a session section
export type Saved = { label: string; tasks: Task[]; id?: string; done?: Done } // id: absent for the older single-list block
export type Screen = { at: 'list' | 'task' | 'map' | 'decisions' | 'settings'; task: string; opened: string[] }
```

새 필드는 모두 선택 필드다. 없을 때는 `undefined` 를 넣지 않고 키 자체를 두지 않는다. 그래서 옛 형식에서 읽힌 값은 지금과 `toEqual` 로 같고(AC-06), 저장된 상태의 모양 이름 `board-2`·`saved-1`·`screen-2`·`groups-2` 를 바꾸지 않아도 된다. `Group` 의 `saved` 는 그대로 둔다(작업 지도 화면의 목록이 쓴다).

### `keys.ts`

```ts
export const KEYWORDS = ['정할 것', '추천', '왜', '뒤', '같은 일'] as const
export type Keys = Pick<Task, 'ask' | 'pick' | 'why' | 'after' | 'same'>
// Whether an indented line under a numbered item starts with a keyword.
export function isKeyLine(line: string): boolean
// The fields of the keyword lines of one item, in the order written. A line that starts with no keyword goes on from the value before it.
export function keysOf(lines: string[]): Keys
// "2번", "세션 57bc559d 1번", several by commas or spaces; anything else is left out.
export function refsIn(value: string): Ref[]
```

- 열쇠말 자리: `(^\s*|\s[/·]\s)(정할 것|추천|왜|뒤|같은 일):\s*`. 한 줄을 이 자리들로 자르고, 자리와 다음 자리 사이가 값이다.
- 값은 `board.ts` 의 `plain()` 으로 표시를 벗기고 앞뒤 빈칸을 뗀다. 빈 값은 필드를 만들지 않는다.
- `refsIn`: `(?:세션\s+([0-9a-f]{4,})\s+)?(\d+)번` 을 모두 찾는다.

### `board.ts`

`parseTasks` 의 줄 모으기를 바꾼다. 번호 줄마다 `{ head: string; keys: string[] }` 를 만든다.

1. 번호 줄이면 새 항목을 연다.
2. 번호 없는 줄이 `isKeyLine` 이면 그 항목의 `keys` 에 넣는다.
3. 번호 없는 줄이 열쇠말 줄이 아니고 `keys` 가 비어 있으면 지금처럼 `head` 에 빈칸 하나로 붙인다.
4. 번호 없는 줄이 열쇠말 줄이 아니고 `keys` 가 있으면 `keys` 에 넣는다(`keysOf` 가 앞 값에 이어 붙인다).

결과는 `{ ...parseTask(head), ...keysOf(keys) }` 다. `parseTask` 는 고치지 않는다.

### `handoff.ts`

```ts
const DONE = /^끝난 일 \(이 세션\)\s*(\d+)?\s*$/
const DONE_ITEM = /^\s+-\s+(.+)$/
// The 끝난 일 block of a section's lines, and the lines without it.
export function splitDone(lines: string[]): { rest: string[]; done?: Done }
// Sessions that are not this one: a section saved under this session's id is this conversation's own.
export function pastOf(saved: Saved[], sessionId: string): Saved[]
```

- `parseSaved` 는 절마다 `splitDone` 으로 끝난 일 블록을 떼어 낸 뒤 나머지 줄을 `parseTasks` 에 넘긴다. 제목 줄의 앞뒤 빈칸은 뗀 뒤 맞춘다. 제목 뒤 글자가 수가 아니면 제목으로 보지 않는다.
- `count = max(N ?? 0, names.length)`. 이름은 `plain()` 으로 벗긴다.
- 절을 남기는 조건: `tasks.length > 0 || done !== undefined`.
- `id` 는 세션 표식 줄의 `id=` 값 전체다. 표식이 없는 절에는 키가 없다.
- `label` 을 만드는 `labelOf` 는 고치지 않는다.

### `graph.ts`

```ts
export type MapNode = { id: string; no: number | null; text: string; mark: string; tone: 'blue' | 'orange' | 'green' | 'gray'; isDone: boolean }
export type MapGroup = { key: string; title: string; nodes: MapNode[] }       // key: 'now', a session id, or `old:<n>`
export type Edge = { from: string; to: string; kind: 'after' | 'same' | 'doc'; isGuess: boolean; hint: string }
export type TaskMap = { groups: MapGroup[]; edges: Edge[]; cut: number }       // cut: past sessions left out

export const PAST_SHOWN = 6
export const DONE_SHOWN = 3
export function progressOf(saved: Saved): string                               // "… · 5개 중 3개 완료" | "… · 열린 일 1개 · 끝난 일 기록 없음"
export function mapOf(tasks: Task[], past: Saved[], isMine: (t: Task) => boolean): TaskMap
export function treeText(map: TaskMap): string[]                               // AC-29, one string per line
```

마디 id 는 `<묶음 key>:<목록 순서>` 다(끝난 일은 `<key>:done:<n>`).

**연결 만들기** (`mapOf` 안, 이 순서로):

1. 적힌 `뒤`: 일마다 `after` 의 가리키는 곳을 찾는다. `session === ''` 이면 같은 묶음의 `number` 번, 아니면 `key` 가 그 글자로 시작하는 첫 묶음의 `number` 번이다. 찾으면 `{ from: 가리킨 일, to: 이 일, kind: 'after', isGuess: false }`.
2. 적힌 `같은 일`: `{ from: 이 일, to: 가리킨 일, kind: 'same', isGuess: false }`.
3. 조건 글자 짐작: `after` 가 없는 일 가운데 `when` 이 조건인 일(AC-27)에 대해 같은 묶음에서 찾는다. `hint` 는 `when` 그대로다. 숫자·영문 낱말 뽑기는 `board.ts` 의 `telling()` 과 같은 식(`/\d+|[a-z]+/g`, 소문자)이다. `telling` 을 `board.ts` 에서 내보내 쓴다.
4. 같은 문서 짐작: `docsIn(note + ' ' + why)`(`log.ts`) 로 일마다 경로를 뽑는다. 경로마다 그 경로를 가진 일을 지도 순서로 늘어놓고 이웃끼리 `{ kind: 'doc', isGuess: true, hint: 경로 }` 로 잇는다.
5. 모든 단계에서, 자기 자신을 가리키거나 두 일 사이에 이미 연결이 있으면(방향 무관) 더하지 않는다.

**나무 글 만들기** (`treeText`): 묶음마다 제목 줄, 뿌리(같은 묶음 안의 `after` 부모가 없는 일)를 목록 순서로, 끝난 일, 빈 줄. 일 하나는 「자기 줄 → 자기 아래 덧붙임 줄(`같은 문서`, `같은 일`, 나머지 `뒤`) → 자식」 순서로 쓴다. 자식은 같은 묶음 안에서 이 일을 첫 `after` 부모로 가진 일이다. 부모를 거슬러 올라가다 자기를 다시 만나면 뿌리로 둔다. 가지 글자는 `├─`·`└─`, `│` 뒤에 빈칸 두 개, 세 칸 빈칸이고, 짐작 자식은 `└┄`·`├┄` 다.

### `mapsvg.ts`

2026-12-26 사용자 결정(D-25)으로 목록 + 화살표 모양에서 층으로 나눈 그래프로 바꿨다. 시제품 배치가 `preview/to-be-map.svg` 다.

```ts
export const LABEL_CHARS = 12
export type Place = { id: string; x: number; y: number }
export function layout(map: TaskMap): { places: Place[]; lone: Place[]; height: number }   // pure, AC-28 rules
export function mapSvg(map: TaskMap): string
```

**배치** (`layout`, 이 순서로):

1. 마디는 끝난 일(`isDone`)을 뺀 모든 일이다. 연결이 하나도 없는 마디는 `lone` 으로 따로 둔다.
2. 층: `kind === 'after'` 연결만 본다. 앞선 일이 없으면 0, 아니면 앞선 일 층의 최댓값 + 1 (재귀, 지나온 일을 다시 만나면 0). `same`·`doc` 연결만 가진 마디는 층이 정해진 상대의 최솟값, 없으면 0.
3. 층 안 순서: 위층에 놓인 상대의 열 자리(0·1) 평균, 같으면 지도 순서. 두 장씩 줄로 끊는다.
4. 좌표: 요약 줄 18씩, 그 아래 12 띄우고 줄마다 높이 44 + 사이 30. 두 장 줄은 x=16·188, 한 장 줄은 x=102. `lone` 은 `연결 없는 일` 제목(14) 아래 두 장씩, 줄 사이 10.

| 값 | 크기 |
|---|---|
| 너비 | 360 (`viewBox="0 0 360 H"`, `width="360"`. 패널이 좁으면 앱이 줄인다) |
| 요약 줄 | 대화마다 한 줄, 높이 18, 글자 11px 굵게, x=8 |
| 카드 | 156 × 44, `rx="8"`, 테두리 1.5 상태 색, 바탕 상태 색 `fill-opacity="0.12"` |
| 동그라미 | 카드 x+16, 가운데 높이. 반지름 8, 안에 흰 글자 표시(`?` `!` `▸`). `○` 는 반지름 7 속 빈 회색 테두리 |
| 꼬리표 | x+30, 10px, `<이 대화 \| 세션 앞 8자 \| 지난 대화> · <번호>` |
| 이름 | x+30, 12px, 12자 뒤 `…` |
| 연결선 | 줄이 다르면 아래 가운데 → 위 가운데 3차 곡선(`C`), 같은 줄이면 옆면끼리 직선. 연결 하나가 `<path>` 하나 |
| 선 | 굵기 1.5, 회색 `#8b949e`. 짐작은 `stroke-dasharray="4 3"`. `뒤` 는 `marker-end` 화살촉(`<marker>` 안은 `<polygon>`), `같은 일` 과 같은 문서는 화살촉 없는 선. 선을 카드보다 먼저 쓴다 |
| 글자 색 | `#6e7781` (밝은 화면과 어두운 화면 모두에서 읽히는 중간 회색) |

글자는 `&`→`&amp;`, `<`→`&lt;`, `>`→`&gt;`, `"`→`&quot;` 로 바꿔 넣는다. 길이가 131072 를 넘으면 빈 문자열을 돌려주고, `map.tsx` 는 빈 문자열이면 나무 글로 그린다(ERR-02).

### 화면 조각

`view.tsx` 가 만드는 `Kit`:

```ts
export type Kit = {
  $: EngineInterface; e: /* the ui.render event */ any; els: /* $.ui.resolve(e) */ any
  board: Board; gauge: Gauge | null; log: Log; groups: Groups; screen: Screen; options: Options | null
  isRunning: boolean; isAsked: boolean; isTerminal: boolean; isDesktop: boolean
  past: Saved[]        // pastOf(saved, session id): the map's groups and the link's count
  shown: Saved[]       // notShown(past, board.tasks): the list under the map
  show: (at: Screen['at'], task?: string) => Promise<void>; flip: (id: string) => Promise<void>; fold: (g: Group) => Promise<void>
}
```

| 파일 | 내보내는 것 | 버튼 key |
|---|---|---|
| `kit.tsx` | `BLUE`·`ORANGE`·`GREEN`·`RED`·`GRAY`, `markOf`, `small`, `row`, `arrow`, `header`, `group`, `part`, `markOn`, `dot`, `back`, `keyedRow` | `group:<이름>`, `part:<이름>`, `back`, `task:<i>:<이름>`, `saved:<i>:<이름>` (모두 지금과 같다) |
| `explain.tsx` | `ABOUT`(네 문장), `explained(kit, name, title)` | `info:ask`·`info:mine`·`info:now`·`info:map`, 숨은 상자 `Box key="tip:<이름>"` |
| `list.tsx` | `list(kit)` | `open:decisions`, `open:settings`, `open:map`, `mine:more`, `now`, `answer:<i>` |
| `detail.tsx` | `detail(kit, name)`, `goText(task)`, `doneText(task)` | `act:go`, `act:done`, `decision:<at>:<i>` |
| `map.tsx` | `taskMap(kit)` | `group:saved`, `saved:<i>:<이름>` |
| `settings.tsx` | `settings(kit, held)`, `everyDecision(kit)` | 지금과 같다 |

**설명 (`explain.tsx`)**

- 데스크톱: 제목을 `<Box key="tip:<이름>" flexDirection="column">` 로 감싸고, 그 안에 제목과 `<Box position="absolute" top={1.5} left={0} right={0} display="none" hover={{ display: 'flex' }} borderStyle="round" backgroundColor="userMessageBackground" padding={1}><Text size="footnote">{문장}</Text></Box>` 를 둔다. 제목이 `Button` 이면 숨은 상자는 버튼 밖 형제다(카드 버튼은 hover `display` 를 가진 상자를 품지 못한다).
- 그 밖: 제목 줄을 `row` 로 두고 끝에 `<Button key="info:<이름>" plain dimColor label="<제목> 설명 보기|접기">ⓘ</Button>` 를 둔다. `screen.opened` 에 `info:<이름>` 이 있으면 제목 바로 아래에 `small(문장)` 을 그린다. `flip` 만 부르므로 묶음과 화면은 그대로다. `show()` 가 `opened` 를 비우므로 화면을 옮기면 접힌다.

**첫 화면 (`list.tsx`)** 은 AC-15 의 순서로 그린다. `saved` 묶음은 없다. 첫 답 전에만 `last` 묶음(직전 대화가 남긴 일, `kit.last`)을 「지금」 위에 그린다(D-28). 맨 아래 링크 묶음은 `결정 모아 보기`, `설정`(`options !== null` 일 때), `작업 지도 · 지난 대화 ${kit.past.length}개` 순서다.

**상세 화면 (`detail.tsx`)**

```ts
export const goText = (t: Task) => (t.state === '결정 대기' ? `「${t.text}」 정할 것을 지금 물어봐` : `「${t.text}」 지금 진행해`)
export const doneText = (t: Task) => `「${t.text}」 완료로 처리해`
```

- 버튼을 그리는 조건: 그 이름의 일이 `board.tasks` 나 `kit.shown` 에 있다.
- `isRunning` 이면 버튼 대신 `small('답하는 중이야. 끝나면 버튼을 누를 수 있어')`.
- 누르면: `runningAtom` 을 다시 읽어 켜져 있으면 그만둔다 → `runningAtom` 을 켠다 → `submitted($, text)` → 거절이면 `runningAtom` 을 끄고 `$.ui.toast('보내지 못했어: ' + 이유)`. 받아들여지면 엔진의 `turn.start`·`turn.complete` 가 값을 이어 고친다.
- `submitted()` 는 `view.tsx` 에서 `kit.tsx` 로 옮겨 답 버튼과 함께 쓴다. `consent` 글은 지금과 같은 모양이다.
- `관련 문서` 는 `docsIn(note + ' ' + why)` 로 뽑는다.

**작업 지도 화면 (`map.tsx`)** 은 위에서 아래로 이렇게 그린다.

1. `‹ 목록`
2. 제목 `작업 지도`. 설명을 붙인다
3. 범례 줄
4. 지도. 데스크톱이고 `Svg` 요소가 있고 SVG 가 비지 않았으면 `<Svg source alt width={360} />` 로 그린다. 아니면 `<Box mono>` 안에 줄마다 `Text` 로 나무 글을 그린다
5. `그 앞의 지난 대화 N개는 줄였어`. `cut > 0` 일 때만 나온다
6. 「저장된 열린 작업」 묶음. 지금 `list()` 의 `saved` 묶음을 그대로 옮긴다. 저장된 일이 없으면 `지난 대화가 저장한 일이 없어`

### `register.tsx`

접힌 한 줄의 개수를 `tasks.items.length` 에서 `parseTasks(e.props.text)?.length` 로 바꾼다. 이미 `parseTasks` 가 `null` 이면 이 가지에 오지 않는다.

### 출력 스타일에 더할 글 (`beginner-friendly.md` 「맥락 줄과 열린 작업」)

「한 줄에 일 하나」 항목 아래에 넣는다. 첫 예시 블록은 건드리지 않는다(`tests/test-output-style.sh` O7 이 첫 블록의 모든 줄을 한 줄 형식으로 검사한다).

````markdown
- **사정은 번호 줄 아래 들여쓴 열쇠말 줄에 쓴다.** 열쇠말은 `정할 것`·`추천`·`왜`·`뒤`·`같은 일` 다섯이고 `열쇠말: 내용` 모양이다. 한 줄에 여럿이면 ` / ` 나 ` · ` 로 나눈다. `(결정 대기)` 줄에는 `정할 것` 과 `추천` 을 꼭 쓴다. 나머지는 있을 때만 쓴다
  - `정할 것` 은 사용자가 정할 한 가지, `추천` 은 추천 답과 ` — ` 뒤의 사유, `왜` 는 이 일이 생긴 까닭이다
  - `뒤` 는 먼저 끝나야 하는 일의 번호다(`2번`). `같은 일` 은 다른 세션 목록에 있는 같은 일이다(`세션 57bc559d 1번` — 세션 id 앞 8자와 그 목록의 번호)
  - 번호 줄의 모양은 그대로다. 열쇠말은 번호 줄에 쓰지 않는다
  ```
  열린 작업 (이 세션)
    3. 지금 — 메인 모델을 Opus 5.6으로 올릴지 정하기 (결정 대기)
       정할 것: 5.6으로 올릴지 / 추천: 올린다 — 같은 값에 성능이 높아
       왜: 다른 세션이 새 모델 출시를 알렸어
       뒤: 2번 · 같은 일: 세션 57bc559d 1번
  ```
````

### 형식 계약 문서 (`plugins/sos-board/HANDOFF-FORMAT.md`)

문서는 다섯 절로 쓴다.

- 「누가 쓰고 누가 읽나」: 쓰는 쪽은 세션이 끝날 때 도는 저장 훅이고 이 저장소 밖에 있다. sos-board 는 읽기만 한다
- 「블록의 모양」: 시작·끝 표식, 세션 표식 줄 `<!-- open-tasks:session id=<세션 id> saved=<ISO 시각> -->`, 열린 작업 목록, 끝난 일 블록
- 「읽는 규칙」: AC-10 과 AC-11
- 「예시」: 세션 둘. 하나는 열쇠말 줄과 끝난 일 3, 하나는 옛 형식이다
- 「예시에서 읽히는 값」: 세션 2, 열린 일 2와 1, 완료 수 3과 기록 없음

### `tests/test-board-task-map.sh`

```
bash tests/test-board-task-map.sh          # every section, as the other tests/test-*.sh
bash tests/test-board-task-map.sh AC-04    # one AC: exit 0 only when that AC's checks pass
```

- `tests/_lib.sh` 를 쓰고, `tests/test-mods.sh` 처럼 `unset CLAUDE_CONFIG_DIR` 한다.
- **mod AC**: `claude plugin test plugins/sos-board` 를 한 번 돌려 출력에서 `(pass) TC-0NN-` 줄 수가 아래 표의 수 이상이고 `(fail) TC-0NN-` 줄이 0 이면 통과다. 수를 표로 두는 것은 테스트를 지워서 통과시키는 것을 막기 위해서다.

  | AC | 줄 수 | AC | 줄 수 | AC | 줄 수 | AC | 줄 수 |
  |---|---|---|---|---|---|---|---|
  | AC-01 | 4 | AC-10 | 2 | AC-18 | 4 | AC-25 | 6 |
  | AC-02 | 5 | AC-11 | 8 | AC-19 | 6 | AC-26 | 6 |
  | AC-04 | 2 | AC-12 | 1 | AC-20 | 3 | AC-27 | 8 |
  | AC-05 | 8 | AC-13 | 4 | AC-21 | 6 | AC-28 | 7 |
  | AC-06 | 5 | AC-14 | 10 | AC-22 | 3 | AC-29 | 6 |
  | AC-07 | 3 | AC-15 | 3 | AC-23 | 2 | AC-30 | 4 |
  | AC-08 | 1 | AC-16 | 5 | AC-24 | 3 | | |
  | | | AC-17 | 5 | | | | |

- **셸 AC**: `ac_03`(줄 수), `ac_08`(출력 스타일의 글자, 예시 블록과 테스트 상수가 같은지, `test-output-style.sh` 통과, mod 쪽 1줄), `ac_09`(두 훅을 임시 대화 기록으로 돌린다. `tests/test-decision-shape.sh` 와 `tests/test-restate-gate.sh` 의 `mk_transcript`·`prompt`·`state` 와 같은 방식), `ac_12`(문서의 글자, 예시와 테스트 상수가 같은지, mod 쪽 1줄), `ac_31`(버전 비교는 `sort -V`), `ac_32`(네 스크립트 실행).
- 인자가 AC 번호면 그 구역만 돌리고 `summary` 의 종료 코드를 돌려준다. 모르는 번호는 종료 코드 2 다.

## 테스트 계획

전체 표는 `TC.md` 다. 요약:

| 층 | 파일 | TC 수 | AC |
|---|---|---|---|
| Unit | `hooks/keys.test.ts` | 14 | AC-04, AC-05, AC-06(일부), AC-08(일부) |
| Unit | `hooks/handoff.test.tsx` (더하기) | 12 | AC-06(일부), AC-10, AC-11, AC-12(일부) |
| Unit | `hooks/graph.test.ts` | 32 | AC-25~AC-30 의 순수 함수 |
| Unit | `hooks/pulse.test.tsx` | 2 | AC-01 |
| Integration | `hooks/first.test.tsx` | 34 | AC-01, AC-02, AC-13~AC-17 |
| Integration | `hooks/explain.test.tsx` | 10 | AC-18, AC-19 |
| Integration | `hooks/detail.test.tsx` | 17 | AC-20~AC-24 |
| Integration | `hooks/map.test.tsx` | 5 | AC-28~AC-30 의 화면 |
| Integration | `hooks/reply.test.tsx` | 4 | AC-06(일부), AC-07 |
| 셸 | `tests/test-board-task-map.sh`, `tests/test-output-style.sh` (O8) | 13 | AC-03, AC-08, AC-09, AC-12, AC-31, AC-32 |
| 수동 | 데스크톱 앱, 터미널 | 2 | AC-33, AC-34 |

Integration 은 `world.tsx` 의 가짜 엔진으로 패널을 띄워 누르고 읽는다(지금 테스트와 같은 방식). 브라우저로 도는 E2E 는 없다. mod 는 Claude 앱 안에서만 그려지므로 실제 화면 확인은 AC-33·AC-34 의 수동 확인이 맡는다.

Invariant: INV-01 은 TC-005-6·TC-011-8·TC-026-4, INV-02 는 TC-006-*, INV-03 은 TC-021-4·TC-022-*, INV-04 는 TC-026-6·TC-027-7, INV-05 는 TC-011-4·TC-025-4, INV-06 은 `tests/test-board-task-map.sh` 의 `ac_32` 안에서 `grep -rn '\$\.fs\.\(write\|append\)' plugins/sos-board/hooks` 가 비었는지로 본다.

## 태스크 분해

각 태스크는 PR 하나다. 위에서 아래 순서로 머지한다. 모든 AC 는 태스크 하나에만 속한다.

### T0: view.tsx 를 화면별 파일로 나누기 (리팩터)

- **파일**: `view.tsx`, `kit.tsx`, `list.tsx`, `detail.tsx`, `settings.tsx`, `first.test.tsx`, `pulse.test.tsx`, `tests/test-board-task-map.sh`(뼈대와 `ac_03`)
- **AC 매핑**: AC-01, AC-02, AC-03
- **의존성**: 없음
- **복잡도**: medium
- **메모**: 동작을 바꾸지 않는다. 기존 81개 테스트가 하나도 고쳐지지 않고 통과해야 한다. AC-01·AC-02 의 새 테스트는 나누기 전에 먼저 써서 통과를 확인한다(특성 테스트).

### T1: 열린 작업 열쇠말 줄 — 읽기와 출력 스타일

- **파일**: `keys.ts`, `board.ts`, `types/index.d.ts`, `register.tsx`, `keys.test.ts`, `reply.test.tsx`, `beginner-friendly.md`, `tests/test-output-style.sh`, `tests/test-board-task-map.sh`(`ac_08`·`ac_09`)
- **AC 매핑**: AC-04, AC-05, AC-06, AC-07, AC-08, AC-09, AC-35
- **AC-35 파일**: `plugins/sos/hooks/restate_gate.py`(목록에서 `결정 대기` 줄 아래 들여쓴 열쇠말 줄도 표식 후보로 본다, 알림 문장), `tests/test-restate-gate.sh`(회귀), `tests/test-board-task-map.sh`(`ac_35`)
- **의존성**: 없음(T0 과 나란히 할 수 있다)
- **복잡도**: medium
- **메모**: sos 버전은 여기서 올리지 않는다. 출력 스타일과 읽기를 한 PR 에 넣어, 열쇠말 줄을 쓰기 시작하는 때와 읽는 때가 어긋나지 않게 한다.

### T2: HANDOFF 읽기 — 세션 id 와 끝난 일

- **파일**: `handoff.ts`, `types/index.d.ts`, `handoff.test.tsx`, `HANDOFF-FORMAT.md`, `tests/test-board-task-map.sh`(`ac_12`)
- **AC 매핑**: AC-10, AC-11, AC-12
- **의존성**: T1(세션 절의 열쇠말 줄을 같은 함수로 읽는다)
- **복잡도**: low

### T3: 첫 화면은 이 대화의 일만 — 제목·순서·작업 지도 화면 뼈대

- **파일**: `list.tsx`, `map.tsx`, `view.tsx`, `first.ts`, `types/index.d.ts`, `first.test.tsx`, 기존 테스트 6개 고쳐 쓰기(`board.test.tsx`, `handoff.test.tsx`)
- **AC 매핑**: AC-13, AC-14, AC-15, AC-16, AC-17
- **의존성**: T0, T2(`pastOf` 와 세션 id)
- **복잡도**: medium
- **메모**: 이 PR 에서 작업 지도 화면은 제목과 「저장된 열린 작업」 목록만 가진다. 그림은 T6 이 더한다. 기존 테스트 고쳐 쓰기는 사람이 `TC.md` 의 표를 승인한 뒤에 한다.

### T4: 네 제목의 설명 — 데스크톱 툴팁과 ⓘ

- **파일**: `explain.tsx`, `list.tsx`, `map.tsx`, `explain.test.tsx`
- **AC 매핑**: AC-18, AC-19
- **의존성**: T3
- **복잡도**: low

### T5: 상세 화면 — 칸과 진행·완료 버튼

- **파일**: `detail.tsx`, `kit.tsx`, `detail.test.tsx`
- **AC 매핑**: AC-20, AC-21, AC-22, AC-23, AC-24
- **의존성**: T0, T1, T3(지난 대화 일은 작업 지도 화면의 목록에서 연다)
- **복잡도**: medium

### T6: 작업 지도 그림 — 연결선·SVG·나무·완료 수

- **파일**: `graph.ts`, `mapsvg.ts`, `map.tsx`, `board.ts`(`telling` 내보내기), `graph.test.ts`, `map.test.tsx`
- **AC 매핑**: AC-25, AC-26, AC-27, AC-28, AC-29, AC-30
- **의존성**: T1, T2, T3
- **복잡도**: high

### T7: 버전·기록·릴리스 준비

- **파일**: 세 `plugin.json`, `marks.ts`, `CHANGELOG.md`, `HANDOFF.md`, `tests/test-board-task-map.sh`(`ac_31`·`ac_32`), `scripts/test_changed.py`
- **AC 매핑**: AC-31, AC-32, AC-33, AC-34
- **의존성**: T0~T6 모두
- **복잡도**: low
- **메모**: `CLAUDE.md` 「릴리스」의 릴리스 PR 이다. 머지 전에 저장소 전체 검사를 한 번 돌리고, 사용자가 `/reload-plugins` 뒤 AC-33·AC-34 를 확인한다. 머지와 태그는 사용자에게 다시 묻는다.

### AC ↔ 태스크 대조

| 태스크 | AC | 개수 |
|---|---|---|
| T0 | AC-01, AC-02, AC-03 | 3 |
| T1 | AC-04, AC-05, AC-06, AC-07, AC-08, AC-09, AC-35 | 7 |
| T2 | AC-10, AC-11, AC-12 | 3 |
| T3 | AC-13, AC-14, AC-15, AC-16, AC-17 | 5 |
| T4 | AC-18, AC-19 | 2 |
| T5 | AC-20, AC-21, AC-22, AC-23, AC-24 | 5 |
| T6 | AC-25, AC-26, AC-27, AC-28, AC-29, AC-30 | 6 |
| T7 | AC-31, AC-32, AC-33, AC-34 | 4 |
| 합계 | AC-01 ~ AC-35 | 35 |

## 파일 구조

```
plugins/sos-board/
├── HANDOFF-FORMAT.md            (새) 형식 계약
├── .claude-plugin/plugin.json   버전
├── types/index.d.ts             Ref·Done, Task·Saved·Screen 의 새 필드
└── hooks/
    ├── keys.ts        (새)  ├── keys.test.ts      (새)
    ├── graph.ts       (새)  ├── graph.test.ts     (새)
    ├── mapsvg.ts      (새)
    ├── kit.tsx        (새)
    ├── explain.tsx    (새)  ├── explain.test.tsx  (새)
    ├── list.tsx       (새)  ├── first.test.tsx    (새)
    ├── detail.tsx     (새)  ├── detail.test.tsx   (새)
    ├── map.tsx        (새)  ├── map.test.tsx      (새)
    ├── settings.tsx   (새)
    ├── reply.test.tsx (새)  ├── pulse.test.tsx    (새)
    ├── view.tsx       값 읽기와 화면 고르기만
    ├── board.ts  handoff.ts  register.tsx  first.ts   고침
    └── board.test.tsx  handoff.test.tsx                기존 테스트 6개 고쳐 쓰기
plugins/sos/output-styles/beginner-friendly.md          열쇠말 줄 규칙
plugins/sos/.claude-plugin/plugin.json                  버전 (T7)
plugins/sos-marks/.claude-plugin/plugin.json, hooks/marks.ts   버전 (T7)
tests/test-board-task-map.sh     (새) AC 별 판정
tests/test-output-style.sh       O8
CHANGELOG.md  HANDOFF.md         (T7)
```

줄 수 어림: `view.tsx` 약 120, `kit.tsx` 약 150, `list.tsx` 약 170, `detail.tsx` 약 160, `map.tsx` 약 90, `settings.tsx` 약 130, `explain.tsx` 약 50, `keys.ts` 약 60, `graph.ts` 약 220, `mapsvg.ts` 약 120. 모두 800줄 아래다.

## 구현 순서

태스크마다 같다.

1. `TC.md` 의 그 태스크 행대로 테스트를 쓴다. 테스트 이름은 TC 번호로 시작한다. 돌려서 실패를 확인하고 커밋한다(RED). 회귀 AC(AC-01, AC-02, AC-03, AC-06, AC-09, AC-32)의 테스트는 이때 통과하는 것이 정상이다.
2. 통과할 만큼만 구현한다(GREEN). 고치는 동안에는 `claude plugin test plugins/sos-board` 와 `bash tests/test-board-task-map.sh AC-NN` 으로 본다.
3. 정리한다(REFACTOR). 함수 50줄, 파일 800줄, 중첩 4단계를 넘지 않는지 본다.
4. `bash tests/test-mods.sh` 로 두 mod 전체와 `claude plugin validate` 를 확인하고 PR 을 낸다.

done.sh 의 기준선은 T0 의 RED 커밋 직후에 한 번 잰다. 그때 `tests/test-board-task-map.sh` 가 저장소에 있어야 한다(없으면 검사가 FAIL 이 아니라 ERROR 로 나온다).
