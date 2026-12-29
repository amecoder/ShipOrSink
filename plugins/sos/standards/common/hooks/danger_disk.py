#!/usr/bin/env python3
"""danger_disk.py — which commands wipe a disk, for danger.py.

disk_reason(head, toks) returns why the command is blocked, or "". A --dry-run, --no-act or -n next
to it changes nothing: `nvme sanitize --dry-run` once wiped a server's boot disk, because that
subcommand has no such option.

  always            nvme sanitize|format, blkdiscard, diskutil eraseDisk — they only work on disks
  on a disk device  mkfs and mkfs.*, wipefs with an erasing option, shred, sgdisk --zap-all, dd of=

A disk device is a /dev name of a disk, a partition or a mapped volume. An image file, /dev/null and
/dev/loop* are not. Limits, accepted: a device hidden in a variable (`dd of=$DISK`; the first group
is blocked anyway), a relative name after `cd /dev`, LVM names (/dev/vg0/root), a redirection or cp
onto a device, partition editors (parted, fdisk), and devices handed over by xargs.
stdlib only.
"""

from __future__ import annotations

import posixpath
import re

DISK_RE = re.compile(r"^/dev/(nvme|sd|hd|vd|xvd|nbd|mmcblk|r?disk|md|dm-|mapper/)")
# short flags are read up to the first one that takes a value: `-c1:ZFS` holds no -Z
WIPEFS_ERASE_RE = re.compile(r"^-[bfnpqiJ]*[ao]")
SGDISK_ZAP_RE = re.compile(r"^-[ogpvezGLVOFDEfP]*Z")

WHY_DISK = (
    "'%s' wipes a disk, and what is on it cannot be recovered — a person runs it "
    "(--dry-run does not make it safe: some of these tools ignore it)"
)


def disk_reason(head: str, toks: list[str]) -> str:
    args = toks[1:]
    name = _always(head, args) or (
        _on_device(head, args) if any(_is_disk(_target(head, a)) for a in args) else ""
    )
    return WHY_DISK % name if name else ""


def _always(head: str, args: list[str]) -> str:
    """The command name if it only ever wipes disks and names a target; `--help` alone names none."""
    if head == "blkdiscard":
        return head if _words(args) else ""
    if head not in ("nvme", "diskutil"):
        return ""
    words = _words(args)
    if len(words) < 2:
        return ""
    wipes = (
        words[0] in ("sanitize", "format")
        if head == "nvme"
        else words[0].lower() == "erasedisk"  # diskutil ignores the case of its verbs
    )
    return "%s %s" % (head, words[0]) if wipes else ""


def _on_device(head: str, args: list[str]) -> str:
    """The command name if it erases or overwrites the disk device among its arguments."""
    if head in ("mkfs", "shred", "dd") or head.startswith("mkfs."):
        return head
    if head == "wipefs" and any(
        WIPEFS_ERASE_RE.match(a) or a.startswith(("--a", "--of")) for a in args
    ):
        return head
    if head == "sgdisk" and any(
        SGDISK_ZAP_RE.match(a) or a == "--zap-all" for a in args
    ):
        return head
    return ""


def _target(head: str, arg: str) -> str:
    """dd names what it writes in of=; reading a disk (if=/dev/sda) is a backup."""
    if head == "dd":
        return arg[3:] if arg.startswith("of=") else ""
    return arg


def _is_disk(path: str) -> bool:
    norm = posixpath.normpath(path) if path else ""
    if norm.startswith(
        "//"
    ):  # POSIX lets normpath keep exactly two; Linux and macOS read them as one
        norm = norm[1:]
    return bool(DISK_RE.match(norm))


def _words(args: list[str]) -> list[str]:
    return [a for a in args if not a.startswith("-")]
