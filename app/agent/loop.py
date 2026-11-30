"""Hand-written tool-use loop on the Anthropic Messages API (ARCHITECTURE §7.1, D-03).

    user msg -> LLM -> [tool_use blocks] -> execute all in parallel -> tool_result blocks -> LLM -> ... -> text

Stops on a turn without tool_use, or after MAX_ITERATIONS LLM calls (returns a safe message, never loops forever).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from app.agent.llm_client import LLM
from app.agent.prompts import SYSTEM_PROMPT
from app.tools.base import Registry, ToolContext, ToolOutcome

MAX_ITERATIONS = 8
LIMIT_MESSAGE = "Xin lỗi, yêu cầu cần quá nhiều bước xử lý. Vui lòng hỏi cụ thể hơn."


@dataclass
class ToolStep:
    tool_use_id: str
    name: str
    input: dict
    ok: bool
    allowed: bool
    output: Any
    latency_ms: int


@dataclass
class AgentResult:
    answer: str
    steps: list[ToolStep] = field(default_factory=list)
    iterations: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    stopped_by_limit: bool = False
    messages: list[dict] = field(default_factory=list)


OnStep = Callable[[ToolStep, ToolContext], Awaitable[None]]


async def run_agent(question: str, ctx: ToolContext, llm: LLM, registry: Registry,
                    history: list[dict] | None = None, on_step: OnStep | None = None,
                    max_iterations: int = MAX_ITERATIONS) -> AgentResult:
    tools = registry.visible_to(ctx.permissions)
    tool_schemas = [t.schema() for t in tools]
    system = SYSTEM_PROMPT.format(username=ctx.username, role=ctx.role)
    messages: list[dict] = [*(history or []), {"role": "user", "content": question}]
    result = AgentResult(answer="", messages=messages)

    for _ in range(max_iterations):
        msg = await llm.create(system=system, messages=messages, tools=tool_schemas)
        result.iterations += 1
        result.input_tokens += msg.usage.input_tokens
        result.output_tokens += msg.usage.output_tokens
        messages.append({"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in msg.content]})

        tool_uses = [b for b in msg.content if b.type == "tool_use"]
        if not tool_uses:
            result.answer = "\n".join(b.text for b in msg.content if b.type == "text").strip()
            return result

        outcomes = await asyncio.gather(*(_run_one(registry, b.name, b.input, ctx) for b in tool_uses))
        results_content = []
        for block, outcome in zip(tool_uses, outcomes):
            step = ToolStep(block.id, block.name, block.input, outcome.ok, outcome.allowed, outcome.data,
                            outcome.latency_ms)
            result.steps.append(step)
            if on_step:
                await on_step(step, ctx)
            results_content.append({"type": "tool_result", "tool_use_id": block.id,
                                    "content": outcome.as_content(), "is_error": not outcome.ok})
        messages.append({"role": "user", "content": results_content})

    result.answer, result.stopped_by_limit = LIMIT_MESSAGE, True
    return result


async def _run_one(registry: Registry, name: str, raw: dict, ctx: ToolContext) -> ToolOutcome:
    tool = registry.get(name)
    if tool is None:
        return ToolOutcome(False, {"error": "unknown_tool", "message": f"No tool named '{name}'."})
    return await tool.execute(raw, ctx)
