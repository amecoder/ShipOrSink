# 외부 모델 실행 — Codex·agy 를 Claude Code 샌드박스 밖에서

sos 가 독립 리뷰나 토론에 Codex·agy 를 부를 때 지키는 실행 규칙이다. 리눅스와 맥에서 같다.

## 규칙

- **Claude Code 샌드박스 밖에서 실행한다.** Bash 도구 호출에 `dangerouslyDisableSandbox: true` 를 준다. 이 명령 하나에만 적용되고 권한 확인은 그대로 거친다.
- **Codex 자기 샌드박스는 그대로 둔다.** 리뷰·토론은 `-s read-only`(또는 읽기 전용 프로필)로 돌린다. 샌드박스를 아예 끄는 `--dangerously-bypass-approvals-and-sandbox` 는 쓰지 않는다.
- **긴 프롬프트는 표준 입력으로 넘긴다.** `codex exec … - < prompt.txt`. 한 인자로 넘기면 운영 체제의 인자 길이 한도에 걸릴 수 있다.
- **실행 결과의 머리말을 본다.** Codex 는 출력 앞에 `sandbox: read-only` 같은 실행 정보를 낸다. 의도한 값과 다르면 설정이 무시된 것이니 보고한다.

## 왜 샌드박스 밖인가

Claude Code 는 명령마다 운영 체제 샌드박스를 씌운다. 리눅스는 bubblewrap, 맥은 Seatbelt 다. 그래서 이 샌드박스 안에서는 아래가 막힌다.

- `~/.codex` 쓰기 — 샌드박스는 작업 폴더와 임시 폴더 밖의 쓰기를 막는다. Codex 는 실행할 때 세션 기록과 앱 서버 상태를 `~/.codex` 에 쓰기 때문에, 시작하자마자 `Read-only file system` 으로 멈춘다.
- 로그인 파일 읽기 — 설정에 따라 막힌다. Claude Code 기본값은 `~/.codex/auth.json` 을 숨기지 않는다. 그런데 자격 증명 파일을 숨기는 샌드박스 설정(`sandbox.credentials` 나 `sandbox.filesystem.denyRead`)이 있으면, 로그인하지 않은 것처럼 보인다.

Codex 의 `-s read-only` 는 자기 샌드박스를 하나 더 씌운다(리눅스 bubblewrap·Landlock, 맥 Seatbelt). 샌드박스 안에서 샌드박스를 또 만드는 것도 두 운영 체제에서 막히기 쉽다.

Claude Code 샌드박스만 끄면 세 문제가 함께 풀리고, Codex 자기 샌드박스가 읽기 전용을 지킨다. 샌드박스에 `~/.codex` 를 열어 주는 방법은 쓰지 않는다. 그 폴더에는 로그인 파일이 있어서, 열면 모든 샌드박스 명령이 그 파일을 읽을 수 있게 된다. 자격 증명을 숨기는 설정을 켠 사용자라면 그 설정도 풀어야 한다.

## 실패를 알아보는 법

아래 문장은 명령이 실패했을 때만 본다. 종료 코드가 0 이 아니거나 결과 파일이 비었을 때다. 성공한 리뷰는 이 문장을 인용하고 있어도 그대로 쓴다.

- `Read-only file system` · `os error 30` — 리눅스에서 샌드박스 안에서 돈 것이다. 샌드박스 밖에서 다시 돌린다.
- `failed to initialize in-process app-server client` — 맥에서 샌드박스 안에서 돈 것이다. 맥은 경로 없이 `Operation not permitted (os error 1)` 를 함께 낸다(`could not create PATH aliases` 경고도 나온다). 샌드박스 밖에서 다시 돌린다.
- `Operation not permitted` · `Permission denied` · `os error 1`·`os error 13` 이 `~/.codex` 경로나 Codex 앱 서버와 함께 나오면 — 같은 원인이다. 다른 경로의 권한 오류(`git … index.lock` 등)는 샌드박스와 상관없다.
- `not logged in` · `401 Unauthorized` — 로그인이 보이지 않는다. 샌드박스 안이었다면 밖에서 다시 돌리고, 밖에서도 그러면 사용자에게 다시 로그인해 달라고 한다.

다시 돌려도 실패하면 다음 리뷰어로 넘어간다. 순서는 Codex, agy, Claude 하위 에이전트다. 넘어갔으면 결과 보고에 어느 리뷰어로 받았는지 적는다.

## 확인한 기기

- 리눅스: 샌드박스 안에서는 `Read-only file system` 으로 멈추고, 밖에서는 머리말 `sandbox: read-only` 로 정상 리뷰했다.
- 맥(codex-cli 0.179.0): 샌드박스 안에서는 `failed to initialize in-process app-server client: Operation not permitted (os error 1)` 로 멈추고, 밖에서는 머리말 `sandbox: read-only` 로 `ok` 를 답했다.

## 쓰는 곳

- [quick-mode.md](quick-mode.md) 2-B — 빠른 모드 Codex 리뷰
- [verify-compound.md](verify-compound.md) 적대 게이트 ⓑ — PR 직전 코드 리뷰
- [brainstorm-design.md](brainstorm-design.md) 적대 게이트 ⓐ — 문서 공격
- `sos:cycle` 스텔스의 상의(`sos-debate.py`)와 머지 전 독립 리뷰
- `sos:ship` 6단계의 독립 모델 리뷰
