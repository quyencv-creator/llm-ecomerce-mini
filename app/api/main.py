"""HTTP API (ARCHITECTURE §4). Run: uv run uvicorn app.api.main:app --reload

Identity: `Authorization: Bearer <JWT>` from POST /auth/login. Role comes only from the signed token (§11).
"""

import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Annotated, Any

from anthropic import APIError
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.actions import service as actions
from app.agent.citations import enforce
from app.agent.llm_client import LLM, LLMError, make_llm
from app.agent.loop import ToolStep, run_agent
from app.auth.jwt import AuthError, authenticate, issue_token, verify_token
from app.auth.roles import ROLE_PERMISSIONS
from app.db.pool import make_pool
from app.db.settings import ro_database_url
from app.ext.client import ExtClient
from app.obs import setup_logging, trace_id_var
from app.tools.base import Registry, ToolContext
from app.tools.registry import default_registry

log = logging.getLogger("api")


class LoginIn(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str
    permissions: list[str]


class DecisionIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)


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
        setup_logging()
        app.state.pool = make_pool()
        app.state.ro_pool = make_pool(ro_database_url())
        await app.state.pool.open()
        await app.state.ro_pool.open()
        app.state.ext = ExtClient()
        app.state.llm = llm or make_llm()
        app.state.registry = registry or default_registry()
        yield
        await app.state.ext.aclose()
        await app.state.ro_pool.close()
        await app.state.pool.close()

    app = FastAPI(title="AI E-commerce Operations Assistant", lifespan=lifespan)

    @app.middleware("http")
    async def trace(request: Request, call_next):
        """One trace id per request: from X-Trace-Id if the caller sent one, else new. Logged + echoed back."""
        tid = request.headers.get("x-trace-id") or uuid.uuid4().hex[:16]
        token = trace_id_var.set(tid)
        t0 = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            trace_id_var.reset(token)
        response.headers["X-Trace-Id"] = tid
        log.info("request", extra={"trace_id": tid, "method": request.method, "path": request.url.path,
                                   "status": response.status_code,
                                   "latency_ms": int((time.perf_counter() - t0) * 1000)})
        return response

    bearer = HTTPBearer(auto_error=False)

    def current_user(request: Request,
                     cred: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> ToolContext:
        if cred is None:
            raise HTTPException(401, "missing bearer token", headers={"WWW-Authenticate": "Bearer"})
        try:
            username, role = verify_token(cred.credentials)
        except AuthError as e:
            raise HTTPException(401, f"invalid token: {e}", headers={"WWW-Authenticate": "Bearer"}) from None
        return ToolContext(username, role, ROLE_PERMISSIONS[role], trace_id_var.get() or uuid.uuid4().hex[:16],
                           {"db": request.app.state.pool, "ro_db": request.app.state.ro_pool,
                            "ext": request.app.state.ext})

    async def audit(step: ToolStep, ctx: ToolContext) -> None:
        async with ctx.deps["db"].connection() as conn:
            await conn.execute(
                "INSERT INTO audit_log (trace_id, username, role, tool, args, allowed, latency_ms) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (ctx.trace_id, ctx.username, ctx.role, step.name, json.dumps(step.input, ensure_ascii=False),
                 step.allowed, step.latency_ms))

    @app.post("/auth/login", response_model=TokenOut)
    async def login(body: LoginIn) -> TokenOut:
        try:
            user = authenticate(body.username, body.password)
        except AuthError:
            raise HTTPException(401, "invalid credentials") from None
        return TokenOut(access_token=issue_token(user), username=user.username, role=user.role,
                        permissions=sorted(ROLE_PERMISSIONS[user.role]))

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
        except (APIError, LLMError) as e:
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

    @app.get("/traces/{trace_id}")
    async def get_trace(trace_id: str, ctx: Annotated[ToolContext, Depends(current_user)]) -> dict:
        """Audit trail of one request: every tool call / decision, who, args, allowed, latency."""
        async with ctx.deps["db"].connection() as conn:
            rows = await (await conn.execute(
                "SELECT ts, username, role, tool, args, allowed, latency_ms FROM audit_log WHERE trace_id = %s "
                "ORDER BY id", (trace_id,))).fetchall()
        if ctx.role != "admin" and any(r["username"] != ctx.username for r in rows):
            raise HTTPException(403, "only admin can read other users' traces")
        return {"trace_id": trace_id, "events": rows}

    def _http(e: actions.ActionError) -> HTTPException:
        return HTTPException(e.status_code, {"error": e.code, "message": e.message})

    @app.get("/actions")
    async def list_actions(ctx: Annotated[ToolContext, Depends(current_user)], status: str | None = None) -> list:
        try:
            return await actions.list_actions(ctx, status)
        except actions.ActionError as e:
            raise _http(e) from None

    @app.post("/actions/{action_id}/approve")
    async def approve(action_id: int, ctx: Annotated[ToolContext, Depends(current_user)],
                      body: DecisionIn | None = None) -> dict:
        try:
            return await actions.approve(action_id, ctx, body.note if body else None)
        except actions.ActionError as e:
            raise _http(e) from None

    @app.post("/actions/{action_id}/reject")
    async def reject(action_id: int, ctx: Annotated[ToolContext, Depends(current_user)],
                     body: DecisionIn | None = None) -> dict:
        try:
            return await actions.reject(action_id, ctx, body.note if body else None)
        except actions.ActionError as e:
            raise _http(e) from None

    return app


app = create_app()
