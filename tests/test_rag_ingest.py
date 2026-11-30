"""P3-01: chunking is deterministic and every chunk is embedded and full-text indexed."""

import psycopg

from app.db.settings import database_url
from app.rag.ingest import chunk_markdown, ingest, load_chunks, slugify

DOC = """# Chính sách A

Lời mở đầu không thuộc mục nào.

## Thời hạn đổi trả

Trong 7 ngày.

## Hoàn tiền

Đoạn một.

Đoạn hai.
"""


def test_chunk_by_section_with_title_prefix():
    chunks = chunk_markdown("a.md", DOC)
    assert [c.section for c in chunks] == ["thoi-han-doi-tra", "hoan-tien"]
    assert chunks[0].content.startswith("Chính sách A — Thời hạn đổi trả\n")
    assert chunks[1].citation == "[a.md#hoan-tien]" and "Đoạn hai." in chunks[1].content


def test_long_section_split_on_paragraphs(monkeypatch):
    import app.rag.ingest as ing

    monkeypatch.setattr(ing, "MAX_CHARS", 20)
    chunks = ing.chunk_markdown("a.md", "# T\n## S\n" + "\n\n".join(["x" * 15] * 3))
    assert [c.section for c in chunks] == ["s-1", "s-2", "s-3"]


def test_slugify_vietnamese():
    assert slugify("Thẩm quyền duyệt hoàn tiền") == "tham-quyen-duyet-hoan-tien"


def test_policy_corpus_sections_unique():
    chunks = load_chunks()
    keys = [(c.source, c.section) for c in chunks]
    assert len(chunks) >= 25 and len(keys) == len(set(keys))


def test_ingest_into_db(need_db):
    n = ingest()
    with psycopg.connect(database_url()) as c:
        total, embedded, indexed, dims = c.execute(
            "SELECT count(*), count(embedding), count(*) FILTER (WHERE tsv <> ''), max(vector_dims(embedding)) "
            "FROM doc_chunks").fetchone()
    assert total == n == len(load_chunks()) and embedded == n and indexed == n and dims == 384
    assert ingest() == n                                  # idempotent re-run
