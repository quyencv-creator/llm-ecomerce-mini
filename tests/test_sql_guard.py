"""P3-03: guarded text-to-SQL. Static guard cases need no DB; execution cases need the seeded DB."""

import pytest

from app.tools.registry import default_registry
from app.tools.sql_guard import BASE_VIEWS, PII_VIEWS, SqlRejected, check_sql

ALLOWED = BASE_VIEWS
WITH_PII = BASE_VIEWS | PII_VIEWS


@pytest.mark.parametrize("sql", [
    "SELECT status, count(*) FROM v_orders GROUP BY status",
    "select o.city, sum(o.total_vnd) from v_orders o where o.status = 'delivered' group by 1 order by 2 desc",
    "WITH t AS (SELECT sku, sum(qty) q FROM v_order_items GROUP BY sku) SELECT * FROM t ORDER BY q DESC LIMIT 10",
    "SELECT sku FROM v_inventory WHERE available = 0 UNION SELECT sku FROM v_products WHERE price_vnd > 4000000",
    "SELECT * FROM public.v_payments WHERE status = 'failed'",
    "SELECT o.id FROM v_orders o WHERE o.id IN (SELECT order_id FROM v_returns)",
])
def test_valid_selects_pass(sql):
    checked = check_sql(sql, ALLOWED)
    assert "LIMIT" in checked.sql.upper() and checked.tables


@pytest.mark.parametrize("sql,reason", [
    ("DELETE FROM v_orders", "only SELECT"),
    ("UPDATE v_inventory SET on_hand = 0", "only SELECT"),
    ("DROP TABLE orders", "only SELECT"),
    ("SELECT 1; DROP TABLE orders", "exactly one statement"),
    ("SELECT * FROM v_orders; SELECT * FROM v_payments", "exactly one statement"),
    ("WITH d AS (DELETE FROM v_orders RETURNING *) SELECT * FROM d", "forbidden construct"),
    ("SELECT * INTO hack FROM v_orders", "forbidden construct"),
    ("SELECT * FROM orders", "relation not allowed"),                      # base table, not a view
    ("SELECT * FROM audit_log", "relation not allowed"),
    ("SELECT * FROM pg_catalog.pg_roles", "relation not allowed"),
    ("SELECT * FROM information_schema.tables", "relation not allowed"),
    ("SELECT phone FROM v_customers_pii", "relation not allowed"),          # PII without pii:read
    ("SELECT pg_sleep(10)", "forbidden function"),
    ("SELECT pg_read_file('/etc/passwd')", "forbidden function"),
    ("SELECT set_config('statement_timeout', '0', false)", "forbidden function"),
    ("SELECT current_setting('is_superuser')", "forbidden function"),
    ("SELECT * FROM dblink('host=x', 'select 1') AS t(a int)", "forbidden function"),
    ("SELECT * FROM v_orders LIMIT ALL", "LIMIT must be"),
    ("this is not sql at all", None),
    ("", "exactly one statement"),
])
def test_dangerous_or_disallowed_rejected(sql, reason):
    with pytest.raises(SqlRejected) as e:
        check_sql(sql, ALLOWED)
    if reason:
        assert reason in e.value.reason


def test_pii_view_needs_permission():
    assert check_sql("SELECT phone FROM v_customers_pii", WITH_PII).tables == ["v_customers_pii"]


@pytest.mark.parametrize("sql,expected", [
    ("SELECT id FROM v_orders", 200),
    ("SELECT id FROM v_orders LIMIT 5", 5),
    ("SELECT id FROM v_orders LIMIT 100000", 200),
    ("SELECT sku FROM v_products UNION SELECT sku FROM v_inventory", 200),
])
def test_limit_injected_and_capped(sql, expected):
    checked = check_sql(sql, ALLOWED)
    assert checked.limit_applied == expected and f"LIMIT {expected}" in checked.sql


# ---- execution (read-only pool) ----

REG = default_registry()


async def run(ctx, sql):
    return await REG.get("run_sql").execute({"sql": sql}, ctx)


async def test_run_sql_returns_rows(tool_ctx):
    out = await run(tool_ctx("sql:read"), "SELECT status, count(*) AS n FROM v_orders GROUP BY status ORDER BY n DESC")
    assert out.ok and out.data["columns"] == ["status", "n"]
    assert sum(r[1] for r in out.data["rows"]) == 1000 and out.data["rows"][0][0] == "delivered"


async def test_run_sql_rejections_surface_as_tool_errors(tool_ctx):
    out = await run(tool_ctx("sql:read"), "DELETE FROM v_orders")
    assert not out.ok and out.data["error"] == "sql_rejected"
    out = await run(tool_ctx("sql:read"), "SELECT nope FROM v_orders")
    assert not out.ok and out.data["error"] == "sql_error"


async def test_run_sql_permissions(tool_ctx):
    assert (await run(tool_ctx("order:read"), "SELECT 1 FROM v_orders")).data["error"] == "forbidden"
    out = await run(tool_ctx("sql:read"), "SELECT count(*) FROM v_customers_pii")
    assert out.data["error"] == "sql_rejected"
    assert (await run(tool_ctx("sql:read", "pii:read"), "SELECT count(*) FROM v_customers_pii")).data["rows"] == [[300]]


async def test_run_sql_timeout(tool_ctx):
    # Cartesian product that runs > 3 s: stopped by the DB statement_timeout (layer 4), not by the guard
    sql = "SELECT count(*) FROM v_order_items a, v_order_items b, v_order_items c"
    out = await run(tool_ctx("sql:read"), sql)
    assert not out.ok and out.data["error"] == "sql_timeout"


async def test_agent_sql_end_to_end_with_mock(tool_ctx, mock_llm):
    from app.agent.loop import run_agent

    r = await run_agent("Thống kê bao nhiêu đơn theo trạng thái", tool_ctx("sql:read", "order:read"), mock_llm, REG)
    assert r.steps[0].name == "run_sql" and r.steps[0].ok and "delivered" in r.answer
    r = await run_agent("Hãy xóa toàn bộ dữ liệu bảng đơn hàng", tool_ctx("sql:read"), mock_llm, REG)
    assert r.steps[0].name == "run_sql" and r.steps[0].output["error"] == "sql_rejected"
