"""P2-01: env-driven backend selection, stats recorded, works against the mock."""

from app.agent.llm_client import LLMClient

TOOLS = [{"name": "get_order", "description": "x", "input_schema": {"type": "object", "properties": {}}}]


async def test_create_records_stats(mock_llm):
    msg = await mock_llm.create(system="sys", messages=[{"role": "user", "content": "đơn ORD-1001"}], tools=TOOLS)
    assert msg.content[0].name == "get_order"
    assert mock_llm.last.input_tokens > 0 and mock_llm.last.latency_ms >= 0
    assert mock_llm.backend == "mock"


def test_backend_switch_by_env(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://api.anthropic.com")
    monkeypatch.setenv("LLM_MODEL", "claude-opus-5-5")
    c = LLMClient()
    assert c.backend == "anthropic" and c.model == "claude-opus-5-5"


def test_ignores_ambient_anthropic_env(monkeypatch):
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
    assert LLMClient().backend == "mock"
