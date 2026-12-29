#!/usr/bin/env python3
from __future__ import annotations

# sos:ship backend evidence — what an API change does to its responses, rows,
# events and outbound calls, recorded at the merge-base and at HEAD.
#
#   sos_effects.py [--cwd DIR] run  <base>
#   sos_effects.py [--cwd DIR] gate <base> --head SHA [--pr N]
#
# gate is the stealth merge gate's check (sos_effects_pr.gate): it sorts the
# changed files again (N/A when no backend file changed, written by itself),
# and for a backend change wants a PASS result, or the SKIP 「건너뜀: effects.sh
# 없음」 when HEAD really has no recorder, and a PR body whose backend section
# is the one drawn from that result. It never records again.
#
# run sorts the files changed since <base>. Without a backend file (source code
# that is not a screen and not a test) the result is N/A and nothing runs.
# Otherwise both commits are exported with `git archive` to scratch folders
# outside the work tree, and the project's effects recorder (effects.sh at the
# repository root, or settings `effects.script` in .sos-evidence.json) runs
# there: `bash <script> --list` names the scenarios, one per line, and
# `bash <script> <scenario>` prints one effects JSON object on stdout with the
# keys response, db_rows, events and outbound_http. A scenario belongs to the
# AC IDs in its name; during a stealth run only the ACs of merged tasks and of
# the current task run (sos_stealth_scope.required_acs). Every run gets
# SOS_EFFECTS_SIDE (base|head), SOS_EFFECTS_SPANS (a file it may write spans
# to) and SOS_EFFECTS_REPO (the real repository root, for caches).
# The result also carries "deps" (sos_effects_deps): the import edges between
# in-repo modules that HEAD adds to the merge-base, drawn as a Mermaid
# flowchart — kept for every status after both copies are exported, SKIP too.
# Every AC carries "trace" (sos_effects_trace): the spans its HEAD run wrote to
# SOS_EFFECTS_SPANS as a Mermaid sequenceDiagram, or why there is none; a
# broken span file is noted there and never changes the status.
# Raw output is never written: sos_effects_diff masks and fixes it first.
# The result is <sos>/results/<HEAD>/effects@<base>.json (sos_results). The
# last stdout line is `EFFECTS <STATUS> <one-line summary>`:
#   N/A    no backend file changed
#   SKIP   「건너뜀: effects.sh 없음」 or 「건너뜀: AC 시나리오 없음」
#   PASS   every chosen scenario ran at HEAD and printed an effects JSON
#   FAIL   a HEAD run failed, printed no effects JSON, or the time limit
#          passed (go back to sos:done); a failing or missing base run is not
#          a FAIL, its rows read 「변경 전 실패」 / 「변경 전 없음」
#   ERROR  not a repository, base not found, uncommitted changes, a broken
#          .sos-evidence.json, an export that failed, or HEAD or the work tree
#          moved during the run (the result stays the ERROR written at its start)
# Exit 0 = PASS, N/A or SKIP; 1 = FAIL; 2 = ERROR.
# Environment: SOS_EFFECTS_TIMEOUT (seconds for all recorder calls, default 900).

import argparse
import io
import json
import os
import posixpath
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
# scripts/ is put on sys.path just above, which neither Ruff nor Pyright follow
from sos_effects_diff import (  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
    Prepared,
    changed_count,
    check_shape,
    diff_rows,
    prepare,
)
from sos_effects_deps import compare  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
from sos_effects_pr import NO_SCRIPT, gate, recorder_mark, utf8_safe, utf8_text  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
from sos_effects_trace import trace_of  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
from sos_evidence import (  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
    BROWSER_EXT,
    NATIVE,
    SETTINGS_FILE,
    changed_paths,
    fork_point,
    native_screen,
    stealth_scope,
)
from sos_evidence_run import Proc, ac_ids, ac_key  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
from sos_results import git, sos_root, write_result  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
from sos_tree import own_changes  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above

CHECK = "effects"
DEFAULT_TIMEOUT = 900
DEFAULT_SCRIPT = "effects.sh"
BACKEND_EXT = frozenset(
    {".py", ".ts", ".mts", ".cts", ".js", ".mjs", ".cjs", ".kt", ".kts", ".java"}
    | {".go", ".rs", ".rb", ".php", ".cs", ".scala", ".ex", ".exs", ".sql"}
)
TEST_DIRS = frozenset({"test", "tests", "__tests__", "e2e"})
TEST_MARKS = (".test.", ".spec.", "_test.")
NO_SCENARIO = "건너뜀: AC 시나리오 없음"
RUNNING_NOTE = "효과를 기록하는 중이거나 기록하다가 멈췄어. 다시 돌려."
BASE_NONE, BASE_FAILED, BASE_OK = "없음", "실패", "ok"
EXIT = {"PASS": 0, "N/A": 0, "SKIP": 0, "FAIL": 1, "ERROR": 2}


