#!/usr/bin/env python3
"""Effects recorder harness for sos backend evidence (FastAPI + Postgres + WireMock).

effects.sh calls it; sos_effects.py calls effects.sh in a scratch copy of one
commit (the merge-base or HEAD):

    python3 effects_harness.py --list         scenario names, one per line
    python3 effects_harness.py "<scenario>"   one effects JSON object on stdout

Every scenario run starts its own containers (Testcontainers): a fresh Postgres
and a WireMock that stands in for the services the app calls. The same commit
therefore gives the same rows and IDs on every run. The app is called in
process through FastAPI's TestClient; the effects are what it answered
(response), the rows of TABLES (db_rows), the rows of EVENT_TABLE (events) and
the calls WireMock saw, read from its request journal GET /__admin/requests
(outbound_http). Spans of the run go to $SOS_EFFECTS_SPANS in the plain list
form when OpenTelemetry is installed.

시험용 데이터만 쓴다. 시나리오의 입력, WireMock 의 응답, DB 의 줄은 모두 지어낸
시험용 값이어야 한다. 효과 JSON 은 가림을 거쳐 PR 본문에 올라간다. 운영 DB,
실제 외부 서비스, 실제 계정·카드·토큰을 쓰지 않는다. 가려야 할 열쇠가 있으면
.sos-evidence.json 의 effects.mask 에 적는다.

Only the standard library is imported at the top, so --list and the output
building functions work without the test dependencies (effects.sh installs those).
"""

from __future__ import annotations

import contextlib
import datetime
import decimal
import importlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

# --- 프로젝트에 맞게 바꾸는 곳 ---------------------------------------------------------------

APP = os.environ.get(
    "SOS_FX_APP", "example_app:app"
)  # module:attribute of the FastAPI app
SERVICE = "api"  # service name of the app in the trace picture
TABLES = ("orders",)  # tables recorded in db_rows
EVENT_TABLE = "outbox"  # rows of this table are the events (None: no events)
# environment the app reads: the database URL and the base URL of each mocked service
DB_ENV = "DATABASE_URL"
MOCK_ENV = ("PAYMENTS_URL",)
# request and response headers kept; all others (Authorization, Cookie, …) never leave
KEEP_HEADERS = frozenset({"content-type", "location", "idempotency-key"})


def _stub(method: str, path: str, status: int, body: dict[str, Any]) -> dict[str, Any]:
    return {
        "request": {"method": method, "urlPath": path},
        "response": {
            "status": status,
            "jsonBody": body,
            "headers": {"Content-Type": "application/json"},
        },
    }


@dataclass(frozen=True)
class Scenario:
    call: Callable[[Any], Any]  # TestClient -> response
    stubs: tuple[dict[str, Any], ...] = field(default_factory=tuple)


# Scenario names carry the AC IDs they prove (sos_effects.py reads AC-\d+ from them).
SCENARIOS: dict[str, Scenario] = {
    "AC-01 주문을 만들면 201 과 결제 요청": Scenario(
        call=lambda c: c.post(
            "/orders", json={"item": "book", "qty": 2, "email": "buyer@example.test"}
        ),
        stubs=(
            _stub(
                "POST",
                "/charges",
                201,
                {"charge_id": "ch_test_1", "status": "captured"},
            ),
        ),
    ),
    "AC-02 결제가 거절되면 402": Scenario(
        call=lambda c: c.post(
            "/orders", json={"item": "lamp", "qty": 1, "email": "buyer@example.test"}
        ),
        stubs=(_stub("POST", "/charges", 402, {"error": "card_declined"}),),
    ),
}

# --- output building (pure, standard library only) -------------------------------------------

TABLE_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,62}")


