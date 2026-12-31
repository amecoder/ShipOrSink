# ShipOrSink (`sos`)

기획부터 PR까지 단계별 완료 조건으로 진행하는 Claude Code 플러그인이다.
PR은 코드 변경을 검토하고 병합하기 위한 요청이다.
`sos:cycle`이 작은 단계 스킬을 순서대로 호출한다.

완료는 모델이 표시한 체크박스가 아니라 명령 출력과 종료 코드로 판정한다.
구현 중에는 테스트를 잠그고, 테스트 변경에는 사람의 승인을 남긴다.

![sos 단계 흐름과 단계별 산출 파일](docs/assets/sos-flow.svg)

## 빠른 시작

### 설치

터미널에서 다음 명령을 실행한다.

```bash
claude plugin marketplace add amecoder/ShipOrSink
claude plugin install sos@shiporsink
```

### 설치 필요 사항

플러그인 설치로는 명령줄 도구가 깔리지 않는다. 설치한 뒤 `/sos:doctor` 를 치면 빠진 도구와 설치 명령을 알려 주고, 승인하면 깔아 준다.

| 도구 | 구분 | 쓰는 곳 |
|---|---|---|
| `git`, `bash`, `python3` | 필수 | 모든 단계와 훅 |
| `jq` | 필수 | 번들된 sos 표준의 훅 |
| `gh` | 선택 | `sos:ship` 의 PR, 스텔스 머지 |
| `codex` | 선택 | 스텔스 토론, 독립 리뷰. 없으면 Claude 하위 에이전트가 대신한다 |
| `agy` | 선택 | 스텔스 토론. 없으면 Claude 하위 에이전트가 대신한다 |
| `playwright` | 선택 | 시안 먼저의 스크린샷. 없으면 HTML 경로와 텍스트로만 보여 준다 |
| `ast-grep` | 선택 | `sos:ship`·스텔스 관문의 린트 규칙 검사. 프로젝트에 규칙(`lint-rules/`)이 있는데 없으면 그 검사가 실패한다 |

언어 설정을 검사하려면 Ruff, ESLint 등 해당 언어의 도구가 설치돼 있어야 한다.

### 첫 사용

작업할 프로젝트의 기능 브랜치에서 Claude Code를 연다.
기본 브랜치에서 시작하면 기능 브랜치를 만들도록 안내하고 멈춘다.
커밋하지 않은 변경이 있으면 먼저 정리 방법을 확인한다.

```text
/sos:cycle 회원가입 API를 만들어 줘
```

기본 모드는 `tdd`다.
표준 적용 상태를 점검하고, 미정 요구사항을 확인한 뒤 문서와 테스트를 만든다.
문서 승인 후 구현과 검증을 진행하며, 푸시와 PR 생성 전에 확인을 받는다.

표준만 적용하려면 다음 명령을 사용한다.

```text
/sos:setup
```

`setup`은 언어와 적용 수준을 설명하고 파일 목록을 미리 보여 준다.
사용자가 승인한 뒤 적용한다.

## 사용법

### 모드 선택

TDD는 실패하는 테스트를 먼저 작성하고 구현하는 개발 방식이다.
AC는 기능의 수용 조건이며, 관찰 가능한 결과로 작성한다.
TC는 AC를 검증하기 위한 테스트 케이스다.

| 모드 | 문서와 구현 방식 | 확인 방식 |
|---|---|---|
| `tdd` | 기획·명세·설계·TC 작성 후 RED → GREEN → REFACTOR | 문서 승인과 푸시·PR 생성 전 확인 |
| `quick` | 기획 문서를 생략하고 요청에서 `done.sh`의 AC를 도출하며, TDD는 강제하지 않는다 | 일반 진행 확인을 줄이고 PR 생성 전 확인 |
| `full` | `tdd`와 같은 산출물과 구현 절차 | 단계 안의 각 스텝까지 확인 |

요구가 명확한 작은 수정에는 `quick`을 제안한다.
새 기능이나 요구가 불명확한 작업에는 `tdd`를 제안한다.
각 단계를 확인하며 진행하려면 `full`을 선택한다.

```text
/sos:cycle quick 로그인 버튼 색 버그를 고쳐 줘
/sos:cycle full 회원가입 API를 단계별로 확인하며 만들어 줘
```

`quick`도 완료 조건 검사와 PR 전 검증을 수행한다.
테스트 변경 승인이나 해결할 수 없는 충돌이 생기면 사람의 판단을 기다린다.
모드별 저장 위치는 [구조 문서](docs/architecture.md)에 설명한다.

### 재개와 선택 플래그

중단한 작업은 상태 파일을 읽어 이어 간다.

```text
/sos:cycle --resume
```

