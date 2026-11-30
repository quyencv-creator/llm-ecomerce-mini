"""P6-01: drive the real Streamlit script headlessly (AppTest) against a running API container.

Needs `docker compose up` (api on API_URL, default http://localhost:8010); skipped otherwise.
"""

import os

import httpx
import pytest

API_URL = os.getenv("UI_TEST_API_URL", "http://localhost:8010")
SCRIPT = os.path.join(os.path.dirname(__file__), "..", "ui", "streamlit_app.py")


@pytest.fixture(autouse=True)
def api_up(monkeypatch):
    try:
        httpx.get(f"{API_URL}/health", timeout=3).raise_for_status()
    except httpx.HTTPError:
        pytest.skip(f"API not running at {API_URL}")
    monkeypatch.setenv("API_URL", API_URL)


def app(user: str):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(SCRIPT, default_timeout=60)
    at.run()
    at.sidebar.selectbox[0].set_value(user).run()
    return at


def test_cs_chat_shows_answer_and_tool_panel():
    at = app("lan.cs")
    assert at.session_state.role == "cs_agent" and len(at.tabs) == 1          # no approvals tab for CS
    at.chat_input[0].set_value("Kiểm tra giúp mình đơn ORD-1023").run()
    assert not at.exception
    assert "ORD-1023" in " ".join(m.value for m in at.markdown)
    assert any("tool call" in e.label for e in at.expander)
    assert at.session_state.history[-1]["body"]["steps"][0]["name"] == "get_order"


def test_permission_denied_is_visible_not_leaked():
    at = app("lan.cs")
    at.chat_input[0].set_value("Đơn ORD-1023 đã thanh toán chưa?").run()
    body = at.session_state.history[-1]["body"]
    assert all(s["name"] != "get_payment_status" for s in body["steps"])


def test_finance_sees_approval_tab_and_can_approve():
    cs = app("lan.cs")
    for oid in ("ORD-1023", "ORD-1234", "ORD-1050", "ORD-1060", "ORD-1070"):      # first one refundable right now
        cs.chat_input[0].set_value(f"Khách muốn hoàn tiền đơn {oid}").run()
        step = cs.session_state.history[-1]["body"]["steps"][0]
        if step["ok"]:
            break
    else:
        pytest.skip("no refundable order left in this DB")
    aid = step["output"]["action_id"]

    fin = app("hoa.finance")
    assert len(fin.tabs) == 2
    fin.button(key=f"approve-{aid}").click().run()
    assert not fin.exception
    assert any(f"#{aid} → EXECUTED" in s.value for s in fin.success)
