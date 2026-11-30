"""Apply app/db/schema.sql (idempotent). Usage: uv run python -m app.db.migrate"""

import os
from pathlib import Path

import psycopg

from app.db.settings import database_url


def migrate(url: str | None = None) -> None:
    sql = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with psycopg.connect(url or database_url(), autocommit=True) as conn:
        conn.execute(sql)


if __name__ == "__main__":
    migrate()
    print("schema applied to", os.getenv("DATABASE_URL", "default url"))
