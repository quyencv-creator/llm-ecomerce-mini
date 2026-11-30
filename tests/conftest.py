import importlib.util
from pathlib import Path

import httpx2
import psycopg
import pytest

from app.agent.llm_client import LLMClient
from app.db.settings import database_url

ROOT = Path(__file__).parents[1]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mock_claude = load_module("mock_claude_server", ROOT / "mock_claude/server.py")


@pytest.fixture
def mock_llm() -> LLMClient:
    """LLMClient wired in-process to the mock-claude ASGI app (no network, no container)."""
    http = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=mock_claude.app), base_url="http://mock")
    return LLMClient(base_url="http://mock", api_key="mock-key", http_client=http, max_retries=0)


@pytest.fixture(scope="session")
def db_available() -> bool:
    try:
        psycopg.connect(database_url(), connect_timeout=3).close()
        return True
    except psycopg.OperationalError:
        return False


@pytest.fixture
def need_db(db_available):
    if not db_available:
        pytest.skip("postgres not running (make up && make seed)")


@pytest.fixture
async def db_pool(need_db):
    from app.db.pool import make_pool
    from app.db.settings import ro_database_url

    pool, ro = make_pool(max_size=3), make_pool(ro_database_url(), max_size=2)
    await pool.open()
    await ro.open()
    pool.ro = ro
    yield pool
    await ro.close()
    await pool.close()


@pytest.fixture
def tool_ctx(db_pool):
    from app.tools.base import ToolContext

    def make(*perms: str, role: str = "ops"):
        return ToolContext("tester", role, frozenset(perms or ("order:read", "inventory:read")), "t-test",
                           {"db": db_pool, "ro_db": db_pool.ro})
    return make
