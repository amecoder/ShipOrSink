#!/usr/bin/env python3
from __future__ import annotations

# sos:ship evidence step — screenshots (and recordings) of the AC scenarios,
# bound to HEAD and kept outside the work tree.
#
#   sos_evidence.py [--cwd DIR] run    <base> [--e2e-dir DIR] [--preview-dir DIR]
#   sos_evidence.py [--cwd DIR] body   <base> --summary-file FILE
#   sos_evidence.py [--cwd DIR] update <base> --pr N
#   sos_evidence.py [--cwd DIR] verify <base> --pr N
#   sos_evidence.py [--cwd DIR] gate   <base> --head SHA --pr N
#
# body, update and verify write and check the PR body region (sos_evidence_pr),
# with the backend section of the effects result (sos_effects_pr) after the
# screen one: body and update refuse an effects FAIL or ERROR.
# run --preview-dir takes the as-is shots of the design preview (as-is.png,
# as-is.AC-02.png): the to-be shots are taken at the as-is width and both sides
# are kept with the evidence. gate is the stealth merge gate's check: it sorts
# the changed files again (N/A when no screen changed, written by itself), and
# for a screen change wants a PASS result whose files are intact and whose PR
# region matches what the first verify pinned. It never takes the evidence again.
#
# run sorts the files changed since <base>, checks the tools, runs the E2E
# tests whose title names an AC ID through Playwright, and records
# <sos>/results/<HEAD>/evidence@<base>.json (sos_results) with the files copied
# to <sos>/results/<HEAD>/evidence@<base>/. The last stdout line is
# `EVIDENCE <STATUS> <one-line summary>`:
#   N/A    no browser or native screen file changed
#   SKIP   a screen changed but there is nothing to take or upload: a native
#          screen 「지원 안 함: 네이티브 화면」, or 「건너뜀: gh <ver>|gh 없음|
#          playwright 없음|브라우저 없음|AC 시나리오 없음」, or a mask list
#          without the fixture's 「가림 적용」 marker 「가림 적용 안 됨」
#   PASS   every chosen AC scenario ran, passed and left a screenshot (and a
#          recording when tagged @video)
#   FAIL   a scenario failed or was left out of the run, the app did not
#          start, or the time limit passed (go back to sos:done)
#   ERROR  not a repository, base not found, uncommitted changes, a broken
#          .sos-evidence.json, HEAD or the work tree moved during the run, or
#          the run broke off (the result stays the ERROR written at its start)
# Exit 0 = PASS, N/A or SKIP; 1 = FAIL; 2 = ERROR.
#
# Playwright is only ever called as `npx --no-install playwright` (no registry
# fetch), with the evidence config template copied to a scratch folder and
# inherited PLAYWRIGHT_* / PW_TEST_* settings dropped (the JSON report path is
# set to the scratch folder). Which files are screens does not depend on the
# E2E folder setting: test files are told by name (.test. / .spec.) or folder
# (e2e/, __tests__/), so pointing --e2e-dir at src/ cannot hide a change.
# During a stealth run only the ACs of merged tasks and the current task run
# (sos_stealth_scope.required_acs); the result keeps that list as `scope`.
# Environment: SOS_EVIDENCE_TIMEOUT (seconds for all Playwright calls, default
# 300); SOS_EVIDENCE_NPX / SOS_EVIDENCE_GH point at other executables (tests).

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
# scripts/ is put on sys.path just above, which neither Ruff nor Pyright follow
from sos_evidence_run import (  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
    GAP_SHOT,
    PASSED,
    Proc,
    Scenario,
    ac_entries,
    browser_missing,
    dropped,
    grep_for,
    last_line,
    report_failures,
    run_proc,
    scenarios_of,
)
from sos_evidence_pr import cmd_body, cmd_gate, cmd_update, cmd_verify  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
import sos_effects_pr  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
from sos_evidence_store import (  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
    as_is_shots,
    discard,
    png_width,
    promote,
    stage_as_is,
    stage_files,
)
from sos_results import git, sos_root, write_result  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
from sos_stealth import load, running  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
from sos_stealth_scope import required_acs  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
from sos_tree import own_changes  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above

