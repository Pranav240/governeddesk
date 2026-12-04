# GovernedDesk API for Cloud Run (week 8). Built by Cloud Build, not on the laptop.
# Pins: uv 0.11.24 and Python 3.11 match the local setup (api/.python-version, uv.lock).
FROM ghcr.io/astral-sh/uv:0.11.24 AS uv

FROM python:3.11-slim-bookworm
COPY --from=uv /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    FASTEMBED_CACHE_PATH=/models \
    NEMO_GUARDRAILS_NO_USAGE_STATS=1
WORKDIR /srv

# Runtime dependencies only (no dev/eval groups), from the lock file.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project

# Bake the embedding model in, so a cold start does not download 130 MB.
RUN uv run --no-sync python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5')"

COPY app ./app
COPY gd_agents ./gd_agents

# Cloud Run sets PORT (8080). No secrets here: Cloud Run injects them from Secret Manager.
RUN useradd --uid 10001 --no-create-home api && chmod -R a+rX /models
USER api
CMD ["sh", "-c", "exec /srv/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
