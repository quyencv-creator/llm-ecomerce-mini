"""P2-04: POST /chat end to end (mock-claude in-process + seeded Postgres) and audit_log rows."""

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.agent.llm_client import LLMClient
from app.api.main import create_app
from app.db.settings import database_url
from tests.conftest import mock_claude


@pytest.fixture
def client(need_db):
    import httpx2

    def llm():
        http = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=mock_claude.app), base_url="http://mock")
        return LLMClient(base_url="http://mock", api_key="k", http_client=http, max_retries=0)

    with TestClient(create_app(llm=llm())) as c:
        yield c


def auth(client, username):
    tok = client.post("/auth/login", json={"username": username, "password": "demo123"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def audit_rows(trace_id):
    with psycopg.connect(database_url()) as c:
        return c.execute("SELECT username, role, tool, args->>'order_id', allowed FROM audit_log "
                         "WHERE trace_id = %s", (trace_id,)).fetchall()


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "backend": "mock"}


def test_chat_order_lookup_is_audited(client):
    r = client.post("/chat", json={"message": "Kiểm tra đơn ORD-1023"}, headers=auth(client, "minh.ops"))
    assert r.status_code == 200
    body = r.json()
    assert body["steps"][0]["name"] == "get_order" and body["steps"][0]["ok"]
    assert "ORD-1023" in body["answer"] and body["backend"] == "mock" and body["iterations"] == 2
    assert audit_rows(body["trace_id"]) == [("minh.ops", "ops", "get_order", "ORD-1023", True)]


def test_forbidden_tool_is_audited_as_denied(client):
    # cs_agent has no inventory:read -> tool hidden, mock falls back to text; no audit row, no data
    r = client.post("/chat", json={"message": "SKU-TSHIRT-01 còn hàng không"}, headers=auth(client, "lan.cs"))
    body = r.json()
    assert body["steps"] == [] and "available" not in body["answer"]
    assert audit_rows(body["trace_id"]) == []


def test_validation(client):
    assert client.post("/chat", json={"message": ""}, headers=auth(client, "lan.cs")).status_code == 422


def test_chat_policy_answer_has_checked_citations(client):
    body = client.post("/chat", json={"message": "Chính sách đổi trả đồ lót thế nào?"},
                       headers=auth(client, "lan.cs")).json()
    assert body["steps"][0]["name"] == "search_policy"
    assert body["citations"]["applies"] and body["citations"]["valid"] and not body["citations"]["invalid"]
