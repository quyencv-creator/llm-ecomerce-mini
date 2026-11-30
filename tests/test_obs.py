"""P6-02: JSON logs carry the request trace id; trace endpoint returns the audit trail."""

import json
import logging
import uuid

from app.obs import JsonFormatter, trace_id_var
from tests.test_api_chat import auth, client  # noqa: F401  (fixture)


def test_json_formatter_includes_trace_and_extra():
    token = trace_id_var.set("abc123")
    try:
        rec = logging.LogRecord("llm", logging.INFO, __file__, 1, "llm_call", None, None)
        rec.latency_ms = 42
        out = json.loads(JsonFormatter().format(rec))
    finally:
        trace_id_var.reset(token)
    assert out["event"] == "llm_call" and out["trace_id"] == "abc123" and out["latency_ms"] == 42


def test_trace_id_echoed_and_used_for_audit(client):  # noqa: F811
    tid = f"t-{uuid.uuid4().hex[:12]}"
    h = {**auth(client, "minh.ops"), "X-Trace-Id": tid}
    r = client.post("/chat", json={"message": "Kiểm tra đơn ORD-1023"}, headers=h)
    assert r.headers["X-Trace-Id"] == tid and r.json()["trace_id"] == tid
    tr = client.get(f"/traces/{tid}", headers=auth(client, "minh.ops")).json()
    assert [e["tool"] for e in tr["events"]] == ["get_order"]
    assert client.get(f"/traces/{tid}", headers=auth(client, "lan.cs")).status_code == 403
    assert client.get(f"/traces/{tid}", headers=auth(client, "admin")).status_code == 200
