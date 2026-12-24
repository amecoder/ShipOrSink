#!/usr/bin/env python3
from __future__ import annotations

# sos:ship evidence step — screenshots (and recordings) of the AC scenarios,
# bound to HEAD and kept outside the work tree.
#
#   sos_evidence.py [--cwd DIR] run <base> [--e2e-dir DIR]
#
# run sorts the files changed since <base>, checks the tools, runs the E2E
# tests whose title names an AC ID through Playwright, and records
# <sos>/results/<HEAD>/evidence@<base>.json (sos_results) with the files copied
# to <sos>/results/<HEAD>/evidence/. The last stdout line is
# `EVIDENCE <STATUS> <one-line summary>`:
#   N/A    no browser or native screen file changed
#   SKIP   a screen changed but there is nothing to take or upload: a native
#          screen 「지원 안 함: 네이티브 화면」, or 「건너뜀: gh <ver>|gh 없음|
#          playwright 없음|브라우저 없음|AC 시나리오 없음」, or a mask list
#          without the fixture's 「가림 적용」 marker 「가림 적용 안 됨」
#   PASS   every chosen AC scenario passed and left a screenshot
#   FAIL   a scenario failed, the app did not start, or the time limit passed
#          (go back to sos:done)
#   ERROR  not a repository, base not found, uncommitted changes, or a broken
#          .sos-evidence.json
# Exit 0 = PASS, N/A or SKIP; 1 = FAIL; 2 = ERROR.
#
# Playwright is only ever called as `npx --no-install playwright` (no registry
# fetch), with the evidence config template copied to a scratch folder.
# During a stealth run only the ACs of merged tasks and the current task run
# (sos_stealth_scope.required_acs); the result keeps that list as `scope`.
# Environment: SOS_EVIDENCE_TIMEOUT (seconds for all Playwright calls, default
# 300); SOS_EVIDENCE_NPX / SOS_EVIDENCE_GH point at other executables (tests).

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
# scripts/ is put on sys.path just above, which neither Ruff nor Pyright follow
from sos_evidence_run import (  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
    Proc,
    Scenario,
    ac_entries,
    grep_for,
    last_line,
    report_failures,
    run_proc,
    scenarios_of,
)
from sos_results import git, sos_root, write_result  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
from sos_stealth import load, running  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above
from sos_stealth_scope import required_acs  # noqa: E402  # pyright: ignore[reportMissingImports]  # see above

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
    unknown = sorted(set(data) - {"e2eDir", "mask"})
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


def is_test_path(path: str, e2e_dir: str) -> bool:
    name = Path(path).name
    if ".test." in name or ".spec." in name or "__tests__" in Path(path).parts:
        return True
    return path == e2e_dir or path.startswith(e2e_dir + "/")


def file_text(root: Path, revs: tuple[str, ...], path: str) -> str:
    """The file at the first revision that has it (HEAD, then the merge base)."""
    for rev in revs:
        text = git(root, "show", f"{rev}:{path}")
        if text is not None:
            return text
    return ""


def classify(root: Path, base: str, settings: Settings) -> tuple[bool, bool] | None:
    """(browser screen changed, native screen changed), or None when git fails."""
    names = git(root, "diff", "--no-renames", "--name-only", f"{base}...HEAD")
    merge_base = git(root, "merge-base", base, "HEAD")
    if names is None or merge_base is None:
        return None
    browser = native = False
    for path in names.splitlines():
        ext = Path(path).suffix.lower()
        if not path or is_test_path(path, settings.e2e_dir):
            continue
        if ext in BROWSER_EXT:
            browser = True
        elif ext in NATIVE and not native:
            native = bool(
                NATIVE[ext].search(file_text(root, ("HEAD", merge_base), path))
            )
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


def project_dir(root: Path, test_dir: Path) -> Path:
    """The nearest folder at or above the E2E folder holding a package.json."""
    for d in (test_dir, *test_dir.parents):
        if (d / "package.json").is_file():
            return d
        if d == root:
            break
    return root


def make_plan(root: Path, settings: Settings, out: Path, budget: float) -> Plan | None:
    npx = executable("SOS_EVIDENCE_NPX", "npx")
    if npx is None:
        return None
    test_dir = root / settings.e2e_dir
    project = project_dir(root, test_dir)
    env = {
        **os.environ,
        "SOS_EVIDENCE_PROJECT": str(project),
        "SOS_EVIDENCE_TEST_DIR": str(test_dir),
        "SOS_EVIDENCE_OUT": str(out),
    }
    base_cfg = next(
        (project / n for n in BASE_CONFIGS if (project / n).is_file()), None
    )
    if base_cfg is not None:
        env["SOS_EVIDENCE_BASE_CONFIG"] = str(base_cfg)
    if settings.mask:
        env["SOS_EVIDENCE_MASK"] = json.dumps(list(settings.mask))
    return Plan(npx, project, test_dir, env, budget)


