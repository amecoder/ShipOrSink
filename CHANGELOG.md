# CHANGELOG

이 저장소의 변경 기록이다. 규칙은 `CLAUDE.md` 「릴리스」에 있다.

- 머지할 때마다 `## 다음 릴리스` 아래 맨 위에 PR 한 줄을 더한다. 굵은 PR 번호, 인라인 코드로 쓴 squash 해시, 커밋 제목 순서이고, 필요하면 아래에 바뀐 점과 후속을 들여 쓴다
- 릴리스할 때 `## 다음 릴리스` 를 `## X.Y.Z (YYYY-MM-DD)` 로 바꾸고, 그 위에 빈 `## 다음 릴리스` 를 새로 둔다. 버전 절의 번호는 `plugins/sos/.claude-plugin/plugin.json` 의 `version` 과 같다(`tests/release.bats`)

## 다음 릴리스

## 0.24.0 (2027-01-02)

"이거 지워도 돼?"나 "추천해 줘"처럼 판단을 묻는 글이면, Claude 가 답하기 전에 최근 기록과 예외를 직접 확인하게 한다. 어려운 추천 문제 16개를 세 번씩 풀게 했을 때 맞힌 답이 48개 중 33개에서 47개로 늘었다. 지어낸 프로젝트 폴더로 시험했고 채점도 AI 가 했다. 영어 질문과 긴 실제 대화에서의 효과는 재지 않았다.

새 기능은 설치하면 켜진다. 끄려면 `/plugin configure sos@shiporsink` 에서 `evidence_check` 를 `false` 로 둔다. 옮길 것은 없고, 세 mod 는 그대로다.

「확인 생략」 바로 뒤에 「하지 마」나 「말고」 같은 거부하는 말이 오면 이제 잠긴 채로 둔다. 낱말로 떨어진 「안」도 거부로 읽으니, "확인 생략. 안 쓰는 파일 지워 줘"처럼 끊어 쓴다.

터미널에서 아래를 차례로 치고 새 창을 연다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
```

- **#164** `1235bc8` 빌드: sos 0.24.0
- **#163** `4f8c2ac` 기능: 답하기 전 근거 점검과 붙여 쓴 「확인생략」
  - 판단이나 추천을 묻는 글이면, 답하기 전에 최근 실행 기록, 예외, 다른 원인, 질문의 전제를 직접 확인하라고 알린다. 설정 `evidence_check`, 기본 켬
  - 되짚기 장치가 붙여 쓴 「확인생략」도 알아듣는다. 「확인 생략하지 마」처럼 바로 뒤에서 거부하거나 다른 세션의 메시지에 든 것은 승인으로 읽지 않는다

## 0.23.0 (2027-01-01)

작업 현황 패널에 두 가지가 더 나온다. 대화를 스스로 비우지 못했으면 그 이유가, 뒤에서 도는 일이 있으면 그 목록이 보인다. 옮길 것은 없다.

이유를 보려면 `sos-board` 와 `sos-continue` 를 함께 올린다. sos-marks 는 sos-board 와 버전만 맞췄고 내용은 그대로다. 휴대폰 앱에서 패널이 보이는지는 확인하지 않았다.

터미널에서 아래를 차례로 치고 새 창을 연다. 셋째 줄부터는 그 mod 를 깔아 둔 사람만 친다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
claude plugin update sos-continue@shiporsink
claude plugin update sos-board@shiporsink
claude plugin update sos-marks@shiporsink
```

- **#162** `8ef4815` 빌드: sos 0.23.0, sos-continue 0.6.0, sos-board·sos-marks 0.18.0
- **#161** `5a5e64d` 기능: 패널에 돌고 있는 일과 자동 비우기 상태 보이기
  - 사용량 막대 아래에 대화를 스스로 비울지, 비우지 못했으면 왜인지가 나온다. `sos-continue` mod 가 있어야 한다
  - 「돌고 있는 일」 묶음에 에이전트, 백그라운드 셸, 워크플로, 모니터, 예약이 나온다. 10분 동안 토큰이 그대로인 에이전트에는 표시가 붙는다
  - 셸 명령의 원문은 보이지 않는다

## 0.22.0 (2026-12-31)

원격 접속으로 글을 보내 일을 맡겨도 자동 이어 가기(`auto_continue`)가 스스로 대화를 비우고 이어 간다. 전에는 휴대폰 등에서 보낸 글의 턴이면 `/sos-clear` 를 직접 쳐 달라고 했다. 세션은 데스크톱 앱에서 돌고 있어야 한다. 옮길 것은 없고, sos-board 와 sos-marks 는 그대로다.

휴대폰으로 읽던 대화도 비워질 수 있다. 원하지 않으면 `auto_continue` 를 끈다. 비운 뒤에도 실제 원격 연결이 유지되는지는 아직 확인하지 않았다.

터미널에서 아래를 차례로 치고 새 창을 연다. 셋째 줄은 `sos-continue` 를 깔아 둔 사람만 친다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
claude plugin update sos-continue@shiporsink
```

- **#160** `203d355` 빌드: sos 0.22.0, sos-continue 0.5.0
- **#159** `e7ea6f2` 기능: 원격 접속으로 받은 글의 턴에서도 스스로 비운다
  - `auto_continue` 의 비우기 요청을 글이 원격 접속으로 왔다는 이유로 거절하지 않는다. 결정을 묻는 답, 도는 에이전트, 다른 예약이 있으면 전처럼 비우지 않는다
  - 비우기 요청을 확인하는 짧은 사이에 온 새 글도 비우기를 취소한다. 전에는 놓쳤다

## 0.21.5 (2026-12-31)

자동 이어 가기(`auto_continue`)를 켜 뒀는데도 Claude 가 `/sos-clear` 를 직접 쳐 달라고 하던 경우를 고쳤다. 비우기 요청에 다른 명령이 붙어 있으면 말없이 무시하던 것을, 단독으로 다시 실행하게 한다. 원격 접속으로 보낸 글의 턴은 전처럼 스스로 비우지 않는다. 옮길 것은 없고, sos-board 와 sos-marks 는 그대로다.

터미널에서 아래를 차례로 치고 새 창을 연다. 셋째 줄은 `sos-continue` 를 깔아 둔 사람만 친다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
claude plugin update sos-continue@shiporsink
```

- **#158** `7296405` 빌드: sos 0.21.5, sos-continue 0.4.1
- **#157** `c223741` 수정: 다른 명령이 붙은 비우기 요청이 조용히 무시되던 것
  - 요청 명령에 `; echo` 나 파이프가 붙으면 `sos-continue` mod 가 말없이 무시했다. 이제 「mod 재시도」 줄로 명령만 단독으로 다시 실행하게 한다. 붙은 명령을 접수하지는 않는다
  - 컨텍스트 가드, 요청 스크립트, 스텔스, 출력 스타일의 안내에 단독으로 실행하라고 적었다

## 0.21.4 (2026-12-30)

다른 기기에서 이미 열려 있는 세션으로 보낸 승인 기록이, 서명이 맞는데도 시작되지 않던 것을 고쳤다. 다른 기기에서 서명해 맡기는 일을 쓰면 일을 받는 기기를 모두 올린다. 옮길 것은 없고, mod 세 개는 그대로다.

터미널에서 아래를 차례로 치고 새 창을 연다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
```

- **#156** `d691ad1` 빌드: sos 0.21.4
- **#155** `35fc993` 수정: 다른 기기에서 온 승인 기록의 빈칸 처리
  - 다른 기기에서 열린 세션으로 보낸 글은 모든 줄 앞에 빈칸 두 개가 붙어, 서명이 맞는 승인 기록도 거부됐다. 모든 줄이 그럴 때만 두 칸을 떼고 확인한다
  - 세션 메시지의 여는 태그에 붙는 `from-session`, `hop-chain` 을 정식 모양과 순서로만 받는다

## 0.21.3 (2026-12-30)

바쁜 컴퓨터에서 보낸 글이 되짚기 장치의 시간 초과로 이유 없이 막히던 것을 고쳤다. 확인이 늦어지면 잠근 채로 글을 들여보내고 이유를 알린다. 다른 기기에서 서명해 맡기는 일을 쓰면 일을 받는 기기를 모두 올린다. 옮길 것은 없고, mod 세 개는 그대로다.

터미널에서 아래를 차례로 치고 새 창을 연다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
```

- **#154** `641abfa` 빌드: sos 0.21.3
- **#153** `fdb316d` 수정: 느린 글 판정이 이유 없이 막히던 것
  - 되짚기 글 훅의 제한을 5초에서 30초로 늘리고 안쪽에 20초 마감을 뒀다. 마감을 넘기면 잠근 채로 글을 들여보내고 이유를 알린다
  - 마감 안에 확인을 마친 서명만 쓴 것으로 적는다. 마감을 넘긴 서명은 같은 글을 다시 보내면 된다
  - 2초 넘게 걸린 판정은 플러그인 데이터 폴더의 `restate-gate.slow.log` 에 단계별 시간과 부하를 적는다. 글의 내용은 적지 않는다
- **#152** `21161cf` 수정: 로컬 CI 의 형식·타입·문서·Renovate 실패
  - `ruff format` 11개 파일, `mypy --strict` 14건, markdownlint 8건을 고쳤다. 동작은 그대로다
  - 800줄을 넘은 되짚기 파일 둘에서 `restate_approval.py`, `restate_loops.py` 를 떼어 냈다
  - `scripts/local-ci.sh` 의 Renovate 검사가 linked worktree 에서도 돈다

## 0.21.2 (2026-12-30)

잠가 둔 테스트와 완료 조건 파일을 특이하게 쓴 명령으로 바꾸면 잠금 훅이 놓치던 세 경우를 막았다. 옮길 것은 없다. 스텔스 중에 다른 명령이 넘겨준 패치(`cat p | git apply -`)는 이제 막히니, 패치를 파일로 저장해 넘긴다. mod 세 개는 그대로다.

터미널에서 아래를 차례로 치고 새 창을 연다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
```

- **#151** `c40a99a` 빌드: sos 0.21.2
- **#150** `9816679` 수정: 잠금 훅이 놓치던 쓰기 세 꼴을 막는다
  - `echo x > 잠긴파일>/dev/null` 처럼 기호를 붙여 쓴 출력, 명령 안에 적은 패치, 한글이거나 이어 붙인 경로로 쓰는 Python 을 판정한다(새 모듈 `sos_shell_pytext.py`)
  - 스텔스 중에 내용을 볼 수 없는 패치(`cat p | git apply -`)는 막는다. 패치를 파일로 저장해 `git apply <파일>` 로 넘기면 된다
  - 테스트 잠금은 잠긴 파일을 건드리지 않는 here-doc 패치를 이제 통과시킨다. `git diff --output=<파일>` 도 쓰기로 본다

## 0.21.1 (2026-12-29)

데스크톱 앱에서 「승인된 일은 끝까지」를 돌려 보며 찾은 문제 셋을 고쳤다. 앱이 보낸 세션 알림이 되짚기 장치를 잠그지 않고, 비운 뒤 훅이 남긴 기록이 PR 직전 검사를 막지 않고, 글 안에 `done.sh` 같은 이름이 있다고 명령이 막히지 않는다. 옮길 것은 없다. mod 세 개는 그대로다.

터미널에서 아래를 차례로 치고 새 창을 연다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
```

- **#149** `5f14823` 빌드: sos 0.21.1
- **#148** `0a571b8` 수정: 앱 시험이 찾은 문제 셋 (알림 글 잠금 · 훅 기록 파일 · 글 속 경로 차단)
  - 데스크톱 앱이 보낸 세션 알림만 온 글은 되짚기 장치의 상태를 바꾸지 않는다. 뒤에 사람이 쓴 말이 붙으면 그 말만으로 승인을 판정한다
  - 비운 뒤 훅이 남긴 `HANDOFF.md` 의 열린 작업 목록과 `.claude/sessions/` 기록은 ship 의 증거 검사와 머지 관문에서 「커밋하지 않은 변경」으로 세지 않는다
  - 스텔스 잠금 훅이 다른 파일에 쓰는 글 안의 `done.sh` 같은 이름만 보고 명령을 막지 않는다

## 0.21.0 (2026-12-29)

패널의 「승인된 일은 끝까지」(`run_to_done`) 스위치 하나로 스텔스와 자동 비우기가 함께 돈다. 문서를 승인하면 묻지 않고 시작한다. 대화가 차면 비우고, 새 대화가 같은 작업과 단계에서 이어 간다. 기본은 꺼짐이다.

어디까지 갈지는 승인하는 `SPEC.md` 머리에 적는다.

- `until: pr`: PR 까지. 작업이 하나일 때만 쓴다
- `until: merge`: 관문을 통과하면 머지까지
- `until: release`: 모두 머지한 뒤 `release_tag: v1.2.0` 처럼 적은 태그의 GitHub 릴리스까지. 원격의 기본 브랜치 기록이 없는 저장소는 `git remote set-head origin -a` 를 한 번 돌려야 시작한다

승인 문서가 없는 일도 스스로 비우는 `auto_continue` 스위치도 패널에 생겼다.

**옮기는 법**: 스텔스(`/sos:cycle --stealth`)로 돌릴 `SPEC.md` 머리에 `until:` 한 줄을 더한다. 지금처럼 머지까지 가려면 `until: merge` 다. 없으면 시작하지 않는다. 0.20.0 에서 `run_to_done` 을 쓰던 일은 `TC.md`·`DESIGN.md`·`done.sh.approved` 도 있어야 한다.

아직 확인하지 못한 것이 있다. 앱과 같은 방식으로 띄운 세션에서는 승인부터 PR 까지 갔지만, 데스크톱 앱 창에서 처음부터 끝까지 돌려 보지는 않았다. `until: release` 의 실제 GitHub 릴리스와 맥 앱도 확인하지 않았다.

