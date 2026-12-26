from __future__ import annotations

# The evidence region of a PR body (sos_evidence.py body / update / verify).
#
#   <!-- sos:evidence:start -->
#   ## 화면 증거
#   찍은 커밋 `<HEAD 12>` · AC n개, 스크린샷 n, 영상 n
#   ### 바꾸기 전 (as-is)          as-is shots, or 「새 화면」
#   ### AC-01 — <title>           ![AC-01 1](./AC-01-1.png), a video as a line ./AC-01-2.webm
#   <!-- sos:evidence:end -->
#
# References are local (./name, next to the body file in the evidence folder);
# `gh pr create|edit --body-file F --attach <file>` (gh 2.99+) rewrites each one
# to the uploaded asset. verify counts https:// references per AC and reports
# any ./ reference left, which is how a failed upload shows. update swaps the
# region whole and leaves every byte outside it as it was.

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
# scripts/ is put on sys.path just above, which neither Ruff nor Pyright follow
from sos_evidence_store import folder_name  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
from sos_results import read_result  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above

START = "<!-- sos:evidence:start -->"
END = "<!-- sos:evidence:end -->"
AS_IS_HEADING = "### 바꾸기 전 (as-is)"
NO_EVIDENCE = "이 커밋의 증거 없음"
NEW_SCREEN = "새 화면"
GH_TIMEOUT = 120
SHA_RE = re.compile(r"찍은 커밋 `([0-9a-f]{7,40})`")
AC_HEADING_RE = re.compile(r"^### (AC-[0-9]+)(?![0-9])")
URL_RE = re.compile(r"\]\((https://[^)\s]+)\)|^(https://\S+)$")
LOCAL_RE = re.compile(r"\]\((\./[^)\s]+)\)|^(\./\S+)$", re.M)
TITLE_NOISE_RE = re.compile(r"AC-[0-9]+|@\w+")


def clean_title(title: str) -> str:
    """The E2E title without its AC IDs and @tags."""
    return " ".join(TITLE_NOISE_RE.sub(" ", title).split()).strip(" —-:·")


def ref(kind: str, label: str, path: str) -> str:
    """A local reference; results keep folder/name, the body sits in that folder."""
    name = path.rsplit("/", 1)[-1]
    return f"./{name}" if kind == "video" else f"![{label}](./{name})"


def _as_is_by_ac(result: dict[str, Any]) -> dict[str | None, list[str]]:
    by: dict[str | None, list[str]] = {}
    for a in result.get("as_is") or []:
        by.setdefault(a.get("ac"), []).append(a["path"])
    return by


def render_region(result: dict[str, Any]) -> str:
    """The whole region, markers included, for one evidence result."""
    head12 = str(result["head"])[:12]
    details = [str(d) for d in result.get("details") or []]
    if result.get("status") != "PASS":
        why = "; ".join(details) or str(result.get("status"))
        return "\n".join(
            [
                START,
                "## 화면 증거",
                "",
                f"찍은 커밋 `{head12}` · {NO_EVIDENCE}",
                "",
                f"이유: {why}",
                END,
            ]
        )
    as_is = _as_is_by_ac(result)
    lines = [
        START,
        "## 화면 증거",
        "",
        f"찍은 커밋 `{head12}` · {details[0] if details else ''}".rstrip(" ·"),
        "",
    ]
    lines += [AS_IS_HEADING, ""]
    if as_is.get(None):
        lines += [ref("screenshot", "as-is", p) for p in as_is[None]]
    elif as_is:
        lines.append("AC 아래에 붙였어.")
    else:
        lines.append(NEW_SCREEN)
    for a in result.get("acs") or []:
        title = clean_title(str(a.get("title", "")))
        lines += ["", f"### {a['id']}" + (f" — {title}" if title else ""), ""]
        lines += [
            ref("screenshot", f"{a['id']} as-is", p) for p in as_is.get(a["id"], [])
        ]
        for n, f in enumerate(a["files"], start=1):
            if f["kind"] == "video":
                lines += ["", ref("video", "", f["path"]), ""]
            else:
                lines.append(ref("screenshot", f"{a['id']} {n}", f["path"]))
        lines += [f"- {note}" for note in a.get("notes") or []]
    return "\n".join([*lines, END])


def replace_region(body: str, region: str) -> str:
    """body with its one region swapped for `region`, or `region` added at the end."""
    starts, ends = body.count(START), body.count(END)
    if starts == 0 and ends == 0:
        return (body.rstrip("\n") + "\n\n" if body.strip() else "") + region + "\n"
    s, e = body.find(START), body.find(END)
    if starts != 1 or ends != 1 or e < s:
        raise ValueError("증거 영역의 시작·끝 표식이 짝이 맞지 않아.")
    return body[:s] + region + body[e + len(END) :]


