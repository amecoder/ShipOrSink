from __future__ import annotations

# Playwright stand-in for tests/_evidence_lib.sh (contract in that file's header).
# Extra switches for the PR #101 review cases, all off unless their file exists:
#   pw-version "sleep"  `--version` hangs 30 s (pids in sleep.pids)
#   pw-strict           behave as Playwright 1.57 does where the plain fake is
#                       lenient: `--list` with no test and no --pass-with-no-tests
#                       fails "No tests found", and a JSON report goes only to
#                       $PLAYWRIGHT_JSON_OUTPUT_FILE when that is set
#   tests.tsv status "skipped"  the test is reported skipped, with no files
#   mode only       the first test carries test.only: --forbid-only fails the
#                   run, otherwise only that test runs
#   mode empty      the report is `{}` and the run exits 0
#   mode novideo    @video tests leave no recording
#   mode foreign    the screenshot attachment points at a PNG outside the output folder
#   mode emptyshot  the screenshot attachment is an empty file
#   mode mutate     the run appends a line to README.md in its folder
#   mode commit     the run makes a commit in its folder (HEAD moves)
#   mode orphan     leaves a child that ignores SIGTERM and holds stdout, then
#                   sleeps 30 s (pids in sleep.pids)
#   marker          JSON body of the evidence fixture's `sos-mask` marker: every
#                   test attaches it, and the masked `sos-evidence` screenshot
#                   when the marker says screenshot true
#   mode attachold  no page screenshot: the test only calls
#                   testInfo.attach('screenshot', { path: <old PNG> }), which
#                   Playwright copies to <test folder>/attachments/<name>-<sha1>.png
# As Playwright 1.57 does: a third tests.tsv column adds tags (`@video`); the
# JSON report lists tags without the `@` (reporters/json.js), the project grep
# sees title and tags; test folders sit in <SOS_EVIDENCE_OUT>/results (the
# evidence config's outputDir), and the page screenshot is test-finished-1.png,
# test-failed-1.png when the test failed.
import base64
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import time
import zlib

F = os.environ["EV_FAKE"]
args = sys.argv[1:]


