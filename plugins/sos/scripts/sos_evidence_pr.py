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
# Each file is a marker line `<!-- sos:file <name> sha256=<12> -->` and, under
# it, the one line that shows it: `![..](./name)` or a bare `./name` (video).
# `gh pr create|edit --body-file F --attach <file>` (gh 2.99+) rewrites each
# local reference to the uploaded asset. verify wants, for every file of the
# result, its marker with the same sha256 and a GitHub asset URL on the line
# under it; any other URL or ./ reference in the region is a problem. The first
# verify after an upload pins the URLs it saw (<sos>/results/<HEAD>/
# evidence-pins/); later verifies need the same URLs and refuse a URL pinned for
# another commit of the same PR. update swaps the region whole, leaves every
# byte outside it as it was, and pins again after its upload.
#
# A backend section (sos_effects_pr, `## 백엔드 증거`) follows the screen one
# inside the same region: body, update and verify take it as `backend`, the
# sos_effects_pr module, passed in by sos_evidence.py. The screen parse stops
# at its heading; a region with only that section has no screen section.
#
# Accepted limit: a URL swapped for another asset before that first verify is
# pinned as it is. ship runs verify right after `gh pr create`, so the window is
# one command; closing it would need sos to run the upload itself.

import hashlib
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
from sos_results import read_result, write_result  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above

START = "<!-- sos:evidence:start -->"
END = "<!-- sos:evidence:end -->"
SCREEN_HEADING = "## 화면 증거"
BACKEND_HEADING = "## 백엔드 증거"
AS_IS_HEADING = "### 바꾸기 전 (as-is)"
NO_EVIDENCE = "이 커밋의 증거 없음"
NEW_SCREEN = "새 화면"
GH_TIMEOUT = 120
SHA_RE = re.compile(r"찍은 커밋 `([0-9a-f]{7,40})`")
AC_HEADING_RE = re.compile(r"^### (AC-[0-9]+)(?![0-9])")
URL_ANY_RE = re.compile(r"https?://[^\s)\]>]+")
FILE_MARK_RE = re.compile(r"^<!-- sos:file (\S+) sha256=([0-9a-f]{12}) -->$")
ASSET = "https://github.com/user-attachments/assets/"
SHOWN_RE = re.compile(
    r"^!\[[^\]]*\]\((https://[^)\s]+|\./[^)\s]+)\)$|^(https://\S+|\./\S+)$"
)
LOCAL_RE = re.compile(r"\]\((\./[^)\s]+)\)|^\s*(\./\S+)\s*$")
TITLE_NOISE_RE = re.compile(r"AC-[0-9]+|@\w+")


def clean_title(title: str) -> str:
    """The E2E title without its AC IDs, @tags and URLs (a URL in the region is a file's)."""
    text = URL_ANY_RE.sub("(주소)", TITLE_NOISE_RE.sub(" ", title))
    # comment markers in a title would hide the lines under it from the parser;
    # a zero-width space keeps them as text
    text = text.replace("<!--", "<!-\u200b-").replace("-->", "-\u200b->")
    return " ".join(text.split()).strip(" —-:·")


def ref(kind: str, label: str, path: str, sha: str) -> list[str]:
    """A file marker and its local reference (the body sits in the evidence folder)."""
    name = path.rsplit("/", 1)[-1]
    mark = f"<!-- sos:file {name} sha256={sha[:12]} -->"
    # gh 2.107.0 turns a lone ![..](./x.webm) line into the bare asset URL,
    # which GitHub shows as a player; a bare ./x.webm line it leaves alone
    return [mark, f"![{label}](./{name})"]


def expected_files(result: dict[str, Any]) -> list[dict[str, str]]:
    """Every file the region shows: section (as-is or an AC), kind, path, sha256.

    An as-is shot named for an AC the result does not hold is left out, so it
    is neither shown nor attached."""
    acs = [a for a in result.get("acs") or []]
    ids = {a["id"] for a in acs}
    out = []
    for a in result.get("as_is") or []:
        ac = a.get("ac")
        if ac is None or ac in ids:
            out.append(
                {
                    "section": ac or "as-is",
                    "kind": "screenshot",
                    "path": a["path"],
                    "sha": a["sha256"],
                }
            )
    for a in acs:
        for f in a["files"]:
            out.append(
                {
                    "section": a["id"],
                    "kind": f["kind"],
                    "path": f["path"],
                    "sha": f["sha256"],
                }
            )
    return out


