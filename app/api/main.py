"""HTTP API (ARCHITECTURE §4). Run: uv run uvicorn app.api.main:app --reload

Identity: until P4-01 (JWT) the caller is taken from dev headers X-User / X-Role. Never from chat text.
"""

import json
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Annotated, Any

from anthropic import APIError
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field

from app.agent.citations import enforce
from app.agent.llm_client import LLM, LLMClient
from app.agent.loop import ToolStep, run_agent
from app.auth.roles import ROLE_PERMISSIONS
from app.db.pool import make_pool
from app.db.settings import ro_database_url
from app.ext.client import ExtClient
from app.tools.base import Registry, ToolContext
from app.tools.registry import default_registry

log = logging.getLogger("api")


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[dict[str, Any]] = Field(default_factory=list, max_length=40)


class StepOut(BaseModel):
    name: str
    input: dict
    ok: bool
    allowed: bool
    output: Any
    latency_ms: int


class CitationsOut(BaseModel):
    applies: bool
    valid: list[str]
    invalid: list[str]
    says_not_found: bool
    warning_added: bool


class ChatOut(BaseModel):
    trace_id: str
    answer: str
    steps: list[StepOut]
    iterations: int
    input_tokens: int
    output_tokens: int
    stopped_by_limit: bool
    backend: str
    citations: CitationsOut


def create_app(llm: LLM | None = None, registry: Registry | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.pool = make_pool()
        app.state.ro_pool = make_pool(ro_database_url())
        await app.state.pool.open()
        await app.state.ro_pool.open()
        app.state.ext = ExtClient()
        app.state.llm = llm or LLMClient()
        app.state.registry = registry or default_registry()
        yield
        await app.state.ext.aclose()
        await app.state.ro_pool.close()
        await app.state.pool.close()

    app = FastAPI(title="AI E-commerce Operations Assistant", lifespan=lifespan)

    def current_user(request: Request, x_user: str = Header(default="demo"),
                     x_role: str = Header(default="cs_agent")) -> ToolContext:
        if x_role not in ROLE_PERMISSIONS:
            raise HTTPException(403, f"unknown role '{x_role}'")
        return ToolContext(x_user, x_role, ROLE_PERMISSIONS[x_role], uuid.uuid4().hex[:16],
                           {"db": request.app.state.pool, "ro_db": request.app.state.ro_pool,
                            "ext": request.app.state.ext})

    async def audit(step: ToolStep, ctx: ToolContext) -> None:
        async with ctx.deps["db"].connection() as conn:
            await conn.execute(
                "INSERT INTO audit_log (trace_id, username, role, tool, args, allowed, latency_ms) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (ctx.trace_id, ctx.username, ctx.role, step.name, json.dumps(step.input, ensure_ascii=False),
                 step.allowed, step.latency_ms))

    @app.get("/health")
    async def health(request: Request) -> dict:
        async with request.app.state.pool.connection() as conn:
            await conn.execute("SELECT 1")
        return {"status": "ok", "backend": getattr(request.app.state.llm, "backend", "custom")}

    @app.post("/chat", response_model=ChatOut)
    async def chat(body: ChatIn, request: Request, ctx: Annotated[ToolContext, Depends(current_user)]) -> ChatOut:
        st = request.app.state
        try:
            r = await run_agent(body.message, ctx, st.llm, st.registry, history=body.history, on_step=audit)
        except APIError as e:
            log.error("llm_error", extra={"trace_id": ctx.trace_id, "error": type(e).__name__})
            raise HTTPException(502, {"error": "llm_unavailable", "trace_id": ctx.trace_id}) from e
        log.info("chat", extra={"trace_id": ctx.trace_id, "user": ctx.username, "role": ctx.role,
                                "tools": [s.name for s in r.steps], "iterations": r.iterations})
        answer, check = enforce(r.answer, r.steps)
        return ChatOut(trace_id=ctx.trace_id, answer=answer, citations=CitationsOut(**check.__dict__),
                       steps=[StepOut(name=s.name, input=s.input, ok=s.ok, allowed=s.allowed, output=s.output,
                                      latency_ms=s.latency_ms) for s in r.steps],
                       iterations=r.iterations, input_tokens=r.input_tokens, output_tokens=r.output_tokens,
                       stopped_by_limit=r.stopped_by_limit, backend=getattr(st.llm, "backend", "custom"))

    return app


app = create_app()
