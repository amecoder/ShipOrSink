#!/usr/bin/env python3
"""Signed approval tickets: work the user approved on another machine.

The user approves a task document once, on the machine that hands out work. That machine signs a ticket
holding the document's hash, the repository, the allowed machines, an expiry and what it is for; it works once.
A prompt that carries a good ticket is then as good as the user's approval for that one document, so the
restate gate unlocks the turn (restate_gate.py) and a paused stealth run may go on (stealth_loop.py).

Off unless the plugin option `orch_public_key` holds the signer's ssh public key. The option is read from
the environment alone, like the stealth options: a run can write settings.json, and must not be able to
bring its own key. Any doubt (no key, a broken ledger, words outside the signed document) is a refusal.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import socket
import subprocess
import tempfile
import textwrap
import time
from pathlib import Path
from typing import Any

TAIL_BYTES = 400_000
INTERRUPTED = "[Request interrupted by user"
FOLLOW_UPS = ("say", "revive")
SAME_PROMPT = 30  # seconds between two hooks reading one prompt, at most
NAMESPACE = "orch-ticket"
SIGNER = "orchestrator"
FORM = re.compile(
    r"\[orch-ticket (?P<kind>\w+)\]\n(?P<body>[A-Za-z0-9+/=]+)\.(?P<sig>[A-Za-z0-9+/=]+)\n\[/orch-ticket\]\n"
    r"\[orch-doc\]\n(?P<doc>.*)\n\[/orch-doc\]",
    re.S,
)
# What Claude Code puts around a message from another session. Any other text next to the ticket was not
# signed, so it must not ride in on the approval; the attributes are the known three, short, on one line.
OPENING = r'<cross-session-message(?: from(?:-name|-mode)?="[^"<>\n]{0,120}")+>'
WRAPPER = re.compile(rf"\s*(?:{OPENING}\s*\0\s*</cross-session-message>|\0)\s*")
PEER = re.compile(rf"\s*{OPENING}.*</cross-session-message>\s*", re.S)
REMOTE = re.compile(r"[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$")


def public_key() -> str:
    return " ".join(os.environ.get("CLAUDE_PLUGIN_OPTION_ORCH_PUBLIC_KEY", "").split()[:2])


def from_session(prompt: str) -> bool:
    """True when another session, not the user, wrote this prompt."""
    return PEER.fullmatch(prompt) is not None


def armor(signature: bytes) -> str:
    """The form ssh-keygen reads. Tickets carry the bare signature: the armor around it has line breaks
    that can change without changing the signature, and a changed ticket must never pass."""
    lines = textwrap.wrap(base64.b64encode(signature).decode(), 70)
    return "\n".join(["-----BEGIN SSH SIGNATURE-----", *lines, "-----END SSH SIGNATURE-----", ""])


def signed(body: bytes, signature: bytes, key: str) -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        signers, sig = Path(tmp, "signers"), Path(tmp, "sig")
        signers.write_text(f'{SIGNER} namespaces="{NAMESPACE}" {key}\n', encoding="utf-8")
        sig.write_text(armor(signature), encoding="utf-8")
        done = subprocess.run(
            ["ssh-keygen", "-Y", "verify", "-f", str(signers), "-I", SIGNER, "-n", NAMESPACE, "-s", str(sig)],
            input=body,
            capture_output=True,
            timeout=5,
            check=False,
        )
    return done.returncode == 0


def repo_of(cwd: str) -> str:
    done = subprocess.run(
        ["git", "-C", cwd or ".", "remote", "get-url", "origin"],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    found = REMOTE.search(done.stdout.strip())
    return found[1] if found else ""


def mid_turn(transcript: str) -> bool:
    """Whether the session is in the middle of a turn: its last reply called a tool, and nobody stopped it
    since. A transcript that cannot be read counts as idle."""
    try:
        with open(transcript, "rb") as fh:
            fh.seek(max(0, os.path.getsize(transcript) - TAIL_BYTES))
            lines = fh.read().decode("utf-8", errors="ignore").splitlines()
    except OSError:
        return False
    for line in reversed(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue  # the first line of the tail may be cut
        if not isinstance(row, dict) or row.get("isSidechain"):
            continue
        if row.get("type") == "user" and INTERRUPTED in line:
            return False
        if row.get("type") == "assistant":
            return (row.get("message") or {}).get("stop_reason") == "tool_use"
    return False


def spend(user: str, ticket: dict[str, Any], session: str) -> bool:
    """Use the ticket up. The gate and stealth see the same prompt, each in its own process, so both may
    take it, but the second only right after the first: a ticket one of them missed cannot come back later.
    A follow-up (say, revive) counts only in the session its task was started in."""
    import fcntl  # not on Windows: accept() then refuses, and nothing changes for a user without the option

    ledger = Path(os.environ["CLAUDE_PLUGIN_DATA"], "orch", "used.json")
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with open(ledger.with_suffix(".lock"), "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        used = json.loads(ledger.read_text(encoding="utf-8")) if ledger.exists() else {}
        if ticket["kind"] in FOLLOW_UPS:
            start = used.get(ticket["parent"], {})
            if start.get("kind") != "start" or start.get("session") != session:
                return False
        now = time.time()
        fresh = {"kind": ticket["kind"], "session": session, "at": now, "by": []}
        entry = used.get(ticket["nonce"], fresh)
        if user in entry["by"] or entry["session"] != session or now - entry["at"] > SAME_PROMPT:
            return False
        tmp = ledger.with_suffix(".tmp")
        entry = {**entry, "by": [*entry["by"], user]}
        tmp.write_text(json.dumps({**used, ticket["nonce"]: entry}), encoding="utf-8")
        os.replace(tmp, ledger)
    return True


def accept(prompt: str, cwd: str, user: str, session: str) -> str | None:
    """The ticket's kind (start, say, revive, event) when the prompt carries a good one, else None."""
    key = public_key()
    found = FORM.search(prompt) if key else None
    if found is None or not session:
        return None
    if WRAPPER.fullmatch(f"{prompt[: found.start()]}\0{prompt[found.end() :]}") is None:
        return None
    try:
        body = base64.b64decode(found["body"], validate=True)
        signature = base64.b64decode(found["sig"], validate=True)
        exact = f"{base64.b64encode(body).decode()}.{base64.b64encode(signature).decode()}"
        if exact != f"{found['body']}.{found['sig']}" or not signed(body, signature, key):
            return None
        ticket: dict[str, Any] = json.loads(body)
        here = socket.gethostname().split(".")[0].lower()
        fits = here in ticket["hosts"] and repo_of(cwd) == ticket["repo"] and found["kind"] == ticket["kind"]
        document = hashlib.sha256(found["doc"].strip("\n").encode("utf-8")).hexdigest()
        if not fits or document != ticket["doc"] or time.time() >= ticket["exp"]:
            return None
        return str(ticket["kind"]) if spend(user, ticket, session) else None
    except (
        ImportError,
        OSError,
        ValueError,
        LookupError,
        TypeError,
        AttributeError,
        binascii.Error,
        subprocess.SubprocessError,
    ):
        return None
