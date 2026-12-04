"""Google Gemini backend (P5-04). Same LLM Protocol as LLMClient, so the agent loop does not change.

Calls Gemini's OpenAI-compatible chat endpoint and converts in both directions:
Anthropic messages -> OpenAI messages, OpenAI reply -> Anthropic Message.
`extra_content` on a tool call holds Gemini's thought signature; it must be sent back unchanged on the next turn.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import uuid
from typing import Any

import httpx
from anthropic.types import Message

from app.agent.llm_client import CallStats, LLMError

log = logging.getLogger("llm")

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
DEFAULT_MODEL = "gemini-3.8-flash"
RETRY_STATUS = {429, 500, 502, 503, 504}
STOP = {"tool_calls": "tool_use", "length": "max_tokens", "content_filter": "refusal"}


def _as_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if b.get("type") == "text")


def to_openai_messages(system: str, messages: list[dict]) -> list[dict]:
    out: list[dict] = [{"role": "system", "content": system}]
    for m in messages:
        content = m["content"]
        if isinstance(content, str):
            out.append({"role": m["role"], "content": content})
            continue
        text = _as_text(content)
        if m["role"] == "assistant":
            msg: dict = {"role": "assistant", "content": text or None}
            calls = []
            for b in content:
                if b["type"] != "tool_use":
                    continue
                call = {"id": b["id"], "type": "function",
                        "function": {"name": b["name"], "arguments": json.dumps(b["input"], ensure_ascii=False)}}
                if b.get("extra_content"):
                    call["extra_content"] = b["extra_content"]
                calls.append(call)
            if calls:
                msg["tool_calls"] = calls
            out.append(msg)
            continue
        for b in content:
            if b["type"] == "tool_result":
                body = _as_text(b.get("content"))
                if b.get("is_error"):
                    body = f"ERROR: {body}"
                out.append({"role": "tool", "tool_call_id": b["tool_use_id"], "content": body})
        if text:
            out.append({"role": "user", "content": text})
    return out


def to_openai_tools(tools: list[dict]) -> list[dict]:
    return [{"type": "function", "function": {"name": t["name"], "description": t.get("description", ""),
                                              "parameters": t["input_schema"]}} for t in tools]


def to_anthropic_message(data: dict, model: str) -> Message:
    try:
        choice = data["choices"][0]
        reply = choice.get("message") or {}
        blocks: list[dict] = []
        if reply.get("content"):
            blocks.append({"type": "text", "text": reply["content"]})
        calls = reply.get("tool_calls") or []
        for c in calls:
            args = json.loads(c["function"].get("arguments") or "{}")
            if not isinstance(args, dict):
                raise TypeError("tool arguments are not an object")
            block = {"type": "tool_use", "id": c.get("id") or f"call_{uuid.uuid4().hex}",
                     "name": c["function"]["name"], "input": args}
            if c.get("extra_content"):
                block["extra_content"] = c["extra_content"]
            blocks.append(block)
    except (KeyError, IndexError, TypeError, ValueError) as e:
        raise LLMError(f"malformed Gemini reply: {type(e).__name__}") from e
    usage = data.get("usage") or {}
    stop = "tool_use" if calls else STOP.get(choice.get("finish_reason"), "end_turn")
    return Message.model_validate({
        "id": data.get("id") or f"msg_{uuid.uuid4().hex}", "type": "message", "role": "assistant", "model": model,
        "content": blocks, "stop_reason": stop, "stop_sequence": None,
        "usage": {"input_tokens": usage.get("prompt_tokens") or 0,
                  "output_tokens": usage.get("completion_tokens") or 0}})


class GeminiClient:
    backend = "gemini"

    def __init__(self, api_key: str | None = None, model: str | None = None, base_url: str | None = None,
                 http_client: httpx.AsyncClient | None = None, max_retries: int = 2,
                 retry_delay: float = 2.0) -> None:
        self._key = api_key or os.getenv("GEMINI_API_KEY", "")
        if not self._key:
            raise LLMError("LLM_PROVIDER=gemini needs GEMINI_API_KEY in .env")
        self.model = model or os.getenv("GEMINI_MODEL") or DEFAULT_MODEL
        self.base_url = (base_url or BASE_URL).rstrip("/")
        self._http = http_client
        self._retries = max_retries
        self._delay = retry_delay
        self.last: CallStats | None = None

    async def create(self, *, system: str, messages: list[dict], tools: list[dict],
                     max_tokens: int = 1024) -> Message:
        body: dict[str, Any] = {"model": self.model, "messages": to_openai_messages(system, messages),
                                "max_tokens": max_tokens}
        if tools:
            body["tools"] = to_openai_tools(tools)
        t0 = time.perf_counter()
        if self._http is not None:
            data = await self._post(self._http, body)
        else:  # one client per call: the eval judge uses a fresh event loop each time
            async with httpx.AsyncClient(timeout=60) as http:
                data = await self._post(http, body)
        msg = to_anthropic_message(data, self.model)
        self.last = CallStats(int((time.perf_counter() - t0) * 1000), msg.usage.input_tokens,
                              msg.usage.output_tokens)
        log.info("llm_call", extra={"backend": self.backend, "model": self.model, "stop": msg.stop_reason,
                                    **self.last.__dict__})
        return msg

    async def _post(self, http: httpx.AsyncClient, body: dict) -> dict:
        for attempt in range(self._retries + 1):
            try:
                r = await http.post(f"{self.base_url}/chat/completions", json=body,
                                    headers={"Authorization": f"Bearer {self._key}"})
            except httpx.TransportError as e:
                error, cause = f"Gemini unreachable: {type(e).__name__}", e
            else:
                if r.status_code == 200:
                    try:
                        return r.json()
                    except ValueError as e:
                        raise LLMError("Gemini reply is not JSON") from e
                error, cause = f"Gemini HTTP {r.status_code}", None
                if r.status_code not in RETRY_STATUS:
                    raise LLMError(error)
            if attempt == self._retries:
                raise LLMError(error) from cause
            await asyncio.sleep(self._delay * 2 ** attempt)
        raise AssertionError("unreachable")