def parse_region(body: str) -> dict[str, Any] | None:
    """sha, AC sections with their uploaded URLs, as-is URLs, local refs; None without a region."""
    s, e = body.find(START), body.find(END)
    if s < 0 or e < s:
        return None
    text = body[s:e]
    sha = SHA_RE.search(text)
    parsed: dict[str, Any] = {
        "sha": sha.group(1) if sha else None,
        "acs": {},
        "as_is": [],
        "loose": [],
        "local": [m.group(1) or m.group(2) for m in LOCAL_RE.finditer(text)],
        "no_evidence": NO_EVIDENCE in text,
    }
    bucket: list[str] = parsed["loose"]
    for line in text.splitlines():
        if line.startswith("### "):
            m = AC_HEADING_RE.match(line)
            if m:
                bucket = parsed["acs"].setdefault(m.group(1), [])
            else:
                bucket = (
                    parsed["as_is"]
                    if line.startswith(AS_IS_HEADING)
                    else parsed["loose"]
                )
            continue
        u = URL_RE.search(line.strip())
        if u:
            bucket.append(u.group(1) or u.group(2))
    return parsed


def _expected(result: dict[str, Any]) -> tuple[dict[str, int], int]:
    as_is = _as_is_by_ac(result)
    per_ac = {
        a["id"]: len(a["files"]) + len(as_is.get(a["id"], []))
        for a in result.get("acs") or []
    }
    return per_ac, len(as_is.get(None, []))


def compare(
    result: dict[str, Any], parsed: dict[str, Any] | None, pr_head: str
) -> list[str]:
    """What the PR body and head say that the result does not; empty when they agree."""
    head = str(result["head"])
    problems = []
    if pr_head != head:
        problems.append(
            f"PR 머리({pr_head[:12] or '?'})가 증거를 찍은 커밋({head[:12]})과 달라."
        )
    if parsed is None:
        if result.get("status") == "PASS":
            problems.append("PR 본문에 증거 영역이 없어.")
        return problems
    if not parsed["sha"] or not head.startswith(parsed["sha"]):
        problems.append(
            f"증거 영역의 커밋({parsed['sha'] or '없음'})이 증거를 찍은 커밋({head[:12]})과 달라."
        )
    problems += [f"올라가지 않은 파일이 남아 있어: {name}" for name in parsed["local"]]
    if result.get("status") != "PASS":
        if (
            parsed["acs"]
            or parsed["as_is"]
            or parsed["loose"]
            or not parsed["no_evidence"]
        ):
            problems.append(f"증거가 없는 커밋인데 영역이 「{NO_EVIDENCE}」가 아니야.")
        return problems
    want, want_as_is = _expected(result)
    got = parsed["acs"]
    for ac in sorted(set(want) | set(got)):
        if ac not in got:
            problems.append(f"{ac} 가 증거 영역에 없어.")
        elif ac not in want:
            problems.append(f"{ac} 는 증거 결과에 없는 AC 야.")
        elif len(got[ac]) != want[ac]:
            problems.append(
                f"{ac} 의 올린 주소가 {len(got[ac])}개인데 증거 파일은 {want[ac]}개야."
            )
    if len(parsed["as_is"]) != want_as_is:
        problems.append(
            f"바꾸기 전 그림의 주소가 {len(parsed['as_is'])}개인데 파일은 {want_as_is}개야."
        )
    if parsed["loose"]:
        problems.append(f"AC 제목 밖에 주소가 {len(parsed['loose'])}개 있어.")
    return problems


def attachments(result: dict[str, Any], head_dir: Path) -> list[Path]:
    """Every file the region references, as-is first, as absolute paths."""
    paths = [a["path"] for a in result.get("as_is") or []]
    paths += [f["path"] for a in result.get("acs") or [] for f in a["files"]]
    return [head_dir / p for p in paths]


def gh_path() -> str | None:
    chosen = os.environ.get("SOS_EVIDENCE_GH")
    if chosen:
        return chosen if os.access(chosen, os.X_OK) else None
    return shutil.which("gh")