def _no_evidence(result: dict[str, Any]) -> list[str]:
    details = [str(d) for d in result.get("details") or []]
    why = "; ".join(details) or str(result.get("status"))
    head12 = str(result["head"])[:12]
    return [
        SCREEN_HEADING,
        "",
        f"찍은 커밋 `{head12}` · {NO_EVIDENCE}",
        "",
        f"이유: {why}",
    ]


def render_region(
    result: dict[str, Any], backend: str | None = None, screen: bool = True
) -> str:
    """The whole region, markers included: the screen section (unless screen is
    False) and then the backend section when there is one."""
    lines = _screen_lines(result) if screen else []
    if backend is not None:
        lines += ["", backend] if lines else [backend]
    return "\n".join([START, *lines, END])


def _screen_lines(result: dict[str, Any]) -> list[str]:
    if result.get("status") != "PASS":
        return _no_evidence(result)
    details = [str(d) for d in result.get("details") or []]
    files = expected_files(result)
    lines = [
        SCREEN_HEADING,
        "",
        f"찍은 커밋 `{str(result['head'])[:12]}` · {details[0] if details else ''}".rstrip(
            " ·"
        ),
        "",
    ]
    lines += [AS_IS_HEADING, ""]
    general = [f for f in files if f["section"] == "as-is"]
    for f in general:
        lines += ref("screenshot", "as-is", f["path"], f["sha"])
    if not general:
        per_ac = any(f["path"].rsplit("/", 1)[-1].startswith("as-is") for f in files)
        lines.append("AC 아래에 붙였어." if per_ac else NEW_SCREEN)
    for a in result.get("acs") or []:
        title = clean_title(str(a.get("title", "")))
        lines += ["", f"### {a['id']}" + (f" — {title}" if title else ""), ""]
        mine = [f for f in files if f["section"] == a["id"]]
        for n, f in enumerate(mine, start=1):
            label = (
                f"{a['id']} as-is"
                if f["path"].rsplit("/", 1)[-1].startswith("as-is")
                else f"{a['id']} {n}"
            )
            gap = [""] if f["kind"] == "video" else []
            lines += [*gap, *ref(f["kind"], label, f["path"], f["sha"]), *gap]
        lines += [f"- {note}" for note in a.get("notes") or []]
    return lines


def replace_region(body: str, region: str) -> str:
    """body with its one region swapped for `region`, or `region` added at the end.

    Every byte outside the region stays as it was."""
    starts, ends = body.count(START), body.count(END)
    if starts == 0 and ends == 0:
        if not body:
            return region + "\n"
        sep = "" if body.endswith("\n\n") else "\n" if body.endswith("\n") else "\n\n"
        return body + sep + region + "\n"
    s, e = body.find(START), body.find(END)
    if starts != 1 or ends != 1 or e < s:
        raise ValueError("증거 영역의 시작·끝 표식이 짝이 맞지 않아.")
    return body[:s] + region + body[e + len(END) :]


def _section_of(line: str) -> str:
    m = AC_HEADING_RE.match(line)
    if m:
        return m.group(1)
    return "as-is" if line.startswith(AS_IS_HEADING) else "기타"


def _refs(line: str) -> list[tuple[str, bool]]:
    """(reference, is it still local) for every URL or ./ reference on a line."""
    found = [(m.start(), m.group(0), False) for m in URL_ANY_RE.finditer(line)]
    found += [
        (m.start(), m.group(1) or m.group(2), True) for m in LOCAL_RE.finditer(line)
    ]
    return [(r, local) for _, r, local in sorted(found)]


def _shown(line: str) -> tuple[str, bool] | None:
    """The one reference a line shows on GitHub: an image `![..](x)` or a bare x.

    A URL anywhere else (in a comment, a link text, after other words) shows no
    picture, so it is not a file's reference."""
    m = SHOWN_RE.match(line.strip())
    if not m:
        return None
    r = m.group(1) or m.group(2)
    return r, r.startswith("./")