터미널에서 아래를 차례로 치고 새 창을 연다. 셋째 줄부터는 그 mod 를 깔아 둔 사람만 친다. sos-marks 는 sos-board 와 버전만 맞췄고 내용은 그대로다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
claude plugin update sos-continue@shiporsink
claude plugin update sos-board@shiporsink
claude plugin update sos-marks@shiporsink
```

- **#147** `2443d07` 빌드: sos 0.21.0
  - 릴리스 리뷰에서 나온 문제를 고쳤다: 전에 쓴 태그로 끝나던 것, 사람이 멈춘 턴을 mod 가 잇던 것, 릴리스할 기본 브랜치를 이름으로 짐작하던 것, 한 줄 배열 아래의 승인 표시를 못 읽던 것
- **#146** `5ae7381` 기능: 승인된 일은 스위치 하나로 비우며 끝까지
  - `run_to_done` 이 스텔스를 시작하고, 대화가 차면 비운 뒤 새 대화가 같은 단계에서 이어 간다. 끝나는 곳은 `SPEC.md` 머리의 `until:`(`pr`·`merge`·`release`)이다
  - 옮기는 법: 스텔스로 돌릴 `SPEC.md` 머리에 `until: merge` 한 줄을 더한다. 0.20.0 에서 `SPEC.md` 와 `MEASURE.md` 만으로 `run_to_done` 을 쓰던 일은 `TC.md`·`DESIGN.md`·`done.sh.approved` 도 있어야 한다
  - 하위 에이전트의 보고를 사람의 글로 읽어 스텔스가 멈추던 것을 고쳤다
  - 패널에 `auto_continue` 스위치가 생겼다
  - 후속: 데스크톱 앱에서 처음부터 끝까지 확인(K10)
## 0.20.0 (2026-12-28)

설정 두 개가 생겼다. 둘 다 기본은 꺼짐이고, 작업 현황 패널의 설정 화면이나 `/plugin configure sos@shiporsink` 에서 켠다. 세션을 켜 두고 대화를 비우는 일은 `sos-continue` mod 가 한다. mod 없이 `run_to_done` 을 켜면 Claude 에게 다시 묻지 말라고 알리기만 하고, 비우기는 지금처럼 부탁한다.

- 「/clear 때 세션 켜 두기」(`keep_on_clear`): 데스크톱 앱에서 `/clear` 만 쳐도 세션이 꺼지지 않고, 새 대화가 저장된 열린 작업을 입력 없이 이어 간다
- 「승인된 일은 끝까지」(`run_to_done`): 스펙과 측정 기준을 승인한 일은 다시 묻지 않고, 완료 기준을 모두 통과할 때까지 대화를 비우며 이어 간다

아직 확인하지 못한 것이 있다. `keep_on_clear` 는 리눅스 앱에서 `/clear` 뒤 이어지는 것까지 확인했다. 켜 둔 동안 휴대폰 같은 원격에서 새 세션이 열리는지는 확인하지 않았으니, 열리지 않으면 이 설정을 끈다. 맥 앱에서는 확인하기 전까지 켜지 않는 것을 권한다. `run_to_done` 은 자동 시험만 통과했고, 앱에서 처음부터 끝까지 돌려 보지는 않았다.

터미널에서 아래를 차례로 치고 새 창을 연다. 셋째 줄부터는 그 mod 를 깔아 둔 사람만 친다. sos-marks 는 sos-board 와 버전만 맞췄고 내용은 그대로다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
claude plugin update sos-continue@shiporsink
claude plugin update sos-board@shiporsink
claude plugin update sos-marks@shiporsink
```

- **#145** `e7eeafb` 빌드: sos 0.20.0
  - `run_to_done` 만 켰을 때, 새 대화가 시작할 일에 승인된 기능의 것이 아닌 일이 섞여 있으면 비우지 않는다
- **#144** `45ecb3c` 기능: 승인된 일은 끝까지 이어 하는 설정 run_to_done 과 패널 스위치
  - 설정 `run_to_done`(기본 꺼짐). `docs/features/<이름>/` 의 `SPEC.md` 와 `MEASURE.md` 가 모두 승인됐고 측정 설계와 완료 기준요건 표가 있는 일만, 가드가 기준을 넘으면 비우고 이어 간다. 승인됐는지는 `sos_run_to_done.py` 가 판정한다
  - 작업 현황 패널의 설정 화면에 「승인된 일은 끝까지」와 「/clear 때 세션 켜 두기」 스위치가 생겼다
  - 후속: 앱에서 승인된 작은 일을 돌려 비운 횟수와 중간 질문 수를 센다(K4)
- **#143** `40a9039` 기능: 앱에서 /clear 만 쳐도 이어 가는 설정 keep_on_clear
  - 설정 `keep_on_clear`(기본 꺼짐)와 `keep_hours`(기본 8). 이어 할 일이 있는 세션은 mod `sos-continue` 가 백그라운드 `sleep` 을 하나 띄워 두어, 데스크톱 앱이 `/clear` 때 세션을 끄지 않는다
  - 리눅스 앱에서 확인했다. 후속: 원격에서 새 세션이 열리는지(K6), 작업이 8시간을 버티는지(T2), 맥 앱(K8)

## 0.19.1 (2026-12-28)

대화를 비운 뒤 다음 일거리가 안 보이던 두 가지를 고쳤다. 데스크톱 앱에서 자동 비우기(설정 `auto_continue`)가 늘 「데스크톱 앱이 아니다」로 거절되던 것과, 앱에서 `/clear` 를 친 뒤 `/reload-plugins` 같은 명령부터 치면 목록이 안 나오던 것이다.

앱에서 `/clear` 만 치고 아무것도 입력하지 않으면 앱이 세션을 켜지 않아서 목록이 저절로 나오지 않는다. 그때는 `/sos-clear` 를 쓴다. 맥 앱의 자동 비우기는 이 판으로 다시 확인한다.

터미널에서 아래를 차례로 치고 새 창을 연다. `sos-continue` 는 깔아 둔 사람만 셋째 줄을 친다. sos-board 와 sos-marks 는 바뀌지 않았다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
claude plugin update sos-continue@shiporsink
```

- **#142** `7e4e395` 수정: 비운 뒤 다음 일거리가 안 보이던 두 가지, sos 0.19.1
  - `sos-continue` 0.2.1: 화면 종류가 비어 있으면 실행 환경 값(`CLAUDE_CODE_ENTRYPOINT`)으로 데스크톱 앱을 알아본다. 거절할 때 읽은 값을 보인다
  - 새 훅 `resume_late.py`: 앱이 비운 뒤 첫 입력이 명령이면 새 대화를 깨워 목록을 보인다. 한 대화에 한 번만 준다
- **#141** `b671e42` 문서: 자동 비우기의 맥 확인 상태
- **#140** `3c86848` 수정: /sos-clear 가 없는 창에는 /clear 를 안내한다
  - `/sos-clear` 를 등록하지 못한 창에서 자동 비우기가 거절·취소·건너뛰어지면 `/clear` 를 알려 준다
  - 맥 앱에서도 `/sos-clear` 가 세션을 끄지 않는 것을 확인했다(2026-12-28, 0.19.0)

## 0.19.0 (2026-12-28)

대화를 비워도 세션이 꺼지지 않는 `/sos-clear` 가 생겼다. 새 대화가 저장된 열린 작업을 읽고 저절로 시작한다. 리눅스 앱에서 확인했고, 맥 앱에서는 아직 확인하지 않았다. 원래 `/clear` 는 그대로다.

일이 다 끝나도 세션을 보관할지 묻지 않는다. 위험 명령 가드는 `//dev/sda` 같은 경로도 막는다. 다른 기기에서 승인한 일을 서명으로 확인하는 설정 `orch_public_key` 도 들어갔고, 기본은 꺼짐이다.

터미널에서 아래를 차례로 치고 새 창을 연다. `sos-continue` 는 깔아 둔 사람만 셋째 줄을 친다. 처음이면 `/sos:mods install continue` 로 깐다. sos-board 와 sos-marks 는 바뀌지 않았다. `sos:setup` 으로 표준을 적용한 저장소는 훅을 다시 적용해야 그 저장소의 가드도 바뀐다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
claude plugin update sos-continue@shiporsink
```

- **#139** `cf5a64a` 빌드: sos 0.19.0, sos-continue 0.2.0
  - `orch_public_key` 를 켠 기기에서, 도구 호출 뒤에 읽을 수 없는 기록이 남은 세션을 쉬는 것으로 본다. 그래서 다른 세션의 메시지가 오면 잠근다
- **#138** `bd08b55` 수정: 디스크 가드와 잠금 판정의 틈, 세 자리 AC 번호
  - 위험 명령 가드가 `//dev/sda` 처럼 슬래시 두 개로 시작하는 디스크 경로도 막는다. `sos:setup` 으로 표준을 적용한 저장소는 훅을 다시 적용해야 바뀐다
  - `orch_public_key` 를 켠 기기에서, 앱 알림과 함께 온 다른 세션의 메시지도 쉬는 세션을 잠그고 스텔스를 멈춘다. 일하는 도중이면 그대로 둔다. 키가 없으면 달라지지 않는다
  - 완료 기준요건 검사가 `AC-100` 이상을 받는다
- **#137** `5d476b5` 기능: 일이 끝나도 세션 보관을 묻지 않기
  - 데스크톱 앱 지침은 일이 다 끝나면 세션을 보관할지 묻게 한다. 출력 스타일에 묻지도 권하지도 않는다는 규칙을 더했다. 사용자가 보관해 달라고 하면 그대로 한다
- **#136** `3fc935c` 기능: 세션을 켠 채 대화를 비우는 /sos-clear
  - 데스크톱 앱은 예약·`/loop`·백그라운드 작업이 없으면 `/clear` 때 세션을 끄고, 저장된 열린 작업이 저절로 이어지지 않는다. mod `sos-continue` 의 `/sos-clear` 는 세션을 켠 채 비운다. 원래 `/clear` 는 그대로다
  - 가드 알림과 출력 스타일은 mod 의 안내 줄이 있으면 `/clear` 대신 `/sos-clear` 를 부탁한다. 자동 비우기를 건너뛸 때의 안내도 `/sos-clear` 다
  - 시험용 mod `sos-clear-probe` 를 지웠다. 설치했던 사람은 `claude plugin uninstall sos-clear-probe@shiporsink`
  - 리눅스 앱에서 세션이 꺼지지 않는 것을 확인했다. 후속: 맥 앱 확인
- **#127** `1b4ceeb` 기능: 다른 기기에서 승인한 일의 서명 확인
  - 설정 `orch_public_key`(기본 빈 값 = 꺼짐)와 `hooks/orch_ticket.py`(새). 서명·문서·저장소·기기·만료·횟수가 맞는 기록이면 그 턴의 되짚기 잠금을 푼다. 추가 지시와 되살리기는 그 작업을 시작한 세션에서만 받는다
  - 키가 있으면 다른 세션의 메시지는 일하는 도중에는 잠금과 스텔스를 그대로 두고, 쉬는 세션이면 잠그고 스텔스를 멈춘다. 키가 없으면 #133 그대로다. 멈춘 스텔스는 서명으로 되살리지 않는다

## 0.18.0 (2026-12-28)

위험 명령 가드가 디스크를 통째로 지우는 명령을 막는다. `sudo` 가 앞에 붙어도, `--dry-run` 이 있어도 막는다. 몇몇 도구는 `--dry-run` 을 모른 척하고 그대로 지우기 때문이다. 이미지 파일을 다루는 명령과 디스크 조회는 그대로 통과한다.

터미널에서 아래를 차례로 치고 새 창을 연다. 두 mod(sos-board·sos-marks)는 바뀌지 않았다. `sos:setup` 으로 표준을 적용한 저장소는 훅을 다시 적용해야 그 저장소의 가드도 바뀐다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
```

- **#135** `6bcf4f7` 빌드: sos 0.18.0
- **#134** `78047c9` 기능: 위험 명령 가드가 디스크 지우기 명령을 막는다
  - `nvme sanitize`·`nvme format`·`blkdiscard`·`diskutil eraseDisk` 는 늘, `mkfs`·`wipefs`(지우는 옵션)·`shred`·`sgdisk --zap-all`·`dd of=` 는 대상이 디스크 장치일 때 막는다. `sudo` 나 `--dry-run` 이 있어도 같다
  - `sudo -nu root …` 처럼 옵션을 묶은 앞말 뒤의 명령도 본다. 폴더 재귀 삭제 같은 기존 판정에도 적용된다
  - 훅 파일이 10개가 됐다(`danger_disk.py`). 이미 `sos:setup` 을 한 저장소의 표준 가드는 훅을 다시 적용해야 바뀐다

## 0.17.0 (2026-12-27)

백엔드 파일을 바꾼 PR 을 ship 하면, PR 본문에 「백엔드 증거」 절이 붙는다. AC 시나리오마다 바꾸기 전과 후의 응답·DB 행·이벤트·바깥 HTTP 차이 표, 새로 생긴 의존 그림, 서비스 간 호출 그림이 들어가고, 스텔스 머지 관문이 이 절을 확인한다. 화면을 바꾼 PR 에는 눈으로 보는 화면 증거가 붙는다.

기능마다 「완료 기준요건」 표(기준요건·확인 명령·통과 기준)를 먼저 쓰고, `measure-check.py criteria --run` 이 결과를 채운 표를 PR 과 완료 보고에 낸다. 컨텍스트가 차면 열린 작업을 저장하고 비운 뒤 이어서 시작하는 자동 이어 가기가 생겼다(설정 `auto_continue`, 기본 끔, 새 mod `sos-continue` 필요, 맥 실제 확인 전). 저장·이어 하기 훅이 sos 에 들어와서, 개인 설정에 같은 훅이 있으면 sos 쪽이 물러난다.

두 mod(sos-board·sos-marks)는 0.15.0 이다. 이미 깔았으면 터미널에서 아래를 차례로 치고 새 창을 연다. 자동 이어 가기를 쓰려면 `/sos:mods install continue` 를 치고 설정 `auto_continue` 를 켠다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
claude plugin update sos-board@shiporsink
claude plugin update sos-marks@shiporsink
```

- **#122** `3239f12` 빌드: sos 0.17.0, 두 mod 0.15.0
- **#124** `e4c8842` 기능: 패널의 측정 열쇠말과 상세 화면 칸 (완료 측정 설계 Task 2)
  - `sos-board`: 열린 작업의 측정 열쇠말 다섯(`가설`·`기준선`·`판정`·`결과`·`측정 문서`)을 일의 칸으로 읽고 상세 화면에 보인다
