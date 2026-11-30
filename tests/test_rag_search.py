"""P3-02: hybrid retrieval quality gate + policy tool shape. Requires `make ingest`."""

import pytest

from app.rag.search import fts_query
from app.tools.registry import default_registry
from eval.retrieval import evaluate


def test_fts_query_drops_stopwords():
    assert fts_query("Đơn COD thì hoàn tiền kiểu gì?") == "đơn | cod | hoàn | tiền | kiểu"
    assert fts_query("?? và") == "''"


@pytest.fixture(scope="module")
def results(db_available):
    if not db_available:
        pytest.skip("postgres not running")
    import asyncio

    return asyncio.run(evaluate(k=5))


def test_hybrid_beats_each_single_mode(results):
    # Baseline measured 2026-11-30 (24 cases): vector 0.92, fts 0.83, hybrid 0.96 recall@5.
    assert results["hybrid"]["recall"] >= 0.9
    assert results["hybrid"]["recall"] >= max(results["vector"]["recall"], results["fts"]["recall"])
    assert results["hybrid"]["mrr"] >= max(results["vector"]["mrr"], results["fts"]["mrr"])


async def test_search_policy_tool_returns_citations(tool_ctx):
    tool = default_registry().get("search_policy")
    out = await tool.execute({"query": "Hoàn tiền về thẻ Visa mất mấy ngày?"}, tool_ctx("policy:read"))
    assert out.ok and out.data["results"][0]["citation"] == "[doi-tra-hoan-tien.md#hoan-tien]"
    assert all(r["citation"].startswith("[") for r in out.data["results"])