CHECK = "evidence"
GH_MIN_ATTACH = (2, 99, 0)
DEFAULT_TIMEOUT = 300
SETTINGS_FILE = ".sos-evidence.json"
TEMPLATE = (
    Path(__file__).resolve().parent.parent
    / "standards/common/testing-templates/playwright.evidence.config.ts"
)
BROWSER_EXT = frozenset({".tsx", ".jsx", ".vue", ".svelte", ".css", ".html"})
NATIVE = {
    ".swift": re.compile(r"^\s*import\s+SwiftUI\b", re.M),
    ".kt": re.compile(r"@Composable\b"),
    ".dart": re.compile(r"""^\s*import\s+['"]package:flutter/""", re.M),
}
NATIVE_NOTE = "지원 안 함: 네이티브 화면"
MASK_NOTE = "가림 적용 안 됨"
BASE_CONFIGS = tuple(
    f"playwright.config.{e}" for e in ("ts", "js", "mts", "mjs", "cts", "cjs")
)
# test folders count only at the repository root: src/pages/e2e/ is a route
TEST_DIRS = frozenset({"e2e", "__tests__"})
# "_test." is a Go convention; in web code it names pages like ab_test.tsx
TEST_NAME_MARKS = (".test.", ".spec.")
NO_TESTS = "No tests found"
RUNNING_NOTE = "증거를 찍는 중이거나 찍다가 멈췄어. 다시 찍어."
# inherited reporter and runner settings could send output into the work tree
PW_ENV_PREFIXES = ("PLAYWRIGHT_", "PW_TEST_")
PW_ENV_KEEP = frozenset(
    {
        "PLAYWRIGHT_BROWSERS_PATH",
        "PLAYWRIGHT_DOWNLOAD_HOST",
        "PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD",
    }
)
EXIT = {"PASS": 0, "N/A": 0, "SKIP": 0, "FAIL": 1, "ERROR": 2}


class SettingsError(ValueError):
    """.sos-evidence.json is not what the step can read."""


@dataclass(frozen=True)
class Settings:
    e2e_dir: str = "e2e"
    mask: tuple[str, ...] = ()


@dataclass(frozen=True)
class Ctx:
    root: Path
    store: Path
    head: str
    base: str
    preview: tuple[tuple[str | None, Path], ...] = ()

    @property
    def width(self) -> int | None:
        """The as-is width the to-be shots are taken at (the screen shot first)."""
        shots = sorted(self.preview, key=lambda s: s[0] is not None)
        return next((w for _, p in shots if (w := png_width(p))), None)


@dataclass(frozen=True)
class Outcome:
    status: str
    summary: str
    details: tuple[str, ...] = ()
    extra: dict[str, Any] | None = None


def load_settings(root: Path) -> Settings:
    """Read .sos-evidence.json; a missing file means the defaults."""
    p = root / SETTINGS_FILE
    if not p.is_file():
        return Settings()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SettingsError(f"{SETTINGS_FILE} 를 읽지 못했어: {e}") from e
    if not isinstance(data, dict):
        raise SettingsError(f"{SETTINGS_FILE} 는 JSON 객체여야 해.")
    # "effects" belongs to the backend evidence (sos_effects.py), which checks it
    unknown = sorted(set(data) - {"e2eDir", "mask", "effects"})
    if unknown:
        raise SettingsError(
            f"{SETTINGS_FILE} 에 모르는 열쇠가 있어: {', '.join(unknown)}"
        )
    e2e = data.get("e2eDir", "e2e")
    mask = data.get("mask", [])
    if not isinstance(e2e, str) or not e2e.strip():
        raise SettingsError(
            f"{SETTINGS_FILE} 의 e2eDir 은 빈 글이 아닌 문자열이어야 해."
        )
    if not isinstance(mask, list) or not all(
        isinstance(m, str) and m.strip() for m in mask
    ):
        raise SettingsError(
            f"{SETTINGS_FILE} 의 mask 는 선택자 문자열의 목록이어야 해."
        )
    return Settings(e2e_dir=e2e.strip().strip("/"), mask=tuple(mask))


