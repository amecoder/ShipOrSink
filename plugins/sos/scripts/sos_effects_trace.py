from __future__ import annotations

# Trace picture of one HEAD scenario run (sos_effects.py): the spans the
# recorder wrote to $SOS_EFFECTS_SPANS as a Mermaid sequenceDiagram.
#
# Two shapes are read and brought to (service, name, span_id, parent_id, start):
#   OTLP JSON   {"resourceSpans": [{"resource": {"attributes": [{"key":
#               "service.name", "value": {"stringValue": …}}]}, "scopeSpans":
#               [{"spans": [{"spanId", "parentSpanId", "name",
#               "startTimeUnixNano"}]}]}]}, one object or one per line (JSONL)
#   plain list  [{"service", "name", "span_id", "parent_id", "start"}]
# Every span whose parent is in another service is one arrow
# `parent service ->> child service: span name`, in start order (ties keep the
# file order). Participants are the services in the order they first start.
#
# trace_of() returns the "trace" object of an AC:
#   {"state": "ok", "mermaid": "sequenceDiagram\n…"}
#   {"state": "없음", "mermaid": null, "note": "N/A: OpenTelemetry 없음"}
#     no file, an empty file or no span in it
#   {"state": "깨짐", "mermaid": null, "note": "스팬을 읽지 못했어(…)"}
#     not JSON, an unknown shape, a wrong type, a duplicate span_id, too deep,
#     or more than MAX_BYTES / MAX_SPANS
# Only service and span names reach the picture, masked by construction
# (scrub): span names may end up in a public PR body, so a masked key or an
# auth scheme word hides the whole rest of its part of the name, a header key
# the whole rest of the name, long letter+digit runs are masked anywhere, and
# markers already in the input are never trusted; times become <시각>, UUIDs
# <ID>. Attributes and ids are never written. The span file is read once and
# deleted.

import base64
import binascii
import contextlib
import datetime
import json
import math
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sos_effects_diff import (  # pyright: ignore[reportMissingImports]  # scripts/ is on sys.path (sos_effects.py)
    DEFAULT_MASK,
    ISO_RE,
    MASKED,
    TIME,
    UUID_RE,
    VOLATILE,
)

MAX_BYTES = 8 * 1024 * 1024  # a span file larger than this is not read
MAX_SPANS = 20000
MAX_ARROWS = 200  # arrows drawn; the rest is counted in "hidden"
MAX_LABEL = 120  # characters of a name before it is cut
# header names whose whole value is a credential, and auth schemes followed by one
HEADER_KEYS = frozenset(
    {"authorization", "proxy-authorization", "cookie", "set-cookie"}
)
SCHEMES = "bearer|basic|token|digest|negotiate|apikey"
SEGMENT = re.compile(r"([,;|&\n])")  # kept by split: odd items are the separators
SECRET_LEN = 20
SECRET_RUN = re.compile(r"[A-Za-z0-9+/_=.-]{%d,}" % SECRET_LEN)
NONE_NOTE = "N/A: OpenTelemetry 없음"
BROKEN = "스팬을 읽지 못했어"
NO_NAME = "(이름 없음)"
UNKNOWN_SERVICE = "unknown_service"
SAFE_ID = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,39}")
# words the sequenceDiagram grammar reads as keywords (case ignored)
RESERVED = frozenset(
    "end participant actor as loop alt else opt par par_over and rect note box"
    " critical option break autonumber activate deactivate title link links"
    " create destroy over properties details left right of".split()
)
# kept as they are in message and label text; everything else is an entity code
PLAIN = re.compile(r"[\w .,:/()\[\]?=&+*~$!'^@|\\-]")
HEX = re.compile(r"[0-9a-fA-F]+")
DIGITS = re.compile(r"[0-9]{1,30}")


class SpanError(ValueError):
    """The span file is not one of the two shapes."""


@dataclass(frozen=True)
class Span:
    service: str
    name: str
    span_id: str
    parent_id: str | None
    start: int | float
    order: int


# --- reading ------------------------------------------------------------------------


