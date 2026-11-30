"""Local multilingual embeddings via fastembed/ONNX (D-05: no torch, ~0.22 GB model, 384-d)."""

from __future__ import annotations

from functools import lru_cache

import numpy as np

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DIM = 384


@lru_cache(maxsize=1)
def _model():
    from fastembed import TextEmbedding

    return TextEmbedding(MODEL)


def embed(texts: list[str]) -> list[list[float]]:
    """L2-normalised vectors so pgvector cosine distance == 1 - dot product."""
    vecs = np.array(list(_model().embed(texts)), dtype=np.float32)
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True)
    return vecs.tolist()


def to_pgvector(vec: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"
