---
type: state
project: ShipOrSink
date: 2026-12-27
---

# ship 의 백엔드 증거 — 진행 상태

판정은 `done.sh` 출력이고, 아래 표는 그 출력을 옮겨 적은 것뿐이다.

```yaml
mode: tdd
stage: build  # T4
done:
  script: docs/features/2026-12-27_backend-evidence/done.sh
  frozen: docs/features/2026-12-27_backend-evidence/done.sh.frozen
  tests_frozen_at: c405f8f  # T1 RED; T2 RED = the commit 「테스트: 백엔드 증거 T2 의존 그래프 시험 (RED)」; T3 RED = the commit 「테스트: 백엔드 증거 T3 트레이스 그림 시험 (RED)」; T4 RED = the commit 「테스트: 백엔드 증거 T4 예시 템플릿 시험 (RED)」
lock: tests/test-ship-effects.sh tests/_effects_lib.sh tests/fixtures/effects/ tests/test-ship-effects-deps.sh tests/test-ship-effects-trace.sh tests/test-ship-effects-templates.sh
```

## 작업

| 작업 | AC | 단계 | PR |
|---|---|---|---|
| T1 효과 기록 | AC-01~08 | 머지 | #126 |
| T2 의존 그래프 | AC-09 | 머지 | #128 |
| T3 트레이스 그림 | AC-10 | 머지 | #129 |
| T4 예시 템플릿 | AC-11 | done | |
| T5 연결 | AC-12~16 (AC-15 수동) | 대기 | |

## 기준선 (2026-12-27, 구현 전)

`DONE 1/15`. AC-16(화면 증거 기존 시험)만 PASS, 나머지 14개는 시험 파일이 없어 FAIL, ERROR 없음. AC-15 는 MANUAL.

T4 RED(2026-12-27): `bash tests/test-ship-effects-templates.sh TC-011` → PASS=0 FAIL=68 (템플릿 폴더가 아직 없다).

## 잠금을 푼 기록

