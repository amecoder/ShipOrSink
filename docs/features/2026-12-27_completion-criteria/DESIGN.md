---
type: design
project: ShipOrSink
date: 2026-12-27
status: approved
approved_by: 코디네이터 (2026-12-27, 사용자가 자는 동안 자율 진행을 승인함)
---

# 완료 기준요건 출력 — TDD 설계 & 아키텍처

AC 는 [SPEC.md](SPEC.md), 테스트 케이스는 [TC.md](TC.md), 결정은 [DECISIONS.md](DECISIONS.md) 에 있다.

## 아키텍처

```
MEASURE.md  ## 완료 기준요건  (표: # · 기준요건 · 확인 명령 · 통과 기준 · [결과])
   │
   ├─ measure_criteria.parse(section)        순수 함수: 표 → 줄 목록 + 줄 오류, 표를 못 읽으면 TableError
   │     └─ command_problem / parse_rule      셸 문법 찾기 · 통과 기준 꼴 읽기
   ├─ measure_criteria.run_row(...)          명령 하나: 셸 없이 Popen, 흘려 읽기, 시간 한도, 그룹 끝내기
   └─ measure_criteria.render(...)           결과 칸까지 채운 마크다운 표 + CRITERIA 줄

measure-check.py
   design   → 기존 네 절 + (절이 있으면) parse 의 오류, 절이 없으면 알림만
   criteria → parse → [--run 이면 run_row 를 줄마다] → render, exit 0/1/2

sos_stealth.py start      → measure_problems(fd, "criteria")   표가 없거나 잘못되면 막음
sos_stealth_merge.gate    → criteria_problems(...)  `criteria --run --total <남은 예산> --acs <맡은 AC>`
hooks/measure_check.py    → criteriaTable 알림(기능 완료 보고에 표가 없을 때)
```

## 파일과 책임

| 파일 | 책임 |
|---|---|
| `plugins/sos/scripts/measure_criteria.py` (새) | 표 읽기, 줄 검사, 셸 문법 찾기, 명령 실행, 표 그리기 |
| `plugins/sos/scripts/measure-check.py` | `criteria` 명령과 인자, `design` 확장 |
| `plugins/sos/scripts/sos_stealth.py`·`sos_stealth_merge.py` | 시작 관문에 `criteria`, 머지 관문에 `criteria --run` |
| `plugins/sos/hooks/measure_check.py` | `criteriaTable` 알림 |
| `plugins/sos/references/measure.md` | 절 틀·꼴·예시·안전 |
| `plugins/sos/skills/{spec,ship,cycle}/SKILL.md`, `references/quick-mode.md` | 절차 |
| `plugins/sos/output-styles/beginner-friendly.md` | 승인 답과 완료 보고의 표 |
| `tests/_lib.sh` (`measure_doc`) | 시험용 MEASURE.md 에 통과하는 기준요건 한 줄을 더함(스텔스 시험이 계속 시작되게) |

## 인터페이스 정의

```
measure-check.py criteria <MEASURE.md> [--run] [--timeout S] [--total S] [--acs AC-01,AC-02]
  stdout: 표, (--run 이면) 빈 줄 뒤 `CRITERIA p/t (수동 n)`
  stderr: (--run 이면 먼저) `[sos 기준요건] <경로> 의 명령 N개를 저장소 루트 <루트> 에서 돌린다`, 문제 줄
  exit:   0 통과(돌리지 않으면: 모든 줄이 바름) · 1 FAIL 이나 잘못된 줄 · 2 표를 읽을 수 없음, 저장소 밖, 쓰는 법
```

```python
@dataclass(frozen=True)
class Row:
    rid: str                 # "K1"
    acs: tuple[str, ...]     # ("AC-05",)
    text: str                # 기준요건 칸(원문, 표 이스케이프 그대로)
    command_cell: str        # 확인 명령 칸(원문)
    rule_cell: str           # 통과 기준 칸(원문)
    result_cell: str         # 결과 칸(없으면 "")
    argv: tuple[str, ...]    # 읽은 명령, 오류면 ()
    rule: Rule | None        # exit 기대값, 찾을 글 목록, manual
    problem: str | None      # 줄 오류
```

## 실행 방식

- `subprocess.Popen(argv, cwd=root, stdin=DEVNULL, stdout=PIPE, stderr=STDOUT, start_new_session=True)`
- `selectors` 로 64 KiB 씩 읽는다. 찾을 글마다 「찾음」 표시와 앞 조각 끝(글 길이 - 1 바이트)만 들고, 마지막 줄용으로 끝 8 KiB 만 둔다. 출력 전체는 들지 않는다
- 시간 한도를 넘으면 그룹에 TERM, 1초 뒤 KILL. 본 프로세스가 끝난 뒤에도 파이프를 쥔 손자가 있으면 1초 더 읽고 그룹을 끝낸다
- 신호로 끝난 것은 `128 + 신호` 로 적는다

## 태스크 분해

| 태스크 | AC | 내용 |
|---|---|---|
| T1 | AC-01~12 | 한 PR: 문서 → RED → GREEN → 측정 |

## TDD 순서

1. RED: `tests/test-measure-criteria.sh`(TC-001~007), `tests/test-measure-criteria-wiring.sh`(TC-008~012) — 기존 잠긴 파일은 건드리지 않는다
2. GREEN: `measure_criteria.py` → `measure-check.py` → 스텔스 → 훅 → 문서
3. 측정: `done.sh`, `criteria --run` 을 이 기능 `MEASURE.md` 에 돌려 「결과」에 적는다
