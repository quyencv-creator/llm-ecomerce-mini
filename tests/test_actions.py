"""P4-02: propose -> human approve/reject -> execute, through the HTTP API (needs postgres + mock-ext containers)."""

import httpx
import psycopg
import pytest
from psycopg.rows import dict_row

from app.db.settings import database_url
from tests.test_api_chat import auth, client  # noqa: F401  (fixture)


def q(sql, *params):
    with psycopg.connect(database_url(), row_factory=dict_row) as c:
        return c.execute(sql, params).fetchall()


def pick(where: str) -> str:
    return q(f"SELECT o.id FROM orders o JOIN payments p ON p.order_id = o.id WHERE {where} ORDER BY o.id LIMIT 1")[0]["id"]


@pytest.fixture
def orders(need_db):
    """Pick orders by business state; restore everything the test touched afterwards."""
    try:
        httpx.get("http://localhost:8090/health", timeout=2).raise_for_status()
    except httpx.HTTPError:
        pytest.skip("mock-ext container not running")
    ids = {
        "refundable": pick("p.status = 'succeeded' AND p.method <> 'cod' AND o.status = 'delivered' "
                           "AND o.total_vnd < 5000000"),
        "large": pick("p.status = 'succeeded' AND o.status = 'delivered' AND o.total_vnd > 5000000"),
        "unpaid": pick("p.status = 'pending'"),
        "cancellable": pick("o.status = 'paid' AND p.status = 'succeeded'"),
        "shipped": pick("o.status = 'shipped'"),
    }
    before = {r["id"]: r for r in q("SELECT o.id, o.status, p.status AS pay FROM orders o JOIN payments p "
                                    "ON p.order_id = o.id WHERE o.id = ANY(%s)", list(ids.values()))}
    q("DELETE FROM pending_actions WHERE order_id = ANY(%s) RETURNING id", list(ids.values()))
    yield ids
    with psycopg.connect(database_url()) as c:
        c.execute("DELETE FROM pending_actions WHERE order_id = ANY(%s)", (list(ids.values()),))
        for oid, r in before.items():
            c.execute("UPDATE orders SET status = %s WHERE id = %s", (r["status"], oid))
            c.execute("UPDATE payments SET status = %s WHERE order_id = %s", (r["pay"], oid))


def propose(client, user, tool_msg):  # noqa: F811
    body = client.post("/chat", json={"message": tool_msg}, headers=auth(client, user)).json()
    return body["steps"][0]


def test_refund_happy_path_four_eyes_and_idempotent_execution(client, orders):  # noqa: F811
    oid = orders["refundable"]
    step = propose(client, "lan.cs", f"Khách muốn hoàn tiền đơn {oid}")
    assert step["name"] == "propose_refund" and step["ok"], step
    aid = step["output"]["action_id"]
    assert q("SELECT status FROM pending_actions WHERE id = %s", aid)[0]["status"] == "PENDING"
    assert q("SELECT status FROM payments WHERE order_id = %s", oid)[0]["status"] == "succeeded"   # nothing paid yet

    # CS cannot approve; ops (no refund:approve) cannot either
    assert client.post(f"/actions/{aid}/approve", headers=auth(client, "lan.cs")).status_code == 403
    assert client.post(f"/actions/{aid}/approve", headers=auth(client, "minh.ops")).status_code == 403

    r = client.post(f"/actions/{aid}/approve", json={"note": "ok"}, headers=auth(client, "hoa.finance"))
    assert r.status_code == 200 and r.json()["status"] == "EXECUTED" and r.json()["decided_by"] == "hoa.finance"
    assert q("SELECT status FROM payments WHERE order_id = %s", oid)[0]["status"] == "refunded"
    # double approval is a conflict, not a second refund
    assert client.post(f"/actions/{aid}/approve", headers=auth(client, "tuan.finance")).status_code == 409
    gw = httpx.get(f"http://localhost:8090/payments/{oid}").json()
    assert [x["idempotency_key"] for x in gw["refunds"]].count(f"action-{aid}") == 1

    denied = q("SELECT username, allowed FROM audit_log WHERE tool = 'approve_action' AND args->>'action_id' = %s "
               "ORDER BY id", str(aid))
    assert [(d["username"], d["allowed"]) for d in denied] == [("lan.cs", False), ("minh.ops", False),
                                                              ("hoa.finance", True), ("tuan.finance", False)]