def _read(path: Path) -> bytes | None:
    """The file's bytes, None when there is none; never follows a link or blocks."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except OSError as e:
        raise SpanError("파일을 열지 못함") from e
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise SpanError("보통 파일이 아님")
        chunks, size = [], 0
        while size <= MAX_BYTES:
            chunk = os.read(fd, min(1 << 20, MAX_BYTES + 1 - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
    except OSError as e:
        raise SpanError("파일을 읽지 못함") from e
    finally:
        os.close(fd)
    data = b"".join(chunks)
    if len(data) > MAX_BYTES:
        raise SpanError(f"{MAX_BYTES >> 20} MiB 넘음")
    return data


def _reject(name: str) -> Any:
    raise ValueError(name)


def _loads(text: str) -> Any:
    return json.loads(text, parse_constant=_reject)


def parse(text: str) -> list[Any]:
    """JSON documents of the file: one, or one per line (OTLP JSONL)."""
    try:
        return [_loads(text)]
    except RecursionError as e:
        raise SpanError("너무 깊게 중첩됨") from e
    except ValueError:
        pass
    docs = []
    for ln in text.splitlines():
        if not ln.strip():
            continue
        try:
            docs.append(_loads(ln))
        except RecursionError as e:
            raise SpanError("너무 깊게 중첩됨") from e
        except ValueError as e:
            raise SpanError("JSON 이 아님") from e
    if len(docs) < 2 or not all(isinstance(d, dict) for d in docs):
        raise SpanError("JSON 이 아님")
    return docs


# --- shapes -------------------------------------------------------------------------


def _start(v: Any) -> int | float:
    """A start as a finite number: JSON numbers, ASCII digit strings, ISO times."""
    try:
        if isinstance(v, bool) or v is None:
            raise ValueError(v)
        if isinstance(v, int):
            return v
        if isinstance(v, float):
            if not math.isfinite(v):
                raise ValueError(v)
            return v
        if isinstance(v, str):
            s = v.strip()
            if DIGITS.fullmatch(s):
                return int(s)
            if not s.isascii():
                raise ValueError(v)
            iso = s[:-1] + "+00:00" if s[-1:] in ("Z", "z") else s
            t = datetime.datetime.fromisoformat(iso)
            if t.tzinfo is None:
                t = t.replace(tzinfo=datetime.timezone.utc)
            return t.timestamp()
    except (ValueError, OverflowError, OSError) as e:
        raise SpanError("시작 시각이 숫자가 아님") from e
    raise SpanError("시작 시각이 숫자가 아님")


def _id(v: Any, *, parent: bool = False) -> str | None:
    """A span id as lower-case hex; base64 ids (protobuf JSON) are decoded."""
    if parent and v in (None, ""):
        return None
    if isinstance(v, bool) or not isinstance(v, (str, int)):
        raise SpanError("span id 가 글자가 아님")
    s = str(v).strip()
    if not s:
        raise SpanError("span id 가 비었음")
    if HEX.fullmatch(s) and len(s) in (16, 32):
        return s.lower()
    if len(s) in (12, 24) and not HEX.fullmatch(s):
        try:
            raw = base64.b64decode(s, validate=True)
        except (binascii.Error, ValueError):
            raw = b""
        if len(raw) in (8, 16):
            return raw.hex()
    return s


def _text(v: Any, what: str, default: str | None = None) -> str:
    if v is None and default is not None:
        return default
    if not isinstance(v, str):
        raise SpanError(f"{what} 이 글자가 아님")
    return v


def _plain(items: list[Any]) -> list[tuple[str, str, str, str | None, Any]]:
    out = []
    for x in items:
        if not isinstance(x, dict):
            raise SpanError("스팬이 객체가 아님")
        out.append(
            (
                _text(x.get("service"), "service"),
                _text(x.get("name"), "name", ""),
                _id(x.get("span_id")) or "",
                _id(x.get("parent_id"), parent=True),
                _start(x.get("start")),
            )
        )
    return out


def _service(resource: Any) -> str:
    if resource is None:
        return UNKNOWN_SERVICE
    if not isinstance(resource, dict):
        raise SpanError("resource 가 객체가 아님")
    attrs = resource.get("attributes") or []
    if not isinstance(attrs, list):
        raise SpanError("resource.attributes 가 목록이 아님")
    for a in attrs:
        if isinstance(a, dict) and a.get("key") == "service.name":
            val = a.get("value")
            name = val.get("stringValue") if isinstance(val, dict) else None
            return _text(name, "service.name")
    return UNKNOWN_SERVICE


def _list(v: Any, what: str) -> list[Any]:
    if v is None:
        return []
    if not isinstance(v, list):
        raise SpanError(f"{what} 이 목록이 아님")
    return v


def _otlp(doc: dict[str, Any]) -> list[tuple[str, str, str, str | None, Any]]:
    out = []
    for rs in _list(doc.get("resourceSpans"), "resourceSpans"):
        if not isinstance(rs, dict):
            raise SpanError("resourceSpans 항목이 객체가 아님")
        service = _service(rs.get("resource"))
        scopes = rs.get("scopeSpans", rs.get("instrumentationLibrarySpans"))
        for sc in _list(scopes, "scopeSpans"):
            if not isinstance(sc, dict):
                raise SpanError("scopeSpans 항목이 객체가 아님")
            for sp in _list(sc.get("spans"), "spans"):
                if not isinstance(sp, dict):
                    raise SpanError("스팬이 객체가 아님")
                out.append(
                    (
                        service,
                        _text(sp.get("name"), "name", ""),
                        _id(sp.get("spanId")) or "",
                        _id(sp.get("parentSpanId"), parent=True),
                        _start(sp.get("startTimeUnixNano")),
                    )
                )
    return out


def spans_of(docs: list[Any]) -> list[Span]:
    """Every span of the documents, checked; raises SpanError."""
    rows: list[tuple[str, str, str, str | None, Any]] = []
    for doc in docs:
        if isinstance(doc, list):
            rows += _plain(doc)
        elif isinstance(doc, dict) and "resourceSpans" in doc:
            rows += _otlp(doc)
        else:
            raise SpanError("OTLP JSON 도 스팬 목록도 아님")
        if len(rows) > MAX_SPANS:
            raise SpanError(f"스팬이 {MAX_SPANS}개 넘음")
    ids = [r[2] for r in rows]
    if len(set(ids)) != len(ids):
        raise SpanError("span id 가 겹침")
    return [Span(*r, order=i) for i, r in enumerate(rows)]


# --- masking and escaping -------------------------------------------------------------


def _secret(m: re.Match[str]) -> str:
    """A long letter+digit run (a key, a JWT) masked; a route keeps its short parts."""
    run = m.group(0)
    if run.startswith("/"):
        return "/".join(_secret_part(p) for p in run.split("/"))
    return _secret_part(run)


def _secret_part(p: str) -> str:
    looks = len(p) >= SECRET_LEN and any(c.isalpha() for c in p)
    return MASKED if looks and any(c.isdigit() for c in p) else p


def _segment(seg: str, keys: frozenset[str]) -> str:
    """One part of a name between , ; | & or line ends: after a masked key or an
    auth scheme word, the whole rest of the part is masked, whatever it holds."""
    names = "|".join(re.escape(k) for k in sorted(keys, key=len, reverse=True))
    cuts = [
        m.end()
        for m in (
            re.search(rf"(?i)(?:{names})\s*[=:]\s*", seg),
            re.search(rf"(?i)\b(?:{SCHEMES})\b[\s:=]+(?=\S)", seg),
        )
        if m
    ]
    if not cuts:
        return SECRET_RUN.sub(_secret, seg)
    return SECRET_RUN.sub(_secret, seg[: min(cuts)]) + MASKED


def scrub(text: str, mask: frozenset[str], volatile: frozenset[str], key: str) -> str:
    """A name as it may be written: masked by construction, markers in it untrusted.

    A masked or volatile key name (service, name) hides the whole name. Times
    become <시각> and UUIDs <ID>. A header key (authorization, cookie) hides
    the rest of the name; any other masked key and any auth scheme word hide
    the rest of their part; long letter+digit runs are masked anywhere."""
    keys = DEFAULT_MASK | {m.lower() for m in mask}
    if key in keys:
        return MASKED
    if key in {v.lower() for v in volatile}:
        return VOLATILE
    text = UUID_RE.sub("<ID>", ISO_RE.sub(TIME, text))
    headers = "|".join(re.escape(k) for k in sorted(keys & HEADER_KEYS))
    m = re.search(rf"(?i)(?:{headers})\s*[=:]", text) if headers else None
    tail = ""
    if m:  # the header key is kept, everything after it goes
        text, tail = text[: m.start()], f"{m.group(0)} {MASKED}"
    parts = SEGMENT.split(text)
    out = "".join(p if i % 2 else _segment(p, keys) for i, p in enumerate(parts))
    return out + tail


def escape(text: str) -> str:
    """Text safe after `: ` or `as `: one line, no ; # < > " % as such."""
    text = " ".join(text.split()) or NO_NAME
    if len(text) > MAX_LABEL:
        text = text[: MAX_LABEL - 1] + "…"
    return "".join(c if PLAIN.fullmatch(c) else f"#{ord(c)};" for c in text)


