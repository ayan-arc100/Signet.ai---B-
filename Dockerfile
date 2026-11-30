# server/Dockerfile
FROM python:3.12-slim AS base
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv && uv sync --no-dev

FROM base AS api
COPY app/ app/
EXPOSE 8001
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]

FROM base AS worker
COPY app/ app/
CMD ["uv", "run", "celery", "-A", "app.workers.celery_app", "worker", "-l", "info", "-c", "4"]
