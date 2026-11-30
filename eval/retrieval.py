"""Retrieval eval: recall@k and MRR per mode over eval/cases/rag_retrieval.yaml.

Usage: uv run python -m eval.retrieval [k]
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import psycopg
import yaml

from app.db.settings import database_url
from app.rag.search import search

CASES = Path(__file__).parent / "cases" / "rag_retrieval.yaml"


def load_cases() -> list[dict]:
    return yaml.safe_load(CASES.read_text("utf-8"))["cases"]


async def evaluate(k: int = 5, modes=("vector", "fts", "hybrid")) -> dict[str, dict]:
    cases = load_cases()
    out: dict[str, dict] = {}
    async with await psycopg.AsyncConnection.connect(database_url()) as conn:
        for mode in modes:
            hit_at_k, rr, misses = 0, 0.0, []
            for c in cases:
                ranked = [f"{h.source}#{h.section}" for h in await search(conn, c["q"], k=k, mode=mode)]
                pos = next((i for i, key in enumerate(ranked) if key in c["expect"]), None)
                if pos is None:
                    misses.append(c["id"])
                else:
                    hit_at_k += 1
                    rr += 1 / (pos + 1)
            out[mode] = {"recall": hit_at_k / len(cases), "mrr": rr / len(cases), "misses": misses}
    return out


def main() -> None:
    k = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    res = asyncio.run(evaluate(k))
    print(f"| mode | recall@{k} | MRR | misses |\n|---|---|---|---|")
    for mode, r in res.items():
        print(f"| {mode} | {r['recall']:.2f} | {r['mrr']:.2f} | {', '.join(r['misses']) or '—'} |")


if __name__ == "__main__":
    main()