- **#133** `39fc1e8` 기능: 컨텍스트 자동 이어 가기 (저장·이어 하기 훅·sos-continue mod·되짚기 장치)
  - 설정 `auto_continue`(기본 끔)·`resume_hooks`(기본 켬). 개인 저장·깨우기·첫 글·복구 훅을 sos 로 옮김(기기 표식, 보여 준 목록만 바꾸기). 새 mod `sos-continue` 가 가드 뒤 정확한 요청 명령을 받아 턴이 끝나면 `/clear` 를 한 번 실행. 되짚기 장치: 다른 세션 메시지는 잠금을 바꾸지 않고, 선택지 하나 고른 답은 승인(거절 선택지는 잠금). 맥 실제 확인 전이라 기본 끔
- **#132** `2ac4d70` 기능: 완료 기준요건 출력 (measure-check criteria·관문·출력 스타일)
  - `MEASURE.md` 「완료 기준요건」 절(기준요건·확인 명령·통과 기준)과 `measure-check.py criteria [--run]`: 명령을 셸 없이 저장소 루트에서 돌려 PASS·FAIL·MANUAL 표와 `CRITERIA 통과/전체` 를 낸다. spec 승인 묶음·ship PR 본문·스텔스 관문·완료 보고 알림이 이 표를 쓴다. 절이 없는 옛 문서는 알림만
- **#131** `d1aa9a0` 기능: 백엔드 증거 T5 — ship 연결 (본문 절·머지 관문·스킬 문서)
  - `sos_effects_pr.py`(새)·`sos_evidence_pr.py`: PR 본문 증거 영역에 `## 백엔드 증거` 절(효과 차이 표·의존 그림·트레이스 그림). 스텔스 머지 관문에 `effects`, `run` 이 남긴 기록 표시가 맞는 결과만 받는다. ship·cycle 스킬과 `references/backend-evidence.md`
- **#130** `01f1173` 기능: 백엔드 증거 T4 — 예시 템플릿 (Python·TypeScript·Kotlin)
  - `standards/common/testing-templates/effects/`(새): 효과 기록 스크립트 약속 README 와 Python(FastAPI)·TypeScript·Kotlin 예시. Testcontainers 로 DB·Kafka, WireMock 기록으로 바깥 호출, 버전은 `effects.sh` 한 곳에 renovate 주석과 함께
- **#129** `33db468` 기능: 백엔드 증거 T3 — 트레이스 그림 (sos_effects_trace)
  - `sos_effects_trace.py`(새): 시나리오가 `SOS_EFFECTS_SPANS` 에 쓴 OpenTelemetry 스팬으로 서비스 간 호출 Mermaid 시퀀스 그림을 AC 마다 효과 결과 `trace` 에 싣는다. 스팬 이름은 열쇠·인증 낱말부터 끝까지 가린다(D10). 없으면 「N/A: OpenTelemetry 없음」
- **#128** `419557c` 기능: 백엔드 증거 T2 — 의존 그래프 (sos_effects_deps)
  - `sos_effects_deps.py`·`sos_effects_deps_js.py`(새): 바꾸기 전·후 커밋에서 저장소 안 import(Python·TS/JS·Kotlin/Java)를 뽑아 새 의존만 강조한 Mermaid 그림을 효과 결과 `deps` 에 싣는다. 정적 근사라 놓치는 경우는 D9
- **#126** `b02d8b6` 기능: 백엔드 증거 T1 — 효과 기록 (sos_effects.py run)
  - `plugins/sos/scripts/sos_effects.py`·`sos_effects_diff.py`(새): 프로젝트의 `effects.sh` 를 바꾸기 전·후 커밋 사본에서 돌려 AC 시나리오마다 응답·DB 행·이벤트·바깥 HTTP 차이를 결과(검사 이름 `effects`)로 남긴다. 시각·ID 고정, 가림 뒤에만 디스크에 쓴다. 아직 ship 이 부르지 않는다(T5)
- **#125** `b78de72` 기능: 사람이 친 /clear 앞뒤를 기록하는 시험용 mod
  - `plugins/sos-clear-probe/`: 맥 앱에서 `/clear` 앞뒤 사건 시각을 기록하고, 설정 `arm_keepalive` 를 켜면 `/clear` 때 `[clear-keepalive]` 예약을 걸고 지운다. 시험 순서는 `docs/plans/2026-12-27_clear-이어하기-맥-시험.md`. 맥 시험 뒤 자동 비우기 요청 1~15번 스펙을 쓰고, 구현이 머지되면 이 mod 를 지운다
- **#123** `55c4310` 기능: 완료 측정 설계 sos 본체 (가설·기준선·판정·재측정)
  - `MEASURE.md` 와 `measure-check.py design|result|table`, 스텔스 시작·머지 관문의 측정 검사, ship 2단계의 결과 검사와 PR 표 「측정」 줄, 답 검사 훅(설정 `measure_check`, 기본 켬), 출력 스타일의 세 줄과 새 열쇠말. 패널 칸은 다음 PR
- **#121** `c9b803d` 수정: 없는 폴더로 cd 한 뒤 잠긴 시험을 고치던 틈
  - 실패한 셸 `cd` 의 원래 폴더를 `&&` 사슬이 끝나는 곳부터 판정 기준에 되살리고, 리다이렉션은 `git -C`·`env -C` 를 따르지 않은 셸 기준으로도 본다. `main` 에서도 새던 `cd x && make; rm tests/y`, `git -C x show > tests/y` 도 막혔다
- **#120** `1679c20` 기능: doctor gh 버전 안내와 PR 뒤 판정 도구 연결 안내 (화면 증거 T5)
  - `sos-doctor.py` 가 `gh` 2.99.0 미만이면 올리는 명령을 보인다. `references/verify-compound.md` 「PR 뒤 판정 도구와 잇기」. 쓰지 않던 `autopilot-flow.*` 그림 삭제. 화면 증거 PR 4 의 `done.sh` 19/19
- **#119** `a536de1` 기능: ship 증거 단계와 스텔스 관문 증거 검사 (화면 증거 T4)
  - ship 7단계 「증거」(겹침 8, PR 9), cycle 스텔스 2·5·6번, `sos_evidence.py gate`, 관문 `GATE_CHECKS` 에 `evidence`. 결과는 갈라진 지점(merge-base) 기준. 영상은 혼자 있는 `![..](./x.webm)` 줄로 써야 gh 가 재생기 주소로 바꾼다(AC-20 실측)
- **#118** `b3deb35` 기능: PR 본문 증거 영역 body·update·verify (화면 증거 T3)
  - `sos_evidence.py body|update|verify` 와 `sos_evidence_pr.py`. 파일마다 표식과 해시를 두고, 첫 대조 때 올린 주소를 고정해 바꿔치기와 옛 커밋 주소를 막는다. `run --preview-dir` 로 as-is 와 같은 너비에서 찍는다. 아직 ship 이 부르지 않는다(T4)
- **#117** `27a7ce7` 수정: Codex·agy 를 Claude Code 샌드박스 밖에서 돌리게 하기
  - 실행 규칙 `references/external-review.md` 를 두고, sos 에서 Codex·agy 를 부르는 여섯 곳이 모두 가리킨다. Codex 자기 샌드박스(`-s read-only`)는 그대로 둔다
  - 샌드박스 안에서는 리눅스가 `Read-only file system`, 맥이 `failed to initialize in-process app-server client: Operation not permitted` 로 멈춘다. 두 기기 모두 샌드박스 밖에서 정상으로 확인했다
  - 토론 스크립트(`sos-debate.py`)가 샌드박스 탓 실패와 로그인 실패에 다시 돌릴 방법을 붙이고, Codex 프롬프트를 표준 입력으로 넘긴다
- **#116** `f6cc271` 수정: 빠른 모드 Codex 리뷰가 긴 변경을 조용히 자르던 것
  - `HEAD` 기준 전체 변경(스테이징·미스테이징·새 파일)을 임시 파일로 두고 Codex 가 직접 읽는다. 잘리면 프롬프트와 결과에 알린다
  - bash·zsh·`set -e` 셸에서 돈다. 큰 새 파일과 일반 파일이 아닌 항목은 내용을 보내지 않고 건너뛴 것을 적는다

## 0.16.0 (2026-12-26)

대화를 비운 직후에도 남은 일이 보인다. 새 대화의 첫 답이 오기 전까지, 직전 대화가 저장한 열린 일이 작업 현황 패널 첫 화면의 「직전 대화가 남긴 일」 묶음에 나온다. 첫 답이 오면 이 대화의 일만 남는다.

두 mod(sos-board·sos-marks)는 0.14.0 이다. sos 자체는 버전만 올랐다. 이미 깔았으면 터미널에서 아래를 차례로 치고 새 창을 연다. 처음 깔면 `/sos:mods install board`, `/sos:mods install marks` 를 친 뒤 `/reload-plugins` 와 `/clear` 를 친다.

```bash
claude plugin marketplace update shiporsink
claude plugin update sos@shiporsink
claude plugin update sos-board@shiporsink
claude plugin update sos-marks@shiporsink
```

- **#115** `5392380` 빌드: sos 0.16.0, 두 mod 0.14.0
- **#114** `205d1e7` 기능: 첫 답 전 첫 화면에 직전 대화의 일 보이기
  - 대화를 비운 뒤 첫 답이 오기 전까지, 직전 대화가 `HANDOFF.md` 에 저장한 열린 일이 작업 현황 패널 첫 화면의 「직전 대화가 남긴 일」 묶음에 나온다. 첫 답이 오면 지금처럼 이 대화의 일만 남는다
  - 저장이 늦으면 바로 안 보일 수 있다. 첫 답 전 30초 동안 2초마다 다시 읽고, `/fold` 로 열 때도 읽는다

## 0.15.0 (2026-12-26)

출력 스타일의 열린 작업 규칙이 둘 늘었다. 일정이 있는 일은 줄 앞에 날짜와 시각을 24시간제로 함께 쓰고(`12-27 20:00 — …`), `무렵`·`이후`·`전` 으로 흐리지 않는다. 다른 기기에서 할 일은 열린 작업 목록 대신 인수인계 문서의 「다른 기기에서 할 일」 절에 기기별로 적는다.

쓰려면 sos 를 올린 뒤 `/reload-plugins` 를 치거나 새 창을 연다.

- **#113** `2775aef` 기능: 열린 작업의 시각과 다른 기기 일 규칙, sos 0.15.0
  - 날짜와 시각에 이르러야 `지금` 으로 올린다. 다른 기기 일은 가져와 저장된 것을 확인한 뒤 절에서 지운다

## 0.14.0 (2026-12-26)

작업 현황 패널이 넓어졌다. 첫 화면은 이 대화의 일만 보이고, 일을 누르면 정할 것·추천·이유 칸과 「진행」·「완료」 버튼이 있는 상세 화면이 열린다. 「작업 지도」 화면은 지난 대화까지 모아 일 사이의 연결을 그래프로 그린다. 출력 스타일은 열린 작업 줄 아래에 열쇠말 줄(`정할 것:`·`추천:`·`왜:`)을 쓰게 가르친다.

두 mod(sos-board·sos-marks)는 0.13.0 이다. 쓰려면 sos 를 올리고 `/sos:mods` 로 두 mod 를 다시 깐 뒤 `/reload-plugins` 를 치거나 새 창을 연다.

- **#112** `b8b4103` 빌드: sos 0.14.0, 두 mod 0.13.0 (패널 확장 T7)
  - 버전과 기록을 맞췄다. mod 폴더의 파일을 고치면 그 폴더를 적은 테스트가 골라지게 `test_changed.py` 를 고쳤다
- **#111** `f82bcf0` 기능: 작업 지도 그래프 (패널 확장 T6)
  - 「작업 지도」 가 대화별 카드와 연결선으로 그려진다. 터미널과 모바일은 나무 모양 글로 보인다. 서로를 기다리는 두 일은 선 하나로 두고 들여 쓰지 않는다
- **#110** `cd1a385` 기능: 상세 화면 칸과 진행·완료 버튼 (패널 확장 T5)
  - 일의 상세 화면에 정할 것, 추천, 이유 같은 칸이 상태 줄과 「지금 상태」 사이에 나오고, 그 아래 「진행」·「완료」 버튼이 붙는다
- **#109** `a2d4e2e` 기능: 네 제목의 설명 — 데스크톱 툴팁과 ⓘ (패널 확장 T4)
  - 「정해 줘」, 「이 대화에서 내가 할 일」, 「지금」, 「작업 지도」 에 설명이 붙는다. 데스크톱은 마우스를 올리면 뜨고, 그 밖의 화면은 제목 옆 `ⓘ` 로 펼친다. 문장은 어느 화면에서나 같다
- **#108** `4ad2cd9` 기능: 첫 화면은 이 대화의 일만, 작업 지도 화면 뼈대 (패널 확장 T3)
  - 첫 화면에는 이 대화의 일만 남고, 지난 대화가 저장한 일은 맨 아래 `작업 지도 · 지난 대화 N개 ›` 로 여는 「작업 지도」 화면으로 옮겼다. 「내 차례」 는 「이 대화에서 내가 할 일」 이 됐고, 정할 것을 기다리는 묶음이 위로 온다
- **#107** `49d1e3e` 기능: HANDOFF 세션 id 와 끝난 일 읽기 (패널 확장 T2)
  - 저장된 세션 절마다 세션 id 전체와 「끝난 일 (이 세션) N」 블록(완료 수와 이름)을 읽는다. 블록의 줄은 열린 일로 섞이지 않고, 끝난 일만 있는 절도 남긴다. 옛 한 덩어리 절은 전처럼 읽는다. 형식 문서 `plugins/sos-board/HANDOFF-FORMAT.md`
