"""P5-04: Gemini adapter. Every reply here is fake; no request leaves the process."""

import json

import httpx
import pytest

from app.agent.gemini_client import GeminiClient, to_anthropic_message, to_openai_messages
from app.agent.llm_client import LLMClient, LLMError, make_llm
from app.agent.loop import run_agent
from app.tools.base import ToolContext, ToolOutcome

SIG = {"google": {"thought_signature": "sig-1"}}
TOOLS = [{"name": "get_order", "description": "x", "input_schema": {"type": "object", "properties": {}}}]


def reply(**message):
    return {"id": "r1", "choices": [{"message": message, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5}}


def call(args='{"order_id": "ORD-1001"}'):
    return {"id": "c1", "type": "function", "function": {"name": "get_order", "arguments": args},
            "extra_content": SIG}


def fake(*responses, **kw):
    """Client whose transport answers with `responses` in order; also returns the recorded requests."""
    seen, queue = [], list(responses)

    def handler(request):
        seen.append(request)
        r = queue.pop(0)
        if isinstance(r, Exception):
            raise r
        return r if isinstance(r, httpx.Response) else httpx.Response(200, json=r)

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return GeminiClient(api_key="k", model="m", http_client=http, retry_delay=0, **kw), seen


async def ask(c):
    return await c.create(system="s", messages=[{"role": "user", "content": "hi"}], tools=TOOLS)


async def test_agent_loop_round_trip():
    c, seen = fake(reply(tool_calls=[call()]), reply(content="xong"))

    class Tool:
        def schema(self):
            return TOOLS[0]

        async def execute(self, raw, ctx):
            return ToolOutcome(True, {"id": raw["order_id"]})

    class Reg:
        def visible_to(self, perms):
            return [Tool()]

        def get(self, name):
            return Tool()

    r = await run_agent("đơn ORD-1001", ToolContext("u", "ops", frozenset(), "t", {}), c, Reg())
    assert r.answer == "xong" and r.steps[0].name == "get_order" and r.input_tokens == 20
    first = json.loads(seen[0].content)
    assert first["tools"][0]["function"]["name"] == "get_order"
    assert seen[0].headers["authorization"] == "Bearer k"
    msgs = json.loads(seen[1].content)["messages"]
    assert msgs[2]["tool_calls"][0]["extra_content"] == SIG  # thought signature sent back
    assert msgs[3]["role"] == "tool" and msgs[3]["tool_call_id"] == "c1" and "ORD-1001" in msgs[3]["content"]


def test_tool_error_is_marked():
    m = to_openai_messages("s", [{"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "c1", "content": "nope", "is_error": True}]}])
    assert m[1] == {"role": "tool", "tool_call_id": "c1", "content": "ERROR: nope"}


@pytest.mark.parametrize("first", [httpx.Response(429), httpx.Response(503), httpx.ConnectError("down")])
async def test_retries_temporary_errors(first):
    c, seen = fake(first, reply(content="ok"))
    assert (await ask(c)).content[0].text == "ok" and len(seen) == 2


async def test_no_retry_on_bad_key():
    c, seen = fake(httpx.Response(401))
    with pytest.raises(LLMError, match="401"):
        await ask(c)
    assert len(seen) == 1


async def test_gives_up_after_retries():
    c, seen = fake(*[httpx.Response(429)] * 3)
    with pytest.raises(LLMError, match="429"):
        await ask(c)
    assert len(seen) == 3


@pytest.mark.parametrize("data", [{}, {"choices": []}, reply(tool_calls=[call("{bad")]),
                                  reply(tool_calls=[call("[1]")])])
def test_malformed_reply(data):
    with pytest.raises(LLMError):
        to_anthropic_message(data, "m")


def test_provider_switch(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert isinstance(make_llm(), LLMClient)
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("GEMINI_MODEL", "my-model")
    c = make_llm()
    assert c.backend == "gemini" and c.model == "my-model"
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(LLMError, match="GEMINI_API_KEY"):
        make_llm()
    monkeypatch.setenv("LLM_PROVIDER", "other")
    with pytest.raises(LLMError, match="unknown"):
        make_llm()