def read(name, default=""):
    try:
        with open(os.path.join(F, name), encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return default


def opt(name, short=None):
    for i, a in enumerate(args):
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
        if a in (name, short) and i + 1 < len(args):
            return args[i + 1]
    return None


def png(text):
    def chunk(kind, data):
        c = kind + data
        return (
            struct.pack(">I", len(data))
            + c
            + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\x10\x20\x30" * 4 for _ in range(4))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"tEXt", b"Title\x00" + text.encode())
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


if "--no-install" not in args:
    sys.exit("npx: refusing to install from the registry (fake)")
rest = [a for a in args if a != "--no-install"]
if not rest or rest[0] != "playwright":
    sys.exit("fake npx: only playwright")
rest = rest[1:]
STRICT = os.path.exists(os.path.join(F, "pw-strict"))


def mask_marker(d, title, n, attach):
    """What evidence-fixture.ts attaches, added to `attach`: the masked
    screenshot when the marker says so (testInfo.attach copies it to
    attachments/sos-evidence-<sha1>.png; its sha256 goes into the marker when
    the marker has none, and into masked.sha) and the `sos-mask` JSON body.
    marker-mode bends it for the PR #103 review cases: dup (a second marker
    with video true before the real one), plain (the marker as text/plain),
    foreignshot (an extra unmasked PNG attached as sos-evidence), foreignvideo
    (the recording lives in another test's folder), pathlessvideo (the
    recording attachment has no path), extravideo (a second recording, as
    another context leaves, in the test folder). The marker's `pages` is 1
    unless it gives one. Titles holding a line of nomarker get
    no marker at all."""
    if any(t and t in title for t in read("nomarker").splitlines()):
        return
    body = json.loads(read("marker"))
    body.setdefault("pages", 1)
    mode = read("marker-mode")
    if body.get("screenshot"):
        data = png(f"masked {title}#{n}")
        p = os.path.join(
            d, "attachments", f"sos-evidence-{hashlib.sha1(data).hexdigest()}.png"
        )
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(data)
        sha = hashlib.sha256(data).hexdigest()
        body.setdefault("sha256", sha)
        with open(os.path.join(F, "masked.sha"), "a", encoding="utf-8") as fh:
            fh.write(sha + "\n")
        attach.append({"name": "sos-evidence", "contentType": "image/png", "path": p})
    if mode == "foreignshot":
        data = png(f"unmasked {title}#{n}")
        p = os.path.join(
            d, "attachments", f"sos-evidence-{hashlib.sha1(data).hexdigest()}.png"
        )
        with open(p, "wb") as fh:
            fh.write(data)
        attach.append({"name": "sos-evidence", "contentType": "image/png", "path": p})
    for a in attach:
        if a["name"] != "video":
            continue
        if mode == "foreignvideo":
            other = os.path.join(os.path.dirname(d), f"zz-other-{n}")
            os.makedirs(other, exist_ok=True)
            a["path"] = os.path.join(other, "video.webm")
            with open(a["path"], "wb") as fh:
                fh.write(b"\x1a\x45\xdf\xa3 other webm")
        elif mode == "pathlessvideo":
            del a["path"]
    if mode == "extravideo":
        extra = os.path.join(d, "video-1.webm")
        with open(extra, "wb") as fh:
            fh.write(b"\x1a\x45\xdf\xa3 another context")
        attach.append({"name": "video", "contentType": "video/webm", "path": extra})
    kind = "text/plain" if mode == "plain" else "application/json"
    if mode == "dup":
        lie = base64.b64encode(json.dumps({**body, "video": True}).encode()).decode()
        attach.append({"name": "sos-mask", "contentType": kind, "body": lie})
    encoded = base64.b64encode(json.dumps(body).encode()).decode()
    attach.append({"name": "sos-mask", "contentType": kind, "body": encoded})


def hang(extra=()):
    pids = [os.getpid()] + [c.pid for c in extra]
    with open(os.path.join(F, "sleep.pids"), "a") as fh:
        fh.write("".join(f"{p}\n" for p in pids))
    time.sleep(30)
    sys.exit(1)


if "--version" in rest:
    if read("pw-version", "1.57.0") == "sleep":
        hang()
    if read("pw-version", "1.57.0") == "fail":
        sys.exit("npm error could not determine executable to run")
    print("Version " + read("pw-version", "1.57.0"))
    sys.exit(0)
if not rest or rest[0] != "test":
    sys.exit("fake playwright: only test and --version")

tests = []
extra_tags = {}
for line in read("tests.tsv").splitlines():
    if "\t" in line:
        title, status, *more = line.split("\t")
        tests.append((title, status.strip()))
        extra_tags[title] = [t for t in " ".join(more).split() if t]
grep, inv = opt("--grep", "-g"), opt("--grep-invert", "-gv")
picked = [
    (t, s)
    for t, s in tests
    if (grep is None or re.search(grep, t)) and not (inv and re.search(inv, t))
]
rep_json = opt("--reporter") == "json"
spec_file = "evidence.spec.ts"


def tags_of(title):
    return re.findall(r"@\w+", title) + extra_tags.get(title, [])


def project(title):
    # the config's project grep /@video/ matches the title and its tags
    return (
        "evidence-video"
        if "@video" in " ".join([title, *tags_of(title)])
        else "evidence"
    )


def spec(n, title, status, attach, errors):
    ok = status == "passed"
    res = (
        []
        if status is None
        else [
            {
                "workerIndex": 0,
                "status": status,
                "duration": 12,
                "errors": errors,
                "attachments": attach,
                "retry": 0,
            }
        ]
    )
    return {
        "title": title,
        "ok": ok or status is None,
        "tags": [t.lstrip("@") for t in tags_of(title)],
        "id": f"t{n}",
        "file": spec_file,
        "line": n + 3,
        "column": 5,
        "tests": [
            {
                "projectName": project(title),
                "projectId": project(title),
                "expectedStatus": "passed",
                "timeout": 30000,
                "annotations": [],
                "status": "expected" if ok or status is None else "unexpected",
                "results": res,
            }
        ],
    }


def report(results):
    specs = [spec(n, *r) for n, r in enumerate(results)]
    bad = sum(1 for r in results if r[1] not in (None, "passed"))
    return {
        "config": {"projects": [{"name": "evidence"}, {"name": "evidence-video"}]},
        "suites": [
            {
                "title": spec_file,
                "file": spec_file,
                "line": 0,
                "column": 0,
                "specs": specs,
                "suites": [],
            }
        ],
        "errors": [],
        "stats": {
            "expected": len(results) - bad,
            "unexpected": bad,
            "flaky": 0,
            "skipped": 0,
        },
    }


if "--list" in rest:
    if STRICT and not picked and "--pass-with-no-tests" not in rest:
        print("Error: No tests found", file=sys.stderr)
        sys.exit(1)
    if rep_json and STRICT and os.environ.get("PLAYWRIGHT_JSON_OUTPUT_FILE"):
        with open(
            os.environ["PLAYWRIGHT_JSON_OUTPUT_FILE"], "w", encoding="utf-8"
        ) as fh:
            fh.write(json.dumps(report([(t, None, [], []) for t, _ in picked])))
    elif rep_json:
        print(json.dumps(report([(t, None, [], []) for t, _ in picked])))
    else:
        print("Listing tests:")
        for n, (t, _) in enumerate(picked):
            print(f"  [{project(t)}] › {spec_file}:{n + 3}:5 › {t}")
        print(f"Total: {len(picked)} tests in 1 file")
    sys.exit(0)

mode = read("mode", "normal")
if mode == "webserver":
    print(
        "[WebServer] Error: listen EADDRINUSE: address already in use :::3000",
        file=sys.stderr,
    )
    print(
        "Error: Process from config.webServer was not able to start. Exit code: 1",
        file=sys.stderr,
    )
    sys.exit(1)
if mode == "sleep":
    child = subprocess.Popen(["sleep", "30"])
    with open(os.path.join(F, "sleep.pids"), "w") as fh:
        fh.write(f"{os.getpid()}\n{child.pid}\n")
    child.wait()
    sys.exit(1)
if mode == "orphan":
    keeper = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(30)",
        ]
    )
    hang([keeper])
