"""P1-02: the official anthropic SDK must talk to the mock unchanged (only base_url differs)."""

import sys
from pathlib import Path

import httpx2  # the anthropic SDK (>=2.x) is built on httpx2
import pytest
from anthropic import AsyncAnthropic, AuthenticationError

sys.path.insert(0, str(Path(__file__).parents[1] / "mock_claude"))
from server import app  # noqa: E402

TOOLS = [
    {"name": n, "description": n, "input_schema": {"type": "object", "properties": {}}}
    for n in ["get_order", "get_payment_status", "track_shipment", "check_inventory", "search_policy", "run_sql"]
]


def client(key: str = "mock-key") -> AsyncAnthropic:
    http = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://mock")
    return AsyncAnthropic(api_key=key, base_url="http://mock", http_client=http, max_retries=0)


async def ask(text: str, tools=TOOLS):
    return await client().messages.create(
        model="claude-sonnet-5-5", max_tokens=256, tools=tools, messages=[{"role": "user", "content": text}])


@pytest.mark.parametrize("text,tool,args", [
    ("Đơn ORD-1023 đã thanh toán chưa?", "get_payment_status", {"order_id": "ORD-1023"}),
    ("ORD-77 đang ở đâu rồi?", "track_shipment", {"order_id": "ORD-77"}),
    ("Cho tôi xem đơn ORD-5", "get_order", {"order_id": "ORD-5"}),
    ("SKU-TSHIRT-01 còn hàng không", "check_inventory", {"sku": "SKU-TSHIRT-01"}),
])
async def test_tool_use(text, tool, args):
    msg = await ask(text)
    assert msg.stop_reason == "tool_use"
    block = msg.content[0]
    assert block.type == "tool_use" and block.name == tool and block.input == args
    assert block.id.startswith("toolu_") and msg.usage.input_tokens > 0


async def test_query_from_text_and_tool_filter():
    msg = await ask("Chính sách đổi trả hàng lỗi?")
    assert msg.content[0].name == "search_policy" and "đổi trả" in msg.content[0].input["query"]
    # a tool not offered in the request is never chosen
    msg = await ask("Đơn ORD-1 đã thanh toán chưa?", tools=[t for t in TOOLS if t["name"] != "get_payment_status"])
    assert msg.content[0].name == "get_order"


async def test_tool_result_round_trip():
    c = client()
    first = await ask("Cho tôi xem đơn ORD-5")
    tu = first.content[0]
    msg = await c.messages.create(model="claude-sonnet-5-5", max_tokens=256, tools=TOOLS, messages=[
        {"role": "user", "content": "Cho tôi xem đơn ORD-5"},
        {"role": "assistant", "content": [tu.model_dump()]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tu.id, "content": '{"status":"paid"}'}]},
    ])
    assert msg.stop_reason == "end_turn" and '"status":"paid"' in msg.content[0].text


async def test_fallback_and_auth():
    msg = await ask("xin chào")
    assert msg.stop_reason == "end_turn" and msg.content[0].type == "text"
    with pytest.raises(AuthenticationError):
        await client(key="").messages.create(model="m", max_tokens=1, messages=[{"role": "user", "content": "x"}])