def is_test_path(path: str) -> bool:
    """A test file by its name, or by a test folder at the repository root.

    The E2E folder the run reads (--e2e-dir, e2eDir) is left out: set to src/
    it would hide every screen. A deeper folder named e2e/ may be a page route.
    """
    p = PurePosixPath(path)
    if any(mark in p.name for mark in TEST_NAME_MARKS):
        return True
    return len(p.parts) > 1 and p.parts[0] in TEST_DIRS


def changed_paths(root: Path, base: str, head: str) -> list[str] | None:
    """Paths changed in base...head, as they are (NUL-separated, never quoted)."""
    try:
        proc = subprocess.run(
            ("git", "-C", str(root), "-c", "core.quotePath=false", "diff")
            + ("--no-renames", "--name-only", "-z", f"{base}...{head}"),
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return [n for n in proc.stdout.split("\0") if n]


def native_screen(root: Path, revs: tuple[str, ...], path: str) -> bool:
    """A native screen file at any of revs: one side is enough (added or removed)."""
    pattern = NATIVE[PurePosixPath(path).suffix.lower()]
    return any(pattern.search(git(root, "show", f"{rev}:{path}") or "") for rev in revs)


def classify(root: Path, base: str, head: str) -> tuple[bool, bool] | None:
    """(browser screen changed, native screen changed), or None when git fails."""
    names = changed_paths(root, base, head)
    merge_base = git(root, "merge-base", base, head)
    if names is None or merge_base is None:
        return None
    browser = native = False
    for path in names:
        ext = PurePosixPath(path).suffix.lower()
        if is_test_path(path):
            continue
        if ext in BROWSER_EXT:
            browser = True
        elif ext in NATIVE and not native:
            native = native_screen(root, (head, merge_base), path)
    return browser, native


def executable(env_name: str, name: str) -> str | None:
    chosen = os.environ.get(env_name)
    if chosen:
        return chosen if os.access(chosen, os.X_OK) else None
    return shutil.which(name)


def gh_problem() -> str | None:
    """Why gh cannot upload the evidence (`gh pr create --attach`), or None."""
    gh = executable("SOS_EVIDENCE_GH", "gh")
    if gh is None:
        return "건너뜀: gh 없음"
    proc = run_proc([gh, "--version"], Path.cwd(), dict(os.environ), 30)
    m = re.search(r"gh version (\d+)\.(\d+)\.(\d+)", proc.out)
    if proc.rc != 0 or not m:
        return "건너뜀: gh 버전을 읽지 못함"
    version = tuple(int(x) for x in m.groups())
    return None if version >= GH_MIN_ATTACH else f"건너뜀: gh {'.'.join(m.groups())}"


@dataclass(frozen=True)
class Plan:
    npx: str
    project: Path
    test_dir: Path
    env: dict[str, str]
    deadline: float


@dataclass(frozen=True)
class Run:
    """One Playwright session: plan, scratch folder, config copy, clock."""

    plan: Plan
    tmp: Path
    cfg: Path
    clock: Callable[[], float]
    budget: float

    @property
    def out(self) -> Path:
        return self.tmp / "out"


def project_dir(root: Path, test_dir: Path) -> Path:
    """The nearest folder at or above the E2E folder holding a package.json."""
    for d in (test_dir, *test_dir.parents):
        if (d / "package.json").is_file():
            return d
        if d == root:
            break
    return root


def clean_env(environ: dict[str, str]) -> dict[str, str]:
    """The environment without inherited Playwright reporter or runner settings."""
    return {
        k: v
        for k, v in environ.items()
        if k in PW_ENV_KEEP or not k.startswith(PW_ENV_PREFIXES)
    }


def make_plan(
    root: Path, settings: Settings, tmp: Path, deadline: float, width: int | None
) -> Plan | None:
    npx = executable("SOS_EVIDENCE_NPX", "npx")
    if npx is None:
        return None
    test_dir = root / settings.e2e_dir
    project = project_dir(root, test_dir)
    env = {
        **clean_env(dict(os.environ)),
        "SOS_EVIDENCE_PROJECT": str(project),
        "SOS_EVIDENCE_TEST_DIR": str(test_dir),
        "SOS_EVIDENCE_OUT": str(tmp / "out"),
    }
    base_cfg = next(
        (project / n for n in BASE_CONFIGS if (project / n).is_file()), None
    )
    if base_cfg is not None:
        env["SOS_EVIDENCE_BASE_CONFIG"] = str(base_cfg)
    if settings.mask:
        env["SOS_EVIDENCE_MASK"] = json.dumps(list(settings.mask))
    if width is not None:
        env["SOS_EVIDENCE_VIEWPORT_WIDTH"] = str(width)
    return Plan(npx, project, test_dir, env, deadline)


def pw(plan: Plan, args: list[str], clock: Callable[[], float], report: Path) -> Proc:
    """npx --no-install playwright <args>, its JSON report bound to `report`."""
    env = {**plan.env, "PLAYWRIGHT_JSON_OUTPUT_FILE": str(report)}
    return run_proc(
        [plan.npx, "--no-install", "playwright", *args],
        plan.project,
        env,
        plan.deadline - clock(),
    )


def timeout_budget() -> float:
    raw = os.environ.get("SOS_EVIDENCE_TIMEOUT", "")
    try:
        value = float(raw) if raw else DEFAULT_TIMEOUT
    except ValueError:
        value = DEFAULT_TIMEOUT
    return value if value > 0 else DEFAULT_TIMEOUT


def stealth_scope(root: Path) -> set[str] | None:
    """ACs a running stealth run asks for now, or None (no run, or unclear scope)."""
    loaded = load(root)
    if loaded is None or not running(loaded[1]):
        return None
    return required_acs(loaded[1])


def chosen_scenarios(
    found: list[Scenario], scope: set[str] | None
) -> tuple[Scenario, ...]:
    keep = []
    for s in found:
        acs = tuple(a for a in s.acs if scope is None or a in scope)
        if acs:
            keep.append(Scenario(s.title, acs))
    return tuple(keep)


def counts(entries: list[dict[str, Any]]) -> str:
    shots = sum(1 for e in entries for f in e["files"] if f["kind"] == "screenshot")
    videos = sum(1 for e in entries for f in e["files"] if f["kind"] == "video")
    return f"AC {len(entries)}개, 스크린샷 {shots}, 영상 {videos}"


def timed_out(budget: float) -> Outcome:
    return Outcome(
        "FAIL", f"시간 한도 {budget:g}초를 넘겼어. sos:done 으로 돌아가 고쳐."
    )


def judge_run(
    proc: Proc,
    report: dict[str, Any] | None,
    budget: float,
    picked: tuple[Scenario, ...],
) -> Outcome | None:
    """FAIL or SKIP from a finished Playwright run, or None when it passed."""
    if proc.timed_out:
        return timed_out(budget)
    if (report is None or proc.rc != 0) and browser_missing(report, proc.out):
        return Outcome(
            "SKIP",
            "건너뜀: 브라우저 없음",
            ("npx playwright install chromium 으로 깔아.",),
        )
    if report is None:
        why = last_line(proc.out) or f"exit {proc.rc}"
        return Outcome(
            "FAIL", f"리포트 없이 끝났어: {why} — sos:done 으로 돌아가 고쳐."
        )
    failed = report_failures(report)
    if failed or proc.rc != 0:
        shown = "; ".join(failed[:5]) or last_line(proc.out) or f"exit {proc.rc}"
        return Outcome("FAIL", f"E2E 실패: {shown} — sos:done 으로 돌아가 고쳐.")
    missing = dropped(report, picked)
    if missing:
        shown = "; ".join(missing[:5])
        return Outcome(
            "FAIL",
            f"고른 시나리오가 실행 결과에 없어: {shown} — test.only 나 조건을 보고 sos:done 으로 돌아가 고쳐.",
        )
    return None


def read_report(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def listed_report(proc: Proc, file: Path) -> dict[str, Any] | None:
    """The --list report: the JSON output file when written, else stdout."""
    if file.is_file():
        return read_report(file)
    text = proc.stdout
    try:
        data = json.loads(text[text.find("{") :]) if "{" in text else None
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def list_scenarios(run: Run) -> Outcome | list[Scenario]:
    args = ["test", "--config", str(run.cfg), "--list", "--reporter=json"]
    proc = pw(
        run.plan, [*args, "--pass-with-no-tests"], run.clock, run.tmp / "list.json"
    )
    if proc.timed_out:
        return timed_out(run.budget)
    if proc.rc != 0 and NO_TESTS in proc.out:
        return []
    listed = listed_report(proc, run.tmp / "list.json")
    if proc.rc != 0 or listed is None:
        why = last_line(proc.out) or f"exit {proc.rc}"
        return Outcome(
            "FAIL", f"E2E 목록을 읽지 못했어: {why} — sos:done 으로 돌아가 고쳐."
        )
    return scenarios_of(listed)


def prepare(ctx: Ctx, settings: Settings, tmp: Path) -> Outcome | Run:
    """Steps 3-4: gh and Playwright present, the E2E folder there, config copied."""
    problem = gh_problem()
    clock = time.monotonic
    budget = timeout_budget()
    plan = make_plan(ctx.root, settings, tmp, clock() + budget, ctx.width)
    if problem is not None:
        return Outcome("SKIP", problem)
    if plan is None:
        return Outcome("SKIP", "건너뜀: playwright 없음")
    version = pw(plan, ["--version"], clock, tmp / "version.json")
    if version.timed_out:
        return timed_out(budget)
    if version.rc != 0:
        return Outcome("SKIP", "건너뜀: playwright 없음")
    if not plan.test_dir.is_dir():
        return Outcome(
            "SKIP",
            "건너뜀: AC 시나리오 없음",
            (f"E2E 폴더 {settings.e2e_dir} 가 없어.",),
        )
    cfg = tmp / TEMPLATE.name
    shutil.copyfile(TEMPLATE, cfg)
    return Run(plan, tmp, cfg, clock, budget)


def take(ctx: Ctx, settings: Settings, scope: set[str] | None) -> Outcome:
    """Steps 3-7 for a browser screen change: tools, scenarios, run, collect."""
    tmp = Path(tempfile.mkdtemp(prefix="sos-evidence."))
    try:
        run = prepare(ctx, settings, tmp)
        if isinstance(run, Outcome):
            return run
        listed = list_scenarios(run)
        if isinstance(listed, Outcome):
            return listed
        picked = chosen_scenarios(listed, scope)
        if not picked:
            return Outcome("SKIP", "건너뜀: AC 시나리오 없음")
        ids = sorted({a for s in picked for a in s.acs})
        args = [
            "test",
            "--config",
            str(run.cfg),
            "--forbid-only",
            "--grep",
            grep_for(ids),
        ]
        proc = pw(run.plan, args, run.clock, run.out / "report.json")
        report = read_report(run.out / "report.json")
        entries = ac_entries(
            report or {}, scope, bool(settings.mask), MASK_NOTE, run.out
        )
        bad = judge_run(proc, report, run.budget, picked)
        if bad is not None:
            # results without files: a failed run leaves nothing to show in a PR
            files_cut = [{**e, "files": []} for e in entries]
            return Outcome(bad.status, bad.summary, bad.details, {"acs": files_cut})
        return collected(ctx, entries)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def moved(ctx: Ctx) -> str | None:
    """Why HEAD or the work tree is no longer what the run started from, or None."""
    head = git(ctx.root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    if head != ctx.head:
        return f"찍는 동안 HEAD 가 바뀌었어({ctx.head[:12]} → {(head or '?')[:12]}). 다시 찍어."
    dirty = own_changes(ctx.root)
    if dirty is None or dirty:
        return "찍는 동안 작업 트리가 바뀌었어. 바뀐 것을 되돌리고 다시 찍어."
    return None


def collected(ctx: Ctx, entries: list[dict[str, Any]]) -> Outcome:
    staged, stored = stage_files(ctx.store / "results" / ctx.head, ctx.base, entries)
    ids = {e["id"] for e in stored}
    # an as-is shot for an AC this run did not take has no place in the region
    shots = tuple(s for s in ctx.preview if s[0] is None or s[0] in ids)
    try:
        as_is = stage_as_is(staged, ctx.base, shots)
    except OSError:
        discard(staged)
        raise
    changed = moved(ctx)
    if changed is not None:
        discard(staged)
        return Outcome("ERROR", changed)
    promote(staged, ctx.base)
    missing = [
        e["id"]
        for e in stored
        if e["result"] != PASSED
        or e["gaps"]
        or not any(f["kind"] == "screenshot" for f in e["files"])
    ]
    notes = sorted({n for e in stored for n in (*e["notes"], *e["gaps"])})
    summary = counts(stored)
    if missing:
        why = "; ".join(notes) or GAP_SHOT
        return Outcome(
            "SKIP",
            f"{why} ({', '.join(missing)}) · {summary}",
            (summary, *notes),
            {"acs": stored, "as_is": as_is},
        )
    return Outcome("PASS", summary, (summary, *notes), {"acs": stored, "as_is": as_is})


def evidence(ctx: Ctx, settings: Settings) -> Outcome:
    kinds = classify(ctx.root, ctx.base, ctx.head)
    if kinds is None:
        return Outcome("ERROR", "바뀐 파일을 읽지 못했어.")
    browser, native = kinds
    if not browser and not native:
        return Outcome("N/A", "화면 파일을 바꾸지 않았어.")
    if not browser:
        return Outcome("SKIP", NATIVE_NOTE)
    scope = stealth_scope(ctx.root)
    got = take(ctx, settings, scope)
    extra = {
        "scope": sorted(scope) if scope is not None else None,
        "mask": len(settings.mask),
    }
    extra = {**extra, "acs": [], **(got.extra or {})}
    if native and got.status == "PASS":
        return Outcome(
            "SKIP", f"{NATIVE_NOTE} · {got.summary}", (*got.details, NATIVE_NOTE), extra
        )
    details = got.details if got.summary in got.details else (got.summary, *got.details)
    if native:
        details = (*details, NATIVE_NOTE)
    return Outcome(got.status, got.summary, details, extra)


def finish(ctx: Ctx | None, out: Outcome) -> int:
    if ctx is not None:
        details = list(out.details) if out.details else [out.summary]
        write_result(
            ctx.store, CHECK, ctx.head, ctx.base, out.status, details, out.extra
        )
    print(f"EVIDENCE {out.status} {out.summary}")
    return EXIT[out.status]


def guarded(ctx: Ctx, settings: Settings) -> Outcome:
    """evidence(), with file errors and a moved HEAD or tree recorded as ERROR."""
    try:
        out = evidence(ctx, settings)
    except OSError as e:
        return Outcome("ERROR", f"증거 파일을 다루지 못했어: {e}")
    changed = moved(ctx) if out.status != "ERROR" else None
    return out if changed is None else Outcome("ERROR", changed)


def cmd_run(
    cwd: Path, base_ref: str, e2e_dir: str | None, preview_dir: str | None
) -> int:
    root_s = git(cwd, "rev-parse", "--show-toplevel")
    store = sos_root(cwd)
    head = git(cwd, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    if not root_s or store is None or not head:
        return finish(None, Outcome("ERROR", "git 저장소나 HEAD 를 찾지 못했어."))
    base = git(cwd, "rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}")
    if not base:
        return finish(None, Outcome("ERROR", f"기준 커밋 {base_ref} 를 찾지 못했어."))
    base = fork_point(cwd, base, head)
    root = Path(root_s)
    preview = as_is_shots(root / preview_dir) if preview_dir else ()
    ctx = Ctx(root, store, head, base, preview)
    # an earlier PASS of this HEAD and base must not outlive a run that breaks off
    write_result(store, CHECK, head, base, "ERROR", [RUNNING_NOTE])
    dirty = own_changes(root)
    if dirty is None:
        return finish(ctx, Outcome("ERROR", "git status 가 실패했어."))
    if dirty:
        return finish(
            ctx, Outcome("ERROR", "커밋하지 않은 변경이 있어. 커밋한 뒤 다시 찍어.")
        )
    try:
        settings = load_settings(root)
    except SettingsError as e:
        return finish(ctx, Outcome("ERROR", str(e)))
    if e2e_dir:
        settings = Settings(e2e_dir=e2e_dir.strip().strip("/"), mask=settings.mask)
    out = guarded(ctx, settings)
    for line in out.details:
        if line != out.summary:
            print(f"  {line}")
    return finish(ctx, out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sos_evidence")
    ap.add_argument("--cwd", default=".")
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="take the evidence of HEAD against <base>")
    run.add_argument("base")
    run.add_argument("--e2e-dir")
    run.add_argument("--preview-dir")
    body = sub.add_parser("body", help="write the PR body with the evidence region")
    body.add_argument("base")
    body.add_argument("--summary-file", required=True)
    for name, text in (("update", "swap the region of a PR"), ("verify", "check a PR")):
        p = sub.add_parser(name, help=text)
        p.add_argument("base")
        p.add_argument("--pr", type=int, required=True)
    gate = sub.add_parser("gate", help="the stealth merge gate's evidence check")
    gate.add_argument("base")
    gate.add_argument("--head", required=True)
    gate.add_argument("--pr", type=int)
    a = ap.parse_args(argv)
    cwd = Path(a.cwd).resolve()
    if a.cmd == "run":
        return cmd_run(cwd, a.base, a.e2e_dir, a.preview_dir)
    return pr_command(cwd, a)


def fork_point(cwd: Path, base: str, head: str) -> str:
    """The commit the branch left base at: results are keyed by it, so a base
    branch that moves on (a fetch before the overlap check) keeps them found.
    The diff base...head is the same either way."""
    return git(cwd, "merge-base", base, head) or base


def pr_command(cwd: Path, a: argparse.Namespace) -> int:
    """body / update / verify: HEAD and base resolved as run does."""
    root_s = git(cwd, "rev-parse", "--show-toplevel")
    store = sos_root(cwd)
    rev = getattr(a, "head", None) or "HEAD"
    head = git(cwd, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}")
    base = git(cwd, "rev-parse", "--verify", "--quiet", f"{a.base}^{{commit}}")
    if not root_s or store is None or not head or not base:
        print("git 저장소, HEAD 나 기준 커밋을 찾지 못했어.")
        return 2
    base = fork_point(cwd, base, head)
    if a.cmd == "body":
        return cmd_body(store, head, base, Path(a.summary_file), sos_effects_pr)
    if a.cmd == "update":
        return cmd_update(Path(root_s), store, head, base, a.pr, sos_effects_pr)
    if a.cmd == "gate":
        kinds = classify(Path(root_s), base, head)
        return cmd_gate(Path(root_s), store, head, base, a.pr, kinds)
    return cmd_verify(Path(root_s), store, head, base, a.pr, sos_effects_pr)


if __name__ == "__main__":
    sys.exit(main())