def pw(plan: Plan, args: list[str], clock: Callable[[], float]) -> Proc:
    left = max(plan.deadline - clock(), 0.1)
    return run_proc(
        [plan.npx, "--no-install", "playwright", *args], plan.project, plan.env, left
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


def copy_files(ctx: Ctx, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Copy each AC's files to results/<HEAD>/evidence/ and record path + sha256."""
    dest = ctx.store / "results" / ctx.head / "evidence"
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)
    stored = []
    for e in entries:
        files = []
        for n, f in enumerate(e["files"], start=1):
            src = Path(f["path"])
            target = dest / f"{e['id']}-{n}{src.suffix}"
            shutil.copyfile(src, target)
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            files.append(
                {"kind": f["kind"], "path": f"evidence/{target.name}", "sha256": digest}
            )
        stored.append({**e, "files": files})
    return stored


def counts(entries: list[dict[str, Any]]) -> str:
    shots = sum(1 for e in entries for f in e["files"] if f["kind"] == "screenshot")
    videos = sum(1 for e in entries for f in e["files"] if f["kind"] == "video")
    return f"AC {len(entries)}개, 스크린샷 {shots}, 영상 {videos}"


def judge_run(
    proc: Proc, report: dict[str, Any] | None, timeout: float
) -> Outcome | None:
    """FAIL or SKIP from a finished Playwright run, or None when it passed."""
    if proc.timed_out:
        return Outcome(
            "FAIL", f"시간 한도 {timeout:g}초를 넘겼어. sos:done 으로 돌아가 고쳐."
        )
    if "Executable doesn't exist" in proc.out:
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
    return None


def read_report(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def list_scenarios(
    plan: Plan, cfg: Path, clock: Callable[[], float]
) -> Outcome | list[Scenario]:
    proc = pw(plan, ["test", "--config", str(cfg), "--list", "--reporter=json"], clock)
    try:
        text = proc.stdout
        listed = json.loads(text[text.find("{") :]) if "{" in text else None
    except ValueError:
        listed = None
    if proc.timed_out or proc.rc != 0 or not isinstance(listed, dict):
        why = (
            "시간 한도를 넘겼어"
            if proc.timed_out
            else last_line(proc.out) or f"exit {proc.rc}"
        )
        return Outcome(
            "FAIL", f"E2E 목록을 읽지 못했어: {why} — sos:done 으로 돌아가 고쳐."
        )
    return scenarios_of(listed)


def take(ctx: Ctx, settings: Settings, scope: set[str] | None) -> Outcome:
    """Steps 3-7 for a browser screen change: tools, scenarios, run, collect."""
    problem = gh_problem()
    tmp = Path(tempfile.mkdtemp(prefix="sos-evidence."))
    try:
        clock = time.monotonic
        budget = timeout_budget()
        plan = make_plan(ctx.root, settings, tmp / "out", clock() + budget)
        if problem is not None:
            return Outcome("SKIP", problem)
        if plan is None or pw(plan, ["--version"], clock).rc != 0:
            return Outcome("SKIP", "건너뜀: playwright 없음")
        if not plan.test_dir.is_dir():
            return Outcome(
                "SKIP",
                "건너뜀: AC 시나리오 없음",
                (f"E2E 폴더 {settings.e2e_dir} 가 없어.",),
            )
        cfg = tmp / TEMPLATE.name
        shutil.copyfile(TEMPLATE, cfg)
        listed = list_scenarios(plan, cfg, clock)
        if isinstance(listed, Outcome):
            return listed
        picked = chosen_scenarios(listed, scope)
        if not picked:
            return Outcome("SKIP", "건너뜀: AC 시나리오 없음")
        ids = sorted({a for s in picked for a in s.acs})
        proc = pw(plan, ["test", "--config", str(cfg), "--grep", grep_for(ids)], clock)
        report = read_report(tmp / "out" / "report.json")
        entries = ac_entries(report or {}, scope, bool(settings.mask), MASK_NOTE)
        bad = judge_run(proc, report, budget)
        if bad is not None:
            # results without files: a failed run leaves nothing to show in a PR
            return Outcome(
                bad.status,
                bad.summary,
                bad.details,
                {"acs": [{**e, "files": []} for e in entries]},
            )
        return collected(ctx, entries)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def collected(ctx: Ctx, entries: list[dict[str, Any]]) -> Outcome:
    stored = copy_files(ctx, entries)
    missing = [
        e["id"]
        for e in stored
        if not any(f["kind"] == "screenshot" for f in e["files"])
    ]
    notes = sorted({n for e in stored for n in e["notes"]})
    summary = counts(stored)
    if missing:
        why = "; ".join(notes) or "스크린샷 없음"
        return Outcome(
            "SKIP",
            f"{why} ({', '.join(missing)}) · {summary}",
            (summary, *notes),
            {"acs": stored},
        )
    return Outcome("PASS", summary, (summary, *notes), {"acs": stored})


def evidence(ctx: Ctx, settings: Settings) -> Outcome:
    kinds = classify(ctx.root, ctx.base, settings)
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


def cmd_run(cwd: Path, base_ref: str, e2e_dir: str | None) -> int:
    root_s = git(cwd, "rev-parse", "--show-toplevel")
    store = sos_root(cwd)
    head = git(cwd, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    if not root_s or store is None or not head:
        return finish(None, Outcome("ERROR", "git 저장소나 HEAD 를 찾지 못했어."))
    base = git(cwd, "rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}")
    if not base:
        return finish(None, Outcome("ERROR", f"기준 커밋 {base_ref} 를 찾지 못했어."))
    root = Path(root_s)
    ctx = Ctx(root, store, head, base)
    dirty = git(root, "status", "--porcelain")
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
    out = evidence(ctx, settings)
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
    a = ap.parse_args(argv)
    return cmd_run(Path(a.cwd).resolve(), a.base, a.e2e_dir)


if __name__ == "__main__":
    sys.exit(main())
