#!/usr/bin/env python3
from __future__ import annotations

# Stand-in for the `gh pr` calls of the ship evidence step (tests/_evidence_lib.sh).
# State lives in $EV_FAKE:
#   pr-body.md   the PR body as GitHub would store it
#   pr-head      headRefOid to report (else HEAD of the working directory)
#   gh-counter   last asset number handed out
#   gh-fail      words that make calls fail: create | edit | view | partial
#                (partial: only the first attachment uploads, then exit 1)
# `pr create|edit --body-file F --attach P ...` follows gh 2.99+: a reference to
# an attached file in the body (`](./x.png)`, or a line that is only `./x.webm`)
# becomes https://github.com/user-attachments/assets/<n>; paths in the body are
# relative to F's folder; an attachment the body does not reference is appended.

import json
import os
import re
import subprocess
import sys

F = os.environ["EV_FAKE"]
ASSET = "https://github.com/user-attachments/assets/"
REF_RE = re.compile(r"(\]\()(\./[^)\s]+)(\))|^(\./\S+)$", re.M)


def path(name: str) -> str:
    return os.path.join(F, name)


def fails(word: str) -> bool:
    try:
        return word in open(path("gh-fail"), encoding="utf-8").read().split()
    except OSError:
        return False


def next_asset() -> str:
    try:
        n = int(open(path("gh-counter"), encoding="utf-8").read().strip() or 0)
    except (OSError, ValueError):
        n = 0
    n += 1
    with open(path("gh-counter"), "w", encoding="utf-8") as f:
        f.write(str(n))
    return f"{ASSET}{n:04d}"


def parse(args: list[str]) -> tuple[list[str], str | None, list[str]]:
    pos, body_file, attach = [], None, []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--body-file", "-F", "--attach", "--title", "-t", "--base", "-B", "--json", "-q", "--jq"):
            val = args[i + 1] if i + 1 < len(args) else ""
            if a in ("--body-file", "-F"):
                body_file = val
            elif a == "--attach":
                attach.append(val.split("#", 1)[0])
            i += 2
            continue
        pos.append(a)
        i += 1
    return pos, body_file, attach


def upload(body: str, here: str, attach: list[str]) -> tuple[str, bool]:
    """Rewrite references to attached files; append the others. (body, all uploaded)."""
    wanted = [os.path.realpath(a) for a in attach]
    if fails("partial"):
        wanted, ok = wanted[:1], False
    else:
        ok = True
    urls: dict[str, str] = {}
    for w in wanted:
        if os.path.isfile(w):
            urls[w] = next_asset()
        else:
            ok = False

    def swap(m: re.Match[str]) -> str:
        ref = m.group(2) or m.group(4)
        url = urls.get(os.path.realpath(os.path.join(here, ref)))
        if url is None:
            return m.group(0)
        return f"{m.group(1)}{url}{m.group(3)}" if m.group(2) else url

    used = {os.path.realpath(os.path.join(here, m.group(2) or m.group(4))) for m in REF_RE.finditer(body)}
    body = REF_RE.sub(swap, body)
    extra = [urls[w] for w in urls if w not in used]
    if extra:
        body = body.rstrip("\n") + "\n\n" + "\n".join(extra) + "\n"
    return body, ok


def head() -> str:
    try:
        return open(path("pr-head"), encoding="utf-8").read().strip()
    except OSError:
        out = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True)
        return out.stdout.strip()


def write_body(args: list[str], verb: str) -> int:
    if fails(verb):
        print(f"fake gh: pr {verb} failed", file=sys.stderr)
        return 1
    _, body_file, attach = parse(args)
    if body_file is not None:
        body = open(body_file, encoding="utf-8").read()
        here = os.path.dirname(os.path.abspath(body_file))
    else:
        try:
            body = open(path("pr-body.md"), encoding="utf-8").read()
        except OSError:
            body = ""
        here = os.getcwd()
    body, ok = upload(body, here, attach)
    with open(path("pr-body.md"), "w", encoding="utf-8") as f:
        f.write(body)
    print("https://github.com/o/r/pull/7")
    return 0 if ok else 1


def view() -> int:
    if fails("view"):
        print("fake gh: pr view failed", file=sys.stderr)
        return 1
    try:
        body = open(path("pr-body.md"), encoding="utf-8").read()
    except OSError:
        body = ""
    print(json.dumps({"body": body, "headRefOid": head()}))
    return 0


def main(argv: list[str]) -> int:
    if argv[:2] == ["pr", "create"]:
        return write_body(argv[2:], "create")
    if argv[:2] == ["pr", "edit"]:
        return write_body(argv[2:], "edit")
    if argv[:2] == ["pr", "view"]:
        return view()
    print(f"fake gh: unsupported: {' '.join(argv)}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
