"""Mock external systems (ARCHITECTURE §4, §7.4): payment gateway + carrier tracking.

Unreliable on purpose: every business endpoint sleeps LATENCY_MS and fails with HTTP 503 at ERROR_RATE.
Both can be changed at runtime via POST /admin/config so tests and demos can simulate outages.
Responses are deterministic per order id; refunds are kept in memory.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import random
import re
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

app = FastAPI(title="mock-ext")

CONFIG = {"latency_ms": int(os.getenv("LATENCY_MS", "100")), "error_rate": float(os.getenv("ERROR_RATE", "0"))}
_rng = random.Random(int(os.getenv("SEED", "0")) or None)
REFUNDS: dict[str, list[dict]] = {}
ORDER_RE = re.compile(r"^ORD-(\d+)$")
BASE_TIME = datetime(2026, 11, 30, tzinfo=UTC)


class Config(BaseModel):
    latency_ms: int | None = Field(default=None, ge=0, le=30_000)
    error_rate: float | None = Field(default=None, ge=0, le=1)
    seed: int | None = None


class RefundRequest(BaseModel):
    amount_vnd: int = Field(gt=0)
    reason: str
    idempotency_key: str


def _h(order_id: str, salt: str) -> int:
    return int(hashlib.sha256(f"{salt}:{order_id}".encode()).hexdigest(), 16)


def _check_order(order_id: str) -> int:
    m = ORDER_RE.match(order_id)
    if not m or not 1001 <= int(m.group(1)) <= 2000:
        raise HTTPException(404, {"error": "order_not_found", "order_id": order_id})
    return int(m.group(1))


@app.middleware("http")
async def chaos(request: Request, call_next):
    if request.url.path.startswith(("/payments", "/shipments")):
        await asyncio.sleep(CONFIG["latency_ms"] / 1000)
        if _rng.random() < CONFIG["error_rate"]:
            return JSONResponse(status_code=503, content={"error": "upstream_unavailable"})
    return await call_next(request)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", **CONFIG}


@app.post("/admin/config")
def set_config(cfg: Config) -> dict:
    global _rng
    if cfg.latency_ms is not None:
        CONFIG["latency_ms"] = cfg.latency_ms
    if cfg.error_rate is not None:
        CONFIG["error_rate"] = cfg.error_rate
    if cfg.seed is not None:
        _rng = random.Random(cfg.seed)
    return CONFIG


@app.get("/payments/{order_id}")
def payment(order_id: str) -> dict:
    _check_order(order_id)
    h = _h(order_id, "pay")
    status = ["succeeded"] * 7 + ["pending", "failed", "succeeded"]
    refunds = REFUNDS.get(order_id, [])
    return {
        "order_id": order_id,
        "gateway_txn_id": f"GW{h % 10**10:010d}",
        "method": ["card", "bank_transfer", "ewallet", "cod"][h % 4],
        "status": "refunded" if refunds else status[h % 10],
        "amount_vnd": 100_000 + (h % 50) * 50_000,
        "captured_at": (BASE_TIME - timedelta(days=h % 180)).isoformat(),
        "refunds": refunds,
    }


@app.post("/payments/{order_id}/refund")
def refund(order_id: str, req: RefundRequest) -> dict:
    _check_order(order_id)
    existing = REFUNDS.setdefault(order_id, [])
    for r in existing:                     # idempotent: same key returns the same refund
        if r["idempotency_key"] == req.idempotency_key:
            return r
    r = {"refund_id": f"RF{len(existing) + 1:03d}-{order_id}", "amount_vnd": req.amount_vnd,
         "reason": req.reason, "idempotency_key": req.idempotency_key, "status": "succeeded",
         "created_at": datetime.now(UTC).isoformat()}
    existing.append(r)
    return r


@app.get("/shipments/{order_id}/tracking")
def tracking(order_id: str) -> dict:
    _check_order(order_id)
    h = _h(order_id, "ship")
    steps = ["created", "picked_up", "in_transit", "out_for_delivery", "delivered"]
    reached = 1 + h % len(steps)
    hubs = ["Kho HN-01", "Hub Hà Nội", "Hub Đà Nẵng", "Hub TP.HCM", "Bưu cục phát"]
    events = [{"status": s, "location": hubs[i], "at": (BASE_TIME - timedelta(hours=(reached - i) * 18)).isoformat()}
              for i, s in enumerate(steps[:reached])]
    return {"order_id": order_id, "carrier": ["GHN", "GHTK", "ViettelPost", "J&T"][h % 4],
            "tracking_no": f"TRK{h % 10**10:010d}", "status": steps[reached - 1], "events": events}
