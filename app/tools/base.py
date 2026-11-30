"""Tool framework (ARCHITECTURE §4, §7.1).

A Tool = name + description + Pydantic input model + async handler + required permission.
`execute` validates input, checks permission (in code, never by prompt — D-06), runs the handler and always returns
a ToolOutcome; it never raises into the agent loop.
"""

from __future__ import annotations

import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ValidationError


@dataclass
class ToolContext:
    username: str
    role: str
    permissions: frozenset[str]
    trace_id: str
    deps: dict[str, Any] = field(default_factory=dict)   # db pool, http clients, ...


@dataclass
class ToolOutcome:
    ok: bool
    data: Any
    allowed: bool = True
    latency_ms: int = 0

    def as_content(self) -> str:
        return json.dumps(self.data, ensure_ascii=False, default=str)


class ToolError(Exception):
    """Expected, user-facing failure (not found, upstream down, ...). `code` is machine-readable."""

    def __init__(self, code: str, message: str, **extra: Any) -> None:
        super().__init__(message)
        self.code, self.message, self.extra = code, message, extra


Handler = Callable[[BaseModel, ToolContext], Awaitable[Any]]


@dataclass
class Tool:
    name: str
    description: str
    input_model: type[BaseModel]
    handler: Handler
    permission: str

    def schema(self) -> dict:
        s = self.input_model.model_json_schema()
        s.pop("title", None)
        return {"name": self.name, "description": self.description, "input_schema": s}

    async def execute(self, raw_input: dict, ctx: ToolContext) -> ToolOutcome:
        t0 = time.perf_counter()

        def done(ok: bool, data: Any, allowed: bool = True) -> ToolOutcome:
            return ToolOutcome(ok, data, allowed, int((time.perf_counter() - t0) * 1000))

        if self.permission not in ctx.permissions:
            return done(False, {"error": "forbidden", "message":
                                f"Role '{ctx.role}' lacks permission '{self.permission}'."}, allowed=False)
        try:
            args = self.input_model.model_validate(raw_input)
        except ValidationError as e:
            return done(False, {"error": "invalid_input", "details": e.errors(include_url=False)})
        try:
            return done(True, await self.handler(args, ctx))
        except ToolError as e:
            return done(False, {"error": e.code, "message": e.message, **e.extra})
        except Exception as e:  # noqa: BLE001 — never crash the loop; the model gets a generic error
            return done(False, {"error": "internal_error", "message": type(e).__name__})


class Registry:
    def __init__(self, tools: list[Tool]) -> None:
        self.tools = {t.name: t for t in tools}

    def visible_to(self, permissions: frozenset[str]) -> list[Tool]:
        """Role-filtered tool list sent to the LLM (defence in depth; execute() re-checks)."""
        return [t for t in self.tools.values() if t.permission in permissions]

    def get(self, name: str) -> Tool | None:
        return self.tools.get(name)
