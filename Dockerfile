# API image (also used for the UI with a different command). Dependencies via uv from the lockfile.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv
WORKDIR /srv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 FASTEMBED_CACHE_PATH=/cache/fastembed
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --group ui --no-install-project
COPY app ./app
COPY data ./data
COPY ui ./ui
EXPOSE 8000 8501
CMD ["sh", "-c", "python -m app.bootstrap && uvicorn app.api.main:app --host 0.0.0.0 --port 8000"]
