"""P1-04: mock payment/shipping APIs, including configurable latency and error rate."""

import importlib.util
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_spec = importlib.util.spec_from_file_location("mock_ext_server", Path(__file__).parents[1] / "mock_ext/server.py")
srv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(srv)


@pytest.fixture
def c():
    client = TestClient(srv.app)
    client.post("/admin/config", json={"latency_ms": 0, "error_rate": 0, "seed": 7})
    srv.REFUNDS.clear()
    return client


def test_payment_and_tracking_deterministic(c):
    a, b = c.get("/payments/ORD-1023").json(), c.get("/payments/ORD-1023").json()
    assert a == b and a["order_id"] == "ORD-1023" and a["status"] in {"succeeded", "pending", "failed"}
    t = c.get("/shipments/ORD-1023/tracking").json()
    assert t["status"] == t["events"][-1]["status"] and t["tracking_no"].startswith("TRK")


@pytest.mark.parametrize("oid", ["ORD-999", "ORD-2001", "abc"])
def test_unknown_order_404(c, oid):
    assert c.get(f"/payments/{oid}").status_code == 404


def test_refund_idempotent(c):
    body = {"amount_vnd": 200_000, "reason": "lỗi sản phẩm", "idempotency_key": "k1"}
    r1 = c.post("/payments/ORD-1100/refund", json=body).json()
    r2 = c.post("/payments/ORD-1100/refund", json=body).json()
    assert r1 == r2
    p = c.get("/payments/ORD-1100").json()
    assert p["status"] == "refunded" and len(p["refunds"]) == 1


def test_error_rate(c):
    c.post("/admin/config", json={"error_rate": 0.3, "seed": 123})
    codes = [c.get("/payments/ORD-1001").status_code for _ in range(200)]
    rate = codes.count(503) / len(codes)
    assert abs(rate - 0.3) <= 0.1 and set(codes) <= {200, 503}
    assert c.get("/health").status_code == 200      # admin/health never fail


def test_latency(c):
    c.post("/admin/config", json={"latency_ms": 300})
    t0 = time.perf_counter()
    c.get("/shipments/ORD-1001/tracking")
    assert time.perf_counter() - t0 >= 0.3