class SettingsError(ValueError):
    """The effects part of .sos-evidence.json is not what run can read."""


@dataclass(frozen=True)
class Settings:
    script: str = DEFAULT_SCRIPT
    mask: frozenset[str] = frozenset()
    volatile: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Outcome:
    status: str
    summary: str
    details: tuple[str, ...] = ()
    extra: dict[str, Any] | None = None


def _names(data: dict[str, Any], key: str) -> frozenset[str]:
    v = data.get(key, [])
    if not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v):
        raise SettingsError(
            f"{SETTINGS_FILE} 의 effects.{key} 는 열쇠 이름 문자열의 목록이어야 해."
        )
    return frozenset(x.strip() for x in v)


def load_settings(root: Path) -> Settings:
    """The `effects` object of .sos-evidence.json; missing file or key = defaults."""
    p = root / SETTINGS_FILE
    if not p.is_file():
        return Settings()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SettingsError(f"{SETTINGS_FILE} 를 읽지 못했어: {e}") from e
    if not isinstance(data, dict):
        raise SettingsError(f"{SETTINGS_FILE} 는 JSON 객체여야 해.")
    fx = data.get("effects", {})
    if not isinstance(fx, dict):
        raise SettingsError(f"{SETTINGS_FILE} 의 effects 는 JSON 객체여야 해.")
    unknown = sorted(set(fx) - {"script", "mask", "volatile"})
    if unknown:
        raise SettingsError(
            f"{SETTINGS_FILE} 의 effects 에 모르는 열쇠가 있어: {', '.join(unknown)}"
        )
    script = fx.get("script", DEFAULT_SCRIPT)
    script = posixpath.normpath(script) if isinstance(script, str) and script else ""
    parts = PurePosixPath(script).parts
    if not parts or script in (".", "/") or script.startswith("/") or ".." in parts:
        raise SettingsError(
            f"{SETTINGS_FILE} 의 effects.script 는 저장소 안의 상대 경로여야 해."
        )
    return Settings(script, _names(fx, "mask"), _names(fx, "volatile"))


def is_test(path: str) -> bool:
    p = PurePosixPath(path)
    name = p.name
    if any(m in name for m in TEST_MARKS) or name == "conftest.py":
        return True
    if name.startswith("test_") and name.endswith(".py"):
        return True
    return any(part in TEST_DIRS for part in p.parts[:-1])


def backend_changed(root: Path, base: str, head: str) -> bool | None:
    """Whether base...head changes a backend file; None when git fails."""
    names = changed_paths(root, base, head)
    merge_base = git(root, "merge-base", base, head)
    if names is None or merge_base is None:
        return None
    for path in names:
        ext = PurePosixPath(path).suffix.lower()
        if ext not in BACKEND_EXT or ext in BROWSER_EXT or is_test(path):
            continue
        if ext in NATIVE and native_screen(root, (head, merge_base), path):
            continue
        return True
    return False