- **#106** `43c157e` 기능: 열린 작업 열쇠말 줄 읽기와 출력 스타일 (패널 확장 T1)
  - 번호 줄 아래 `정할 것:`·`추천:`·`왜:`·`뒤:`·`같은 일:` 줄을 패널이 그 일의 칸으로 읽는다. 열쇠말 줄이 없는 옛 목록은 그대로 읽힌다. 접힌 한 줄은 일의 수를 센다. 출력 스타일이 쓰는 법을 가르친다
  - 되짚기 장치는 `(결정 대기)` 줄 바로 아래 열쇠말 줄의 `추천:` 도 승인 표식으로 읽는다. 상태는 번호 줄의 괄호로만 보고, 빈 줄과 새 목록 제목에서 끊는다
- **#105** `7231d48` 리팩터: 작업 현황 패널 view.tsx 를 화면별 파일로 나누기 (패널 확장 T0)
  - 그리는 모습은 그대로다. `view.tsx` 478 → 98줄, `kit`·`list`·`detail`·`settings.tsx` 로 나눴다. 패널 확장 설계 문서(`docs/features/2026-12-24_board-task-map/`)도 들어갔다. mod 테스트 81 → 90개 통과
  - 후속: 리뷰 [제안] 2건(번호 없는 `TC-004-` 를 한 줄로 세는 것, 두 mod 폴더를 합쳐 세는 것)은 같은 판정 스크립트를 넓히는 T1 에서 고친다
- **#103** `3a761c1` 기능: 화면 증거 가림 (PR 4 T2)
  - `.sos-evidence.json` 의 `mask` 요소를 스크린샷과 영상에서 가린다. 가림이 한 프레임이라도 풀리면 그 영상은 버린다. 새 템플릿 `evidence-fixture.ts`
- **#104** `aaf5c1e` 수정: 맥에서 실패하던 셸 테스트 5개
  - 테스트만 고쳤다. BSD `sed -i` 문법과 `/var`·`/private/var` 경로 차이가 원인이다. 맥 셸 테스트 실패 5 → 0
- **#101** `0cf6db5` 기능: 화면 증거 찍기와 결과 기록 (PR 4 T1)

## 0.13.1 (2026-12-25)

테스트 잠금 훅이 긴 셸 명령을 이유 없이 막던 것을 고쳤다. 긴 글이 든 명령을 파일 이름으로 읽다가 `File name too long` 으로 멈추고, 테스트를 잠그지 않은 저장소에서도 명령을 막았다. 3.14 이전 Python 을 쓰는 컴퓨터에서 났다.

쓰려면 sos 를 올린 뒤 `/reload-plugins` 를 치거나 새 창을 연다.

- **#102** `4a3fb30` 빌드: sos 0.13.1 릴리스
- **#97** `c19bfb7` 수정: 잠금 훅이 긴 글을 판정하다 멈추던 것
  - 파일 이름이 될 수 없는 긴 낱말을 경로로 보지 않는다(3.14 이전 Python 의 「File name too long」). 잠금 상태 파일을 읽지 못하면 잠금 없음이 아니라 막는다. 구분자가 3만 5천 개인 글도 0.3초에 판정한다(전에는 12~13초, 훅 제한 10초). 새 모듈 `sos_fs.py`
  - 후속: `cd` 실패 뒤 원래 폴더 처리는 이 PR 에서 뺐다. 리뷰 [제안] 4건(테스트처럼 생긴 긴 이름 지나친 막음, 깊은 glob, 스텔스의 `Path.is_file`, root 에서 도는 T46)은 반영하지 않았다

## 0.13.0 (2026-12-24)

되짚기 장치가 승인 전 턴에서도 읽기만 하는 일을 덜 막는다. 비교만 하는 awk, 글자 그대로의 낱말을 도는 반복문, `CronList`, `claude plugin list`·`details` 가 통과하고, 정할 것 묶음 뒤 「둘다 고치자」 같은 답은 승인으로 읽는다. 다른 세션·CI 알림은 잠금 상태를 바꾸지 않는다.

작업 현황 패널은 진행 중(파란 ● 깜빡임), 정해 줘(주황 ? 깜빡임), 쉬는 중(회색 ●)을 색과 모양으로 가른다. 질문으로 끝나는 답도 「정해 줘」로 켜진다.

쓰려면 sos 를 올린 뒤 `/reload-plugins` 를 치거나 새 창을 연다. 패널은 `sos-board` mod 가 설치돼 있어야 보인다(`/sos:mods install board`).

- **#100** `4817a3a` 빌드: sos 0.13.0 릴리스
- **#99** `381caeb` 수정: 되짚기 장치가 잠긴 턴의 읽기와 선택지 답을 막던 것
  - 잠긴 턴에서 비교만 하는 awk, 글자 그대로의 낱말을 도는 반복문, `CronList`, `claude plugin list`·`details` 가 통과한다. 다른 세션·CI 알림은 잠금 상태를 바꾸지 않는다. 정할 것 묶음 뒤 「둘다 고치자」 같은 답은 승인이다(부정·물음·미루는 동사는 제외)
- **#98** `221f3a4` 기능: 작업 현황 패널 상태 셋(진행·정해 줘·쉼)을 색과 모양으로 구분
  - 진행 중 파란 ● 깜빡임, 정해 줘 주황 ? 깜빡임, 쉬는 중 회색 ● 고정. 질문으로 끝나는 답도 「정해 줘」로 켜진다(버튼 없음). sos-board·sos-marks 0.12.1

## 0.12.0 (2026-12-23)

Claude 화면을 바꾸는 mod 두 개를 따로 설치할 수 있다. `sos-board` 는 지금 하는 일과 열린 작업을 옆 패널에 보여 주고, `sos-marks` 는 답의 중요한 글자를 색으로 그린다. 설치하지 않으면 달라지는 것이 없다.

쓰려면 sos 를 올린 뒤 다음을 친다. Claude Code 2.1.348 과 2.1.353 에서 시험했다.

- `/sos:mods install board` 와 `/sos:mods install marks` 로 설치한다. `/sos:mods` 만 치면 상태가 나온다
- 설치하거나 켜고 끈 뒤에는 `/reload-plugins` 를 치거나 새 창을 연다. `marks` 는 그다음 `/clear` 도 해야 표시 규칙이 바뀐다
- 패널은 `/fold` 로 열고 닫는다. 패널을 띄울 수 없는 화면에서는 답 아래의 열린 작업 목록을 펼치고 접는다
- 색은 터미널과 데스크톱 앱에서 그린다. 모바일 앱에서는 색이나 글자로만 보일 수 있다
- 끄려면 `/sos:mods off board` 를 친다. 쌓인 기록은 남는다

- **#96** `54cca4c` 빌드: sos 0.12.0 릴리스
- **#95** `142d6d8` 기능: 화면 mod 두 개(sos-board·sos-marks)와 /sos:mods
  - `sos-board` 는 답의 맥락 줄과 열린 작업, 끝난 세션이 `HANDOFF.md` 에 저장한 열린 작업, 결정 기록을 옆 패널에 보여 준다. `sos-marks` 는 답의 강조 표시를 색으로 그린다. 따로 설치하고 `/sos:mods` 로 끄고 켠다
  - 패널의 답하기 버튼은 이름이 똑같은 선택지에만 추천을 붙인다. 추천 문구가 다르면 따로 버튼이 된다
  - 선택지에 없는 답은 `keep_own_words` 설정을 켤 때만 기록한다. 기록은 `~/.claude/plugins/store/` 에만 남는다
  - CI 에 Claude Code CLI 설치 단계(2.1.348)를 더했다. codex 리뷰 네 차례: [필수] 6 → 2 → 1 → 0

## 0.11.0 (2026-12-22)

세 가지가 바뀐다. 첫째, 표준을 적용하면 언어별 린터가 지원하는 범위에서 임시방편 주석과 사유 없는 억제 표시를 막는다(언어별 범위는 `standards/README.md` 「주석 기준」). 함께 깔리는 ast-grep 규칙으로 `sos:ship` 이 빈 `catch` 같은 코드도 막는다. 둘째, 조직 설정 파일의 내용이 빈 객체(`{}`)이면 관리 설정으로 보지 않아, 바뀐 sos 설정이 열린 창에 바로 적용된다. 셋째, 되짚기 장치가 잠근 턴에도 데스크톱 앱의 작업 목록과 다음 단계 상자를 그릴 수 있다.

표준을 다시 적용한 프로젝트가 할 일은 다음과 같다.

- ast-grep 0.51.4 이상을 깐다. 규칙이 있는데 ast-grep 이 없거나 낮으면 `sos:ship` 과 스텔스 머지 관문이 멈춘다
- 이미 `sgconfig.yml` 이 있었다면 `ruleDirs` 에 `lint-rules/rules` 를, `testConfigs` 에 `- testDir: lint-rules/rule-tests` 를 더한다. 앞의 것이 없으면 sos 규칙이 돌지 않고(적용할 때 경고가 나온다), 뒤의 것이 없으면 sos 규칙의 시험만 빠진다
- TypeScript 는 개발 의존성 `@eslint-community/eslint-plugin-eslint-comments` 4.8.1 을 더하고, Ruby 는 RuboCop 을 1.92 이상으로 올린다
- `TODO` 류 주석을 검사하는 언어(Rust·Ruby 빼고)에서는 이미 있던 주석도 린터에 걸리니 그 주석부터 정리한다

- **#94** `22f1898` 빌드: sos 0.11.0 릴리스
- **#93** `06e974c` 수정: 잠긴 턴에도 앱 작업 목록·다음 단계 도구 허용
  - 되짚기 장치가 잠긴 턴에 데스크톱 앱의 `mcp__ccd_turn__update_plan`·`wrap_up` 까지 막아, 승인을 구하는 턴에 다음 단계 상자가 그려지지 않았다. 두 도구만 정확한 이름으로 연다. 같은 이름 아래 다른 도구와 다른 앱 도구는 그대로 막힌다
  - `test-restate-gate.sh` 1195개 실패 0. 리뷰 1차 [필수] 0건(접두사 대신 정확한 이름 제안 반영), agy 2차 [필수] 0건
- **#92** `b9d66bd` 기능: ast-grep 린트 규칙 자리와 승격 고리 (계획 PR 3)
  - 표준을 적용하면 모든 레벨에 `sgconfig.yml` 과 `lint-rules/` 가 깔린다. 규칙 8개가 언어 7개의 빈 `catch` 와 Python 의 `except: pass` 를 막고, 규칙마다 고치는 법(`note`)이 나온다. `--only lint-rules` 로 따로 깔 수 있다
  - `sos:ship` 1단계와 스텔스 머지 관문이 `lint-rules-check.py` 로 그 커밋의 파일을 검사한다. 규칙이 있으면 ast-grep 0.51.4 이상이 필요하고, 없으면 설치 명령을 낸다. 규칙이 없으면 N/A
  - 같은 학습이 두 PR 에서 나오면 `sos_learning.py` 가 `docs/solutions/LINT-CANDIDATES.md` 에 규칙 후보를 한 번 올린다. 규칙은 사람이 승인한 뒤 별도 PR 에서 만든다
  - `sos:doctor` 에 ast-grep(선택), CI 템플릿 `ci-lint-rules.yml`. codex 리뷰 1차 [필수] 1건 반영, 2차 [필수] 0건
- **#90** `e84e89f` 수정: 빈 조직 설정 파일을 관리 설정으로 보지 않음
  - 0.10.0 은 조직 설정이 없어도 `remote-settings.json` 이 있기만 하면(내용 `{}`) 관리 설정으로 봐서, 바뀐 설정을 열린 창에 바로 적용하지 않았다. 공백을 뺀 내용이 정확히 `{}` 면 정책 없음으로 본다
  - 실제 창에서 확인했다: 기준을 5% 로 바꾸면 다음 글에 알림, 60% 로 올리면 멈춤. `test-live-options.sh` 89개. codex 리뷰 세 번, 마지막 [필수] 0건
- **#87** `cd6a30a` 기능: 언어별 린터가 임시방편·억제 주석을 막게 설정
  - 언어 10개 템플릿이 `TODO`·`FIXME` 류 주석, 대상이나 사유가 없는 억제, 쓸모없는 억제를 막는다. 언어별로 막는 칸과 통과하는 형식은 `standards/README.md` 「주석 기준」. 이미 있던 주석도 걸린다
  - TypeScript 는 개발 의존성 `@eslint-community/eslint-plugin-eslint-comments` 4.8.1 이 늘고, Ruby 는 RuboCop 1.92 이상이 필요하다
  - Java 로컬 훅 `checkstyle`·`google-java-format`·`spotbugs` 가 셸 문법 오류로 항상 실패하던 것을 고쳤다. Dart 템플릿에서 현재 SDK 에 없는 규칙을 지웠다
  - 나쁜 예시 60개 가운데 막는 수 13 → 60(리뷰 뒤 늘려 64/64), 좋은 예시 26/26. codex 리뷰 두 번, 마지막 [필수] 0건. 머지 전 검사: 셸 26개, bats 451개 실패 0(19개 건너뜀)
  - 후속: 주석 검사의 빈틈(Ruby `disable all`, Dart `type=lint`, Rust·Ruby `TODO`, 따옴표가 겹친 셸 줄 뒤의 오탐), 계획의 PR 3

## 0.10.0 (2026-12-20)

두 가지가 바뀐다. 첫째, sos 설정을 바꾸면 이미 열려 있는 창에도 다음 글부터 적용된다. `danger_guard` 를 끄는 것만 새로 연 창부터 적용된다. 둘째, `sos:ship` 이 새로 더한 줄의 임시방편 주석과 사유 없는 억제 표시를 막는다. 꼭 필요한 예외는 `docs/COMMENT-LEDGER.md` 에서 사람이 승인한다.

