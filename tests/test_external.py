"""P3-05: external API tools — retry policy, honest failure, stale fallback, idempotent refund."""

import time

import httpx
import pytest

from app.ext.client import ExtClient, UpstreamNotFound, UpstreamUnavailable
from app.tools.registry import default_registry
from tests.conftest import ROOT, load_module

mock_ext = load_module("mock_ext_server_p35", ROOT / "mock_ext/server.py")
REG = default_registry()


@pytest.fixture
def ext():
    mock_ext.CONFIG.update(latency_ms=0, error_rate=0.0)
    mock_ext.REFUNDS.clear()
    return ExtClient(base_url="http://ext", transport=httpx.ASGITransport(app=mock_ext.app), backoff_s=0.01)


def scripted(*responses):
    """Transport returning the given status codes / exceptions in order."""
    seq = list(responses)

    def handler(request):
        r = seq.pop(0) if len(seq) > 1 else seq[0]
        if isinstance(r, Exception):
            raise r
        return httpx.Response(r, json={"order_id": "ORD-1001", "status": "succeeded"})
    return httpx.MockTransport(handler)


async def test_retries_5xx_then_succeeds():
    c = ExtClient(base_url="http://x", transport=scripted(503, 503, 200), backoff_s=0.01)
    assert (await c.payment("ORD-1001"))["status"] == "succeeded" and c.calls == 3


async def test_retries_timeouts_then_gives_up():
    c = ExtClient(base_url="http://x", transport=scripted(httpx.ReadTimeout("slow")), backoff_s=0.01)
    with pytest.raises(UpstreamUnavailable) as e:
        await c.payment("ORD-1001")
    assert c.calls == 3 and e.value.detail == "ReadTimeout"


@pytest.mark.parametrize("code,exc,calls", [(404, UpstreamNotFound, 1), (400, UpstreamUnavailable, 1)])
async def test_4xx_not_retried(code, exc, calls):
    c = ExtClient(base_url="http://x", transport=scripted(code), backoff_s=0.01)
    with pytest.raises(exc):
        await c.payment("ORD-1001")
    assert c.calls == calls


async def test_refund_retry_is_idempotent(ext):
    a = await ext.refund("ORD-1100", 100_000, "lỗi", "key-1")
    b = await ext.refund("ORD-1100", 100_000, "lỗi", "key-1")       # e.g. a retry after a lost response
    assert a == b and len((await ext.payment("ORD-1100"))["refunds"]) == 1


# ---- tools ----

def with_ext(tool_ctx, ext, *perms):
    ctx = tool_ctx(*perms)
    ctx.deps["ext"] = ext
    return ctx


async def test_payment_tool_ok(tool_ctx, ext):
    out = await REG.get("get_payment_status").execute({"order_id": "ORD-1023"}, with_ext(tool_ctx, ext, "payment:read"))
    assert out.ok and out.data["source"] == "payment_gateway" and isinstance(out.data["in_sync"], bool)


async def test_payment_tool_outage_is_honest_with_stale_fallback(tool_ctx, ext):
    mock_ext.CONFIG["error_rate"] = 1.0
    out = await REG.get("get_payment_status").execute({"order_id": "ORD-1023"}, with_ext(tool_ctx, ext, "payment:read"))
    assert not out.ok and out.data["error"] == "upstream_unavailable"
    assert "stale_cached_status" in out.data and ext.calls == 3


async def test_shipment_tool(tool_ctx, ext):
    ctx = with_ext(tool_ctx, ext, "shipment:read")
    out = await REG.get("track_shipment").execute({"order_id": "ORD-1500"}, ctx)       # shipped in seed
    assert out.ok and out.data["events"]
    pending = await REG.get("search_orders").execute({"status": "pending", "limit": 1}, tool_ctx())
    oid = pending.data["orders"][0]["id"]
    out = await REG.get("track_shipment").execute({"order_id": oid}, ctx)
    assert out.ok and "chưa bàn giao" in out.data["message"] and ext.calls == 1       # no upstream call needed


async def test_payment_needs_permission(tool_ctx, ext):
    out = await REG.get("get_payment_status").execute({"order_id": "ORD-1023"}, with_ext(tool_ctx, ext, "order:read"))
    assert out.data["error"] == "forbidden" and ext.calls == 0


async def test_real_container_timeout_bound(tool_ctx):
    """Against the docker mock-ext with 2.5 s latency: every attempt times out; whole call stays under 8 s."""
    admin = httpx.Client(base_url="http://localhost:8090", timeout=2)
    try:
        admin.post("/admin/config", json={"latency_ms": 2500, "error_rate": 0})
    except httpx.HTTPError:
        pytest.skip("mock-ext container not running")
    ext = ExtClient()
    try:
        t0 = time.perf_counter()
        out = await REG.get("get_payment_status").execute({"order_id": "ORD-1023"},
                                                          with_ext(tool_ctx, ext, "payment:read"))
        elapsed = time.perf_counter() - t0
    finally:
        admin.post("/admin/config", json={"latency_ms": 100})
        await ext.aclose()
    assert out.data["error"] == "upstream_unavailable" and ext.calls == 3 and elapsed < 8, elapsed