- 2026-12-27 T1: `tc_005_1` 이 결과를 `json.dumps(…, sort_keys=True)` 로 꺼내 한글이 `\uc2dc…` 로 바뀌어 `<시각>` 을 찾지 못했다. 시험 버그라 `ensure_ascii=False` 만 더하고 다시 잠갔다. 기대 값과 케이스 수는 그대로다
- 2026-12-27 T1 리뷰: codex 리뷰 [필수] 12건. 결함 10건을 고치고 둘(D6·D7)은 SPEC 변경 델타로 뜻을 분명히 했다. 회귀 시험은 잠긴 파일을 건드리지 않고 새 파일 `tests/test-ship-effects-review.sh` 에 두었다(25건, 고치기 전 코드에서 17건 실패)
- 2026-12-27 T1 재리뷰: [필수] 4건. 3건을 고치고(출력 읽기, 칸 전체 가림의 행 순서) 1건은 받아들인 한계(D8)로 적었다. 회귀 시험 r2 3건 더함(고치기 전 코드에서 5건 실패)
- 2026-12-27 T1 수정분 리뷰 반영: 끝난 뒤에도 남은 프로세스가 출력을 계속 쓰면 읽던 쪽이 끝없이 쌓던 것을 고쳤다(끝나면 더 받지 않고, 한 갈래 32 MiB 까지만). 회귀 시험 r3_1 을 더했다. 처음 쓴 r3_1 은 `capture` 가 그룹을 끄는 것이 `setsid` 보다 먼저 와서 쓰는 프로세스가 뜨지 않아 아무것도 재지 않았다. 뜰 때까지 기다리고 떴는지도 보게 고쳤다. 고치기 전 코드에서는 메모리 상한 2 GB 아래 `MemoryError` 로 실패한다. 상한 없이 돌리면 머신 메모리를 다 쓰니(실제로 앱이 꺼졌다) 옛 코드로 잴 때는 `ulimit -v` 를 건다. 결과 회귀 33/33, 잠긴 시험 97/97, `done.sh` AC-01~08 PASS(DONE 9/15, 나머지는 T2~T5)
- 2026-12-27 70b65a7 리뷰(codex): [필수] 2건, [제안] 1건. 둘 다 상한을 넘은 출력의 앞부분만으로 판정하던 것이라(`--list` 뒤쪽 시나리오가 빠짐, 뒤에 붙은 두 번째 JSON 이 버려짐) 넘친 것을 표시해 실패로 본다. 회귀 시험 r4 2건 더함(고치기 전 코드에서 2건 실패). [제안]은 `r3_1` 의 pid 파일에 바깥 셸 pid 가 적혀 정리가 실제 `yes` 를 끄지 못한다는 것이다. 이번 범위 밖이라 고치지 않았다(`yes` 는 읽는 쪽이 닫히면 SIGPIPE 로 끝난다). 결과 회귀 35/35, 잠긴 시험 97/97, AC-01~08 PASS
- 2026-12-27 T2 리뷰(codex): `sos_effects_deps.py` 에 [필수] 5건. ① TS/JS 주석과 문자열 안의 `import`·`require` 가 화살표가 됨 ② Java/Kotlin import 뒤에 주석이 붙으면 그 import 를 놓침 ③ 저장소의 `com.vendor` 와 앞이 같은 바깥 패키지 `com.vendor.lib.X` 를 저장소 안 의존으로 봄 ④ `require('./')`(폴더의 index)를 놓침 ⑤ ast 로 읽기에 너무 깊은 파이썬 파일에서 RecursionError 가 나 `run` 이 멈추고 SKIP 도 남지 않음. 다섯 다 고쳤다 — 주석을 걷고 문자열 속은 가린 뒤 읽는다. JVM 은 패키지가 정확히 같고 그 안에 가져온 이름(타입·함수·속성·파일)이 있을 때만 잇는다. 폴더 index 를 푼다. 읽지 못한 파일은 건너뛰어 `deps.unread` 에 적는다. 잠긴 시험은 건드리지 않고 회귀 시험을 새 파일 `tests/test-ship-effects-deps-review.sh` 에 두었다(5건, 고치기 전 코드에서 5건 실패). 결과 회귀 5/5 통과(확인 9개 PASS=9 FAIL=0), 잠긴 시험 25/25, T1 시험 97/97, T1 회귀 35/35, `done.sh` DONE 10/15(AC-01~09·AC-16 PASS)
- 2026-12-27 T2 2차 리뷰(codex, fda766d..6cf12fe): [필수] 5건, [제안] 1건. 걷어 내고 정규식으로 찾는 방식이 계속 새서 TS/JS 는 작은 토크나이저로 바꿨다(새 파일 `sos_effects_deps_js.py`: 코드·따옴표 둘·템플릿과 그 안 `${…}` 코드의 재귀 읽기·주석 둘·앞 토큰으로 가르는 정규식 리터럴). ① `{...require('./util')}` 를 놓침 ② 템플릿 `${require('./util')}` 를 놓침 ③ `/'/` 정규식 안 따옴표가 진짜 `require` 를 삼킴 ④ Kotlin `enum class Color` 의 이름을 `class` 로 읽음 ⑤ `fun <T> List<T>.firstOrNullCustom()` 의 이름을 `List` 로 읽음 — Kotlin·Java 는 `{…}` 본문과 `(…)` 매개변수를 뺀 맨 위 선언에서 타입 이름(`enum class`·`annotation class` 도)과 `fun`·`val`·`var` 이름(형 매개변수·확장 받는 쪽을 넘어 `(`·`:`·`=` 앞 마지막 낱말)을 모은다. [제안] ⑥ `r1_5` 가 `deps.unread` 에 `app/big.py` 가 있는지도 본다. 회귀 시험 `r2_1`~`r2_5` 5건 더함(고치기 전 코드에서 5건 실패, ⑥ 은 고치기 전 코드에서도 통과 — 동작은 1차에서 이미 맞았고 확인만 더했다). 결과 회귀 10/10(확인 PASS=15 FAIL=0), 잠긴 시험 25/25, T1 시험 97/97, T1 회귀 35/35, `done.sh` DONE 10/15
- 2026-12-27 T2 3차 리뷰(codex, 6cf12fe..6f91177): [필수] 4건. ① 파일 맨 앞 BOM 때문에 첫 `import './util'` 을 놓침 — 모든 언어에서 BOM 을 뗀다(`utf-8-sig`) ② `i++ / require(…)` 의 `/` 를 정규식으로 읽음 — `++`·`--` 를 토큰으로 두고 그 뒤 `/` 는 나누기 ③ TSX `<div></div>` 뒤 `require` 를 놓침 — `.ts`·`.mts`·`.cts` 가 아닌 파일에서 식이 시작하는 자리의 `<이름`·`<>` 를 JSX 요소로 읽는다. 태그(따옴표·`{…}` 속성), 자식 글(`'` 포함), 안긴 요소를 닫힐 때까지 건너뛰고 `{…}` 만 코드로 읽는다. 이것으로 2차의 JSX `'` 한계도 없어졌다 ④ Kotlin `val answer get() = 42` 의 이름을 `get` 으로 읽음 — `fun`·`val`·`var` 이름은 `<…>` 를 뺀 글에서 마지막 점 뒤 첫 낱말로 읽는다. 회귀 시험 `r3_1`~`r3_4` 4건 더함(고치기 전 코드에서 4건 실패). 결과 회귀 14/14(확인 PASS=19 FAIL=0), 잠긴 시험 25/25, T1 시험 97/97, T1 회귀 35/35, `done.sh` DONE 10/15. 남은 놓침은 DECISIONS.md D9 에 받아들인 한계로 적었다. 3차 수정은 멈춤 기준대로 다시 리뷰받지 않는다
- 2026-12-27 T3 리뷰(codex): `sos_effects_trace.py` 에 [필수] 4건. ① `Authorization: Bearer <값>` 에서 `Bearer` 만 가리고 자격 증명은 그림에 남음 ② 시작 시각 `²`(유니코드 숫자)에서 잡지 못한 ValueError 로 `run` 전체가 멈춤 ③ 스팬 경로에 폴더를 만들면 IsADirectoryError 로 효과 기록 전체가 ERROR ④ 효과 가림 목록에 `service` 가 있으면 서로 다른 서비스가 참여자 하나로 합쳐져 화살표가 사라짐. 넷 다 고쳤다 — `authorization`·`cookie` 같은 헤더 열쇠는 값 끝까지, `Bearer`·`Basic`·`Token`·`Digest`·`Negotiate` 뒤 자격 증명을 가린다. 시작 시각은 ASCII 숫자 글·유한한 JSON 수·ISO 시각만 받고 그 밖은 그 AC 만 `깨짐`. 스팬 파일은 연 fd 로 종류를 보고 읽으며 읽는 동안의 OS 오류도 `깨짐` 으로 가둔다(파일을 읽다 나는 ValueError·TypeError·OSError 는 모두 그 AC 의 `깨짐`). 가린 서비스는 원래 이름마다 `<가림-n>` 으로 따로 남고, 가린 뒤 이름이 겹치면 `(n)` 을 붙인다. 잠긴 시험은 건드리지 않고 회귀 시험을 새 파일 `tests/test-ship-effects-trace-review.sh` 에 두었다(4건 `r1_1`~`r1_4`, 고치기 전 코드에서 4건 실패 — 확인 PASS=4 FAIL=12). 결과 회귀 4/4(확인 PASS=16 FAIL=0), 잠긴 시험 65/65, T1 시험 97/97, T1 회귀 35/35, T2 시험 25/25, T2 회귀 20/20, `done.sh` DONE 11/15
- 2026-12-27 T3 2차 리뷰(codex, c81cfa6..2b686ef): [필수] 2건, [제안] 1건, 그리고 더할 규칙 1건. ① `Token Bearer <값>` 에서 `Bearer` 만 가리고 값이 남음 ② `password=<가림>값` 처럼 값이 가림 표식으로 시작하면 가리지 않음 ③(더함) 열쇠 없이 나온 긴 비밀 값(JWT·hex·base64) ④[제안] ISO 주 날짜 `2026-W52-7T10:00:00Z` 를 `깨짐` 으로 봄. 정규식을 덧대지 않고 가림을 짜임새로 바꿨다 — 이름을 `,`·`;`·`|`·`&`·줄바꿈으로 나눈 조각마다, 가림 열쇠(`=`·`:`) 나 인증 방식 낱말(Bearer·Basic·Token·Digest·Negotiate·ApiKey, 대소문자 무시) 뒤는 그 조각 끝까지 통째로 `<가림>` 이고, 입력에 든 표식은 믿지 않는다. 헤더 열쇠(`authorization`·`cookie` 등) 뒤는 이름 끝까지. 글자와 숫자가 함께 든 20자 이상 덩어리(`[A-Za-z0-9+/_=.-]`)는 어디서든 `<가림>`, `/` 로 시작하는 경로는 그 부분만 가려 `/api/v1/orders` 같은 경로와 낱말은 읽힌다. 시작 시각은 ASCII 글이면 끝 `Z` 만 맞춘 뒤 `datetime.fromisoformat` 이 읽는 모든 꼴을 받는다. 회귀 시험 `r2_1`~`r2_4` 4건을 `tests/test-ship-effects-trace-review.sh` 에 더했다(고치기 전 코드에서 4건 실패 — 확인 PASS=15 FAIL=16). 처음 쓴 `r2_1` 은 결과 폴더에 `tail` 이 없는지 보았는데 결과의 `details` 라는 열쇠 이름에 `tail` 이 들어 있어 맞는 코드에서도 실패했다. 시험 버그라 그 값을 `leak-a8`·`leak-a9` 로 바꿨다(고치기 전 코드에서도 그대로 실패한다 — 다른 값들이 새기 때문). 결과 회귀 8/8(확인 PASS=47 FAIL=0), 잠긴 시험 65/65, T1 시험 97/97, T1 회귀 35/35, T2 시험 25/25, T2 회귀 20/20, `done.sh` DONE 11/15
- 2026-12-27 T3 3차 리뷰(codex, 2b686ef..66be7d5): [필수] 3건, 모두 조각 경계로 새는 것. ① `password=abc|xyz123` 의 `xyz123` ② `Bearer` + 줄바꿈 + 값 ③ 가림 열쇠 `foo&bar` 가 `&` 로 나뉘어 `foo&bar=값` 을 가리지 못함. 조각 나누기를 없앴다 — 이름을 NFKC 로 맞추고 보이지 않는 글자(폭 없는 공백·소프트 하이픈)를 뗀 뒤, 가림 열쇠(쓴 그대로, 대소문자 무시, 긴 것 먼저)와 인증 방식 낱말을 이름 전체에서 찾는다. 처음 찾은 자리 뒤는 이름 끝까지 통째로 `<가림>` 이다. 찾은 것이 없는 이름에만 긴 글자+숫자 덩어리 규칙과 경로 처리가 그대로 남는다(찾은 자리 앞에도 적용). 이 규칙으로 2차 회귀 `r2_1`·`r2_2` 의 「구분자 뒤 글은 보인다」 확인 3개가 뜻을 잃어 「구분자 뒤 글도 가린다」로 뒤집었다. 회귀 시험 `r3_1`~`r3_4` 4건 더함(`\r\n`·탭·`;`·`,`·`|`·`&`·U+2028/2029·U+3000·NBSP·폭 없는 공백·전각·소프트 하이픈 변형 포함, 고치기 전 코드에서 뒤집은 확인 3개와 함께 4건 모두 실패 — 확인 PASS=54 FAIL=18). 결과 회귀 12/12(확인 PASS=72 FAIL=0), 잠긴 시험 65/65, T1 시험 97/97, T1 회귀 35/35, T2 시험 25/25, T2 회귀 20/20, `done.sh` DONE 11/15, `git diff origin/main` 의 gitleaks 찾은 것 없음. 받아들인 한계는 DECISIONS.md D10. 3차 수정은 멈춤 기준대로 다시 리뷰받지 않는다
- 2026-12-27 T4 리뷰(codex): 예시 템플릿에 [필수] 5건, [제안] 3건. 여덟 다 고쳤다. ① TS 하네스가 큰 효과 JSON 을 다 쓰기 전에 `process.exit()` 로 끝나 JSON 이 잘림 — 쓰기 콜백을 기다리고 `process.exitCode` 를 둔다(라이브러리가 남긴 핸들로 안 끝날 때를 위해 `unref()` 한 2초 뒤 종료 타이머만 둔다) ② Kotlin 앱 포트 18080 고정 — 다른 서버가 그 포트에 있으면 그쪽에 요청함. `ServerSocket(0)` 의 빈 포트를 쓰고, 시작 전에 아무도 답하지 않는지 보고, 앱 `main` 이 던지면 「the app did not start」로 실패 ③ Kotlin 구독자가 15초 안에 파티션을 못 받으면 `events: []` 로 넘어감 — 「no partition assignment」로 실패(전체 30초 상한도 둔다). TS 구독자의 그룹 참여 기다림에도 15초 상한을 더했다 ④ WireMock admin 이 400 을 돌려줘도 계속 감 — 세 하네스 모두 admin 호출(`admin_post`·`admin_get`, `adminPost`·`adminGet`)이 2xx 가 아니면 실패 ⑤ TS 질의 열쇠 `constructor` 에서 TypeError — 프로토타입 없는 객체로 모은다(Python dict·Kotlin Map 은 해당 없음, Python 은 시험으로 확인) ⑥[제안] `http://[` 같은 깨진 URL 이 기록 변환 전체를 멈춤 — 항목마다 가두고 원래 글을 path 로 남긴다(세 하네스) ⑦[제안] TS settle 이 구독 뒤 1초가 지나 온 첫 메시지 다음을 기다리지 않음 — `waitQuiet`: 마지막 메시지(또는 settle 시작) 뒤 1초 조용하면 끝, 10초 상한 ⑧[제안] 잠긴 `tests/test-ship-effects-templates.sh` 의 `tmp()` 가 `$(…)` 하위 셸에서 목록에 더해 임시 폴더가 남았고, `py_compile` 이 템플릿 폴더에 `__pycache__` 를 남겼다. 시험 버그라 잠금을 풀고 임시 폴더를 루트 하나 아래에 두게 고친 뒤(`PYTHONDONTWRITEBYTECODE=1`·`PYTHONPYCACHEPREFIX` 도 둔다) 다시 잠갔다. 기대 값과 케이스 수(68)는 그대로다. 회귀 시험은 새 파일 `tests/test-ship-effects-templates-review.sh`(`r1_1`~`r1_8`, 확인 18개, 고치기 전 코드에서 18개 모두 실패). 컨테이너 없이 순수 함수와 작은 가짜(400 을 돌려주는 HTTP 서버, 천천히 읽는 파이프, 짧은 실제 타이머)로 본다. Kotlin(②③④⑥)은 시험 실행에 컴파일러가 없어 소스에 가드가 있는지만 보고, 임시 Gradle 프로젝트에서 컴파일과 `--list` 를 따로 확인했다. r1_1 과 r1_4 의 Python·TS 확인은 고치기 전 코드에 시험이 부르는 함수(`main` 내보내기·`admin_*`)가 없어 실패한 것이다 — Python 은 고치기 전에도 urllib 가 400 에 예외를 냈다. RED 커밋 뒤 이 파일의 시험 버그 둘을 고쳤다: 객체 글자 `__proto__:` 가 프로토타입이 되어 기대 값이 틀렸고, `process.exit(` 를 아예 금지하던 확인을 `unref()` 타이머만 허용하게 바꿨다. 결과 회귀 18/18, 템플릿 시험 68/68, T1 97/97·35/35, T2 25/25·20/20, T3 65/65·72/72, bats pins·renovate·templates 48/48, `done.sh` DONE 12/15, 실제 Python 실행 `EFFECTS PASS AC 2개, 차이 3줄, 새 의존 0`(남은 컨테이너 없음)
