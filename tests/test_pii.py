"""P4-01: PII masking by role, in tool output and at the DB level for run_sql."""

import psycopg
import pytest

from app.auth.pii import mask_email, mask_phone
from app.db.settings import ro_database_url
from app.tools.registry import default_registry

REG = default_registry()


@pytest.mark.parametrize("raw,masked", [("0912345678", "0912***678"), ("+84 912 345 678", "8491***678"),
                                        ("123", "***"), (None, None)])
def test_mask_phone(raw, masked):
    assert mask_phone(raw) == masked


def test_mask_email():
    assert mask_email("user12@example.com") == "u***@example.com" and mask_email("bad") == "bad"


async def test_get_order_masks_for_cs_not_for_finance(tool_ctx):
    cs = (await REG.get("get_order").execute({"order_id": "ORD-1023"}, tool_ctx("order:read"))).data
    fin = (await REG.get("get_order").execute({"order_id": "ORD-1023"}, tool_ctx("order:read", "pii:read"))).data
    assert cs["pii_masked"] and "***" in cs["customer_phone"] and cs["customer_email"].startswith(fin["customer_email"][0])
    assert not fin["pii_masked"] and "***" not in fin["customer_phone"] and len(fin["customer_phone"]) == 10
    assert cs["customer_phone"][-3:] == fin["customer_phone"][-3:]


def test_nopii_db_role_cannot_read_pii_view(need_db):
    with psycopg.connect(ro_database_url()) as c, c.transaction():
        c.execute("SET LOCAL ROLE assistant_ro_nopii")
        assert c.execute("SELECT count(*) FROM v_orders").fetchone()[0] == 1000
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("SELECT phone FROM v_customers_pii")


async def test_run_sql_db_layer_blocks_pii_even_if_guard_bypassed(tool_ctx, monkeypatch):
    import app.tools.sql_query as sq
    from app.tools.sql_guard import BASE_VIEWS, PII_VIEWS

    monkeypatch.setattr(sq, "allowed_views", lambda perms: BASE_VIEWS | PII_VIEWS)   # simulate a guard bug
    out = await REG.get("run_sql").execute({"sql": "SELECT phone FROM v_customers_pii"}, tool_ctx("sql:read"))
    assert not out.ok and out.data["error"] == "forbidden"