def test_proposer_cannot_approve_own_action(client, orders):  # noqa: F811
    step = propose(client, "admin", f"hoàn tiền đơn {orders['refundable']}")
    r = client.post(f"/actions/{step['output']['action_id']}/approve", headers=auth(client, "admin"))
    assert r.status_code == 403 and r.json()["detail"]["error"] == "four_eyes"


def test_large_refund_needs_admin(client, orders):  # noqa: F811
    step = propose(client, "lan.cs", f"hoàn tiền đơn {orders['large']}")
    aid = step["output"]["action_id"]
    r = client.post(f"/actions/{aid}/approve", headers=auth(client, "hoa.finance"))
    assert r.status_code == 403 and r.json()["detail"]["error"] == "needs_admin"
    assert client.post(f"/actions/{aid}/approve", headers=auth(client, "admin")).json()["status"] == "EXECUTED"


def test_business_rules_on_proposal(client, orders):  # noqa: F811
    step = propose(client, "lan.cs", f"hoàn tiền đơn {orders['unpaid']}")
    assert not step["ok"] and step["output"]["error"] == "not_refundable"
    first = propose(client, "lan.cs", f"hoàn tiền đơn {orders['refundable']}")
    dup = propose(client, "lan.cs", f"hoàn tiền đơn {orders['refundable']}")
    assert first["ok"] and dup["output"]["error"] in {"duplicate_open_action", "amount_exceeds_refundable"}
    step = propose(client, "minh.ops", f"hủy đơn {orders['shipped']}")
    assert step["output"]["error"] == "not_cancellable"


def test_cancel_flow_and_reject(client, orders):  # noqa: F811
    step = propose(client, "minh.ops", f"Khách muốn hủy đơn {orders['cancellable']}")
    aid = step["output"]["action_id"]
    assert q("SELECT status FROM orders WHERE id = %s", orders["cancellable"])[0]["status"] == "paid"
    assert client.post(f"/actions/{aid}/approve", headers=auth(client, "hoa.finance")).status_code == 403  # no cancel:approve
    done = client.post(f"/actions/{aid}/approve", headers=auth(client, "admin")).json()
    assert done["status"] == "EXECUTED" and done["result"]["follow_up"] == "propose a refund (paid online)"
    assert q("SELECT status FROM orders WHERE id = %s", orders["cancellable"])[0]["status"] == "cancelled"

    r = propose(client, "lan.cs", f"hoàn tiền đơn {orders['refundable']}")["output"]["action_id"]
    rej = client.post(f"/actions/{r}/reject", json={"note": "quá hạn đổi trả"}, headers=auth(client, "hoa.finance"))
    assert rej.json()["status"] == "REJECTED"
    assert client.post(f"/actions/{r}/approve", headers=auth(client, "tuan.finance")).status_code == 409


def test_gateway_outage_fails_then_retry_succeeds(client, orders):  # noqa: F811
    aid = propose(client, "lan.cs", f"hoàn tiền đơn {orders['refundable']}")["output"]["action_id"]
    httpx.post("http://localhost:8090/admin/config", json={"error_rate": 1.0})
    try:
        failed = client.post(f"/actions/{aid}/approve", headers=auth(client, "hoa.finance")).json()
    finally:
        httpx.post("http://localhost:8090/admin/config", json={"error_rate": 0.0})
    assert failed["status"] == "FAILED" and "payment gateway" in failed["error"]
    retried = client.post(f"/actions/{aid}/approve", headers=auth(client, "tuan.finance")).json()
    assert retried["status"] == "EXECUTED" and retried["error"] is None


def test_list_actions_scoped_by_permission(client, orders):  # noqa: F811
    propose(client, "lan.cs", f"hoàn tiền đơn {orders['refundable']}")
    assert client.get("/actions", headers=auth(client, "lan.cs")).status_code == 403
    fin = client.get("/actions?status=PENDING", headers=auth(client, "hoa.finance")).json()
    assert fin and {a["kind"] for a in fin} == {"refund"}
