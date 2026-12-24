from __future__ import annotations

# Evidence files of one run (sos_evidence.py): staged next to their final
# folder, then swapped in whole. Each base gets its own folder,
# <sos>/results/<HEAD>/evidence@<base>/, so a run against one base never
# removes or replaces the files another base's result points at.

import hashlib
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any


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