def parse_region(body: str) -> dict[str, Any] | None:
    """The one region of body: sha, file entries under their markers, loose references.

    None without any marker; {"broken": why} when the markers do not pair up."""
    starts, ends = body.count(START), body.count(END)
    if starts == 0 and ends == 0:
        return None
    s, e = body.find(START), body.find(END)
    if starts != 1 or ends != 1 or e < s:
        return {
            "broken": f"증거 영역 표식이 시작 {starts}개, 끝 {ends}개야. 영역은 정확히 하나여야 해."
        }
    text = body[s:e]
    lines = text.split("\n")
    cut = [i for i, ln in enumerate(lines) if ln.rstrip("\r") == BACKEND_HEADING]
    if cut:
        lines = lines[: cut[0]]
        if not any(ln.rstrip("\r") == SCREEN_HEADING for ln in lines):
            return None
        text = "\n".join(lines)
    sha = SHA_RE.search(text)
    parsed: dict[str, Any] = {
        "sha": sha.group(1) if sha else None,
        "entries": [],
        "loose": [],
        "sections": [],
        "no_evidence": NO_EVIDENCE in text,
    }
    section, pending, hidden = "기타", None, False
    for line in text.splitlines():
        # lines inside a multi-line HTML comment show nothing on GitHub
        opens = "<!--" in line and "-->" not in line.split("<!--")[-1]
        if hidden or opens:
            hidden = "-->" not in line.split("<!--")[-1] if opens else "-->" not in line
            parsed["loose"] += [
                {"section": section, "ref": r, "local": lo} for r, lo in _refs(line)
            ]
            continue
        if line.startswith("### "):
            if pending:
                parsed["entries"].append({**pending, "ref": None, "local": False})
                pending = None
            section = _section_of(line)
            parsed["sections"].append(section)
        mark = FILE_MARK_RE.match(line.strip())
        if mark:
            if pending:
                parsed["entries"].append({**pending, "ref": None, "local": False})
            pending = {"section": section, "name": mark.group(1), "sha": mark.group(2)}
            continue
        shown = _shown(line) if pending and not line.startswith("### ") else None
        if pending and shown:
            parsed["entries"].append({**pending, "ref": shown[0], "local": shown[1]})
            pending = None
            continue
        parsed["loose"] += [
            {"section": section, "ref": r, "local": lo} for r, lo in _refs(line)
        ]
    if pending:
        parsed["entries"].append({**pending, "ref": None, "local": False})
    return parsed


def _entry_problems(result: dict[str, Any], parsed: dict[str, Any]) -> list[str]:
    want = {
        (f["section"], f["path"].rsplit("/", 1)[-1]): f["sha"][:12]
        for f in expected_files(result)
    }
    ids = {a["id"] for a in result.get("acs") or []}
    problems = [
        f"{s} 는 증거 결과에 없는 AC 야."
        for s in dict.fromkeys(parsed["sections"])
        if s.startswith("AC-") and s not in ids
    ]
    got: dict[tuple[str, str], dict[str, Any]] = {}
    for en in parsed["entries"]:
        key = (en["section"], en["name"])
        if key in got or key not in want:
            problems.append(
                f"{en['section']} 아래의 {en['name']} 는 증거 결과에 없는 파일이야."
            )
            continue
        got[key] = en
    for (section, name), sha in want.items():
        en = got.get((section, name))
        if en is None:
            problems.append(f"{section} 의 {name} 가 증거 영역에 없어.")
        elif en["sha"] != sha:
            problems.append(
                f"{section} 의 {name} 가 다른 커밋의 파일이야(sha256 {en['sha']})."
            )
        elif en["ref"] is None:
            problems.append(f"{section} 의 {name} 에 올린 주소가 없어.")
        elif en["local"]:
            problems.append(f"올라가지 않은 파일이 남아 있어: {section} 의 {name}")
        elif not en["ref"].startswith(ASSET):
            problems.append(
                f"{section} 의 {name} 주소가 GitHub 첨부 주소가 아니야: {en['ref']}"
            )
    urls = [en["ref"] for en in parsed["entries"] if en["ref"] and not en["local"]]
    if len(set(urls)) != len(urls):
        problems.append("증거 영역에 같은 주소가 두 번 나와.")
    return problems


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
    if "broken" in parsed:
        return [*problems, parsed["broken"]]
    if not parsed["sha"] or not head.startswith(parsed["sha"]):
        problems.append(
            f"증거 영역의 커밋({parsed['sha'] or '없음'})이 증거를 찍은 커밋({head[:12]})과 달라."
        )
    for lo in parsed["loose"]:
        what = "올라가지 않은 파일" if lo["local"] else "표식 없는 주소"
        problems.append(f"{lo['section']} 아래에 {what}가 있어: {lo['ref']}")
    if result.get("status") != "PASS":
        if parsed["entries"] or not parsed["no_evidence"]:
            problems.append(f"증거가 없는 커밋인데 영역이 「{NO_EVIDENCE}」가 아니야.")
        return problems
    if not result.get("acs") or any(
        not any(f["kind"] == "screenshot" for f in a["files"])
        for a in result.get("acs") or []
    ):
        problems.append(
            "PASS 인데 증거 파일이 없는 AC 가 있어. sos_evidence.py run 이 쓴 결과가 아니야."
        )
    return problems + _entry_problems(result, parsed)


