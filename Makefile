.PHONY: up down migrate seed ingest test lint
up:      ; docker compose up -d --build --wait
down:    ; docker compose down
migrate: ; uv run python -m app.db.migrate
ingest:  ; uv run python -m app.rag.ingest
seed:    ; uv run python -m data.seed
test:    ; uv run pytest -q
lint:    ; uv run ruff check .