def gh(root: Path, args: list[str]) -> tuple[int, str]:
    """Run gh in root: (exit code, stdout, or the last line of its errors)."""
    exe = gh_path()
    if exe is None:
        return 127, "gh 를 찾지 못했어."
    try:
        proc = subprocess.run(
            [exe, *args],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=GH_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, f"gh 를 실행하지 못했어: {e}"
    if proc.returncode != 0:
        tail = (
            proc.stderr.strip().splitlines() or proc.stdout.strip().splitlines() or [""]
        )[-1]
        return proc.returncode, tail
    return 0, proc.stdout


def pr_state(root: Path, pr: int) -> tuple[str, str] | str:
    """(body, headRefOid) of PR `pr`, or why gh could not read it."""
    rc, out = gh(root, ["pr", "view", str(pr), "--json", "body,headRefOid"])
    if rc != 0:
        return f"gh pr view {pr} 가 실패했어: {out}"
    try:
        data = json.loads(out)
        return str(data["body"] or ""), str(data["headRefOid"] or "")
    except (ValueError, KeyError, TypeError):
        return f"gh pr view {pr} 의 출력을 읽지 못했어."


# --- commands (called by sos_evidence.py) -----------------------------------

CHECK = "evidence"
USABLE = frozenset({"PASS", "N/A", "SKIP"})
BODY_NAME = "pr-body.md"


def _result(store: Path, head: str, base: str) -> dict[str, Any] | str:
    """The usable evidence result of head against base, or why there is none."""
    data = read_result(store, CHECK, head, base)
    if data is None or data.get("head") != head or data.get("base") != base:
        return (
            f"이 커밋의 증거가 없어({head[:12]}). sos_evidence.py run 으로 먼저 찍어."
        )
    status = data.get("status")
    if status not in USABLE:
        return f"이 커밋의 증거가 {status} 야. sos:done 으로 돌아가 고친 뒤 다시 찍어."
    return data


def _body_path(store: Path, head: str, base: str) -> Path:
    return store / "results" / head / folder_name(base) / BODY_NAME


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def cmd_body(store: Path, head: str, base: str, summary_file: Path) -> int:
    """Write the new PR body; print its path, then `--attach` and a file per line."""
    data = _result(store, head, base)
    if isinstance(data, str):
        print(data)
        return 1
    try:
        summary = summary_file.read_text(encoding="utf-8")
    except OSError as e:
        print(f"요약 파일을 읽지 못했어: {e}")
        return 2
    body = summary
    if data["status"] == "PASS":
        try:
            body = replace_region(summary, render_region(data))
        except ValueError as e:
            print(f"요약 파일의 {e}")
            return 1
    path = _body_path(store, head, base)
    _write(path, body)
    print(path)
    if data["status"] == "PASS":
        for f in attachments(data, store / "results" / head):
            print("--attach")
            print(f)
    return 0


def cmd_verify(root: Path, store: Path, head: str, base: str, pr: int) -> int:
    data = _result(store, head, base)
    if isinstance(data, str):
        print(data)
        return 1
    state = pr_state(root, pr)
    if isinstance(state, str):
        print(state)
        return 2
    body, pr_head = state
    problems = compare(data, parse_region(body), pr_head)
    for p in problems:
        print(f"  {p}")
    if problems:
        print(f"PR #{pr} 의 증거 영역이 증거 결과와 맞지 않아.")
        return 1
    print(f"PR #{pr} 의 증거 영역이 증거 결과와 맞아({head[:12]}).")
    return 0


def cmd_update(root: Path, store: Path, head: str, base: str, pr: int) -> int:
    """Swap the region of PR `pr` for this commit's evidence, then verify."""
    data = _result(store, head, base)
    if isinstance(data, str):
        print(data)
        return 1
    state = pr_state(root, pr)
    if isinstance(state, str):
        print(state)
        return 2
    body = state[0]
    if data["status"] == "N/A" and START not in body and END not in body:
        print("화면을 바꾸지 않은 커밋이고 본문에 증거 영역도 없어. 고칠 것이 없어.")
        return cmd_verify(root, store, head, base, pr)
    try:
        new = replace_region(body, render_region(data))
    except ValueError as e:
        print(f"PR #{pr} 본문의 {e} 손으로 고친 뒤 다시 돌려.")
        return 1
    path = _body_path(store, head, base)
    _write(path, new)
    args = ["pr", "edit", str(pr), "--body-file", str(path)]
    if data["status"] == "PASS":
        for f in attachments(data, store / "results" / head):
            args += ["--attach", str(f)]
    rc, out = gh(root, args)
    if rc != 0:
        print(f"gh pr edit {pr} 가 실패했어: {out}")
    checked = cmd_verify(root, store, head, base, pr)
    return 2 if rc != 0 else checked
