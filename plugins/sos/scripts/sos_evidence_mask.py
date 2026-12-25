from __future__ import annotations

# What a test of a masked run may keep (sos_evidence.py run, task T2).
#
# With a mask list in .sos-evidence.json, a test's files count as evidence only
# when standards/common/testing-templates/evidence-fixture.ts vouches for them:
#   - exactly one `sos-mask` attachment, application/json, whose body is
#     {"screenshot": bool, "video": bool, "sha256": hex|null};
#   - the screenshot: the one `sos-evidence` attachment, as testInfo.attach
#     copies it (<test folder>/attachments/sos-evidence-<sha1>.png, under the
#     run's results folder), a PNG whose sha256 is the marker's;
#   - the recordings: only when the marker's video is true and the test folder
#     (the one holding that screenshot) has exactly the marker's `pages`
#     recordings of Playwright's own.
# Anything else (no marker, two markers, a marker of another type, a file of
# another test, a PNG attached under the same name) keeps nothing.
# Accepted limit: which recording belongs to which page is not recorded by
# Playwright, so a test that opens a second recording context while this
# context's recording breaks can pass the other context's recording off as
# this one's. evidence-fixture.ts tells projects not to use such tests.
import base64
import binascii
import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

MASKED_SHOT = "sos-evidence"
MASK_MARKER = "sos-mask"
MASKED_NAME = re.compile(r"sos-evidence-[0-9a-f]{40}\.png")
NOTE_VIDEO_CUT = "영상 뺌: 가림 실패"
PNG = b"\x89PNG\r\n\x1a\n"
HEX64 = re.compile(r"[0-9a-f]{64}")


def marker(atts: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The fixture's marker, or None when it is missing, doubled or malformed."""
    found = [a for a in atts if a.get("name") == MASK_MARKER]
    if len(found) != 1:
        return None
    att = found[0]
    if att.get("contentType") != "application/json" or not isinstance(
        att.get("body"), str
    ):
        return None
    try:
        value = json.loads(base64.b64decode(att["body"], validate=True))
    except (binascii.Error, ValueError):
        return None
    if not isinstance(value, dict) or not all(
        isinstance(value.get(k), bool) for k in ("screenshot", "video")
    ):
        return None
    sha = value.get("sha256")
    if value["screenshot"] != (
        isinstance(sha, str) and HEX64.fullmatch(sha) is not None
    ):
        return None
    pages = value.get("pages")
    if value["video"] and (type(pages) is not int or pages < 1):
        return None
    return {
        "screenshot": value["screenshot"],
        "video": value["video"],
        "sha256": sha,
        "pages": pages,
    }


def _shot(atts: list[dict[str, Any]], results: Path, sha: str) -> Path | None:
    """The real path of the one masked screenshot the marker names, or None."""
    shots = [a for a in atts if a.get("name") == MASKED_SHOT]
    if len(shots) != 1 or shots[0].get("contentType") != "image/png":
        return None
    path = shots[0].get("path")
    if not isinstance(path, str):
        return None
    try:
        real = Path(path).resolve(strict=True)
        # where and what it is first: nothing else is read
        if (
            MASKED_NAME.fullmatch(real.name) is None
            or real.parent.name != "attachments"
            or real.parent.parent.parent != results
            or not real.is_file()
        ):
            return None
        digest = hashlib.sha256()
        with real.open("rb") as fh:
            head = fh.read(len(PNG) + 1)
            digest.update(head)
            for chunk in iter(lambda: fh.read(1 << 16), b""):
                digest.update(chunk)
    except OSError:
        return None
    if not head.startswith(PNG) or len(head) <= len(PNG):
        return None
    return real if digest.hexdigest() == sha else None


def _own_videos(
    atts: list[dict[str, Any]], folder: Path, is_video: Callable[[dict[str, Any]], bool]
) -> list[dict[str, Any]]:
    """Real recordings of this test: Playwright's own, in its own folder."""
    out = []
    for a in atts:
        if a.get("name") != "video" or not is_video(a):
            continue
        try:
            real = Path(str(a["path"])).resolve(strict=True)
        except OSError:
            continue
        if real.parent == folder:
            out.append(a)
    return out


def masked_entry(
    atts: list[dict[str, Any]],
    out_dir: Path,
    results_dir: str,
    is_video: Callable[[dict[str, Any]], bool],
    mask_note: str,
) -> tuple[list[dict[str, str]], list[str], bool, bool]:
    """Files, notes, whether a missing recording is excused, and whether the
    test carried a valid marker at all."""
    m = marker(atts)
    if m is None:
        return [], [mask_note], False, False
    # the marker's own word on the recording is kept whatever else fails
    cut_note = [] if m["video"] else [NOTE_VIDEO_CUT]
    results = (out_dir / results_dir).resolve()
    shot = _shot(atts, results, m["sha256"]) if m["screenshot"] else None
    if shot is None:
        return [], [mask_note, *cut_note], False, True
    files = [{"kind": "screenshot", "path": str(shot)}]
    videos = _own_videos(atts, shot.parent.parent, is_video)
    # trusted only when masking held and every recording is one of the
    # fixture's own pages: a recording of another context is not vouched for
    if m["video"] and len(videos) == m["pages"]:
        files += [{"kind": "video", "path": str(v["path"])} for v in videos]
        return files, [], False, True
    if m["video"] and not videos:
        return files, [], False, True
    # the note follows the marker; only a recording really left out is excused
    return files, [NOTE_VIDEO_CUT], bool(videos), True
