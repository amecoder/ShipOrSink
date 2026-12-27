"""A tiny FastAPI orders API for the effects harness example (replace it with your app).

POST /orders charges the payments service ($PAYMENTS_URL/charges), writes the
order to Postgres ($DATABASE_URL) and an "order.created" row to the outbox.
시험용 데이터만 쓴다 — 이 앱은 예시라서 실제 결제 서비스에 붙이지 않는다.
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

try:
    from opentelemetry import trace
except ImportError:  # tracing is optional
    trace = None

PRICE = 600
SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
  id serial PRIMARY KEY, item text NOT NULL, qty int NOT NULL, email text NOT NULL,
  status text NOT NULL, charge_id text, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS outbox (
  id serial PRIMARY KEY, topic text NOT NULL, payload jsonb NOT NULL);
"""


class Order(BaseModel):
    item: str
    qty: int
    email: str


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        conn.execute(SCHEMA)
    yield


app = FastAPI(lifespan=lifespan)


def _span(name: str, **attrs: Any) -> Any:
    if trace is None:
        from contextlib import nullcontext

        return nullcontext()
    return trace.get_tracer("example_app").start_as_current_span(name, attributes=attrs)


def _charge(amount: int) -> httpx.Response:
    with _span("POST /charges", **{"peer.service": "payments"}):
        return httpx.post(
            f"{os.environ['PAYMENTS_URL']}/charges", json={"amount": amount}, timeout=10
        )


@app.post("/orders")
def create_order(order: Order) -> JSONResponse:
    with _span("POST /orders"):
        charge = _charge(order.qty * PRICE)
        paid = charge.status_code == 201
        status = "paid" if paid else "declined"
        charge_id = charge.json().get("charge_id") if paid else None
        with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
            row = conn.execute(
                "INSERT INTO orders (item, qty, email, status, charge_id) VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (order.item, order.qty, order.email, status, charge_id),
            ).fetchone()
            order_id = row[0] if row else None
            if paid:
                conn.execute(
                    "INSERT INTO outbox (topic, payload) VALUES (%s, %s)",
                    (
                        "order.created",
                        json.dumps({"order_id": order_id, "amount": order.qty * PRICE}),
                    ),
                )
        body = {"id": order_id, "status": status}
        return JSONResponse(body, status_code=201 if paid else 402)
