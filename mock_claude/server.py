"""Mock of the Anthropic Messages API (POST /v1/messages), non-streaming.

Deterministic and scripted (ARCHITECTURE §7.5):
- last user turn carries tool_result blocks -> answer with a text summary of those results;
- otherwise match rules.yaml (regex on user text) -> tool_use for a tool present in the request;
- no match -> plain text fallback.
Swap for the real API by pointing ANTHROPIC_BASE_URL at https://api.anthropic.com.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse

RULES_PATH = Path(os.getenv("MOCK_RULES", Path(__file__).with_name("rules.yaml")))
RULES: list[dict[str, Any]] = yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))["rules"]

app = FastAPI(title="mock-claude")


def _tokens(obj: Any) -> int:
    """Rough token estimate (4 chars/token) so `usage` looks realistic."""
    return max(1, len(json.dumps(obj, ensure_ascii=False)) // 4)


def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    return " ".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")


def _tool_results(content: Any) -> list[dict]:
    if isinstance(content, str):
        return []
    return [b for b in content if isinstance(b, dict) and b.get("type") == "tool_result"]


def _result_text(block: dict) -> str:
    c = block.get("content", "")
    return c if isinstance(c, str) else _text_of(c)


def _decide(body: dict) -> tuple[list[dict], str]:
    messages = body.get("messages") or []
    if not messages or messages[-1].get("role") != "user":
        raise HTTPException(400, "last message must have role 'user'")
    last = messages[-1]["content"]

    results = _tool_results(last)
    if results:
        parts = []
        for r in results:
            label = "LỖI" if r.get("is_error") else "Kết quả"
            parts.append(f"{label}: {_result_text(r)}")
        return [{"type": "text", "text": "[mock] " + "\n".join(parts)}], "end_turn"

    text = _text_of(last)
    available = {t["name"] for t in body.get("tools") or []}
    for rule in RULES:
        if rule["tool"] not in available:
            continue
        m = re.search(rule["pattern"], text, flags=re.IGNORECASE)
        if not m:
            continue
        first = next((g for g in m.groups() if g), m.group(0))
        args = {k: ((first if v == 0 else m.group(v)) if isinstance(v, int) else v)
                for k, v in (rule.get("args") or {}).items()}
        if "query_from_text" in (rule.get("flags") or []):
            args["query"] = text
        block = {"type": "tool_use", "id": f"toolu_mock_{uuid.uuid4().hex[:20]}", "name": rule["tool"],
                 "input": args}
        return [block], "tool_use"

    return [{"type": "text", "text": "[mock] Tôi chưa hiểu yêu cầu. Bạn có thể cung cấp mã đơn hàng hoặc SKU?"}], "end_turn"


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "rules": len(RULES)}


@app.post("/v1/messages")
def messages(body: dict, x_api_key: str | None = Header(default=None),
             authorization: str | None = Header(default=None)) -> JSONResponse:
    # SDK 1.x sends `x-api-key`; SDK 2.x sends `Authorization: Bearer <key>`. Accept either, require one.
    bearer = (authorization or "").removeprefix("Bearer ").strip()
    if not (x_api_key or bearer):
        return JSONResponse(status_code=401, content={
            "type": "error", "error": {"type": "authentication_error", "message": "API key is required"}})
    if body.get("stream"):
        return JSONResponse(status_code=400, content={
            "type": "error", "error": {"type": "invalid_request_error", "message": "mock: streaming not supported"}})
    for field in ("model", "max_tokens", "messages"):
        if field not in body:
            return JSONResponse(status_code=400, content={
                "type": "error", "error": {"type": "invalid_request_error", "message": f"{field}: Field required"}})

    content, stop_reason = _decide(body)
    return JSONResponse({
        "id": f"msg_mock_{uuid.uuid4().hex[:24]}",
        "type": "message",
        "role": "assistant",
        "model": body["model"],
        "content": content,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": _tokens(body["messages"]) + _tokens(body.get("tools", [])),
                  "output_tokens": _tokens(content)},
    })