- `--resume`: `STATE.md` 등 실행 기록에서 중단 지점을 확인한다.
- `--no-setup`: 표준 셋업 단계를 건너뛴다.
- `--sdd`: 구현을 태스크별 서브에이전트에 맡긴다.
- `--review`: 독립 모델의 추가 적대 리뷰를 요청한다.
- `--stealth`: SPEC·TC·DESIGN 승인 뒤 사람에게 묻지 않고 PR·머지까지 간다. 아래 「스텔스」 절.

적대 리뷰는 명세와 코드의 모순이나 누락을 찾아 검토하는 절차다.
기본 `ship`의 독립 서브에이전트 리뷰와 추가 독립 모델 리뷰는 구분한다.
플래그의 기준은 [`cycle` 스킬](plugins/sos/skills/cycle/SKILL.md)이다.

### 필요한 단계만 실행

스킬은 특정 단계의 절차와 완료 조건을 담은 지침이다.
전체 사이클 없이 필요한 스킬을 직접 호출할 수 있다.

- `sos:setup`: 번들된 sos 표준을 선택하고 적용한다. `CLAUDE.md`·`HANDOFF.md`·`docs/adr`·`docs/features` 가 없으면 먼저 만들고, 있으면 그대로 둔다.
- `sos:spec`: 기획과 명세를 작성하고 승인받는다.
- `sos:tc`: AC별 정상·경계·오류·회귀 테스트 케이스를 설계한다.
- `sos:build`: 실패 테스트를 커밋하고 잠근 뒤 구현한다.
- `sos:done`: 실행 가능한 완료 조건이 통과할 때까지 수정한다.
- `sos:regress`: 스펙 변경과 기존 테스트의 충돌을 처리하고 전체 회귀 테스트를 실행한다.
- `sos:ship`: 최종 검증과 리뷰를 수행하고 승인 후 PR을 만든다. 푸시 직전에 기본 브랜치와 같은 파일을 고쳤는지 보고(`stale-branch.sh`), 겹치면 다시 얹은 뒤 검증을 다시 통과해야 푸시한다.
- `sos:ci`: 요청이 있을 때 GitHub Actions를 설정한다.

`cycle`까지 포함해 단계 스킬은 9개다.
`ci`는 기본 사이클 밖에 있으며 배포 파이프라인은 다루지 않는다.
기획이나 스펙만 요청하면 `spec`에서 끝낸다.

단계 밖에서 돕는 스킬도 있다.

- `sos:help`: 지금 상황에 맞는 sos 스킬과 기본 에이전트를 1~3개 추천한다. 「다 보여 줘」라고 하면 전체 목록을 보여 준다.
- `sos:eval`: LLM 기능의 대표 입력 모음(골든셋, 20건 이상)을 돌려 실패 유형별 건수를 보고하고 이전 결과와 견준다.

### 캐묻기

`sos:grill` 은 무엇을 만들지 아직 안 정해진 요청을, 말없이 가정한 것이 남지 않을 때까지 캐묻는다.
`sos:spec` 이 처음에 부르고, "캐물어"라고 해도 불린다.
0.6.0 부터 `sos:spec` 은 개인 `grilling` 스킬이 있어도 `sos:grill` 을 쓴다.
질문마다 추천 답이 붙어서 "응"이라고만 답하면 추천대로 정해진다.

질문 받는 방식은 세 가지다. 설정 `grill_mode` 로 기본을 정하고, 대화에서 말하면 그 캐묻기 동안만 바뀐다.

- `batch` (기본): 라운드마다 지금 물을 수 있는 질문을 번호를 붙여 한 번에 낸다. "한 번에"라고 말하면 이 방식이다
- `one`: 한 턴에 질문 하나를 쉬운 설명과 선택지, 추천과 함께 낸다. "하나씩"이라고 말하면 이 방식이다
- `doc`: `docs/plans/<날짜>_<주제>-질문서.md` 에 질문을 쓰고, 사용자가 `답:` 줄을 채운다. 빈 답은 추천 답으로 받는다. "문서로"라고 말하면 이 방식이다

### 시안 먼저

화면, 사용자가 읽는 문구, CLI 출력, 보고서 모양처럼 사람이 눈으로 판단하는 결과물을 바꿀 때는 구현하기 전에 시안을 보여 주고 컨펌받는다. 모드(`tdd`·`full`·`quick`)와 상관없다.

- 지금 모습(as-is)과 바뀔 모습(to-be), 차이 목록을 기능 폴더 `docs/features/<날짜>_<기능>/preview/` 에 두고 커밋한다
- 컨펌하면 `PREVIEW.md` 맨 위에 `상태: 컨펌` 줄이 생기고, 그 뒤에야 done.sh 와 구현으로 간다. 범위나 색 같은 다른 질문에 「응」이라고 한 것은 시안 컨펌이 아니다
- `playwright` 가 있으면 스크린샷을 찍고, 없으면 HTML 파일 경로를 알려 준다
- 테스트로 판정하는 출력(API 응답, `--json`)과 오타만 고치는 변경은 대상이 아니다

