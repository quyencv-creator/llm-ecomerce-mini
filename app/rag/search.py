"""Hybrid retrieval: pgvector cosine + Postgres full-text, fused with Reciprocal Rank Fusion (ARCHITECTURE §7.3).

Why hybrid: embeddings catch paraphrases ("trả lại sản phẩm" ~ "đổi trả"); full-text catches exact tokens the
small embedding model blurs (numbers, "COD", "P1", product groups). RRF needs no score calibration between the two.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from psycopg import AsyncConnection

from app.rag.embed import embed, to_pgvector

Mode = Literal["hybrid", "vector", "fts"]
CANDIDATES = 20
RRF_K = 60
_STOP = {"là", "và", "của", "có", "không", "cho", "được", "thì", "bao", "nhiêu", "nào", "gì", "khi", "với", "các",
         "những", "một", "này", "đó", "ở", "trong", "thế", "như", "hay", "hoặc", "để", "the", "a", "of", "?"}


@dataclass
class Hit:
    source: str
    section: str
    content: str
    score: float
    vector_rank: int | None = None
    fts_rank: int | None = None

    @property
    def citation(self) -> str:
        return f"[{self.source}#{self.section}]"


def fts_query(text: str) -> str:
    """OR of informative tokens: recall-oriented; RRF and the vector side handle precision."""
    tokens = [t for t in re.findall(r"\w+", text.lower()) if t not in _STOP and len(t) > 1]
    return " | ".join(dict.fromkeys(tokens)) or "''"


async def _vector(conn: AsyncConnection, query: str) -> list[tuple]:
    vec = to_pgvector(embed([query])[0])
    cur = await conn.execute(
        "SELECT id, source, section, content FROM doc_chunks ORDER BY embedding <=> %s::vector LIMIT %s",
        (vec, CANDIDATES))
    return await cur.fetchall()


async def _fts(conn: AsyncConnection, query: str) -> list[tuple]:
    cur = await conn.execute(
        "SELECT id, source, section, content FROM doc_chunks, to_tsquery('simple', %s) q "
        "WHERE tsv @@ q ORDER BY ts_rank_cd(tsv, q) DESC, id LIMIT %s", (fts_query(query), CANDIDATES))
    return await cur.fetchall()


def _row(r) -> tuple:
    return tuple(r.values()) if isinstance(r, dict) else tuple(r)


async def search(conn: AsyncConnection, query: str, k: int = 5, mode: Mode = "hybrid") -> list[Hit]:
    vec = [_row(r) for r in await _vector(conn, query)] if mode in ("hybrid", "vector") else []
    fts = [_row(r) for r in await _fts(conn, query)] if mode in ("hybrid", "fts") else []
    hits: dict[int, Hit] = {}
    for ranking, attr in ((vec, "vector_rank"), (fts, "fts_rank")):
        for rank, (cid, source, section, content) in enumerate(ranking, start=1):
            hit = hits.setdefault(cid, Hit(source, section, content, 0.0))
            setattr(hit, attr, rank)
            hit.score += 1.0 / (RRF_K + rank)
    return sorted(hits.values(), key=lambda h: h.score, reverse=True)[:k]
