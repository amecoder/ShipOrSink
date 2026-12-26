from __future__ import annotations

# Evidence files of one run (sos_evidence.py): staged next to their final
# folder, then swapped in whole. Each base gets its own folder,
# <sos>/results/<HEAD>/evidence@<base>/, so a run against one base never
# removes or replaces the files another base's result points at.

import hashlib
import os
import re
import shutil
import struct
import tempfile
from pathlib import Path
from typing import Any

# as-is shots of the design preview step (references/design-preview.md):
# as-is.png for the screen, as-is.AC-02.png for one AC
AS_IS_RE = re.compile(r"^as-is(?:\.(AC-[0-9]+))?\.png$")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def folder_name(base: str) -> str:
    return f"evidence@{base}"


def stage_files(
    head_dir: Path, base: str, entries: list[dict[str, Any]]
) -> tuple[Path, list[dict[str, Any]]]:
    """Copy each AC's files into a new staging folder; record path + sha256.

    Recorded paths already name the final folder (evidence@<base>/...).
    """
    head_dir.mkdir(parents=True, exist_ok=True)
    name = folder_name(base)
    staged = Path(tempfile.mkdtemp(dir=head_dir, prefix=f".{name}."))
    stored = []
    try:
        for e in entries:
            files = []
            for n, f in enumerate(e["files"], start=1):
                src = Path(f["path"])
                target = staged / f"{e['id']}-{n}{src.suffix}"
                shutil.copyfile(src, target)
                digest = hashlib.sha256(target.read_bytes()).hexdigest()
                files.append(
                    {
                        "kind": f["kind"],
                        "path": f"{name}/{target.name}",
                        "sha256": digest,
                    }
                )
            stored.append({**e, "files": files})
    except OSError:
        shutil.rmtree(staged, ignore_errors=True)
        raise
    return staged, stored


def promote(staged: Path, base: str) -> Path:
    """Put the staged folder in place of evidence@<base>/ and return it."""
    final = staged.parent / folder_name(base)
    old = None
    if final.exists():
        old = Path(tempfile.mkdtemp(dir=staged.parent, prefix=".old-")) / "x"
        os.replace(final, old)
    os.replace(staged, final)
    if old is not None:
        shutil.rmtree(old.parent, ignore_errors=True)
    return final


def discard(staged: Path) -> None:
    shutil.rmtree(staged, ignore_errors=True)


def as_is_shots(preview: Path | None) -> tuple[tuple[str | None, Path], ...]:
    """(AC or None, file) for each as-is PNG in the preview folder, sorted by name."""
    if preview is None or not preview.is_dir():
        return ()
    found = []
    for p in sorted(preview.iterdir()):
        m = AS_IS_RE.match(p.name)
        if m and p.is_file():
            found.append((m.group(1), p))
    return tuple(found)


def png_width(path: Path) -> int | None:
    """The width in a PNG header, or None when the file is not a PNG."""
    try:
        with path.open("rb") as f:
            head = f.read(24)
    except OSError:
        return None
    if len(head) < 24 or not head.startswith(PNG_SIGNATURE) or head[12:16] != b"IHDR":
        return None
    width = struct.unpack(">I", head[16:20])[0]
    return width if width > 0 else None


def stage_as_is(
    staged: Path, base: str, shots: tuple[tuple[str | None, Path], ...]
) -> list[dict[str, Any]]:
    """Copy the as-is shots next to the evidence files; record ac, path, sha256."""
    name = folder_name(base)
    stored = []
    for ac, src in shots:
        target = staged / src.name
        shutil.copyfile(src, target)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        stored.append({"ac": ac, "path": f"{name}/{target.name}", "sha256": digest})
    return stored
