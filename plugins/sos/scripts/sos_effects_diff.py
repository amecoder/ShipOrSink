from __future__ import annotations

# Effects JSON of one scenario run (sos_effects.py): mask, fix the values that
# change on every run, and diff two runs column by column.
#
# The four columns are response, db_rows, events and outbound_http. prepare()
# turns raw recorder output into what may be written to disk:
#   1. mask    a key named in the mask list (case ignored) keeps "<가림>"; the
#              sha256 of the old value is kept in memory only, so a changed
#              secret still shows as a changed row without its value
#   2. fix     ISO date-times (also inside longer strings) and the values of
#              time-like keys become "<시각>", volatile keys "<값>"
#   3. order   (done first, in memory) the rows of every db_rows table are
#              sorted by how they will be written, so a table read in another
#              order is the same table
#   4. number  UUIDs and the values of id-like keys become <ID-1>, <ID-2> ... in
#              the order they are met (keys in sorted order); a value met
#              again gets the same number, so links between rows stay visible
# Accepted limit: rows that differ only by their IDs cannot be told apart, so
# when such rows swap IDs between runs and another column points at one of
# them, that pointer may show as a changed <ID-n>. Recorders that seed IDs
# (a fresh database per run) do not meet it.
# diff_rows() flattens both sides to path -> value and returns one row per
# changed path, or one {"path": null} row for a column without a change.

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any

COLUMNS = ("response", "db_rows", "events", "outbound_http")
DEFAULT_MASK = frozenset(
    {"authorization", "cookie", "set-cookie", "password", "token", "secret", "api_key"}
)
MASKED = "<가림>"
TIME = "<시각>"
VOLATILE = "<값>"
ISO_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?"
)
UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
# whole-word endings only: "update" or "candidate" are not dates
TIME_KEY_RE = re.compile(
    r"(?:^(?:time|date|timestamp)$|_at$|At$|_time$|Time$|_date$|Date$|_timestamp$|Timestamp$)"
)
ID_KEY_RE = re.compile(r"(?:^id|_id|Id|ID)$")
ROOT = "(값)"


@dataclass
class Prepared:
    """One run's effects, safe to write, and the masked values' hashes by column/path."""

    effects: dict[str, Any]
    masked: dict[str, dict[str, str]] = field(default_factory=dict)


PLAIN_KEY_RE = re.compile(r"[^.\[\]\"\s]+")


def _join(path: str, key: str | int) -> str:
    """path + key; a key with dots, brackets, quotes or spaces is quoted, so
    {"a.b": 1} and {"a": {"b": 1}} never share a path."""
    if isinstance(key, int):
        return f"{path}[{key}]"
    if not PLAIN_KEY_RE.fullmatch(key):
        return f"{path}[{json.dumps(key, ensure_ascii=False)}]"
    return f"{path}.{key}" if path else key