def participants(services: list[str]) -> tuple[list[str], dict[str, str]]:
    """participant lines and the id of every service, in the given order."""
    direct = {s for s in services if SAFE_ID.fullmatch(s) and s.lower() not in RESERVED}
    ids: dict[str, str] = {}
    lines = []
    n = 0
    for s in services:
        if s in direct:
            ids[s] = s
            lines.append(f"  participant {s}")
            continue
        n += 1
        while f"s{n}" in direct:
            n += 1
        ids[s] = f"s{n}"
        lines.append(f"  participant s{n} as {escape(s)}")
    return lines, ids


def labels(
    services: list[str], mask: frozenset[str], volatile: frozenset[str]
) -> dict[str, str]:
    """A distinct label per service: masked ones get <가림-n>, clashes a (n)."""
    out: dict[str, str] = {}
    used: set[str] = set()
    hidden = 0
    for s in services:
        lab = scrub(s, mask, volatile, "service")
        if lab in (MASKED, VOLATILE):
            hidden += 1
            lab = f"{lab[:-1]}-{hidden}>"
        base, k = lab, 2
        while lab in used:
            lab, k = f"{base} ({k})", k + 1
        used.add(lab)
        out[s] = lab
    return out


def diagram(
    spans: list[Span], mask: frozenset[str], volatile: frozenset[str]
) -> dict[str, Any]:
    """The ok trace object of checked spans."""
    ordered = sorted(spans, key=lambda s: (s.start, s.order))
    service = {s.span_id: s.service for s in spans}
    label = labels(list(dict.fromkeys(s.service for s in ordered)), mask, volatile)
    head, ids = participants(list(label.values()))
    arrows = []
    for s in ordered:
        parent = service.get(s.parent_id or "")
        if parent is None or parent == s.service:
            continue
        name = escape(scrub(s.name, mask, volatile, "name"))
        arrows.append(f"  {ids[label[parent]]}->>{ids[label[s.service]]}: {name}")
    out: dict[str, Any] = {
        "state": "ok",
        "mermaid": "\n".join(["sequenceDiagram", *head, *arrows[:MAX_ARROWS]]),
    }
    if len(arrows) > MAX_ARROWS:
        out["hidden"] = len(arrows) - MAX_ARROWS
    return out


def trace_of(
    path: Path,
    mask: frozenset[str] = frozenset(),
    volatile: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """The "trace" object of an AC from the span file at path; the file goes."""
    try:
        data = _read(path)
        if data is None or not data.strip():
            return {"state": "없음", "mermaid": None, "note": NONE_NOTE}
        spans = spans_of(parse(data.decode("utf-8-sig", errors="strict")))
    # anything else a malformed file can raise is contained here too: one span
    # file never stops the run
    except (ValueError, TypeError, OSError, RecursionError, MemoryError) as e:
        why = str(e) if isinstance(e, SpanError) else "읽을 수 없는 글"
        return {"state": "깨짐", "mermaid": None, "note": f"{BROKEN}({why})"}
    finally:
        drop(path)
    if not spans:
        return {"state": "없음", "mermaid": None, "note": NONE_NOTE}
    return diagram(spans, mask, volatile)


def drop(path: Path) -> None:
    with contextlib.suppress(OSError):
        path.unlink()
