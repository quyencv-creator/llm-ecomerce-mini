"""P2-03: read tools against the seeded DB (make up && make seed)."""

import psycopg
import pytest

from app.agent.loop import run_agent
from app.db.settings import database_url
from app.tools.registry import default_registry

REG = default_registry()


def sql(q, *p):
    with psycopg.connect(database_url()) as c:
        return c.execute(q, p).fetchone()


async def call(ctx, name, **args):
    return await REG.get(name).execute(args, ctx)


async def test_get_order_matches_db(tool_ctx):
    out = await call(tool_ctx(), "get_order", order_id="ORD-1023")
    assert out.ok
    status, total = sql("SELECT status, total_vnd FROM orders WHERE id = 'ORD-1023'")
    d = out.data
    assert d["status"] == status and d["total_vnd"] == total
    assert sum(i["qty"] * i["unit_price_vnd"] for i in d["items"]) == total
    assert d["payment"]["status"] in {"pending", "succeeded", "failed", "refunded"}
    assert d["pii_masked"] and "***" in d["customer_phone"]                        # ops: masked (P4-01)


@pytest.mark.parametrize("args,error", [
    ({"order_id": "ORD-999999"}, "not_found"),
    ({"order_id": "1023; DROP TABLE orders"}, "invalid_input"),
    ({}, "invalid_input"),
])
async def test_get_order_errors(tool_ctx, args, error):
    out = await REG.get("get_order").execute(args, tool_ctx())
    assert not out.ok and out.data["error"] == error


async def test_search_orders_filters(tool_ctx):
    out = await call(tool_ctx(), "search_orders", status="returned", date_from="2026-06-01", limit=5)
    assert out.ok
    (n,) = sql("SELECT count(*) FROM orders WHERE status='returned' AND created_at >= '2026-06-01'")
    assert out.data["total_matches"] == n and out.data["returned"] == min(5, n)
    assert all(o["status"] == "returned" for o in out.data["orders"])


async def test_search_orders_requires_filter_and_caps_limit(tool_ctx):
    assert (await call(tool_ctx(), "search_orders")).data["error"] == "too_broad"
    assert (await call(tool_ctx(), "search_orders", status="paid", limit=500)).data["error"] == "invalid_input"


async def test_check_inventory(tool_ctx):
    out = await call(tool_ctx(), "check_inventory", sku="SKU-TSHIRT-01")
    (avail,) = sql("SELECT sum(on_hand - reserved) FROM inventory WHERE sku='SKU-TSHIRT-01'")
    assert out.ok and out.data["total_available"] == avail and len(out.data["warehouses"]) == 3
    assert (await call(tool_ctx(), "check_inventory", sku="SKU-NOPE-99")).data["error"] == "not_found"


async def test_inventory_needs_permission(tool_ctx):
    out = await call(tool_ctx("order:read", role="cs_agent"), "check_inventory", sku="SKU-TSHIRT-01")
    assert not out.allowed and out.data["error"] == "forbidden"


async def test_agent_with_real_tools(tool_ctx, mock_llm):
    r = await run_agent("Đơn ORD-1500 thế nào rồi?", tool_ctx(), mock_llm, REG)
    assert r.steps[0].name == "get_order" and r.steps[0].ok and "ORD-1500" in r.answer