### 스텔스

사람이 SPEC·TC·DESIGN 을 승인한 뒤에 `/sos:cycle --stealth` 로 시작하면, 그다음은 사람에게 묻지 않고 작업마다 구현, 완료 판정, PR, 독립 리뷰, 머지까지 간다. 응답이 끝날 때마다 Stop 훅이 다음 단계를 지시한다.

- 완료 조건(SPEC 의 AC, TC, 잠긴 테스트, `done.sh`)과 TEST-LEDGER 는 훅이 잠근다. 태그, 릴리스, 패키지·이미지 배포, 기본 브랜치·강제 푸시도 막는다. 더 막을 명령은 설정 `stealth_deny` 에 적는다
- 머지는 `done.sh` 판정, CI 통과, 리뷰 [필수] 0건, PR 머리와 로컬 HEAD 일치를 확인한 명령으로만 한다. 작업이 실패하면 한 번 다시 시도하고, 그래도 실패하면 초안 PR 로 남긴다. 끝나면 `STEALTH-REPORT.md` 에 결과를 쓴다
- 사람이 글을 쓰면 멈추고, 「이어서 진행」이라고 쓰면 다시 간다. 스텔스가 스스로 다시 가는 길은 없다
- 오래 도는 스텔스는 터미널에서 시작 명령으로 연다. 그 세션에만 자동 압축이 켜지고, 컨텍스트가 `stealth_compact_pct`(기본 60%, 1M 모델은 1M 기준)에 닿으면 대화를 압축한다. 압축 직후 훅이 지금 작업·단계·남은 AC 를 다시 넣어 같은 일을 이어 간다. 사용자 설정 파일은 바꾸지 않는다

```bash
bash "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/*/sos/0.10.0/scripts/sos-stealth.sh
```

기준을 이 세션에만 바꾸려면 끝에 `--pct 50` 처럼 붙인다. 경로의 `0.10.0` 은 설치한 판으로 바꾼다.

- 터미널이 닫히면 스텔스는 끊긴 세션에 묶인 채 선다. 같은 자리에서 새 세션을 열면 첫 답에서 알려 주고, 사람이 「이어서 진행」이라고 쓰면 새 세션이 넘겨받는다. `claude --resume` 으로 같은 대화를 다시 열어도 된다

### 업데이트

새 버전이 나오면 Claude Code를 새로 켤 때 Claude가 알려 준다.
세션 시작 훅이 하루에 한 번 GitHub 릴리스 태그를 확인하고, 실패하면 조용히 넘어간다.
알림이 필요 없으면 환경 변수 `SOS_UPDATE_CHECK=off`를 둔다.

```text
/sos:update
```

`sos:update`는 마켓플레이스를 새로 받고 sos를 올린 뒤 전후 버전을 보고한다.
새 버전은 `/reload-plugins`를 치거나 새 세션을 열어야 적용된다.
플러그인이 reload를 대신 할 수는 없다.

자동으로 올리려면 Claude Code 내장 자동 업데이트를 켠다.
서드파티 마켓플레이스는 기본으로 꺼져 있다.
`/plugin`의 **Marketplaces**에서 shiporsink의 자동 업데이트를 켜거나, 설정 파일에 다음을 넣는다.

```json
{
  "extraKnownMarketplaces": {
    "shiporsink": {
      "source": { "source": "github", "repo": "amecoder/ShipOrSink" },
      "autoUpdate": true
    }
  }
}
```

### 화면 mod 세 개

sos 는 Claude 화면과 동작을 바꾸는 mod 를 세 개 함께 낸다. mod 는 사용자 권한으로 도는 코드라 따로 설치하고, 끄면 실행되지 않는다.

| 이름 | 하는 일 |
|---|---|
| `board` | 답의 맥락 줄과 열린 작업 목록을 옆 패널에 모아 보인다. 정한 것을 저장소별로 기록하고, sos 설정을 패널에서 바꾼다. `/fold` 로 열고 닫는다 |
| `marks` | 답의 강조 표시를 색으로 그린다. 좋은 결과는 초록, 문제는 빨강, 개념은 보라, 핵심은 금색 상자다 |
| `continue` | 대화를 비우고 열린 작업을 이어 간다. 사람은 `/clear` 대신 `/sos-clear` 를 친다. 데스크톱 앱은 `/clear` 때 예약이나 백그라운드 작업이 없으면 세션을 꺼서 일이 저절로 이어지지 않는데, `/sos-clear` 는 세션을 켠 채 비운다. 자동으로도 비울 수 있다. 설정 `auto_continue` 나 `run_to_done` 을 켜면, 가드가 기준을 넘었을 때 Claude 가 보낸 이 세션의 비우기 요청을 받아 턴이 끝난 뒤 `/clear` 를 한 번 실행한다. 자동 비우기는 데스크톱 앱에서만 하고, 조건이 빠지면 답 아래에 이유를 보인다. 설정 `keep_on_clear` 를 켜면 이어 할 일이 있는 세션은 `/clear` 만 쳐도 꺼지지 않는다. `/sos-continue` 로 기록을 본다 |

