from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.db.settings import database_url


def make_pool(url: str | None = None, **kw) -> AsyncConnectionPool:
    """Async pool returning dict rows. Caller must `await pool.open()` (or use `async with`)."""
    return AsyncConnectionPool(url or database_url(), kwargs={"row_factory": dict_row}, open=False,
                               min_size=1, max_size=kw.pop("max_size", 5), **kw)