if mode == "only" and picked:
    if "--forbid-only" in rest:
        print(
            "Error: item focused with '.only' is not allowed due to the '--forbid-only' CLI flag",
            file=sys.stderr,
        )
        sys.exit(1)
    picked = picked[:1]
if not picked:
    print("Error: No tests found", file=sys.stderr)
    sys.exit(1)
if mode == "mutate":
    with open("README.md", "a", encoding="utf-8") as fh:
        fh.write("changed during the run\n")
if mode == "commit":
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "moved"], check=True)

out = os.environ.get("SOS_EVIDENCE_OUT") or "test-results"
os.makedirs(out, exist_ok=True)
out_tests = os.path.join(out, "results")
results = []
for n, (title, status) in enumerate(picked):
    slug = (
        re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-")[:40] + f"-{project(title)}-{n}"
    )
    d = os.path.abspath(os.path.join(out_tests, slug))
    os.makedirs(d, exist_ok=True)
    errors, attach = [], []
    if status == "skipped":
        pass
    elif mode == "nobrowser":
        status = "failed"
        msg = (
            "browserType.launch: Executable doesn't exist at "
            "/ms-playwright/chromium-1200/chrome-linux/chrome"
        )
        errors = [{"message": msg}]
        print(f"  1) {title}\n    Error: {msg}")
    elif mode == "attachold":
        old = os.path.join(F, "old.png")
        with open(old, "wb") as fh:
            fh.write(png(f"old {title}#{n}"))
        with open(old, "rb") as fh:
            sha1 = hashlib.sha1(fh.read()).hexdigest()
        copied = os.path.join(d, "attachments", f"screenshot-{sha1}.png")
        os.makedirs(os.path.dirname(copied), exist_ok=True)
        with open(old, "rb") as src, open(copied, "wb") as dst:
            dst.write(src.read())
        attach.append(
            {"name": "screenshot", "contentType": "image/png", "path": copied}
        )
    else:
        ended = "finished" if status == "passed" else "failed"
        shot = os.path.join(d, f"test-{ended}-1.png")
        if mode == "foreign":
            shot = os.path.join(F, "foreign.png")
        with open(shot, "wb") as fh:
            fh.write(b"" if mode == "emptyshot" else png(f"{title}#{n}"))
        attach.append({"name": "screenshot", "contentType": "image/png", "path": shot})
        if project(title) == "evidence-video" and mode != "novideo":
            vid = os.path.join(d, "video.webm")
            with open(vid, "wb") as fh:
                fh.write(b"\x1a\x45\xdf\xa3 fake webm " + title.encode())
            attach.append({"name": "video", "contentType": "video/webm", "path": vid})
        if read("marker"):
            mask_marker(d, title, n, attach)
        if status != "passed":
            errors = [{"message": "Error: expect(locator).toBeVisible() failed"}]
            print(f"  1) {title}\n    Error: expect(locator).toBeVisible() failed")
    results.append((title, status, attach, errors))
doc = json.dumps({} if mode == "empty" else report(results))
targets = [os.path.join(out, "report.json")]
targets += [
    os.environ[k]
    for k in ("PLAYWRIGHT_JSON_OUTPUT_FILE", "PLAYWRIGHT_JSON_OUTPUT_NAME")
    if os.environ.get(k)
]
for t in targets:
    os.makedirs(os.path.dirname(os.path.abspath(t)), exist_ok=True)
    with open(t, "w", encoding="utf-8") as fh:
        fh.write(doc)
if rep_json:
    print(doc)
if mode == "empty":
    sys.exit(0)
sys.exit(1 if any(r[1] not in ("passed", "skipped") for r in results) else 0)