```text
/sos:mods                 # 목록과 상태
/sos:mods install board   # 설치
/sos:mods off board       # 끄기. 쌓인 기록은 남는다
/sos:mods on board        # 다시 켜기
```

바꾼 뒤에는 `/reload-plugins` 를 치거나 새 창을 연다. `marks` 는 표시 규칙을 대화마다 한 번 읽으므로 `/reload-plugins` 다음 `/clear` 도 한다.
패널은 열린 작업의 상태 괄호가 「결정 대기」나 「사용자」면 내 차례로 읽는다. 다른 말을 쓰면 `/config` 에서 `sos-board` 의 「내 차례로 읽을 말」에 쉼표로 나눠 넣는다.
결정 기록에는 고른 선택지와 추천 이유, 작업이 지나온 과정이 남는다. 이 컴퓨터의 `~/.claude/plugins/store/` 에만 저장된다. 선택지에 없는 답은 적지 않고, 「선택지에 없는 답도 기록」을 켜면 그 글의 앞 400자를 적는다.

### 기본으로 켜지는 대화 기능과 끄는 법

0.5.0 부터 아래 기능은 sos 를 설치하면 바로 켜진다. 모두 한국어 대화를 전제로 한다.

- **출력 스타일** `sos:beginner-friendly`: 결론 세 줄을 먼저 쓰고, 고를 것이 있으면 선택지·추천·다른 걸 고르면 순서의 묶음으로 끝낸다. 스타일이 `force-for-plugin` 이라 sos 가 켜져 있는 동안 사용자의 `outputStyle` 설정보다 앞선다. 다른 스타일을 쓰려면 sos 를 끈다(`/plugin disable sos@shiporsink`)
- **정할 것 묶음 모양 검사**: 직전 답이 결정을 묻는데 위 묶음이 빠졌으면 다음 답 직전에 Claude 에게 알린다
- **되짚기 장치**: 사용자가 새 글을 보낼 때마다 그 턴을 잠근다. 잠긴 턴에서는 읽는 도구만 된다. Claude 가 이해한 내용을 되짚고 승인을 구한 뒤 사용자가 "응"·"진행해" 같은 승인하는 말로 답하면 풀린다. "좋아 그런데 테스트도 추가해"처럼 다른 지시가 붙거나 "승인 없이"처럼 부정하는 말이 있으면 풀리지 않는다. "1번 좋아"처럼 선택지 이름은 붙여도 된다. 영어로도 된다. "go ahead"·"yes" 로 풀리고, "yes but …"·"no wait"·"not yet" 처럼 영어 부정이나 조건이 붙으면 풀리지 않는다. 글에 `확인 생략` 이 있거나 글을 `skip restate`·`skip approval` 로 시작하면 바로 풀린다. 영어 쪽을 맨 앞에서만 받는 이유는 "do not skip restate"·"how to skip approval" 처럼 그 말을 언급만 한 글을 풀지 않기 위해서다. 받아들인 한계: 글 맨 앞에서 그 말을 설명하거나 되묻는 글("skip approval step in the PR workflow …", "skip restate? no, ask me first")도 풀린다

검사, 장치, 가드는 플러그인 설정에서 끄거나 바꾼다. 설정 파일이나 환경 변수를 직접 고치지 않는다.

```text
/plugin configure sos@shiporsink
```

바꾼 값은 이미 열려 있는 다른 창에도 다음 글부터 적용된다. 훅이 실행될 때마다 사용자 `settings.json` 의 값을 읽기 때문이다. 파일을 읽지 못하거나 `jq` 가 없거나 조직의 관리 설정이 있으면 창을 열 때 받은 값을 쓴다. 실행 중인 AI 도 그 파일을 고칠 수 있어서 아래 값은 다르게 읽는다.

- `danger_guard`: 켜면 열린 창에 바로 적용된다. 끄면 새로 연 창부터 적용되어, 가드를 켠 채 연 창은 파일만 고쳐서는 풀리지 않는다. 가드를 끈 채 연 창은 이 보호를 받지 못하니 다시 켰으면 새 창을 연다
- `stealth_deny`·`stealth_wait_ci`: 창을 열 때 받은 값만 쓴다