def uploaded(parsed: dict[str, Any] | None) -> dict[str, str]:
    """section/name -> uploaded URL, for the pin of a verified region."""
    if not parsed or "broken" in parsed:
        return {}
    return {
        f"{en['section']}/{en['name']}": en["ref"]
        for en in parsed["entries"]
        if en["ref"] and not en["local"]
    }


def attachments(result: dict[str, Any], head_dir: Path) -> list[Path]:
    """Every file the region references, as absolute paths, in region order."""
    return [head_dir / f["path"] for f in expected_files(result)]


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


def _backend_section(backend: Any, store: Path, head: str, base: str) -> str | None:
    """The backend section for this commit, None without one; ValueError when it must not be drawn."""
    return None if backend is None else backend.section_for(store, head, base)


def cmd_body(
    store: Path, head: str, base: str, summary_file: Path, backend: Any = None
) -> int:
    """Write the new PR body; print its path, then `--attach` and a file per line."""
    data = _result(store, head, base)
    if isinstance(data, str):
        print(data)
        return 1
    try:
        section = _backend_section(backend, store, head, base)
    except ValueError as e:
        print(e)
        return 1
    try:
        summary = summary_file.read_text(encoding="utf-8")
    except OSError as e:
        print(f"요약 파일을 읽지 못했어: {e}")
        return 2
    body = summary
    if data["status"] == "PASS" and not data.get("acs"):
        print("증거 결과가 PASS 인데 파일이 없어. sos_evidence.py run 으로 다시 찍어.")
        return 1
    screen = data["status"] == "PASS"
    if screen or section is not None:
        try:
            body = replace_region(summary, render_region(data, section, screen))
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


PINS = "evidence-pins"


def _pin_path(store: Path, head: str, base: str, pr: int) -> Path:
    """Outside the evidence folder: a new run at this HEAD replaces that folder whole."""
    return store / "results" / head / PINS / f"pr-{pr}@{base}.json"


