FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY sentinela sentinela
COPY modelos modelos
ENV PATH="/app/.venv/bin:$PATH"
USER nobody
CMD ["sh", "-c", "uvicorn sentinela.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