def export(root: Path, rev: str, dest: Path) -> None:
    """The tree of rev into dest (git archive); OSError when it fails."""
    proc = subprocess.run(
        ("git", "-C", str(root), "archive", "--format=tar", rev),
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise OSError(
            f"git archive {rev[:12]} 가 실패했어: {proc.stderr.decode(errors='replace').strip()}"
        )
    dest.mkdir(parents=True, exist_ok=True)
    try:
        with tarfile.open(fileobj=io.BytesIO(proc.stdout)) as tar:
            tar.extractall(dest, filter="data")
    except (
        tarfile.TarError
    ) as e:  # an absolute or outside link is refused by the data filter
        raise OSError(f"커밋 {rev[:12]} 사본을 풀지 못했어: {e}") from e


@dataclass(frozen=True)
class Captured(Proc):
    # stdout went past MAX_OUTPUT: what is kept is only its start
    overflow: bool = False


def capture(
    argv: list[str], cwd: Path, env: dict[str, str], timeout: float
) -> Captured:
    """Run argv in its own process group with output kept in memory only.

    Raw recorder output may hold secrets before masking, so it never goes
    through a file; the whole group goes when it ends or times out."""
    if timeout <= 0:
        return Captured(124, "", "", timed_out=True)
    try:
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except OSError as e:
        return Captured(127, "", str(e))
    # wait for the process, not for the end of its output: a child left in
    # the background (or in a session of its own) may hold the pipes open
    bufs: list[bytearray] = [bytearray(), bytearray()]
    stop = threading.Event()
    readers = [
        threading.Thread(target=_drain, args=(pipe, buf, stop), daemon=True)
        for pipe, buf in ((proc.stdout, bufs[0]), (proc.stderr, bufs[1]))
    ]
    for t in readers:
        t.start()
    timed_out = False
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
    _kill(proc)
    if timed_out:
        proc.wait()
    for t in readers:
        t.join(DRAIN_GRACE)
    # a reader still blocked on a pipe some stray process holds keeps nothing more
    stop.set()
    overflow = len(bufs[0]) > MAX_OUTPUT
    out, err = (bytes(b[:MAX_OUTPUT]).decode("utf-8", errors="replace") for b in bufs)
    return Captured(proc.returncode, out, err, timed_out, overflow)


DRAIN_GRACE = 2.0  # seconds to read what is left after the process ended
MAX_OUTPUT = 32 * 1024 * 1024  # bytes kept per stream; more is not one effects JSON


def _drain(pipe: Any, buf: bytearray, stop: threading.Event) -> None:
    try:
        for chunk in iter(lambda: pipe.read1(65536), b""):
            if stop.is_set():
                return
            if len(buf) <= MAX_OUTPUT:  # one byte past the cap marks the overflow
                buf.extend(chunk[: MAX_OUTPUT + 1 - len(buf)])
    except (OSError, ValueError):
        pass


def _kill(proc: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def _reject(name: str) -> Any:
    raise ValueError(f"JSON 이 아닌 값 {name}")


def loads(text: str) -> Any:
    """Strict JSON: NaN and Infinity are not JSON and never reach a result."""
    return json.loads(text, parse_constant=_reject)


@dataclass
class Recorder:
    """One side's copy and the shared clock."""

    side: str
    copy: Path
    script: str
    repo: Path
    tmp: Path
    deadline: float

    def present(self) -> bool:
        return (self.copy / self.script).is_file()

    def call(self, args: list[str], spans: Path | None = None) -> Captured:
        # GIT_DIR, GIT_WORK_TREE and the like would point git in the copy back at the real repository
        kept = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env = {
            **kept,
            "SOS_EFFECTS_SIDE": self.side,
            "SOS_EFFECTS_REPO": str(self.repo),
            "SOS_EFFECTS_SPANS": str(
                spans or self.tmp / f"spans-{self.side}-list.json"
            ),
        }
        return capture(
            ["bash", str(self.copy / self.script), *args],
            self.copy,
            env,
            self.deadline - time.monotonic(),
        )

    def listed(self) -> list[str] | None:
        """Scenario names, or None when --list fails."""
        proc = self.call(["--list"])
        if proc.timed_out or proc.rc != 0 or proc.overflow:
            return None
        return [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]


def timeout_budget() -> float:
    raw = os.environ.get("SOS_EFFECTS_TIMEOUT", "")
    try:
        value = float(raw) if raw else DEFAULT_TIMEOUT
    except ValueError:
        value = DEFAULT_TIMEOUT
    return value if value > 0 else DEFAULT_TIMEOUT


def pick(names: list[str], scope: set[str] | None) -> list[tuple[str, tuple[str, ...]]]:
    """(scenario, its ACs in scope) for every scenario naming an AC in scope.

    A scenario that also names an AC out of scope still runs for the ACs in
    scope (it is the only record of them); its result is filed under those
    ACs only, so no out-of-scope AC gets an entry (SPEC AC-08)."""
    out = []
    for n in names:
        acs = tuple(a for a in ac_ids(n) if scope is None or a in scope)
        if acs:
            out.append((n, acs))
    return out


def fail(summary: str) -> Outcome:
    return Outcome("FAIL", f"{summary} — sos:done 으로 돌아가 고쳐.")


def spans_file(rec: Recorder, n: int) -> Path:
    return rec.tmp / f"spans-head-{n}.json"


def run_head(rec: Recorder, name: str, n: int, s: Settings) -> Prepared | Outcome:
    proc = rec.call([name], spans_file(rec, n))
    if proc.timed_out:
        return fail(f"시간 한도 {timeout_budget():g}초를 넘겼어({name})")
    if proc.overflow:
        return fail(f"시나리오 「{name}」의 출력이 {MAX_OUTPUT >> 20} MiB 를 넘었어")
    if proc.rc != 0:
        # stderr is raw (not masked): it is left out of the result
        return fail(
            f"시나리오 「{name}」가 exit {proc.rc} 로 끝났어(오류 출력은 가리기 전 글이라 옮기지 않았어. 그 시나리오를 직접 돌려 봐)"
        )
    try:
        data = loads(proc.stdout)
    except ValueError:
        return fail(f"시나리오 「{name}」의 출력이 JSON 이 아니야")
    problem = check_shape(data)
    if problem:
        return fail(f"시나리오 「{name}」: {problem}")
    return prepare(data, s.mask, s.volatile)


LIST_FAILED = "list-failed"


def run_base(
    rec: Recorder, listed: set[str] | str | None, name: str, s: Settings
) -> tuple[str, Prepared | None]:
    if listed == LIST_FAILED:
        return BASE_FAILED, None
    if listed is None or name not in listed:
        return BASE_NONE, None
    proc = rec.call([name], rec.tmp / "spans-base.json")
    try:
        ok = proc.rc == 0 and not proc.timed_out and not proc.overflow
        data = loads(proc.stdout) if ok else None
    except ValueError:
        data = None
    if data is None or check_shape(data):
        return BASE_FAILED, None
    return BASE_OK, prepare(data, s.mask, s.volatile)


def record(
    head: Recorder, base: Recorder, s: Settings, scope: set[str] | None
) -> Outcome:
    if not head.present():
        return Outcome("SKIP", NO_SCRIPT)
    names = head.listed()
    if names is None:
        return fail("효과 기록 스크립트의 --list 가 실패했어")
    picked = pick(names, scope)
    if not picked:
        return Outcome("SKIP", NO_SCENARIO)
    base_names: set[str] | str | None = None
    if base.present():
        listed = base.listed()
        base_names = LIST_FAILED if listed is None else set(listed)
    acs: list[dict[str, Any]] = []
    for n, (name, ids) in enumerate(picked):
        got = run_head(head, name, n, s)
        if isinstance(got, Outcome):
            return got
        trace = trace_of(spans_file(head, n), s.mask, s.volatile)
        state, before = run_base(base, base_names, name, s)
        rows = diff_rows(before, got)
        effects = {"base": before.effects if before else None, "head": got.effects}
        acs += [
            {
                "id": a,
                "scenario": name,
                "base_state": state,
                "rows": rows,
                "trace": trace,
                "effects": effects,
            }
            for a in ids
        ]
    acs.sort(key=lambda a: ac_key(a["id"]))
    rows_n = sum(
        changed_count(a["rows"]) for a in {a["scenario"]: a for a in acs}.values()
    )
    summary = f"AC {len({a['id'] for a in acs})}개, 차이 {rows_n}줄"
    return Outcome("PASS", summary, (summary,), {"acs": acs})


@dataclass(frozen=True)
class Ctx:
    root: Path
    store: Path
    head: str
    base: str


def moved(ctx: Ctx) -> str | None:
    head = git(ctx.root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    if head != ctx.head:
        return f"기록하는 동안 HEAD 가 바뀌었어({ctx.head[:12]} → {(head or '?')[:12]}). 다시 돌려."
    dirty = own_changes(ctx.root)
    if dirty is None or dirty:
        return "기록하는 동안 작업 트리가 바뀌었어. 되돌리고 다시 돌려."
    return None


def effects(ctx: Ctx, s: Settings) -> Outcome:
    changed = backend_changed(ctx.root, ctx.base, ctx.head)
    if changed is None:
        return Outcome("ERROR", "바뀐 파일을 읽지 못했어.")
    if not changed:
        return Outcome("N/A", "백엔드 파일을 바꾸지 않았어.")
    scope = stealth_scope(ctx.root)
    tmp = Path(tempfile.mkdtemp(prefix="sos-effects.")).resolve()
    if tmp.is_relative_to(ctx.root.resolve()):
        shutil.rmtree(tmp, ignore_errors=True)
        return Outcome(
            "ERROR",
            "임시 폴더(TMPDIR)가 저장소 안이야. 사본은 작업 트리 밖에서 돌아야 해. TMPDIR 을 저장소 밖으로 두고 다시 돌려.",
        )
    try:
        export(ctx.root, ctx.head, tmp / "head")
        export(ctx.root, ctx.base, tmp / "base")
        deps = compare(tmp / "base", tmp / "head", is_test)
        deadline = time.monotonic() + timeout_budget()
        recs = [
            Recorder(side, tmp / side, s.script, ctx.root, tmp, deadline)
            for side in ("head", "base")
        ]
        got = record(recs[0], recs[1], s, scope)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    extra = {
        "scope": sorted(scope) if scope is not None else None,
        "script": s.script,
        "acs": [],
        "deps": deps,
    }
    summary, details = got.summary, got.details
    if got.status == "PASS":
        summary = f"{summary}, 새 의존 {len(deps['new'])}"
        details = (summary,)
    return Outcome(got.status, summary, details, {**extra, **(got.extra or {})})


def finish(ctx: Ctx | None, out: Outcome) -> int:
    if ctx is not None:
        # a lone surrogate from a recorder's JSON escape cannot be written as UTF-8
        details = utf8_safe(list(out.details) if out.details else [out.summary])
        extra = utf8_safe(dict(out.extra or {}))
        # what only run writes: the gate and the PR section want it (sos_effects_pr)
        whole: dict[str, Any] = {"check": CHECK, "head": ctx.head, "base": ctx.base}
        whole |= {"status": out.status, "details": details, **extra}
        extra["recorder"] = recorder_mark(whole)
        write_result(ctx.store, CHECK, ctx.head, ctx.base, out.status, details, extra)
    print(utf8_text(f"EFFECTS {out.status} {out.summary}"))
    return EXIT[out.status]


def resolve(cwd: Path, base_ref: str, rev: str = "HEAD") -> Ctx | str:
    root_s = git(cwd, "rev-parse", "--show-toplevel")
    store = sos_root(cwd)
    head = git(cwd, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}")
    if not root_s or store is None or not head:
        return "git 저장소나 HEAD 를 찾지 못했어."
    base = git(cwd, "rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}")
    if not base:
        return f"기준 커밋 {base_ref} 를 찾지 못했어."
    return Ctx(Path(root_s), store, head, fork_point(cwd, base, head))


def cmd_run(cwd: Path, base_ref: str) -> int:
    ctx = resolve(cwd, base_ref)
    if isinstance(ctx, str):
        return finish(None, Outcome("ERROR", ctx))
    # an earlier PASS of this HEAD and base must not outlive a run that breaks off
    write_result(ctx.store, CHECK, ctx.head, ctx.base, "ERROR", [RUNNING_NOTE])
    dirty = own_changes(ctx.root)
    if dirty is None or dirty:
        why = (
            "git status 가 실패했어."
            if dirty is None
            else "커밋하지 않은 변경이 있어. 커밋한 뒤 다시 돌려."
        )
        return finish(ctx, Outcome("ERROR", why))
    try:
        out = effects(ctx, load_settings(ctx.root))
    except SettingsError as e:
        return finish(ctx, Outcome("ERROR", str(e)))
    except OSError as e:
        return finish(ctx, Outcome("ERROR", f"커밋 사본을 다루지 못했어: {e}"))
    changed = moved(ctx) if out.status != "ERROR" else None
    if changed is not None:
        out = Outcome("ERROR", changed)
    return finish(ctx, out)


def blob_at(root: Path, head: str, path: Any) -> bool:
    """Whether the tree of head holds a file at path (a relative path)."""
    if not isinstance(path, str) or not path or path.startswith("/"):
        return False
    path = posixpath.normpath(path)
    if path == "." or ".." in PurePosixPath(path).parts:
        return False
    return git(root, "cat-file", "-t", f"{head}:{path}") == "blob"


def cmd_gate(cwd: Path, base_ref: str, rev: str, pr: int | None) -> int:
    ctx = resolve(cwd, base_ref, rev)
    if isinstance(ctx, str):
        print(f"effects: {ctx}")
        return 2
    try:
        settings = load_settings(ctx.root)
    except SettingsError as e:
        print(f"effects: {e}")
        return 2

    def script_there(data: dict[str, Any]) -> bool:
        # the recorder the settings name now, or the one the result was taken with
        return blob_at(ctx.root, ctx.head, settings.script) or blob_at(
            ctx.root, ctx.head, data.get("script")
        )

    changed = backend_changed(ctx.root, ctx.base, ctx.head)
    return gate(ctx.root, ctx.store, ctx.head, ctx.base, pr, changed, script_there)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sos_effects")
    ap.add_argument("--cwd", default=".")
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="record the effects of HEAD against <base>")
    run.add_argument("base")
    g = sub.add_parser("gate", help="the stealth merge gate's effects check")
    g.add_argument("base")
    g.add_argument("--head", required=True)
    g.add_argument("--pr", type=int)
    a = ap.parse_args(argv)
    if a.cmd == "gate":
        return cmd_gate(Path(a.cwd).resolve(), a.base, a.head, a.pr)
    return cmd_run(Path(a.cwd).resolve(), a.base)


if __name__ == "__main__":
    sys.exit(main())
