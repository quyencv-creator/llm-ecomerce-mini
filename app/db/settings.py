import os
from pathlib import Path


def _load_dotenv() -> None:
    """Minimal .env loader so scripts/tests work without extra deps; real env vars win."""
    env = Path(__file__).parents[2] / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()


def database_url() -> str:
    return os.getenv("DATABASE_URL", "postgresql://ecom:ecom@localhost:5433/ecom")


def ro_database_url() -> str:
    return os.getenv("RO_DATABASE_URL", "postgresql://assistant_ro:assistant_ro@localhost:5433/ecom")