- **#89** `2236a20` 빌드: sos 0.10.0 릴리스
- **#88** `bb75dfd` 수정: 열린 창의 훅도 바뀐 설정을 바로 따르게 함
  - 훅이 실행될 때마다 사용자 `settings.json` 의 옵션을 읽는다. 파일을 읽지 못하거나 `jq` 가 없거나 조직의 관리 설정이 있으면 창을 열 때 받은 값을 쓴다
  - `danger_guard` 는 켜면 바로, 끄면 새로 연 창부터 적용된다. `stealth_deny`·`stealth_wait_ci` 는 창을 열 때 받은 값만 쓴다. 실행 중인 AI 가 파일을 고쳐 가드를 스스로 풀지 못하게 하려는 것이다
  - 새 검사 `test-live-options.sh` 69개. codex 리뷰 네 번, 마지막 [필수] 0건. 머지 전 전체 검사에서 새로 생긴 실패 0(main 에 있던 `test-stealth.sh` 2건과 bats 4건은 그대로)
  - 후속 제안: `restate_gate` 를 한 턴 안에서 껐다 켤 때 앞 요청의 잠금 상태가 이어지는 것, `decision_mode` 값 안의 줄바꿈 처리 차이
- **#86** `03eb0b0` 기능: 임시방편·억제 주석을 막는 주석 검사
  - 새 검사 `comment-check.py`. 새로 더한 줄에서 임시방편 낱말이 든 주석과, 대상 규칙이나 사유가 없는 억제 표시를 막는다. `sos:ship` 5단계에 들어가고 뒤 단계 번호가 하나씩 밀린다
  - 예외는 `docs/COMMENT-LEDGER.md` 에서 사람이 승인한다. 잠금 훅이 승인 칸을 지킨다
  - 검사 결과를 HEAD 와 기준 커밋별로 남긴다(`sos_results.py`). 스텔스 머지 관문이 주석 검사와 겹침 검사를 직접 다시 돌린다
  - codex 적대 리뷰 네 번([필수] 11건 반영, 마지막 0건). 머지 전 검사: 셸 25개, bats 439개 실패 0(58개 건너뜀)
  - 후속: 언어별 린터 설정(계획의 PR 2)

## 0.9.0 (2026-12-18)

기본 동작이 바뀐다. 사용자가 정할 것이 여럿이면 Claude 가 한 답에 하나씩 묻고, 남은 결정은 열린 작업에 「결정 대기」로 남긴다. 예전처럼 한 답에 모두 받으려면 `/plugin configure sos@shiporsink` 에서 `decision_mode` 를 `batch` 로 바꾼다. `sos:grill` 캐묻기는 지금처럼 `grill_mode` 를 따른다.

- **#85** `0bc8f8e` 빌드: sos 0.9.0 릴리스
- **#84** `47ad8bc` 기능: 정할 것을 한 답에 하나씩 묻는 decision_mode 설정
  - 새 설정 `decision_mode`(`one`·`batch`, 기본 `one`). 새 훅 `decision-mode.sh` 가 글마다 지금 값을 Claude 에게 알린다. 비었거나 두 값 밖이면 `one`, `claude -p` 같은 비대화형 실행은 `batch`
  - `one` 에서 한 답에 묶음이 둘 이상이면 묶음 모양 검사가 알린다. 줄 맨 앞의 「내 추천은」만, 코드 블록 밖에서만 센다
  - codex 리뷰 두 번(1차 [필수] 1건 반영, 2차 [필수] 0건). 머지 전 검사: 셸 24개, bats 439/439

## 0.8.0 (2026-12-11)

되짚기 장치를 영어로도 승인한다. yes·ok·good·go ahead 같은 말로 풀리고, no·wait·but 같은 부정이 섞이면 잠긴다. 한글 승인 말에 어·그래·그러자를 더했고, 글을 `skip restate`·`skip approval` 로 시작하면 「확인 생략」과 같다. 설정을 바꿀 필요는 없다.

- **#83** `30e4c90` 빌드: sos 0.8.0 릴리스
- **#82** `732b065` 기능: 되짚기 장치에 영어 승인 말 추가
  - 영어 승인 말(yes·ok·good·lgtm·go ahead·sounds good·as recommended 등)을 받고, no·wait·but 같은 영어 부정이 섞이면 잠근다. 승인 판정은 대소문자를 가리지 않는다(바꾼 `approval_words` 포함)
  - 한글 승인 말에 어·그래·그러자를 더했다. 원래 받던 dmd·승인해·tmddls 를 목록에 보이게 적었다
  - 글을 `skip restate`·`skip approval` 로 시작하면 「확인 생략」과 같다. 글 맨 앞에서 그 말을 설명만 하는 글도 풀리는 것은 받아들인 한계다(README)
  - 내장 목록 `BUILTIN_WORDS` 가 정본이다. 목록의 말이 모두 실제로 승인되는지, `plugin.json`·README 의 목록이 같은지 시험이 본다. codex 리뷰 세 번(1·2차 [필수] 반영, 3차는 한계로 적고 멈춤). 머지 전 검사: 셸 23개, bats 439/439, 되짚기 시험 1148건

## 0.7.1 (2026-12-10)

고치기 셋: 위험 명령 가드가 놓친 꼴 27가지(PR 머지·닫기와 함께 지우는 보호 브랜치를 조회해 막음, `busybox`·`$SHELL`·`<<<`·붙은 리다이렉트 등), 잠긴 턴의 읽기 목록(git tag 목록·merge-base·base64), 되짚기 장치가 「~하자」로 끝나는 다른 지시를 승인으로 받던 결함. 표준을 깐 프로젝트는 `sos:setup` 을 다시 돌리면 새 판정 파일 `danger_gh.py` 가 깔린다.

- **#81** `c56ea6b` 빌드: sos 0.7.1 릴리스
- **#80** `953a7fd` 수정: 위험 명령 가드가 놓친 꼴 27가지를 막음
  - `gh pr merge/close --delete-branch` 는 지울 head 브랜치를 `gh pr view` 로 5초 안에 조회해, 보호 브랜치이거나 조회할 수 없으면(실패, 시간 초과, 변수 선택자·repo, `GH_REPO`·`GH_HOST`, `xargs`) 막는다. 새 판정 파일 `danger_gh.py` 를 `sos:setup` 이 함께 깐다(훅 9개)
  - `busybox`·`toybox`, `$SHELL -c`, 셸이 받는 `<<<` 글, 붙은 리다이렉트(`sh>/tmp/log`, `bash<<<…`), 받은 파일을 `cat` 으로 `| sh`, `bash -euo pipefail` 의 값, `~/.claude` 의 references·_references·scripts 폴더, `gh issue edit -l ai-ready` 를 막는다. ssh heredoc, 스크립트를 쓰고 실행, `(( ))` 뒤 `<<` 는 한계로 적었다. `cd ~/.claude && find . -mtime +30 -delete` 는 계속 막는다
  - agy 리뷰 세 번(1차 [필수] 4건, 2차 2건, 3차 1건, 3차를 마지막으로 정함). 가드 시험 1100건, 개인 가드 옛 시험 실패 37 → 11(모두 의도된 차이)
- **#79** `3ea88d3` 수정: 잠긴 턴의 읽기 목록에 git tag 목록·merge-base·base64
  - 되짚기 장치가 잠긴 턴에서 `git tag --list`(목록 옵션만), `git merge-base`, `base64 -d` 를 통과시킨다. 태그 만들기·지우기, `base64 -o`(BSD), 값에 `signature` 가 든 `--format`·`--sort`(gpg 실행)는 막는다
  - agy 리뷰 세 번(1차 [필수] 2건, 2차 1건, 3차 0건). 되짚기 시험 1037건
- **#78** `0a80c57` 수정: 되짚기 장치가 「~하자」로 끝나는 다른 지시를 승인으로 받음
  - 승인하는 「~자」 말을 정해진 목록(하자·진행하자·시작하자·만들자·가자)으로 좁혔다. 「진행안하자」「중지하자」「생략하자」「롤백하자」「skip하자」는 이제 잠금을 풀지 않는다. 「커밋하자」처럼 목록에 없는 말도 잠긴 채로 남는다
  - 「만들자」「가자」와 이어서·계속·이대로 뒤의 하자·시작하자·가자·만들자는 승인이다
  - agy 리뷰 두 번(1차 [필수] 1건, 2차 0건). 되짚기 시험 978건

## 0.7.0 (2026-12-10)

새 기능 다섯 가지: 위험 명령 가드(`danger_guard`), 대화 훅 셋(`confusion_watch`·`confusion_words`·`cycle_suggest`·`merge_docs_reminder`), `/sos:help` 스킬 추천과 `/sos:eval` LLM 기능 평가, `sos:setup` 첫 단계의 `CLAUDE.md`·`HANDOFF.md` 만들기, `sos:ship` 푸시 전 겹침 검사(`stale-branch.sh`). README 「필요한 단계만 실행」·「기본으로 켜지는 대화 기능과 끄는 법」 절.

- **#77** `be5c6ce` 빌드: sos 0.7.0 릴리스
  - `plugin.json` 0.7.0, README 에 `danger_guard` 줄, `sos:help`·`sos:eval`, setup 첫 단계, ship 겹침 검사, 어렵다는 말 집계 명령. 머지 전 bats 439/439, 셸 시험 전부, `release.bats` 4/4, 공개 저장소 검사 0건. agy 리뷰 필수 0건. 태그 `v0.7.0` 과 GitHub 릴리스는 따로 승인받는다
- **#76** `453cb27` 기능: ship 푸시 전 겹침 검사와 스텔스 경계 (0.7.0 PR 4)
  - 새 `scripts/stale-branch.sh`: 브랜치가 갈라진 뒤 기본 브랜치에서도 바뀐 파일이 있으면 exit 1, 검사할 수 없으면 exit 0 과 stderr 의 `건너뜀:` 이유. 이름 바꾸기의 옛 경로와 한글 이름도 본다. `--base` 가 없으면 `origin/HEAD` 부터 찾는다
  - `sos:ship` 6단계: 푸시 직전 겹침 검사. 겹치면 rebase(이미 푸시했으면 merge)하고 리뷰까지 1~5단계와 겹침 검사를 다시 통과해야 푸시한다. 충돌이면 `--abort` 로 되돌린다
  - 스텔스: 그 충돌은 작업 실패다. 훅이 막지 못하는 경계 셋(밖에서 온 글 실행, 검증 안 된 MCP, 자율 승인 라벨)을 cycle 절과 Stop 훅 안내에 넣었다
  - agy 리뷰 두 번(1차 [필수] 5건, 2차 0건). 겹침 시험 42건, 실제 세션에서 겹친 브랜치를 rebase 해 양쪽 줄이 모두 남는 것을 확인
- **#75** `16baf14` 기능: sos:help·sos:eval 스킬과 setup 첫 단계 (0.7.0 PR 3)
  - `/sos:help` 는 지금 단계에 맞는 sos 스킬·기본 에이전트를 1~3개 추천하고, `/sos:eval` 은 LLM 기능의 골든셋을 돌려 실패 유형별 건수를 보고한다. 표준 규칙 `ai-eval-harness.md` 가 `/sos:eval` 을 가리킨다
  - 레벨 적용 첫 단계가 `CLAUDE.md`·`HANDOFF.md`·`docs/adr`·`docs/features` 를 없을 때만 만들고 manifest 에 넣지 않는다. slim 은 새 개요 틀 `PROJECT_CLAUDE_MD_TEMPLATE.md` 를 쓴다. 템플릿 단계는 두 파일을 `--pick` 으로 고를 때만 복사하고, 예전 sos 가 manifest 에 남긴 두 줄은 다음 적용 때 지운다
  - agy 리뷰 세 번(1차 [필수] 1건, 2차 1건, 3차 0건). 셋업 시험 46건, bats 439개와 셸 시험 전부 통과
- **#74** `137548e` 기능: 대화 훅 셋 — 어렵다는 말 감지·사이클 제안·머지 뒤 기록 알림 (0.7.0 PR 2)
  - 새 설정 `confusion_watch`·`confusion_words`·`cycle_suggest`·`merge_docs_reminder`(기본 켬). 셋 다 막지 않고 오류에도 조용히 통과한다
  - 머지 뒤 알림은 위험 명령 가드의 셸 분석기로 명령을 읽는다. 여기 문서·주석 속 글은 데이터로 보고, 분석기가 확신하지 못하면 조용히 있는다
  - 어렵다는 말 기록에는 잡힌 말만 남기고 글 원문은 남기지 않는다. 백그라운드 알림(`<task-notification>`)에는 두 훅 모두 반응하지 않는다
  - agy 리뷰 세 번(1차 [필수] 6건, 2차 2건, 3차 0건). 시험 185건, 실제 세션에서 세 훅의 훅 응답 기록 확인
- **#72** `e0b28f8` 문서: 열린 작업 목록을 날짜순으로 정렬
  - 출력 스타일의 열린 작업을 상태별 묶음 대신 할 때가 이른 순서로 놓는다. 줄 앞에 `지금`·날짜·조건·`날짜 없음` 을 쓰고, 상태 괄호는 할 일 바로 뒤, 덧붙임은 괄호 뒤 ` — ` 로
  - `tests/test-output-style.sh` O7 이 규칙, 상태 여섯 가지, 순서(지금 → 날짜 → 조건 → 날짜 없음), 이어하기 줄을 본다. 날짜끼리 순서와 번호 연속은 보지 않는다
  - 독립 리뷰 두 번(1차 [필수] 1건 반영, 2차 0건). 전체 검사의 dart 3·셸 린트 1·스텔스 셸 2 실패는 main `1550ff1` 에서도 같은 맥에서 난다
- **#73** `a966b86` 수정: 되짚기 장치가 「이어서 진행해」를 승인으로 받음
  - 「이어서」·「계속」·「이대로」 바로 뒤의 진행해·진행하자를 한 승인 말로 본다. 다른 말이 섞이면 그대로 잠긴다
  - 리뷰 [필수] 1건(「계속 진행안하자」처럼 `\S*하자` 에 걸리는 낱말이 풀리던 틈)을 고쳤다. 되짚기 시험 931건