| 설정 | 값 | 하는 일 |
|---|---|---|
| `danger_guard` | `true`/`false` (기본 `true`) | 위험 명령 가드. 받은 코드를 셸로 바로 실행하는 명령(받아서 `sh` 로 넘기는 꼴, 사람이 보는 대화면 묻고 무인 실행이면 막음), 보호 브랜치(`main`·`master`·`dev`·`develop`·`staging`·`production`) 삭제(`gh pr merge -d` 는 지울 브랜치를 `gh pr view` 로 조회해서 본다), 시스템·홈·자격증명·Claude 설정 폴더 재귀 삭제, `ai-ready` 라벨 스스로 붙이기, 디스크 장치 지우기·덮어쓰기(`mkfs`·`wipefs -a`·`nvme sanitize`·`dd of=/dev/sda` 등, `--dry-run` 이 있어도)를 막는다. `sos:setup` 을 하지 않은 저장소에서도 돈다 |
| `decision_shape` | `true`/`false` (기본 `true`) | 정할 것 묶음 모양 검사. `decision_mode` 가 `one` 이면 한 답에 묶음이 둘 이상인 것도 알린다 |
| `measure_check` | `true`/`false` (기본 `true`) | 측정 줄 검사. 직전 답이 승인을 구하는데 `가설:`·`측정:`·`기준:` 줄이 빠졌거나, 완료 보고의 「반영 후 결과」에 채택·기각이 없으면 다음 답 직전에 알린다. 막지는 않는다. 기능의 측정 문서(`MEASURE.md`)는 이 설정과 상관없이 `measure-check.py` 가 관문에서 본다 |
| `decision_mode` | `one`/`batch` (기본 `one`) | 사용자가 정할 것이 여럿일 때 묻는 방식. `one` 은 한 답에 하나씩 묻고 남은 결정을 열린 작업에 `(결정 대기)` 로 남긴다. `batch` 는 한 답에 모두 번호를 붙여 묻는다. 비었거나 두 값 밖이면 `one`, `claude -p` 같은 비대화형 실행은 `batch` 다. `sos:grill` 캐묻기는 `grill_mode` 를 따른다 |
| `confusion_watch` | `true`/`false` (기본 `true`) | 어렵다는 말 감지. 글 앞부분이 직전 답이 어렵다고 하면 어려운 곳을 짚고 다시 설명하라고 알린다. 횟수는 플러그인 데이터 폴더의 `confusion-watch.jsonl` 에 남고(잡힌 말만 남기고 글 원문은 남기지 않는다) 표 아래 명령으로 주별로 센다 |
| `confusion_words` | 쉼표로 나눈 말 (기본 빈 값) | 어렵다는 말 감지에 더할 말 |
| `cycle_suggest` | `true`/`false` (기본 `true`) | 구현하는 말과 규모가 보이는 말이 함께 있는 글에 `/sos:cycle` 을 권한다. 세션에 한 번, 스텔스 중에는 내지 않는다 |
| `merge_docs_reminder` | `true`/`false` (기본 `true`) | `gh pr merge` 직후 저장소 루트에 `HANDOFF.md`·`CHANGELOG.md` 가 있으면 갱신하라고 알린다 |
| `restate_gate` | `true`/`false` (기본 `true`) | 되짚기 장치 |
| `approval_words` | 쉼표로 나눈 말 (기본 빈 값) | 승인하는 말을 바꾼다. 비우면 내장 목록(승인·승인해·tmddls·진행해·진행하자·이대로 진행·이어서 진행·계속 진행·응·어·ㅇㅇ·dmd·그래·그러자·맞아·맞어·좋아·굿·추천대로·하자·시작하자·만들자·가자·yes·yep·yeah·ok·okay·sure·good·approve·approved·proceed·lgtm·agreed·continue·go ahead·sounds good·looks good·do it·let's go·let's do it·as recommended)을 쓴다. 영어는 대소문자를 가리지 않는다. 「이어서 진행해」「이대로 가자」「계속 하자」처럼 이어서·계속·이대로 바로 뒤의 진행해·진행하자·하자·가자·만들자도 승인이다. 목록에 없는 「~하자」(「커밋하자」, 「생략하자」 등)는 승인이 아니다. 「go」「right」「fine」 한 낱말은 다른 뜻으로도 자주 쓰여서 승인이 아니다 |
| `orch_public_key` | ssh 공개 키 (기본 빈 값) | 맡긴 일의 승인 확인. 사용자가 다른 기기에서 승인한 작업 문서에 서명이 붙어 오면, 이 키로 서명·문서·저장소·기기·만료·횟수를 확인하고 맞을 때만 되짚기 잠금을 푼다. 승인한 작업에 이어지는 추가 지시도 같은 방법으로 확인한다. 일하는 도중에 온 다른 세션의 메시지가 스텔스를 멈추거나 풀린 턴을 잠그지 않게도 한다. 멈춘 스텔스는 서명한 기록으로 이어지지 않고, 사용자가 「이어서 진행」이라고 써야 한다. 비우면 아무것도 바뀌지 않는다. 환경 변수로만 읽어서, 바꾸면 새로 연 세션부터 적용된다 |
| `context_guard_pct` | 1~95 의 정수, `0` 은 끔 (기본 `40`) | 컨텍스트 가드. 사용량이 이 퍼센트 이상이면 새 글마다, 도구 실행 뒤에는 세션당 한 번 Claude 에게 알린다. 자동 compact 가 꺼져 있으면 작업을 마무리하고 `/clear` 를 요청하라고, 켜져 있으면 「열린 작업」 목록을 최신으로 두라고 알린다 |
| `auto_continue` | `true`/`false` (기본 `false`) | 컨텍스트 자동 이어 가기. 켜면 컨텍스트 가드가 기준을 넘었을 때 Claude 가 조건(지금 일을 검증까지 끝냄, 사용자 결정을 기다리지 않음, 백그라운드 작업·예약 없음 — `[clear-keepalive]` 예약과 `[sos-keep]` 작업은 세지 않음)을 채우면 가드가 알려 준 명령으로 비우기를 요청한다. `sos-continue` mod(`/sos:mods install continue`)가 같은 세션의 그 요청을 받아 턴이 끝난 뒤 `/clear` 를 한 번 실행하고, 새 대화는 저장된 열린 작업으로 이어 간다. 데스크톱 앱에서만 비우고, 그 세션에 원격 접속으로 글을 보내도 비운다. 터미널, mod 가 없을 때, `resume_hooks` 가 꺼졌을 때는 지금처럼 `/clear` 를 부탁한다 |
| `run_to_done` | `true`/`false` (기본 `false`) | 승인된 일은 끝까지. 켜면 사람이 승인한 일을 스텔스로 시작해, 다시 묻지 않고 `SPEC.md` 머리의 `until:` 에 적힌 데까지 간다. `pr` 은 PR 까지, `merge` 는 머지까지, `release` 는 머지한 뒤 `release_tag:` 에 적은 태그와 GitHub 릴리스까지다. 승인한 일은 `docs/features/<이름>/` 의 `SPEC.md`·`TC.md`·`DESIGN.md`·`MEASURE.md` 머리에 모두 `status: approved` 가 있고 `done.sh.approved` 가 있는 일이다. 대화가 컨텍스트 가드 기준을 넘으면 `sos-continue` mod(`/sos:mods install continue`)가 비우고, 새 대화가 같은 작업과 단계에서 이어 간다. 비우기는 데스크톱 앱에서만 하고, 못 비우면 그대로 이어 간다. 사람이 글을 쓰면 멈추고, 「이어서 진행」이라고 쓰면 다시 간다. 끄면 `/sos:cycle --stealth` 로만 시작한다 |
| `keep_on_clear` | `true`/`false` (기본 `false`) | 켜면 데스크톱 앱에서 /clear 만 쳐도 세션이 꺼지지 않고, 새 대화가 저장된 열린 작업을 입력 없이 이어 간다. 답 끝 「열린 작업」에 이어 할 일((진행 중) 이나 「`/clear` 뒤에 시작」)이 있을 때 sos-continue mod(`/sos:mods install continue`)가 자기만 하는 백그라운드 작업 `[sos-keep]` 을 하나 띄워 둔다. `resume_hooks` 나 같은 일을 하는 개인 훅이 켜져 있어야 이어 간다. 붙잡힌 세션마다 메모리를 더 쓴다(약 340MB). 앱이 바뀌면 안 될 수 있다. 맥 앱에서는 확인하지 않았다 |
| `keep_hours` | 1~24 의 정수 (기본 `8`) | `keep_on_clear` 가 세션을 붙잡아 두는 시간. 마지막 답이 끝난 때부터 센다 |
| `resume_hooks` | `true`/`false` (기본 `true`) | 열린 작업 저장·이어 하기 훅. 세션이 끝날 때 마지막 답의 「열린 작업」을 `HANDOFF.md` 의 `open-tasks` 표식 사이에 세션별로, 기기 표식(`device=mac` 등, 환경 변수 `SOS_DEVICE` 로 바꿈)과 함께 저장한다. `/clear` 뒤에는 새 대화를 깨워 이 기기의 목록으로 이어 가게 하고, 앱이 비운 세션은 첫 글에 목록을 붙인다. 첫 입력이 `/reload-plugins` 같은 명령이면 바로 뒤에 새 대화를 깨워 목록을 보인다(데스크톱 앱). 붙여 준 목록만 기록해 두었다가 그 세션이 끝날 때 바꾸므로, 다른 기기나 늦게 들어온 목록은 지우지 않는다. 사용자 `settings.json` 에 같은 일을 하는 개인 훅(`handoff-open-tasks.sh`·`clear-resume-wake.sh`·`clear-resume-first-prompt.sh`·`session-compact-recover.sh`)이 있으면 그 훅에 맡기고 물러난다 |
| `grill_mode` | `batch`/`one`/`doc` (기본 `batch`) | `sos:grill` 의 질문 받는 방식. 위 「캐묻기」 절 |
| `stealth_deny` | 쉼표나 줄바꿈으로 나눈 정규식 (기본 빈 값) | 스텔스 중 더 막을 명령. 내장 배포 차단 목록은 늘 켜져 있다 |
| `stealth_wait_ci` | `true`/`false` (기본 `false`) | 켜면 스텔스 머지 관문이 CI 가 끝날 때까지 기다리고, 켜진 워크플로가 없는 저장소의 PR 도 머지를 허락한다 |
| `stealth_compact_pct` | 1~95 의 정수 (기본 `60`) | `sos-stealth.sh` 로 연 스텔스 세션의 자동 압축 기준. 스텔스 중에는 컨텍스트 가드가 알리지 않는다 |
| `context_window` | `auto`/`200k`/`1m` (기본 `auto`) | 컨텍스트 가드가 쓰는 창 크기. `auto` 는 모델 이름에 `[1m]` 이 있으면 1M 으로 본다. 세션 중 `/model` 로 1M 모델을 골랐다면 `1m` 으로 적는다 |