def pin_problems(
    store: Path, head: str, base: str, pr: int, urls: dict[str, str]
) -> list[str]:
    """The URLs first verified for this commit stay the same, and none is an older commit's.

    The first verify runs right after the upload, so what it sees is what gh
    uploaded; it is written down then, and later verifies (the merge gate) compare."""
    pin = _pin_path(store, head, base, pr)
    if pin.is_file():
        try:
            pinned = json.loads(pin.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return [f"고정해 둔 주소 파일 {pin} 을 읽지 못했어."]
        return (
            [] if pinned == urls else ["처음 대조한 뒤로 증거 영역의 주소가 바뀌었어."]
        )
    older: set[str] = set()
    for other in (store / "results").glob(f"*/{PINS}/pr-{pr}@*.json"):
        if other != pin:
            try:
                older |= set(json.loads(other.read_text(encoding="utf-8")).values())
            except (OSError, ValueError, AttributeError):
                continue
    reused = sorted(set(urls.values()) & older)
    if reused:
        return [f"다른 커밋 때 올린 주소가 남아 있어: {u}" for u in reused]
    _write(pin, json.dumps(urls, ensure_ascii=False, indent=1))
    return []


def cmd_verify(
    root: Path, store: Path, head: str, base: str, pr: int, backend: Any = None
) -> int:
    data = _result(store, head, base)
    if isinstance(data, str):
        print(data)
        return 1
    state = pr_state(root, pr)
    if isinstance(state, str):
        print(state)
        return 2
    body, pr_head = state
    parsed = parse_region(body)
    problems = compare(data, parsed, pr_head)
    if backend is not None:
        problems += backend.section_problems(store, head, base, body)
    if not problems and data["status"] == "PASS":
        problems = pin_problems(store, head, base, pr, uploaded(parsed))
    for p in problems:
        print(f"  {p}")
    if problems:
        print(f"PR #{pr} 의 증거 영역이 증거 결과와 맞지 않아.")
        return 1
    print(f"PR #{pr} 의 증거 영역이 증거 결과와 맞아({head[:12]}).")
    return 0


def cmd_update(
    root: Path, store: Path, head: str, base: str, pr: int, backend: Any = None
) -> int:
    """Swap the region of PR `pr` for this commit's evidence, then verify."""
    data = _result(store, head, base)
    if isinstance(data, str):
        print(data)
        return 1
    try:
        section = _backend_section(backend, store, head, base)
    except ValueError as e:
        print(f"{e} 본문은 고치지 않았어.")
        return 1
    state = pr_state(root, pr)
    if isinstance(state, str):
        print(state)
        return 2
    body, pr_head = state
    if pr_head != head:
        print(
            f"PR #{pr} 의 머리({pr_head[:12] or '?'})가 증거를 찍은 커밋({head[:12]})과 달라. "
            "이 커밋을 푸시했는지, 그 커밋에서 다시 찍었는지 봐. 본문은 고치지 않았어."
        )
        return 1
    if (
        data["status"] == "N/A"
        and section is None
        and START not in body
        and END not in body
    ):
        print("화면을 바꾸지 않은 커밋이고 본문에 증거 영역도 없어. 고칠 것이 없어.")
        return cmd_verify(root, store, head, base, pr, backend)
    # without a screen change the region holds the backend section alone
    screen = not (data["status"] == "N/A" and section is not None)
    try:
        new = replace_region(body, render_region(data, section, screen))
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
    if rc == 0:
        # a new upload hands out new URLs: the pin of this commit is taken again
        _pin_path(store, head, base, pr).unlink(missing_ok=True)
    if rc != 0:
        print(f"gh pr edit {pr} 가 실패했어: {out}")
    checked = cmd_verify(root, store, head, base, pr, backend)
    return 2 if rc != 0 else checked


def _file_problems(store: Path, head: str, data: dict[str, Any]) -> list[str]:
    """Every file the result records is there with the sha256 it records."""
    problems = []
    head_dir = store / "results" / head
    recorded = [f for a in data.get("acs") or [] for f in a["files"]]
    recorded += list(data.get("as_is") or [])
    for f in recorded:
        p = head_dir / f["path"]
        try:
            digest = hashlib.sha256(p.read_bytes()).hexdigest()
        except OSError:
            problems.append(f"evidence: 기록된 증거 파일이 없어: {f['path']}")
            continue
        if digest != f.get("sha256"):
            problems.append(f"evidence: 증거 파일이 찍은 뒤 바뀌었어: {f['path']}")
    return problems


def cmd_gate(
    root: Path,
    store: Path,
    head: str,
    base: str,
    pr: int | None,
    kinds: tuple[bool, bool] | None,
) -> int:
    """The stealth merge gate: compare, never take again (done.sh checks the tests).

    kinds is (browser screen changed, native screen changed) for base...head,
    sorted again here so a result written by hand cannot say N/A for a screen."""
    if kinds is None:
        print("evidence: 바뀐 파일을 읽지 못했어.")
        return 2
    if not any(kinds):
        write_result(
            store,
            CHECK,
            head,
            base,
            "N/A",
            ["화면 파일을 바꾸지 않았어(관문이 다시 가름)."],
        )
        print("evidence: N/A — 화면 파일을 바꾸지 않았어.")
        return 0
    if pr is None:
        print("evidence: 화면을 바꿨는데 PR 번호가 없어 증거 영역을 대조할 수 없어.")
        return 1
    data = read_result(store, CHECK, head, base)
    if data is None or data.get("head") != head or data.get("base") != base:
        print(
            f"evidence: 화면을 바꿨는데 이 커밋({head[:12]})의 증거 결과가 없어. sos_evidence.py run 으로 찍어."
        )
        return 1
    if data.get("status") != "PASS":
        shown = "; ".join(str(d) for d in (data.get("details") or [])[:3])
        print(
            f"evidence: 화면을 바꿨는데 증거 결과가 {data.get('status')} 야. {shown}".rstrip()
        )
        return 1
    problems = _file_problems(store, head, data)
    state = pr_state(root, pr)
    if isinstance(state, str):
        print(f"evidence: {state}")
        return 2
    body, pr_head = state
    parsed = parse_region(body)
    problems += [f"evidence: {p}" for p in compare(data, parsed, pr_head)]
    if not problems:
        if not _pin_path(store, head, base, pr).is_file():
            problems.append(
                "evidence: 올린 뒤 대조한 기록이 없어. gh pr create 바로 뒤에 sos_evidence.py verify 를 돌려."
            )
        else:
            problems += [
                f"evidence: {p}"
                for p in pin_problems(store, head, base, pr, uploaded(parsed))
            ]
    for p in problems:
        print(p)
    return 1 if problems else 0