def jsonable(v: Any) -> Any:
    """A DB or app value as plain JSON: times as ISO text, decimals and UUIDs as text."""
    if isinstance(v, dict):
        return {str(k): jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [jsonable(x) for x in v]
    if isinstance(v, (datetime.datetime, datetime.date, datetime.time)):
        return v.isoformat()
    if isinstance(v, (decimal.Decimal, uuid.UUID)):
        return str(v)
    if isinstance(v, (bytes, bytearray, memoryview)):
        return bytes(v).hex()
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    return str(v)


def table_sql(name: str) -> str:
    """SELECT for one recorded table; refuses a name that is not a plain identifier."""
    if not isinstance(name, str) or not TABLE_RE.fullmatch(name):
        raise ValueError(f"not a plain table name: {name!r}")
    return f'SELECT * FROM "{name}" ORDER BY 1'


def _body(raw: Any) -> Any:
    if isinstance(raw, (bytes, bytearray)):
        raw = bytes(raw).decode("utf-8", "replace")
    if isinstance(raw, str):
        if not raw:
            return None
        try:
            return json.loads(raw)
        except ValueError:
            return raw
    return jsonable(raw)


def _headers(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    out = {}
    for k, v in raw.items():
        if isinstance(k, str) and k.lower() in KEEP_HEADERS:
            out[k.lower()] = ", ".join(map(str, v)) if isinstance(v, list) else str(v)
    return out


def _call(entry: Any) -> dict[str, Any] | None:
    """One journal entry as an outbound call, or None when it is not readable."""
    req = entry.get("request") if isinstance(entry, dict) else None
    if not isinstance(req, dict):
        return None
    raw_url = req.get("url")
    url: str = raw_url if isinstance(raw_url, str) else ""
    try:
        parts = urllib.parse.urlsplit(url)
        path, query = (
            parts.path,
            urllib.parse.parse_qs(parts.query, keep_blank_values=True),
        )
    except ValueError:  # not a URL (e.g. "http://["): the part before ? and # only
        path, query = re.split(r"[?#]", url, maxsplit=1)[0], {}
    resp = entry.get("response") or entry.get("responseDefinition") or {}
    status = resp.get("status") if isinstance(resp, dict) else None
    return {
        "method": req["method"] if isinstance(req.get("method"), str) else "?",
        "path": path,
        "query": query,
        "headers": _headers(req.get("headers")),
        "body": _body(req.get("body")),
        "status": status
        if isinstance(status, int) and not isinstance(status, bool)
        else None,
    }


def outbound_from_journal(journal: Any) -> list[dict[str, Any]]:
    """outbound_http from a WireMock journal (GET /__admin/requests), oldest call first."""
    reqs = journal.get("requests") if isinstance(journal, dict) else None
    if not isinstance(reqs, list):
        return []
    rows = []
    for i, entry in enumerate(reqs):
        call = _call(entry)
        if call is None:
            continue
        logged = entry["request"].get("loggedDate")
        ok = isinstance(logged, (int, float)) and not isinstance(logged, bool)
        rows.append((logged if ok else None, -i, call))
    if all(r[0] is not None for r in rows):
        rows.sort(key=lambda r: (r[0], r[1]))
    else:  # the journal lists the newest call first
        rows.sort(key=lambda r: r[1])
    return [r[2] for r in rows]


APP_ORIGIN = "http://app"  # the app's own origin in response headers (it may carry a random port)


def _own_origin(headers: dict[str, str], origin: str | None) -> dict[str, str]:
    if not origin:
        return headers
    return {k: v.replace(origin.rstrip("/"), APP_ORIGIN) for k, v in headers.items()}


def build_effects(
    response: dict[str, Any],
    db_rows: dict[str, Any],
    events: list[Any],
    outbound: list[dict[str, Any]],
    origin: str | None = None,
) -> dict[str, Any]:
    """The effects JSON: the four keys sos_effects.py checks.

    origin is the base URL the app was called at; in response headers (Location)
    it becomes APP_ORIGIN, so a changing port is not a difference.
    """
    return {
        "response": {
            "status": response.get("status"),
            "headers": _own_origin(_headers(response.get("headers")), origin),
            "body": _body(response.get("body")),
        },
        "db_rows": jsonable(db_rows),
        "events": jsonable(events),
        "outbound_http": outbound,
    }


def span_rows(records: list[Any]) -> list[dict[str, Any]]:
    """Spans in the plain list form of sos_effects_trace.

    A client span with a peer service (attribute peer.service) gets a child span
    in that service: WireMock stands in for it and writes no spans itself.
    """
    out = []
    for r in records:
        span_id = r.get("span_id") if isinstance(r, dict) else None
        if not isinstance(span_id, str):
            continue
        base = {
            k: r.get(k) for k in ("service", "name", "span_id", "parent_id", "start")
        }
        out.append(base)
        if isinstance(r.get("peer"), str) and r["peer"]:
            out.append(
                {
                    **base,
                    "service": r["peer"],
                    "span_id": span_id + "-peer",
                    "parent_id": span_id,
                }
            )
    return out


def write_spans(path: str, rows: list[dict[str, Any]]) -> None:
    """Write the spans to path ($SOS_EFFECTS_SPANS); no path, no file."""
    if not path:
        return
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)


# --- running one scenario (needs the test dependencies) --------------------------------------


def _log(msg: str) -> None:
    print(f"effects_harness: {msg}", file=sys.stderr)


def _tracing() -> Any:
    """An in-memory span exporter on the global tracer provider, or None without OpenTelemetry."""
    try:
        from opentelemetry import trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import SimpleSpanProcessor
        from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
            InMemorySpanExporter,
        )
    except ImportError:
        return None
    exporter = InMemorySpanExporter()
    provider = TracerProvider(resource=Resource.create({"service.name": SERVICE}))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return exporter