- **#71** `245cb88` 기능: 위험 명령 가드를 표준과 플러그인 훅에 합침 (0.7.0 PR 1)
  - 원격 코드 실행, 보호 브랜치 삭제, 보호 폴더 삭제, `ai-ready` 라벨 붙이기를 같은 판정 코드(`danger.py`·`danger_read.py`·`danger_paths.py`)로 막는다. 표준을 깐 저장소는 기존 가드가, 깔지 않은 저장소는 새 플러그인 훅(설정 `danger_guard`, 기본 켬)이 부른다. 받은 코드 실행만 사람이 보는 대화에서 묻는다
  - 독립 리뷰 다섯 번(우회 26·19·11개 등)을 반영했다. 가드 시험 924건
  - 큰 여기 문서 판정이 수십 초 걸리던 문제를 고쳤다(`hooklib.tokens_of`, 1.6 MB 41초 → 5초 안). 다른 훅도 같이 빨라진다
  - 받아들인 한계: 문자열로 읽는 가드라, 일부러 숨긴 꼴은 언제나 새로 나온다. 실수로 칠 법한 꼴만 반드시 막고, 숨긴 꼴은 싸면 막거나 `danger.py` 설명에 한계로 적는다. 브랜치는 서버 보호가, 폴더는 샌드박스가 진짜 장치다

## 0.6.0 (2026-12-09)

새 기능 다섯 가지: `sos:grill` 캐묻기(`grill_mode`), `/sos:doctor` 도구 점검, 화면·문구를 바꾸기 전의 시안 먼저, 사람 없이 PR·머지까지 가는 스텔스(`/sos:cycle --stealth`, `stealth_deny`·`stealth_wait_ci`), 스텔스 자동 압축과 넘겨받기(`sos-stealth.sh`, `stealth_compact_pct`). README 「캐묻기」·「시안 먼저」·「스텔스」 절.

