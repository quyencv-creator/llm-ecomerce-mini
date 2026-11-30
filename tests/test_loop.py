"""P2-02: agent loop with fake tools (no DB). Real LLM wire format via mock-claude, scripted LLM for edge cases."""

import asyncio
import time

from anthropic.types import Message
from pydantic import BaseModel

from app.agent.loop import LIMIT_MESSAGE, run_agent
from app.tools.base import Registry, Tool, ToolContext, ToolError


class OrderIn(BaseModel):
    order_id: str


async def fake_get_order(args: OrderIn, ctx):
    await asyncio.sleep(0.2)
    if args.order_id == "ORD-404":
        raise ToolError("not_found", "no such order")
    return {"order_id": args.order_id, "status": "delivered"}


async def boom(args, ctx):
    raise RuntimeError("db exploded")


REG = Registry([
    Tool("get_order", "Get order", OrderIn, fake_get_order, "order:read"),
    Tool("get_payment_status", "Payment", OrderIn, fake_get_order, "payment:read"),
    Tool("explode", "Always fails", OrderIn, boom, "order:read"),
])


def ctx(*perms: str) -> ToolContext:
    return ToolContext("an", "cs_agent", frozenset(perms or ("order:read",)), "t-1")


def msg(*content: dict, stop="end_turn") -> Message:
    return Message.model_validate({"id": "m", "type": "message", "role": "assistant", "model": "x",
                                   "content": list(content), "stop_reason": stop, "stop_sequence": None,
                                   "usage": {"input_tokens": 10, "output_tokens": 5}})


def tu(i: str, name: str, **inp) -> dict:
    return {"type": "tool_use", "id": i, "name": name, "input": inp}


class ScriptedLLM:
    model = "scripted"

    def __init__(self, *turns: Message):
        self.turns, self.calls = list(turns), []

    async def create(self, *, system, messages, tools, max_tokens=1024):
        self.calls.append({"messages": [dict(m) for m in messages], "tools": [t["name"] for t in tools]})
        return self.turns.pop(0) if len(self.turns) > 1 else self.turns[0]


async def test_end_to_end_with_mock_claude(mock_llm):
    r = await run_agent("Cho tôi xem đơn ORD-1023", ctx(), mock_llm, REG)
    assert [s.name for s in r.steps] == ["get_order"] and r.steps[0].ok
    assert "delivered" in r.answer and r.iterations == 2 and r.input_tokens > 0


async def test_parallel_tools_and_message_shape():
    llm = ScriptedLLM(msg(tu("a", "get_order", order_id="ORD-1"), tu("b", "get_order", order_id="ORD-2"),
                          stop="tool_use"),
                      msg({"type": "text", "text": "xong"}))
    t0 = time.perf_counter()
    r = await run_agent("2 đơn", ctx(), llm, REG)
    assert time.perf_counter() - t0 < 0.35          # two 0.2 s tools ran concurrently
    assert r.answer == "xong" and len(r.steps) == 2
    results = llm.calls[1]["messages"][-1]["content"]
    assert [b["tool_use_id"] for b in results] == ["a", "b"] and all(b["type"] == "tool_result" for b in results)


async def test_tools_filtered_by_role_and_rechecked():
    llm = ScriptedLLM(msg(tu("a", "get_payment_status", order_id="ORD-1"), stop="tool_use"),
                      msg({"type": "text", "text": "không có quyền"}))
    r = await run_agent("thanh toán?", ctx("order:read"), llm, REG)
    assert "get_payment_status" not in llm.calls[0]["tools"]          # hidden from the model ...
    assert r.steps[0].allowed is False and r.steps[0].output["error"] == "forbidden"   # ... and enforced


async def test_errors_become_tool_results_not_crashes():
    llm = ScriptedLLM(msg(tu("a", "get_order", order_id="ORD-404"), tu("b", "get_order", wrong=1),
                          tu("c", "explode", order_id="x"), tu("d", "nope"), stop="tool_use"),
                      msg({"type": "text", "text": "ok"}))
    r = await run_agent("?", ctx(), llm, REG)
    assert [s.output["error"] for s in r.steps] == ["not_found", "invalid_input", "internal_error", "unknown_tool"]
    assert all(b["is_error"] for b in llm.calls[1]["messages"][-1]["content"])
    assert "db exploded" not in str(r.steps[2].output)                # internals not leaked to the model


async def test_iteration_cap():
    llm = ScriptedLLM(msg(tu("a", "get_order", order_id="ORD-1"), stop="tool_use"))   # always asks for a tool
    r = await run_agent("loop", ctx(), llm, REG, max_iterations=3)
    assert r.stopped_by_limit and r.answer == LIMIT_MESSAGE and r.iterations == 3 and len(llm.calls) == 3


async def test_on_step_callback():
    seen = []

    async def on_step(step, c):
        seen.append((step.name, c.trace_id))

    llm = ScriptedLLM(msg(tu("a", "get_order", order_id="ORD-1"), stop="tool_use"), msg({"type": "text", "text": "x"}))
    await run_agent("?", ctx(), llm, REG, on_step=on_step)
    assert seen == [("get_order", "t-1")]