def _otel_records(exporter: Any) -> list[dict[str, Any]]:
    if exporter is None:
        return []
    out = []
    for s in exporter.get_finished_spans():
        attrs = dict(s.attributes or {})
        out.append(
            {
                "service": str(s.resource.attributes.get("service.name", SERVICE)),
                "name": s.name,
                "span_id": format(s.context.span_id, "016x"),
                "parent_id": format(s.parent.span_id, "016x") if s.parent else None,
                "start": s.start_time,
                "peer": attrs.get("peer.service"),
            }
        )
    return out


class _Refuse(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None  # a 3xx stays an answer (and so a failure), never followed


_NO_REDIRECT = urllib.request.build_opener(_Refuse)


def _admin(req: urllib.request.Request) -> bytes:
    """One WireMock admin call; anything but a 2xx answer raises."""
    try:
        with _NO_REDIRECT.open(req, timeout=30) as r:
            status, data = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, data = e.code, e.read()
    if not 200 <= status < 300:
        text = data[:200].decode("utf-8", "replace")
        raise RuntimeError(
            f"WireMock {req.get_method()} {req.full_url} answered {status}: {text}"
        )
    return data


def admin_get(url: str) -> Any:
    """GET a WireMock admin URL as JSON; a non-2xx answer raises."""
    return json.loads(_admin(urllib.request.Request(url)).decode("utf-8"))  # noqa: S310


def admin_post(url: str, body: Any) -> None:
    """POST JSON to a WireMock admin URL; a non-2xx answer (a rejected stub) raises."""
    data = json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    _admin(urllib.request.Request(url, data=data, headers=headers, method="POST"))  # noqa: S310


def _read_db(url: str) -> tuple[dict[str, Any], list[Any]]:
    import psycopg
    from psycopg.rows import dict_row

    def rows(conn: Any, table: str) -> list[Any]:
        try:
            return list(conn.execute(table_sql(table)).fetchall())
        except psycopg.errors.UndefinedTable:
            return []  # not created by this commit

    with psycopg.connect(url, autocommit=True, row_factory=dict_row) as conn:
        db = {t: rows(conn, t) for t in TABLES}
        events = rows(conn, EVENT_TABLE) if EVENT_TABLE else []
    return db, events


@contextlib.contextmanager
def _containers() -> Iterator[tuple[str, str]]:
    """A fresh Postgres and WireMock; yields (database URL, WireMock base URL)."""
    from testcontainers.core.container import DockerContainer
    from testcontainers.core.wait_strategies import HttpWaitStrategy
    from testcontainers.community.postgres import PostgresContainer

    pg = PostgresContainer(os.environ["SOS_FX_POSTGRES_IMAGE"], driver=None)
    wm = (
        DockerContainer(os.environ["SOS_FX_WIREMOCK_IMAGE"])
        .with_exposed_ports(8080)
        .waiting_for(HttpWaitStrategy(8080, "/__admin/health"))
    )
    with pg, wm:
        yield (
            pg.get_connection_url(),
            f"http://{wm.get_container_host_ip()}:{wm.get_exposed_port(8080)}",
        )


def _load_app(spec: str) -> Any:
    module, _, attr = spec.partition(":")
    sys.path.insert(0, os.getcwd())
    return getattr(importlib.import_module(module), attr or "app")


def run(name: str) -> dict[str, Any]:
    """Run one scenario against fresh containers; the effects JSON."""
    sc = SCENARIOS[name]
    with _containers() as (db_url, mock_url):
        for stub in sc.stubs:
            admin_post(mock_url + "/__admin/mappings", stub)
        os.environ[DB_ENV] = db_url
        for env in MOCK_ENV:
            os.environ[env] = mock_url
        exporter = _tracing()
        from fastapi.testclient import TestClient

        with TestClient(_load_app(APP)) as client:
            resp = sc.call(client)
        response = {
            "status": resp.status_code,
            "headers": dict(resp.headers),
            "body": resp.content,
        }
        db, events = _read_db(db_url)
        outbound = outbound_from_journal(admin_get(mock_url + "/__admin/requests"))
    write_spans(
        os.environ.get("SOS_EFFECTS_SPANS", ""), span_rows(_otel_records(exporter))
    )
    return build_effects(response, db, events, outbound, origin=str(client.base_url))


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        _log("usage: effects_harness.py --list | <scenario>")
        return 2
    if argv[0] == "--list":
        print("\n".join(SCENARIOS))
        return 0
    if argv[0] not in SCENARIOS:
        _log(f"no scenario named {argv[0]!r}")
        return 2
    out = sys.stdout
    try:
        with contextlib.redirect_stdout(
            sys.stderr
        ):  # only the effects JSON goes to stdout
            effects = run(argv[0])
    except Exception as e:  # noqa: BLE001  # any failure is a failed run, reported on stderr
        _log(f"scenario failed: {type(e).__name__}: {e}")
        return 1
    out.write(json.dumps(effects, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