- **#70** `aa545bc` 빌드: sos 0.6.0 릴리스
  - `plugin.json` 0.6.0, README 「시안 먼저」·「스텔스」 절과 스텔스 설정 셋. 머지 전에 시험 설정 실제 세션으로 PR 1·3·4·5 판정(모두 채택, PR 3 은 #69 뒤), bats 439/439, 셸 시험 20개 통과. CI 는 멈춘 동안이라 로컬 검사로 대신했다. 태그 `v0.6.0` 과 GitHub 릴리스는 2026-12-09 에 만들었다
- **#69** `d12df49` 수정: quick 경로에서도 시안 먼저 (0.6.0 PR 3 판정 실패 수정)
  - 릴리스 전 실제 세션에서 quick 모드가 시안 없이 화면을 고쳤다. 규칙을 cycle 「공통 원칙」 7번과 quick 줄, `sos:done` 에 두고, 다른 질문에 대한 승인은 시안 컨펌이 아니라고 적었다. 스텔스는 묻지 않고 결정자가 고른다. PR 1·3 판정 채택(계획서 「진행 기록」)
- **#68** `5cee566` 기능: 터미널이 닫힌 스텔스를 사람이 골라 넘겨받기
  - 터미널이 닫혀 끊긴 세션에 묶인 스텔스를, 스텔스가 돌던 자리(시작 브랜치나 그 작업 폴더)의 새 세션이 첫 글에 한 번 알린다. 사람이 「이어서 진행」이나 `sos-stealth.sh` 로 고르면 넘겨받는다. 스스로 다시 가는 길은 없다(2026-12-09 사용자 결정). `claude --resume` 은 세션 번호를 유지한다
- **#67** `3418654` 기능: 스텔스 60% 자동 압축 (0.6.0 PR 5)
  - `sos-stealth.sh` 로 연 세션에만 자동 압축을 켜고 `stealth_compact_pct`(기본 60, 1M 모델은 1M 기준)에서 압축한다. 압축 직전 훅이 상태 옆 `COMPACT.md` 와 요약 지시를, 직후 훅이 압축 기록·STATE.md·마지막 결정을 다시 넣는다. 멈춘 스텔스면 이어 가라고 하지 않는다. 스텔스 중에는 컨텍스트 가드가 알리지 않는다
  - 실제 세션 판정 채택(계획서 「진행 기록」). 아주 큰 파일을 통째로 읽어 압축이 헛돌면 Claude Code 가 세션을 세우고 스텔스는 멈춤 표시 없이 선다 — 사람이 「이어서 진행」으로 잇는다
- **#66** `5fc9b15` 문서: sos 0.7.0 계획 (개인 설정에서 옮길 기능 9개)
  - 0.6.0 과 따로 0.7.0 으로 낸다. 위험 명령 가드 합치기, 대화 훅 셋, 스킬 셋, ship 푸시 전 겹침 검사와 스텔스 경계, 릴리스 PR. 결정 D1~D11 은 캐묻기로 정해 승인됐다
- **#65** `ef2bbaf` 기능: 되짚기 장치가 git grep·reflog·range-diff 를 읽기로 받기
  - 잠긴 턴에 `git grep`(페이저 `-O`·`--open-files-in-pager` 는 막음), `git reflog` 보기(허용 목록: `show`·`list`·`exists`·`HEAD`·`@{}`·경로 꼴 ref, `reflog --all expire` 같은 옵션 선행 쓰기는 막음), `git range-diff` 를 받는다. `git remote -v` 는 이미 받고 있었다
  - 출력 스타일: `/clear` 뒤에 이어 갈 일은 열린 작업에 `(진행 중)` 과 「`/clear` 뒤에 시작」을 같은 줄에 적는다
- **#64** `de6cda7` 수정: cycle 스텔스의 sos 위치를 스킬 Base directory 로 찾기
  - F1: cycle 스킬이 `<sos>` 를 `ls -d ~/.claude/plugins/cache/*/sos/*/ | tail -1` 로 찾아 `CLAUDE_CONFIG_DIR` 를 무시하고 글자 순으로 판을 골랐다(0.9.0 > 0.10.0). 다른 스킬처럼 Base directory 두 단계 위를 쓰고, 모든 스크립트 명령을 따옴표로 묶었다. `standards/README.md` 의 손 명령도 `CLAUDE_CONFIG_DIR` 를 따른다
- **#63** `b5b7013` 문서: PR 4 스텔스 실제 세션 판정 기록 (채택)
  - 비공개 시험 저장소에서 작업 둘(성공 하나, 실패 하나)로 판정 기준 다섯 가지가 모두 맞았다. 새 결함 F1(cycle 스킬의 sos 위치 찾기가 `CLAUDE_CONFIG_DIR` 를 무시)을 계획서 「진행 기록」에 적었다
- **#62** `4e8e7be` 수정: 스텔스 작업이 여럿일 때 작업별 AC 로 판정
  - 기능 하나를 작업 여러 개로 나눠 머지할 때 마지막 작업 말고는 머지할 수 없던 결함(머지 관문·`sos:done` 루프·`sos:ship` 이 `done.sh` 전체 exit 0 을 요구, 두 번째 작업은 동결에서도 멈춤)을 고쳤다. PR 4 실제 세션 판정을 준비하다 찾았다
  - `sos_stealth.py start --task T1:제목:AC-01,AC-02` 로 작업마다 AC 를 적는다(옮기는 법: 스텔스를 새로 시작할 때 AC 를 붙인다. 이미 돌고 있는 옛 상태는 예전처럼 `done.sh` 전체로 판정). 새 `done-check` 와 머지 관문은 머지한 작업 + 지금 작업의 AC 만 PASS 를 요구하고, ERROR·DONE 줄 없음·FAIL 없는 exit 1 은 고장으로 막는다. `freeze` 는 같은 사본이 있으면 통과한다
  - agy 리뷰 [필수] 3건(같은 AC 덮어쓰기 우회, 빈 범위 통과, cycle 문구) 반영, 재리뷰 [필수] 0건. 새 시험 `tests/test-stealth-scope.sh` 54개, bats 439/439
- **#61** `06c128b` 기능: 바뀐 파일과 관련된 테스트만 돌리는 test_changed.py
  - `references/implement-tdd.md`: RED·GREEN 은 새 테스트와 바꿀 코드에 닿는 테스트만 돌린다. `references/quick-mode.md`: 반복마다 전체를 돌리지 않고 Ship 검증 묶음이 한 번. 전체 테스트는 `sos:ship`·`sos:regress` 가 PR 직전에 돈다
  - 이 저장소: `scripts/test_changed.py`(바뀐 파일 이름을 언급하는 테스트, 직접·간접 importer 의 테스트, 표준 언어 bats, 바뀐 `.md` 의 markdownlint). CLAUDE.md 에 「고치는 동안 선택 실행, 머지 직전 전체 한 번」과 「리뷰는 PR 마다 한 번, [필수] 가 있을 때만 고친 부분 재리뷰」(2026-12-08 사용자 결정). 이 PR 기준 검사 시간 약 6분 → 52초

- **#60** `4d1632a` 기능: 스텔스 머지 관문 stealth_wait_ci (CI 기다리기·검사 없음)
  - 플러그인 설정 `stealth_wait_ci`(기본 꺼짐). `merge-ok --wait` 는 다른 관문이 다 통과한 뒤 `gh pr checks --watch` 로 기다리고 PR 머리를 다시 본다. 대기는 done.sh 가 쓰고 남은 Bash 600초 안에서 기본 420초(`SOS_STEALTH_CI_TIMEOUT`). 켜진 Actions 워크플로가 0개라 검사가 없는 PR 은 `merge_no_ci` 로 적고, 잠금 훅이 설정이 켜졌을 때만 그 머지를 허락한다. 설정은 훅에만 전달돼서 판단을 훅에 뒀다. 검사 목록이 `null` 이면 거부. 0.6.0 계획서 D6 에 예외 한 줄. agy 리뷰 네 번([필수] 3 → 0 → 0 → 0)

- **#59** `4c43692` 수정: 스텔스 잠금 docker·podman 값 옵션 한 목록, compose --parallel
  - `scripts/sos_stealth_cmds.py`: docker·podman·compose 의 값 옵션을 `CONTAINER_OPTS` 한 목록으로 합치고 `--parallel` 을 더해, `docker|podman compose --parallel 2 push` 가 잠금을 빠져나가던 틈을 막았다. 평소 명령(`docker build -f`·`logs -f`·`run -p`)은 통과하는 시험과 두 목록이 어긋나지 않는지 보는 시험을 더했다. #57 리뷰의 참고 의견 반영

- **#58** `0f6d472` 기능: 스텔스 토론·재시도·머지 관문·보고 절차 (PR 4c)
  - `scripts/sos-debate.py`: codex·agy 에 같은 질문을 나란히 묻고 둘 다 실패하면 Claude 하위 에이전트로 대신하라고 알린다. 240초 제한, 시간이 넘으면 프로세스 그룹째 정리, 어떤 실패도 JSON 을 낸다. `scripts/sos_stealth_merge.py` 와 `sos_stealth.py merge-ok`·`review-path`: 깨끗한 작업 트리, 승인 사본과 같은 `done.sh` 의 exit 0, CI 통과, 리뷰 [필수] 0건(끝 줄 「[필수] N건」 필수), PR 머리와 HEAD 일치일 때만 그 머리를 적고, #57 잠금은 그 머리로만 머지를 통과시킨다. 리뷰 파일은 `.git` 안에 HEAD 이름으로 둬서 새 푸시 뒤 옛 리뷰가 통하지 않는다. cycle 스킬 「스텔스」 절, done-loop 의 ralph-loop 안내를 스텔스로 바꾸고 `references/ralph-prompt.md` 삭제. agy 독립 리뷰 세 번([필수] 5 → 0 → 0, 제안 반영)

- **#51** `5fdc808` 기능: 되짚기 장치 승인 말·읽기 명령 확대와 셸 판정 우회 수정
  - 짧은 승인 말(`ㅇㅇ`·`굿`·`이어서 진행`·`계속 진행`)과 번호로 고른 답을 승인으로 받고, 잠긴 턴의 읽기 명령(`readlink`·`ps`·`for` 반복문 등)을 더 받는다. 셸 판정을 새 파일 `hooks/restate_shell.py` 로 옮기고, 독립 보안 검토 여섯 번에서 찾은 「읽기로 보이지만 실제로는 쓰거나 실행하는」 꼴을 막았다(옵션 허용 목록, zsh 산술 평가, sed `\/` 등). 판정 실패·시간 초과·상태 파일 고장은 잠근 채로 두고(fail-closed, 새 파일 `hooks/restate_state.py`), 두 훅에 `onFailure: "block"` 을 달았다. #56 의 스텔스 잠금 건너뛰기는 새 구조로 옮겼다. 1811줄이라 `large-pr-approved` 라벨(2026-12-08 사용자 승인)

- **#57** `06d56ca` 기능: 스텔스 중 완료 조건과 배포 명령 잠금 (PR 4b)
  - `hooks/stealth_guard.py`: 스텔스 중 SPEC·TC·`done.sh`·TEST-LEDGER 쓰기와 배포성 명령(태그, 강제·기본 브랜치 푸시, 릴리스, 패키지·이미지 배포, kubectl·helm·terraform 등)을 막는다. 판정은 `scripts/sos_stealth_cmds.py` 가 셸 단어를 풀어 서브커맨드 위치로 본다. 프로젝트 설정 `stealth_deny` 로 패턴을 더한다. agy 독립 리뷰 네 번([필수] 3 → 1 → 1 → 0)

- **#56** `eb80c2d` 기능: 스텔스 랄프 상태와 Stop 훅 반복 장치 (PR 4a)
  - `scripts/sos_stealth.py`: 시작 점검(SPEC·TC·DESIGN `status: approved`, `done.sh.approved`, 기능 브랜치, doctor 필수 도구)과 공용 git 폴더의 상태 파일. `hooks/stealth_loop.py`: Stop 훅이 다음 단계를 이어 시키고, 사람 글이면 멈추고 「이어서 진행」이면 다시 간다. 진척 없는 3회·상한 300회면 스스로 멈춘다. 되짚기 장치는 Stop 훅이 묶은 세션의 멈추지 않은 스텔스에서만 잠금을 건너뛴다. 4b(잠금)·4c(절차) 전에는 시작 절차가 없어 사용자 동작은 그대로다
  - 확인할 사실 2·4번을 실제 세션(2.1.339)으로 확인: Stop 훅이 이어 간 턴에는 UserPromptSubmit 이 불리지 않고, 플러그인 훅이 PreCompact·SessionStart(`compact`)를 받는다. agy 독립 리뷰 세 번([필수] 8 → 2 → 0)

- **#55** `ac64a92` 기능: 화면·문구·출력 모양을 바꾸기 전에 시안부터 컨펌
  - `references/design-preview.md`: as-is 캡처, to-be 목업, 차이 목록을 기능 폴더 `preview/` 에 두고 컨펌받은 뒤 구현. `PREVIEW.md` 의 `상태:` 줄을 `sos:build`(RED 전)와 quick 모드(done.sh 전)가 확인한다. 스텔스는 결정자가 고르고 PR 본문에 붙인다

- **#54** `59bec64` 기능: /sos:doctor 도구 점검과 설치 필요 사항 표
  - 필수(`git`·`bash`·`python3`·`jq`)·선택(`gh`·`codex`·`agy`·`playwright`) 도구를 찾고 운영체제별 설치 명령을 보여 준다. 설치는 승인 뒤에만. `--json` 은 스텔스 시작 점검용. README 「설치 필요 사항」 표

- **#53** `37cccdf` 기능: sos:grill 캐묻기와 질문 받는 방식 설정
  - 개인 grilling(mattpocock/skills, MIT) 이식. 질문 받는 방식 `batch`·`one`·`doc`(설정 `grill_mode`, 대화의 「하나씩」「문서로」「한 번에」로 그 캐묻기 동안만 바꿈). `sos:spec` 은 개인 `grilling` 이 있어도 `sos:grill` 을 쓴다

- **#52** `b692cd6` 문서: sos 0.6.0 계획 (스텔스 랄프 등 다섯 기능)
  - `docs/plans/2026-12-08_sos-0.6.0-계획.md`. PR 1~5(캐묻기 이식, 도구 점검, 시안 먼저, 스텔스 랄프, 60% 압축)와 릴리스 PR

## 0.5.0 (2026-12-07)

**동작이 바뀐다.** 0.5.0 부터 출력 스타일 `sos:beginner-friendly`, 되짚기 장치, 정할 것 묶음 검사, 컨텍스트 가드(40%)가 설치만으로 켜진다. 끄려면 `/plugin configure sos@shiporsink` 에서 `restate_gate`·`decision_shape` 를 `false`, `context_guard_pct` 를 `0` 으로 둔다. 출력 스타일은 sos 가 켜져 있는 동안 사용자 `outputStyle` 보다 앞서므로, 다른 스타일을 쓰려면 sos 를 끈다(README 「기본으로 켜지는 대화 기능과 끄는 법」).

- **#48** `42ec25b` 빌드: sos 0.5.0 릴리스
  - `plugin.json` 0.5.0. 머지 전에 시험 설정에서 실제 세션으로 가드(켬·끔)와 기본 켜짐(빈 옵션·끈 옵션)을 확인했다. CI 모두 통과. 태그 `v0.5.0` 과 GitHub 릴리스는 2026-12-07 에 만들었다
- **#50** `d0c81c8` 기능: 출력 스타일과 대화 훅을 기본으로 켠다
  - 스타일에 `force-for-plugin: true`, `restate_gate`·`decision_shape` 기본 `true`, `context_guard_pct` 기본 40. 훅은 값이 비어 있거나 없으면 기본값으로 보고 `false`·`0`·`no`·`off` 일 때만 끈다. 2026-12-07 사용자 결정
- **#49** `18b85b6` 수정: 컨텍스트 가드가 CLAUDE_CONFIG_DIR 의 설정을 읽는다
  - 설정 폴더를 옮긴 세션에서 홈 설정의 `autoCompactEnabled`·`model` 로 판정하던 것을 고쳤다. 0.5.0 실제 세션 확인에서 찾았다
- **#44** `cb0ef28` 기능: 컨텍스트 가드 플러그인 옵션 (0.5.0)
  - 컨텍스트 사용률이 `context_guard_pct`(기본 0, 끔) 이상이면 마무리하고 `/clear` 를 부탁하라고 알린다(자동 compact 가 켜져 있으면 열린 작업을 최신으로 유지하라고). 창 크기는 `context_window`(`auto`·`200k`·`1m`). 압축 직후에는 이전 사용량으로 알리지 않는다. 새 옵션이라 0.5.0 으로 낸다. 실제 세션 확인은 릴리스 전에 한다

## 0.4.5 (2026-12-06)

- **#47** `86ca60b` 빌드: sos 0.4.5 릴리스
  - `plugin.json` 0.4.5. CI 전부 초록(bats 는 Gradle 플러그인 내려받기 일시 오류로 한 번 다시 돌림). 태그 `v0.4.5` 와 GitHub 릴리스는 2026-12-07 승인받아 만들었다
- **#46** `b2ae950` 수정: 잠금 훅이 흔적 없는 git 꼴과 쓰기 명령을 막는다
  - 다른 커밋으로 되돌리는 `reset --hard`, `clean -f`(·`-i`), 커밋을 지정한 `checkout`, `read-tree -u`, `worktree add`·`move`, 압축 도구, sqlite3, 편집기 명령, sed `w`, awk 출력, 내려받기 도구의 출력 옵션을 막는다(새 모듈 `sos_shell_git.py`·`sos_shell_writers.py`·`sos_shell_progs.py`). 막을 때 대안을 안내한다. 표준 가드 훅의 간접 실행 안내를 실제 이유로 고쳤다. 리뷰 세 번, 잠금 셸 시험 662 → 1006건, 흔한 명령 93개는 이전 판과 같다
- **#45** `ea23f3a` 기능: 잠긴 턴에서 mypy·test-diff-check·동결된 done.sh 허용
  - 되짚기 장치가 잠근 턴에서도 sos:ship 마지막 검사(mypy 읽기 옵션, sos 의 `test-diff-check.py`, 동결본과 같은 `done.sh`)를 돌린다. `cd` 가 있거나 경로에 변수가 있으면 허용하지 않는다. ship 스킬은 절대 경로로 부르게 고쳤다. 독립 리뷰 두 번, 되짚기 시험 425 → 548건
- **#43** `b646a69` 빌드: 시험용 Gemfile.lock 의 rack 을 3.2.9 로 (CVE-2026-142592)
  - 다시 켠 보안 검사(Trivy)가 시험용 잠금 파일의 rack 3.2.8 HIGH 취약점으로 실패하던 것을 고쳤다. 이 PR 부터 CI 전부 초록
- **#42** `7972431` 문서: sos 0.4.5 계획과 컨텍스트 가드(0.5.0) 계획

## 0.4.4 (2026-12-06)

- **#41** `e23195e` 빌드: sos 0.4.4 릴리스
  - `plugin.json` 0.4.4. 실제 대화형 세션에서 E2·E5~E8 을, 빈 폴더 적용으로 E1 을 다시 확인했고 모두 기대대로다(계획서 「PR 7」). bats 439/439. 태그 `v0.4.4` 와 GitHub 릴리스는 같은 날 승인받아 만들었다
- **#40** `4a20b94` 수정: 잠금 훅이 붙은 연산자와 셸이 읽는 입력을 판정 (E8)
  - 빈칸 없는 연산자·괄호, 비어 있을 수 있는 확장(`$x\rm`, `r${x}m`, `${x:-글}`, `$IFS`, 중괄호), 셸이 입력으로 읽는 글(`| bash`, `<<<`, `. <(…)`), `sh -c` 위치 인자, `trap`·`env -S`·`flock -c`·`watch`·`parallel`, sudo 옵션, xargs 에 넘긴 낱말, 붙거나 띄운 리다이렉트를 판정한다(새 모듈 `scripts/sos_shell_stdin.py`). 독립 리뷰 세 번, 잠금 셸 시험 409 → 662건, 흔한 명령 72개는 이전 판과 같다
  - 설계 철학 「가드의 한계」에 추적하지 않는 것을 적었다. 쓰기 명령 목록 밖의 명령(`git checkout .`, `git reset --hard`, `tar -cf` 등)은 0.4.5
- **#39** `5ab1abb` 수정: 잠금 훅이 주석과 줄 잇기 뒤의 쓰기를 판정 (E7)
  - 줄 잇기를 bash 처럼 합치고 주석을 지운 뒤 판정한다(`sos_shell_subst.normalize`). 여기 문서 본문의 주석은 따옴표만 빈칸으로 바꾸고, 따옴표 친 본문의 줄 잇기는 두 판을 모두 판정한다. 독립 리뷰 두 번, 잠금 셸 시험 381 → 409건
  - 새로 찾은 틈 E8(이전부터): 빈칸 없는 구분자 `echo a;rm …`, `$x\rm …`, `bash <<< "rm …"`, `bash -c` 5단 겹침(계획서 「PR 5」)
- **#38** `027016e` 수정: 잠금 훅이 명령 치환 안의 쓰기를 판정 (E6)
  - `$( )`, `$(( ))`, `$[ ]`, 백틱, `<( )`·`>( )` 안의 명령도 바깥 명령과 같은 규칙으로 판정한다(새 모듈 `scripts/sos_shell_subst.py`). 짝이 맞지 않으면 모든 낱말을 대상으로 본다. 독립 리뷰 네 번의 [필수] 11건과 같은 자리 1건 반영, 잠금 셸 시험 296 → 381건
  - 새로 찾은 틈 E7: 주석 속 작은따옴표와 줄 잇기(`\` 뒤 줄바꿈)가 다음 줄을 가린다(이전부터, 계획서 「PR 4」)
- **#37** `7f34de8` 수정: 잠금 훅이 여기 문서 본문 글자로 막던 일 (E5)
  - 여기 문서를 연 줄이 `cat`·`tee` 하나뿐이면 본문을 판정에서 뺀다. 파이프·다른 명령·따옴표 안의 헤더·치환이 든 본문은 그대로 판정한다. 독립 리뷰 [필수] 1건 반영
  - 새로 찾은 틈 E6: 잠금 훅은 명령 치환 `$( )`·백틱 안을 읽지 않는다(이전부터, 계획서 「PR 3」)
- **#36** `7cdee5b` 수정: 되짚기 장치가 셋업 검사·pytest 를 막던 일 (E2)
  - 잠긴 턴에서 `apply.sh --check|--diff`, `git check-ignore`, `gh auth status`, pytest(`python -m pytest`, `bin/pytest`, `uv run --frozen|--no-sync pytest`)가 된다. pytest 의 플러그인·설정·출력 경로 옵션은 막는다. 판정 일부를 `hooks/restate_runs.py` 로 나눴다
- **#35** `73ddb7b` 수정: 파이썬 첫 커밋·언어 이름·CI 핀 결함 (E1·E3·E4)
  - 파이썬 bootstrap 이 `.venv` 를 만들고 mypy 를 깐다. mypy 훅은 `.venv/bin/mypy` 가 없으면 만드는 법을 알린다. `apply.sh --lang` 은 없는 언어 이름이면 exit 2. `ci-python.yml` 의 ruff·mypy·pip-audit 버전을 고정했다
  - 0.4.4 계획 `docs/plans/2026-12-05_sos-0.4.4-계획.md` 을 함께 넣었다. 다음은 E2(되짚기 장치), E5(잠금 훅), 릴리스 0.4.4
- **#34** `75431cc` 리팩터: sos 스킬 description 을 줄여 카탈로그 토큰 절감
  - 11개 스킬의 description 만 줄였다. drskill 0.8.2 기준 sos 합계 1185 → 552 토큰, `/sos:cycle`(tdd) 시험에서 단계 스킬 7개 모두 불림. 사용자 설치본에는 다음 릴리스부터 반영된다
- **#33** `4a68273` 문서: sos 0.4.3 전체 기능 시험 보고서
  - 21개 기능 중 19개 통과, 0.4.0 결함 11건 재발 없음. 새 결함 E1~E5(`docs/reports/2026-12-05_sos-0.4.3-전체-시험.md`) — 수정 계획은 아직 없다

## 0.4.3 (2026-12-03)

- **#32** `2f5142f` 빌드: sos 0.4.3 릴리스
  - `plugin.json` 0.4.3. 실제 대화형 세션에서 잠금 훅 여섯 가지와 되짚기 장치 세 가지를 확인했고 모두 기대대로다(계획서 「실제 세션 확인」). 태그 `v0.4.3` 과 GitHub 릴리스는 같은 날 승인받아 만들었다
- **#31** `a31a344` 수정: 되짚기 표식을 답 앞뒤와 결정 대기 줄에서만 (D2)
  - 되짚기 장치가 직전 답의 앞 10줄, 끝 20줄, 열린 작업의 `(결정 대기)` 줄에서만 표식을 찾는다. 긴 보고 가운데나 진행 중 목록에 든 표식으로 다음 "응"이 승인으로 풀리던 틈을 막았다
  - 처음 계획한 「끝 20줄만」은 세션 기록 실측에서 진짜 승인 7건을 잠가 범위를 넓혔다(계획서 「PR 3 — D2」)
- **#30** `b191618` 수정: 잠금 훅이 놓치던 셸 명령 꼴을 판정 (D1)
  - `bash -c`·`eval`, 인터프리터 한 줄 코드, 압축 풀기, 패치, 폴더째 지우기, 다른 폴더의 절대 경로로 잠긴 테스트를 바꾸던 틈을 막았다. 셸 해석은 `plugins/sos/scripts/sos_shell*.py` 로 옮겼다
  - 독립 리뷰 세 번에서 찾은 [필수] 13건을 고쳤다. 검사 `tests/test-test-lock-shell.sh` 270건
- **#29** `17f1153` 수정: 플러그인 파이썬 린트·타입 지적 0 과 CI 검사 대상 (D3)
  - 플러그인 훅·스크립트 7개 파일의 ruff·mypy 지적을 없애고 CI python 잡 검사 대상에 더했다. 동작은 같다(구문 트리 비교)
  - 0.4.3 계획 `docs/plans/2026-12-03_sos-0.4.3-계획.md` 을 함께 넣었다
- **#28** `54b60cc` 문서: 0.4.2 실제 세션 확인 결과
  - 하위 폴더 저장소의 대화형 세션에서 잠금 훅 셋, 되짚기 장치 둘을 확인했고 모두 기대대로다

## 0.4.2 (2026-12-03)

- **#27** `10a3843` 빌드: sos 0.4.2 릴리스
  - `plugin.json` 0.4.2. 태그 `v0.4.2` 와 GitHub 릴리스는 따로 승인받아 만든다
- **#26** `2135aad` 수정: 되짚기 장치의 읽기 명령과 영어 표식 (C3·C4)
  - 잠긴 턴에서 `test`·`[`, 도구의 `--version`, `git --git-dir=… ls-tree`·`rev-parse`, `gh release|issue|run` 의 `view|list` 가 된다
  - 직전 답에 "I understand"·"My recommendation is"·"Recommended:"·"Shall I proceed" 가 있으면 다음 승인을 받는다
- **#25** `02ab54f` 수정: 잠금 훅이 상대 경로를 셸 폴더 기준으로 읽기 (C1·C2)
  - 테스트 잠금 훅이 명령 속 상대 경로를 셸의 현재 폴더 기준으로 읽는다. 앱이 하위 폴더에 있는 저장소에서 하위 폴더의 `docs/TEST-LEDGER.md` 를 sos 장부로 막던 일과 `../tests/…` 를 놓치던 일이 없어진다
  - 명령 안의 `cd`·서브셸·`git -C`·`env -C` 를 따라가고, 따라가지 못하면 이전처럼 저장소 맨 위 기준도 본다. 계획 `docs/plans/2026-12-03_sos-0.4.2-계획.md`

## 0.4.1 (2026-12-03)

- **#24** `8211929` 빌드: sos 0.4.1 릴리스
  - `plugin.json` 0.4.1. 재측정에서 새로 본 작은 결함 둘은 0.4.2 로 미뤘다. 태그 `v0.4.1` 과 GitHub 릴리스는 따로 승인받아 만든다
- **#23** `1c22036` 수정: Docker CI 템플릿의 Trivy 버전 고정과 SARIF 주석
  - `ci-docker.yml` 의 두 Trivy 단계가 `TRIVY_VERSION`(v0.76.2)을 쓴다. 이전에는 trivy-action 기본값 v0.70.0 이 돌아 Renovate 가 올리지 못했다
  - SARIF 결과는 지금처럼 아티팩트로만 올린다. Security 탭에 올리려면 무엇이 필요한지 주석에 적었다
- **#22** `4eafaf7` 문서: 0.4.1 재측정 결과
  - 빈 환경에서 결함 재현 11건이 모두 고쳐졌고, slugkit `/sos:cycle` 의 사람 손 횟수는 6회에서 1회로 줄었다
- **#21** `1b2b08b` 수정: 업데이트 안내 문장과 샌드박스 밖 bats 안내 (N1·N2)
  - 세션 시작 업데이트 안내가 "sos 플러그인 새 버전 X 이 나왔다(설치된 버전: Y)." 로 나온다
- **#20** `3fa5936` 수정: 실행되지 않는 글의 push 낱말로 막지 않기 (B8)
  - 표준 보호 훅이 `cat > ci.yml <<'EOF'`(본문에 `on: push:`) 뒤의 무관한 `python3 -c` 를 숨긴 push 로 막지 않는다. `#` 주석 안의 push 도 마찬가지다
  - 해석이 애매하거나 본문이 YAML 이 아닌 파일·다른 명령으로 가면 지금처럼 막는다
- **#19** `708cff3` 수정: 되짚기 장치 승인 판정과 읽기 목록 (B1·B2)
  - "좋아 그런데 테스트도 추가해"처럼 승인 말 옆에 다른 지시가 붙거나 "승인 없이"처럼 부정하는 말이 있으면 풀리지 않는다. "1번 좋아"처럼 선택지 이름은 붙여도 된다
  - 잠긴 턴에서 `git ls-files`, `git remote -v`·`get-url`, `od`, `awk`(실행·쓰기 없는 프로그램), `claude-promote.py status|unowned` 가 된다. 명령 앞 변수 대입은 `SOS_*`·`LC_*` 같은 안전한 이름만 허용한다
- **#18** `6cf6fd8` 수정: 파이썬 표준 셋업 직후 첫 커밋이 막힘 (B6·B7·B9)
  - ruff 와 pre-commit 이 sos 가 깐 `.claude`·`.githooks` 를 건너뛴다. bootstrap 은 `src/`·`tests/` 가 없으면 `ruff --fix` 를 건너뛰고, `/sos:setup` 은 import-linter 패키지 이름을 묻는다
  - 이미 깐 저장소는 `pyproject.toml` 의 `[tool.ruff]` 에 `extend-exclude = [".claude", ".githooks"]` 를, `.pre-commit-config.yaml` 맨 위에 `exclude: ^(\.claude|\.githooks)/` 를 직접 넣는다
- **#17** `d3e8022` 수정: 테스트 잠금이 다 쓴 승인과 2>&1 에서 잘못 판정 (B3·B4·B5)
  - 승인 줄의 `commit` 칸이 채워지면 그 테스트는 다시 잠긴다. 에이전트는 빈 `commit` 칸에 커밋 해시만 적을 수 있다. `2>&1`·`2>/dev/null` 이 붙은 읽기 명령은 막히지 않는다
- **#16** `59dfc59` 문서: sos 전체 기능 시험 결과와 수정 계획
  - 빈 환경에서 21개 기능 중 17개 통과, 결함 9건·작은 결함 2건. 0.4.1 수정 계획(PR 다섯 개)을 이어서 진행한다

## 0.4.0 (2026-12-01)

- **#15** `50923a5` 빌드: 0.4.0 릴리스
  - `plugin.json` 0.4.0, README 「선택 기능 켜기」. 태그 `v0.4.0` 과 GitHub 릴리스는 머지 뒤 승인받아 만들었다
- **#14** `458826e` 기능: 되짚기 장치와 승인 말 설정 (0.4.0 B)
  - 플러그인 설정 `restate_gate`(기본 꺼짐)를 켜면 새 글마다 턴을 잠그고, 직전 답이 승인을 구한 뒤 승인하는 말이 오면 푼다. 잠긴 턴에서는 읽는 도구만 된다. `approval_words` 로 승인하는 말을 바꾼다
  - 표시 문장에 "진행할까"를 더했고, 출력 스타일에 승인을 구하는 답의 되짚는 문장을 적었다
  - CI 를 멈춘 상태라 로컬 bats 427건·셸 테스트(되짚기 253건)로 확인하고 머지했다
- **#13** `efc0ce4` 기능: 출력 스타일과 정할 것 묶음 모양 검사 (0.4.0 A)
  - 출력 스타일 `sos:beginner-friendly` 는 `/output-style` 에서 고를 때만 켜진다. 묶음 검사는 플러그인 설정 `decision_shape`(기본 꺼짐)를 켰을 때만 돈다
  - `/sos:update` 가 이미 최신이면 업데이트 명령을 건너뛴다
  - 계획: `docs/plans/2026-12-01_sos-0.4.0-계획.md`. CI 를 멈춘 상태라 로컬 bats 427건·셸 테스트로 확인하고 머지했다
- **#12** `5e0efde` 문서: 설정 이식 전수조사 보고서와 홈 설정 파일 무시
  - CI 를 멈춘 상태(아래 HANDOFF)에서 로컬 markdownlint·`templates.bats`·`release.bats` 로 확인하고 머지했다
- **#11** `b1b5f62` 기능: /sos:claude-promote 승격 현황 스킬
  - 개인 Claude Code 설정 저장소(`SOS_PROMOTE_REPO`)의 원격 `main` 만 읽어, `sos-promote.toml` 기능 목록의 상태와 반영 뒤 변경, 미분류 파일을 보여 준다. 슬래시 전용
  - 버전은 올리지 않았다. 0.4.0 에서 출력 스타일 묶음과 함께 릴리스한다

## 0.3.0 (2026-11-30)

새 버전이 나오면 세션을 시작할 때 알려 주고, `/sos:update` 한 번으로 올릴 수 있게 했다. 문서(README 보강, 설계 철학·구조 문서)도 이 릴리스에 묶었다.

- **#10** `073c388` 기능: 업데이트 알림과 `/sos:update` (0.3.0)
  - SessionStart(`startup`) 훅 `scripts/update-check.py`: 설치 버전과 GitHub 의 정식판 태그를 하루 한 번 비교해 새 버전이면 Claude 의 맥락에 한 줄을 넣는다. 원격 2초 제한, 실패하면 조용히 넘어간다, `SOS_UPDATE_CHECK=off` 로 끈다
  - `skills/update`: 마켓플레이스 갱신과 `claude plugin update` 뒤 전후 버전 보고, `/reload-plugins` 안내
  - README 에 Claude Code 내장 자동 업데이트(`autoUpdate`) 켜는 법
  - 플러그인 버전 0.2.2 → 0.3.0
- **#9** `f00c6fe` 문서: 플러그인 설명 두 곳을 실제 동작에 맞춤
  - `cycle` 의 quick 행: `sos:build` 대신 "구현(TDD 강제 없음, 테스트 잠금 없음)"
  - `test-diff-check.py` 머리 주석: 장부를 HEAD 가 아니라 작업 트리에서 읽는다
- **#8** `252d275` 문서: README 보강과 설계 철학·구조 문서 추가
  - README 63 → 197줄(빠른 시작·모드 비교·산출물 위치·승인 지점), `docs/philosophy.md`·`docs/architecture.md` 새로, Excalidraw 그림 2장
  - 824줄로 PR 크기 상한(800)을 넘어 저장소 주인 승인으로 `large-pr-approved` 라벨을 붙였다

## 0.2.2 (2026-11-29)

템플릿을 새 저장소에 실제로 적용해 보다 찾은 결함 넷(Next 없는 React 의 ESLint, Tailwind 없는 Prettier, Docker CI 두 곳)을 고쳤다.

- **#7** `aa18268` 수정: 실제 적용에서 드러난 템플릿 결함 넷 고치기 (0.2.2)
  - `typescript-react`: `next` 의존성이 없으면 `eslint-config-next` 를 뺀 `eslint.config.react.mjs` 를 깔고 `eslint-config-next` 를 설치하지 않는다(`dev-dependencies.txt` 의 `next` 태그)
  - `typescript-react`: Tailwind 가 없으면 복사한 `.prettierrc` 에서 `prettier-plugin-tailwindcss` 와 `tailwindStylesheet` 를 지운다. `vitest.config.ts`·`.dependency-cruiser.cjs`·`ci-typescript.yml` 을 prettier 3.9.10 형식으로 맞췄다
  - `ci-docker.yml`: hadolint `failure-threshold: warning`, 저장·스캔 이미지 태그를 전체 sha(`sha-${GITHUB_SHA}`)로 통일
  - 플러그인 버전 0.2.1 → 0.2.2

## 0.2.1 (2026-11-28)

사용자에게 깔리는 템플릿 주석에서 옛 저장소 이름을 걷어 냈다. 동작은 바뀌지 않는다.

- **#5** `041bc81` 수정: 템플릿 주석의 옛 저장소 이름 정리 (0.2.1)
  - Ruby·Swift·Go·Rust·Python 템플릿 주석 5곳을 sos·ShipOrSink 기준으로, 테스트 주석 3곳 정리
  - 플러그인 버전 0.2.0 → 0.2.1
## 0.2.0 (2026-11-27)

sos 를 원래 저장소 없이 혼자 운영할 수 있게 보강했다(단독 운영 1~4).

- **#4** `a60e5b0` 기능: 릴리스 절차와 버전 0.2.0 (단독 운영 4/4)
  - `plugin.json` 버전 0.1.0 → 0.2.0, CHANGELOG 를 버전 절로 묶음
  - `CLAUDE.md` 「릴리스」 절, `tests/release.bats`(버전과 CHANGELOG 버전 절 일치 검사 4개)
  - 후속: `v0.2.0` 태그와 GitHub 릴리스는 사람 승인 후
- **#3** `2fc599e` 문서: CLAUDE.md·AGENTS.md 추가와 출처 주석 정리 (단독 운영 3/4)
  - 루트 `CLAUDE.md`(저장소 관리 규칙)·`AGENTS.md`(공통 작업 규칙) 추가
  - 원래 저장소 출처 주석 4곳 제거, AGENTS.md 32 KiB 한도 테스트 skip 해제
  - 문서 수치 검사(`tests/claims.bats`)가 루트 문서까지 확인
  - 후속: PR 4 에서 릴리스 절차·CHANGELOG 규칙·플러그인 버전 0.2.0
- **#2** `dbd909c` 기능: 테스트·CI·협업 장치 이식 (단독 운영 2/4)
  - 원래 저장소 bats 34개 파일·픽스처, CI·PR 검사·보안 리뷰·ai-ready 가드·이슈 폼·라벨·ruleset·CODEOWNERS, Renovate(꺼짐)·주간 최신성 검사, 검사 도구 스크립트·pre-commit 을 옮김 (autopilot 제외, 이 저장소에는 `.claude/`·`.githooks/` 를 깔지 않음)
  - 테스트 루트 변수 분리: `REPO_ROOT` = `plugins/sos/standards`, `PROJECT_ROOT` = 저장소 루트
  - `apply.sh --help` 가 색 코드를 글자로 찍던 문제 수정
  - 저장소에 `no-issue`·`large-pr-approved` 라벨 생성
  - 후속: CI bats 잡은 `ubuntu-24.04` 고정(26.04 이전 과제) · AGENTS.md 한도 테스트 skip 은 PR 3 에서 제거 · ruleset 은 아직 GitHub 에 반영하지 않음(`apply-github-settings.sh`)
- **#1** `2502d42` 문서: sos 표준 설치 안내와 설명서 정리 (단독 운영 1/4)
  - 비공개 원래 저장소 clone 안내 92줄을 `$SOS_STANDARDS` 기준으로 교체, `plugins/sos/standards/README.md` 설명서 추가
  - 주석·배너·도움말 이름표를 sos 로 교체 (`.dev-standards.manifest`·`dev-standards:issue-gate` 표식은 호환을 위해 유지)
  - 복사 흔적 `.source-commit`·`.local-changes` 삭제
  - 후속: `apply.sh --help` 색 코드가 글자로 찍히는 기존 문제는 PR 2 에서 고친다. 플러그인 버전은 0.1.0 그대로(PR 4)
## 0.1.0 (2026-11-26)

- `9c87f98` 기능: ShipOrSink(sos) 단계 플러그인 첫 공개