어렵다는 말이 주마다 몇 번 잡혔는지는 터미널에서 이렇게 센다. 기록 폴더를 `CLAUDE_PLUGIN_DATA` 로 알려 줘야 한다. 빠뜨리면 기록이 있어도 0건으로 나온다. 경로의 `0.10.0` 은 설치한 판으로 바꾼다.

```bash
C="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
CLAUDE_PLUGIN_DATA="$C/plugins/data/sos-shiporsink" python3 "$C"/plugins/cache/*/sos/0.10.0/hooks/confusion_watch.py --report
```

되짚기 장치는 `claude -p` 와 SDK 세션에서는 동작하지 않는다. 승인할 사람이 없기 때문이다.

되짚기 장치는 승인 전에 Claude 가 먼저 움직이지 않게 하는 장치이고, 보안 경계(샌드박스)가 아니다. 잠긴 턴의 셸 명령은 셸 문법을 흉내 내어 읽기인지 판정하므로 셸 기능을 빠짐없이 막았다고 보장하지 못한다. 알려진 한계는 이렇다.

- 읽기 목록의 명령은 이미 있는 파일을 실행할 수 있다. `bash tests/test-*.sh`, `pytest`, 프로젝트의 `done.sh` 는 잠기기 전에 있던 내용 그대로 돈다
- WebFetch 처럼 읽는 도구도 바깥으로 요청을 보낸다
- `git -C <다른 저장소>` 는 그 저장소의 설정(`core.fsmonitor` 등)을 따른다
- 판정이 막지 못한 명령이 있으면 [이슈](https://github.com/amecoder/ShipOrSink/issues)로 알려 달라

### 개인 설정 승격 현황

```text
/sos:claude-promote
```

개인 Claude Code 설정을 git 저장소로 관리하면서 그 기능을 sos 로 옮길 때 쓰는 확인 명령이다.
설정의 `env` 에 `SOS_PROMOTE_REPO`(예: `<owner>/<repo>`)를 두면, 그 저장소의 원격 `main` 에 있는 `sos-promote.toml` 을 읽는다.
어느 기능이 옮겨졌는지, 옮긴 뒤 다시 바뀌었는지, 목록에 없는 새 파일이 있는지를 보여 준다.
로컬 사본은 읽지 않고 파일도 고치지 않는다. 슬래시로만 부를 수 있다.

## 산출물은 어디에 남는가

아래 경로는 플러그인을 사용하는 프로젝트를 기준으로 한다.
`tdd`와 `full`의 기능 문서는 `docs/features/<YYYY-MM-DD>_<기능>/`에 모인다.

- `BRIEF.md`: 문제, 대상, 목적, 범위를 기록한다.
- `PLAN.md`: 기술 접근, 영향 범위, 리스크를 기록한다.
- `SPEC.md`: 번호가 붙은 AC와 불변 조건을 기록한다.
- `DESIGN.md`: 인터페이스, 테스트 계획, 구현 태스크를 기록한다.
- `TC.md`: AC와 실제 테스트 위치를 연결한다.
- `done.sh`: AC별 검증 명령을 실행한다.
- `STATE.md`: 진행 단계, 잠금 상태, 실행 결과와 재개 정보를 기록한다.

`quick`의 `done.sh`와 실행 기록은 Git 관리 디렉터리의 `sos/done/<인코딩한 브랜치>/`에 둔다.
일반 저장소에서는 `.git/sos/done/` 아래이며, `STATE.md`는 첫 실패 반복 뒤에 만든다.
기획 문서를 생략한다는 뜻이지 검증 기록까지 없앤다는 뜻은 아니다.

테스트 변경 승인 장부는 프로젝트의 `docs/TEST-LEDGER.md`다.
검사·명령·결과를 담은 최종 표는 생성한 PR 본문에 남긴다.
[구조 문서](docs/architecture.md)에서 작성 시점과 파일 간 연결을 설명한다.

## 사람이 승인하는 지점

셋업은 적용할 파일을 미리 본 뒤 승인한다.
`tdd`와 `full`은 기획·명세·설계와 TC를 검토하고 승인한다.
`full`은 구현과 검증의 세부 진행도 확인한다.

스펙 변경으로 기존 테스트를 고쳐야 하면 ledger에 변경 이유와 대체 테스트를 기록한다.
Ledger는 변경 제안과 승인 내역을 남기는 장부다.
사용자가 직접 `approved_by`와 `approved_at`을 채운다.

푸시와 PR 생성 전에 사용자에게 확인한다.
`sos:ship`은 병합하지 않으며, 병합은 사용자가 한다.

## 왜 테스트를 잠그는가

에이전트에게 “테스트를 고치지 마”라고 말하는 것만으로는 거의 막히지 않는다(METR 2025-06).
ImpossibleBench(2025-10)에서는 Claude 계열이 쓴 우회의 대부분이 테스트 수정이었다.
`sos`는 지시와 함께 실행 시점의 장치를 둔다.

1. RED 커밋 뒤 테스트 잠금 훅이 대상 파일의 편집을 차단한다.
2. 사람이 ledger에서 승인한 파일만 변경할 수 있게 한다.
3. PR 직전 diff 검사로 테스트 삭제, skip 추가, 단언문 감소를 확인한다.

훅은 도구 실행 전 호출되는 검사다.
이 가드는 같은 권한의 셸을 통한 의도적 우회까지 막는 보안 경계가 아니다.
알려진 구문 우회는 막지만, 변수에 담은 값이나 인코딩된 글은 추적하지 않는다.
PR에서 사람이 ledger diff를 읽는 것이 마지막 관문이다.

[설계 철학](docs/philosophy.md)에서 잠금의 이유와 가드의 한계를 설명한다.

## 완료 판정과 구성 원칙

`done.sh`의 종료 코드 0과 명령 출력이 완료 근거다.
`STATE.md`의 체크박스는 실행 결과를 옮긴 기록이다.
같은 실패가 진전 없이 3번 반복되면 멈추고 근거를 보고한다.

스킬은 절차를 정하고, `PreToolUse` 훅은 도구 실행 전에 검사한다.
스크립트는 잠금·승인 해석·diff 검사를 수행하고, 표준은 프로젝트의 품질 도구 설정을 제공한다.
프로젝트의 `CLAUDE.md`와 `.claude/rules`가 플러그인 설명보다 우선한다.

번들된 sos 표준은 `slim`, `standard`, `full`, `enterprise`의 4수준과 언어 10개를 지원한다.
적용 수준 `full`과 사이클 모드 `full`은 서로 다른 설정이다.
품질 기준과 적용·업데이트 방법은 [표준 설명서](plugins/sos/standards/README.md)에 있다.

## 테스트

다음 명령은 ShipOrSink 저장소 루트에서 실행한다.
Bats는 표준을 검사하고, `test-*.sh`는 스킬과 훅 등을 검사한다.

```bash
bats --jobs 8 tests/*.bats
for t in tests/test-*.sh; do bash "$t" || echo "FAIL $t"; done
```

반복문은 실패한 스크립트를 `FAIL`로 표시하므로 전체 출력을 확인한다.
`tests/`는 플러그인 설치본에 포함되지 않는다.

## 출처

`plugins/sos/standards/`의 표준은 예전 dev-standards 템플릿에서 출발했다.
현재는 이 저장소에서 직접 관리한다.
단계 구성과 완료 판정 루프는 Anthropic Claude Code best practices, OpenAI harness engineering, mattpocock/skills의 생각을 참고했다.

## 라이선스

MIT
