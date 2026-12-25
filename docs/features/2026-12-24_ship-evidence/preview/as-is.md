---
type: design
project: ShipOrSink
date: 2026-12-24
---

# as-is (0.13.0)

PR 표(`plugins/sos/skills/ship/SKILL.md` 8단계). 증거 줄이 없다.

```
| 검사 | 명령 | 결과 |
|---|---|---|
| 테스트 | `pytest -q` | 42 passed |
| 완료 조건 | `bash <done.sh 절대 경로>` | DONE 5/5, exit 0 |
| 테스트 약화 | `test-diff-check.py origin/main` | OK |
| 주석 검사 | `comment-check.py origin/main` | OK |
| 린트 규칙 | `lint-rules-check.py origin/main` | PASS (규칙 8개) 또는 N/A |
| 리뷰 | 독립 서브에이전트 | 지적 0건 |
| 겹침 | `stale-branch.sh --base origin/main` | exit 0 |
```

PR 본문의 증거 영역: 없음.
