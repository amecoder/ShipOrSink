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

기본 도구는 `git`, `python3`, `bash`다.
번들된 sos 표준의 훅에는 `jq`도 필요하다.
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

적대 리뷰는 명세와 코드의 모순이나 누락을 찾아 검토하는 절차다.
기본 `ship`의 독립 서브에이전트 리뷰와 추가 독립 모델 리뷰는 구분한다.
플래그의 기준은 [`cycle` 스킬](plugins/sos/skills/cycle/SKILL.md)이다.

### 필요한 단계만 실행

스킬은 특정 단계의 절차와 완료 조건을 담은 지침이다.
전체 사이클 없이 필요한 스킬을 직접 호출할 수 있다.

- `sos:setup`: 번들된 sos 표준을 선택하고 적용한다.
- `sos:spec`: 기획과 명세를 작성하고 승인받는다.
- `sos:tc`: AC별 정상·경계·오류·회귀 테스트 케이스를 설계한다.
- `sos:build`: 실패 테스트를 커밋하고 잠근 뒤 구현한다.
- `sos:done`: 실행 가능한 완료 조건이 통과할 때까지 수정한다.
- `sos:regress`: 스펙 변경과 기존 테스트의 충돌을 처리하고 전체 회귀 테스트를 실행한다.
- `sos:ship`: 최종 검증과 리뷰를 수행하고 승인 후 PR을 만든다.
- `sos:ci`: 요청이 있을 때 GitHub Actions를 설정한다.

`cycle`까지 포함해 단계 스킬은 9개다.
`ci`는 기본 사이클 밖에 있으며 배포 파이프라인은 다루지 않는다.
기획이나 스펙만 요청하면 `spec`에서 끝낸다.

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
