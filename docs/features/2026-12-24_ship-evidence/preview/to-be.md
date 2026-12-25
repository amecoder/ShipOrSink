---
type: design
project: ShipOrSink
date: 2026-12-24
---

# to-be

## PR 표

```
| 검사 | 명령 | 결과 |
|---|---|---|
| 테스트 | `pytest -q` | 42 passed |
| 완료 조건 | `bash <done.sh 절대 경로>` | DONE 5/5, exit 0 |
| 테스트 약화 | `test-diff-check.py origin/main` | OK |
| 주석 검사 | `comment-check.py origin/main` | OK |
| 린트 규칙 | `lint-rules-check.py origin/main` | PASS (규칙 8개) 또는 N/A |
| 리뷰 | 독립 서브에이전트 | 지적 0건 |
| 증거 | `sos_evidence.py run origin/main` | PASS (AC 2개, 스크린샷 3, 영상 1) |
| 겹침 | `stale-branch.sh --base origin/main` | exit 0 |
```

증거 줄의 다른 결과:

```
| 증거 | `sos_evidence.py run origin/main` | N/A |
| 증거 | `sos_evidence.py run origin/main` | 건너뜀: gh 2.45.0 |
| 증거 | `sos_evidence.py run origin/main` | 건너뜀: playwright 없음 |
| 증거 | `sos_evidence.py run origin/main` | 지원 안 함: 네이티브 화면 |
```

## PR 본문 증거 영역 (본문 끝)

```
<!-- sos:evidence:start -->
## 화면 증거

찍은 커밋 `3f2a9c1d4e5f` · AC 2개 · 스크린샷 3 · 영상 1

### 바꾸기 전 (as-is)
![as-is](https://github.com/user-attachments/assets/…)

### AC-01 — 로그인 버튼이 오른쪽 위에 보인다
![AC-01 1](https://github.com/user-attachments/assets/…)

### AC-02 — 틀린 비밀번호면 오류 문구가 뜬다
![AC-02 1](https://github.com/user-attachments/assets/…)
![AC-02 2](https://github.com/user-attachments/assets/…)

https://github.com/user-attachments/assets/…
<!-- sos:evidence:end -->
```

as-is 스크린샷이 없을 때 「바꾸기 전」 자리:

```
### 바꾸기 전 (as-is)
새 화면
```

가림 때문에 영상을 뺐을 때 그 AC 아래:

```
### AC-02 — 틀린 비밀번호면 오류 문구가 뜬다
![AC-02 1](https://github.com/user-attachments/assets/…)
영상 뺌: 가림 실패
```

다시 찍었는데 붙일 것이 없을 때:

```
<!-- sos:evidence:start -->
## 화면 증거

찍은 커밋 `9b1c0d2e3f4a` · 이 커밋의 증거 없음 — 건너뜀: playwright 없음
<!-- sos:evidence:end -->
```