def _digest(v: Any) -> str:
    raw = json.dumps(v, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


def _same(a: Any, b: Any) -> bool:
    """Equal as JSON: true is not 1, 1 is not 1.0."""
    return json.dumps(a, sort_keys=True, ensure_ascii=False) == json.dumps(
        b, sort_keys=True, ensure_ascii=False
    )


def _mask(v: Any, keys: frozenset[str], path: str, seen: dict[str, str]) -> Any:
    if isinstance(v, dict):
        out = {}
        for k, x in v.items():
            p = _join(path, str(k))
            if str(k).lower() in keys:
                seen[p] = _digest(x)
                out[k] = MASKED
            else:
                out[k] = _mask(x, keys, p, seen)
        return out
    if isinstance(v, list):
        return [_mask(x, keys, _join(path, i), seen) for i, x in enumerate(v)]
    return v


def _scalar(v: Any) -> bool:
    return v is not None and not isinstance(v, (dict, list, bool))


def _fix(v: Any, volatile: frozenset[str], ids: Any) -> Any:
    """Times and volatile keys fixed; ids(value) gives the placeholder of an id."""
    if isinstance(v, dict):
        out = {}
        for k in sorted(v, key=str):
            x, name = v[k], str(k)
            if x == MASKED:
                out[k] = x
            elif name.lower() in volatile and _scalar(x):
                out[k] = VOLATILE
            elif TIME_KEY_RE.search(name) and _scalar(x):
                out[k] = TIME
            elif ID_KEY_RE.search(name) and _scalar(x):
                out[k] = ids(x)
            else:
                out[k] = _fix(x, volatile, ids)
        return out
    if isinstance(v, list):
        return [_fix(x, volatile, ids) for x in v]
    if isinstance(v, str):
        return UUID_RE.sub(lambda m: ids(m.group(0).lower()), ISO_RE.sub(TIME, v))
    return v


def _sorted_tables(
    db: Any, keys: frozenset[str], vol: frozenset[str], known: Any
) -> Any:
    """Rows of every table in an order that does not depend on how they were read.

    The key is the row as it will be written (masked, fixed), with IDs already
    numbered (in response) shown by their number and new ones blanked; ties
    fall back to the raw row, which is only held in memory."""
    if not isinstance(db, dict):
        return db
    out = {}
    for table, rows in db.items():
        if isinstance(rows, list):
            rows = sorted(
                rows,
                key=lambda r: (
                    json.dumps(
                        _fix(_mask(r, keys, "", {}), vol, known),
                        sort_keys=True,
                        ensure_ascii=False,
                    ),
                    json.dumps(r, sort_keys=True, ensure_ascii=False, default=str),
                ),
            )
        out[table] = rows
    return out


def _canonical_tables(db: Any) -> Any:
    if not isinstance(db, dict):
        return db
    return {
        t: sorted(rows, key=lambda r: json.dumps(r, sort_keys=True, default=str))
        if isinstance(rows, list)
        else rows
        for t, rows in db.items()
    }


def prepare(
    raw: dict[str, Any], mask: frozenset[str], volatile: frozenset[str]
) -> Prepared:
    """Order, mask, fix and number one run's four columns (see the header)."""
    keys = DEFAULT_MASK | {m.lower() for m in mask}
    vol = frozenset(v.lower() for v in volatile)
    masked: dict[str, dict[str, str]] = {}
    numbers: dict[str, str] = {}

    def ids(value: Any) -> str:
        key = json.dumps(value, ensure_ascii=False)
        if key not in numbers:
            numbers[key] = f"<ID-{len(numbers) + 1}>"
        return numbers[key]

    def known(value: Any) -> str:
        return numbers.get(json.dumps(value, ensure_ascii=False), "<ID>")

    out: dict[str, Any] = {}
    for col in COLUMNS:
        v = raw.get(col)
        if col in keys:  # a whole column named in the mask list
            # tables read in another order are the same tables
            whole = _canonical_tables(v) if col == "db_rows" else v
            out[col], masked[col] = MASKED, {ROOT: _digest(whole)}
            continue
        if col == "db_rows":
            v = _sorted_tables(v, keys, vol, known)
        seen: dict[str, str] = {}
        v = _mask(v, keys, "", seen)
        out[col] = _fix(v, vol, ids)
        masked[col] = {p or ROOT: d for p, d in seen.items()}
    return Prepared(out, masked)


def flatten(v: Any, path: str = "") -> dict[str, Any]:
    """path -> leaf value; an empty dict or list is a leaf of its own."""
    if isinstance(v, dict) and v:
        out: dict[str, Any] = {}
        for k in sorted(v, key=str):
            out.update(flatten(v[k], _join(path, str(k))))
        return out
    if isinstance(v, list) and v:
        out = {}
        for i, x in enumerate(v):
            out.update(flatten(x, _join(path, i)))
        return out
    return {path or ROOT: v}


_MISSING = object()


def _row(col: str, path: str, before: Any, after: Any) -> dict[str, Any]:
    row: dict[str, Any] = {"section": col, "path": path}
    if before is _MISSING:
        row["change"] = "added"
    elif after is _MISSING:
        row["change"] = "removed"
    else:
        row["change"] = "changed"
    if before is not _MISSING:
        row["before"] = before
    if after is not _MISSING:
        row["after"] = after
    return row


def column_rows(
    col: str, base: Any, head: Any, mb: dict[str, str], mh: dict[str, str]
) -> list[dict[str, Any]]:
    fb, fh = flatten(base), flatten(head)
    order = list(fh) + [p for p in fb if p not in fh]
    rows = []
    for p in order:
        b, h = fb.get(p, _MISSING), fh.get(p, _MISSING)
        if b is not _MISSING and h is not _MISSING and _same(b, h):
            if b == MASKED and mb.get(p) != mh.get(p):
                rows.append(
                    {"section": col, "path": p, "change": "changed", "masked": True}
                )
            continue
        rows.append(_row(col, p, b, h))
    return rows or [{"section": col, "path": None}]


def diff_rows(base: Prepared | None, head: Prepared) -> list[dict[str, Any]]:
    """Rows for every column; a missing base makes every head value an added row."""
    rows: list[dict[str, Any]] = []
    for col in COLUMNS:
        if base is None:
            rows += [
                _row(col, p, _MISSING, v) for p, v in flatten(head.effects[col]).items()
            ]
            continue
        rows += column_rows(
            col,
            base.effects[col],
            head.effects[col],
            base.masked.get(col, {}),
            head.masked.get(col, {}),
        )
    return rows


def changed_count(rows: list[dict[str, Any]]) -> int:
    return sum(1 for r in rows if r.get("path") is not None)


def check_shape(data: Any) -> str | None:
    """Why recorder output is not an effects JSON, or None."""
    if not isinstance(data, dict):
        return "효과 JSON 이 객체가 아니야."
    missing = [c for c in COLUMNS if c not in data]
    if missing:
        return (
            f"효과 JSON 에 열쇠가 빠졌어: {', '.join(missing)} (네 칸이 다 있어야 해)"
        )
    return None
