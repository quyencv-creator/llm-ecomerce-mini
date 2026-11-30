"""Container entrypoint helper: make a fresh database usable with zero manual steps.

migrate (always, idempotent) -> seed if there are no orders -> ingest policies if there are no chunks.
Usage: python -m app.bootstrap
"""

import time

import psycopg

from app.db.migrate import migrate
from app.db.settings import database_url


def wait_for_db(timeout_s: int = 60) -> None:
    deadline = time.time() + timeout_s
    while True:
        try:
            psycopg.connect(database_url(), connect_timeout=3).close()
            return
        except psycopg.OperationalError:
            if time.time() > deadline:
                raise
            time.sleep(1)


def main() -> None:
    wait_for_db()
    migrate()
    with psycopg.connect(database_url()) as c:
        orders = c.execute("SELECT count(*) FROM orders").fetchone()[0]
        chunks = c.execute("SELECT count(*) FROM doc_chunks").fetchone()[0]
    if orders == 0:
        from data.seed import seed

        print("seeded:", seed())
    if chunks == 0:
        from app.rag.ingest import ingest

        print("policy chunks ingested:", ingest())
    print(f"bootstrap done (orders existed: {orders}, chunks existed: {chunks})")


if __name__ == "__main__":
    main()
