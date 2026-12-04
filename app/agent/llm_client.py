"""Thin wrapper over the Anthropic SDK (ARCHITECTURE §4, D-02).

Backend is chosen only by env: LLM_BASE_URL (mock-claude or https://api.anthropic.com), LLM_API_KEY, LLM_MODEL.
Project-specific names on purpose: a shell may already export ANTHROPIC_BASE_URL (e.g. Claude Code does), which
must never silently redirect this app to the real API. The wrapper adds per-call latency/token logging and a Protocol so tests can inject a fake.
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from typing import Any, Protocol

from anthropic import AsyncAnthropic
from anthropic.types import Message

import app.db.settings  # noqa: F401  (loads .env)

log = logging.getLogger("llm")


class LLMError(Exception):
    """The LLM backend failed or is misconfigured (non-Anthropic providers)."""


class LLM(Protocol):
    model: str

    async def create(self, *, system: str, messages: list[dict], tools: list[dict],
                     max_tokens: int = 1024) -> Message: ...


@dataclass
class CallStats:
    latency_ms: int
    input_tokens: int
    output_tokens: int


class LLMClient:
    def __init__(self, base_url: str | None = None, api_key: str | None = None, model: str | None = None,
                 http_client: Any = None, max_retries: int = 2) -> None:
        self.base_url = base_url or os.getenv("LLM_BASE_URL", "http://localhost:8080")
        self.model = model or os.getenv("LLM_MODEL", "claude-sonnet-5-5")
        kwargs: dict[str, Any] = {"base_url": self.base_url, "max_retries": max_retries,
                                  "api_key": api_key or os.getenv("LLM_API_KEY", "mock-key")}
        if http_client is not None:
            kwargs["http_client"] = http_client
        self._client = AsyncAnthropic(**kwargs)
        self.last: CallStats | None = None

    @property
    def backend(self) -> str:
        return "anthropic" if "anthropic.com" in self.base_url else "mock"

    async def create(self, *, system: str, messages: list[dict], tools: list[dict],
                     max_tokens: int = 1024) -> Message:
        t0 = time.perf_counter()
        msg = await self._client.messages.create(model=self.model, system=system, messages=messages,
                                                 tools=tools, max_tokens=max_tokens)
        self.last = CallStats(int((time.perf_counter() - t0) * 1000), msg.usage.input_tokens,
                              msg.usage.output_tokens)
        log.info("llm_call", extra={"backend": self.backend, "model": self.model, "stop": msg.stop_reason,
                                    **self.last.__dict__})
        return msg


def make_llm(model: str | None = None) -> LLM:
    """Pick the provider from LLM_PROVIDER: anthropic (default, also the mock) or gemini."""
    provider = (os.getenv("LLM_PROVIDER") or "anthropic").lower()
    if provider == "anthropic":
        return LLMClient(model=model)
    if provider == "gemini":
        from app.agent.gemini_client import GeminiClient
        return GeminiClient(model=model)
    raise LLMError(f"unknown LLM_PROVIDER '{provider}' (use anthropic or gemini)")
