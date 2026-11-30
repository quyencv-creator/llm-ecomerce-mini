"""P1-03: requires `docker compose up -d postgres` and `make seed`."""

import psycopg
import pytest

from app.db.settings import database_url, ro_database_url


@pytest.fixture(scope="module")
def admin():
    try:
        conn = psycopg.connect(database_url(), connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("postgres not running")
    yield conn
    conn.close()


@pytest.fixture
def ro():
    with psycopg.connect(ro_database_url(), autocommit=True) as conn:
        yield conn


def test_seed_counts(admin):
    count = lambda t: admin.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
    assert count("orders") == 1000
    assert count("customers") == 300
    assert count("products") == 150
    assert count("payments") == 1000
    assert count("order_items") >= 1000


def test_seed_consistency(admin):
    # order total equals the sum of its lines
    bad = admin.execute("""
        SELECT count(*) FROM orders o JOIN (SELECT order_id, sum(qty*unit_price_vnd) s FROM order_items
        GROUP BY order_id) i ON i.order_id = o.id WHERE i.s <> o.total_vnd""").fetchone()[0]
    assert bad == 0
    # shipped/delivered orders have a shipment
    missing = admin.execute("""SELECT count(*) FROM orders o WHERE o.status IN ('shipped','delivered')
        AND NOT EXISTS (SELECT 1 FROM shipments s WHERE s.order_id = o.id)""").fetchone()[0]
    assert missing == 0


def test_ro_can_select_views(ro):
    assert ro.execute("SELECT count(*) FROM v_orders").fetchone()[0] == 1000
    assert ro.execute("SELECT sum(available) FROM v_inventory").fetchone()[0] >= 0


@pytest.mark.parametrize("sql", [
    "SELECT * FROM orders",                                   # base table, not a view
    "SELECT * FROM audit_log",
    "INSERT INTO pending_actions(kind, order_id, reason, proposed_by) VALUES ('refund','ORD-1001','x','x')",
    "DELETE FROM v_inventory WHERE false",                    # simple (auto-updatable) view
    "UPDATE customers SET phone = '0'",
    "DROP TABLE orders",
])
def test_ro_cannot_touch_tables_or_write(ro, sql):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        ro.execute(sql)


def test_ro_cannot_write_join_view(ro):
    # join view is not updatable; rejected before the privilege check, either way nothing is written
    with pytest.raises((psycopg.errors.InsufficientPrivilege, psycopg.errors.ObjectNotInPrerequisiteState)):
        ro.execute("DELETE FROM v_orders")


def test_ro_statement_timeout(ro):
    assert ro.execute("SHOW statement_timeout").fetchone()[0] == "3s"
    with pytest.raises(psycopg.errors.QueryCanceled):
        ro.execute("SELECT pg_sleep(5)")
