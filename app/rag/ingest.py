"""Chunk policy markdown by `##` section and load into doc_chunks (ARCHITECTURE §7.3).

Usage: uv run python -m app.rag.ingest   (replaces all chunks; idempotent)

Each chunk = "<doc title> — <section>\\n<body>", so a chunk is self-describing for both retrieval and citation.
Sections longer than MAX_CHARS are split on blank lines (paragraph boundaries), never mid-sentence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import psycopg

from app.db.migrate import migrate
from app.db.settings import database_url
from app.rag.embed import embed, to_pgvector

POLICY_DIR = Path(__file__).parents[2] / "data" / "policies"
MAX_CHARS = 1200


@dataclass
class Chunk:
    source: str      # file name, e.g. doi-tra-hoan-tien.md
    section: str     # slug used in citations, e.g. thoi-han-doi-tra
    heading: str
    content: str

    @property
    def citation(self) -> str:
        return f"[{self.source}#{self.section}]"


_VI = str.maketrans("àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ",
                    "aaaaaaaaaaaaaaaaaeeeeeeeeeeeiiiiiooooooooooooooooouuuuuuuuuuuyyyyyd")


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower().translate(_VI)).strip("-")


def chunk_markdown(source: str, text: str) -> list[Chunk]:
    title = next((ln[2:].strip() for ln in text.splitlines() if ln.startswith("# ")), source)
    chunks: list[Chunk] = []
    for part in re.split(r"(?m)^## ", text)[1:]:
        heading, _, body = part.partition("\n")
        heading, body = heading.strip(), body.strip()
        pieces, buf = [], ""
        for para in re.split(r"\n\s*\n", body):
            if buf and len(buf) + len(para) > MAX_CHARS:
                pieces.append(buf)
                buf = ""
            buf = f"{buf}\n\n{para}" if buf else para
        pieces.append(buf)
        slug = slugify(heading)
        for i, piece in enumerate(pieces):
            section = slug if len(pieces) == 1 else f"{slug}-{i + 1}"
            chunks.append(Chunk(source, section, heading, f"{title} — {heading}\n{piece}"))
    return chunks


def load_chunks(directory: Path = POLICY_DIR) -> list[Chunk]:
    return [c for f in sorted(directory.glob("*.md")) for c in chunk_markdown(f.name, f.read_text("utf-8"))]


def ingest(url: str | None = None, directory: Path = POLICY_DIR) -> int:
    migrate(url)
    chunks = load_chunks(directory)
    vectors = embed([c.content for c in chunks])
    with psycopg.connect(url or database_url()) as conn, conn.cursor() as cur:
        cur.execute("TRUNCATE doc_chunks RESTART IDENTITY")
        cur.executemany(
            "INSERT INTO doc_chunks (source, section, content, embedding) VALUES (%s, %s, %s, %s::vector)",
            [(c.source, c.section, c.content, to_pgvector(v)) for c, v in zip(chunks, vectors)])
    return len(chunks)


if __name__ == "__main__":
    print("chunks ingested:", ingest())
