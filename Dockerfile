# 1. Build the React files.
FROM node:24-slim AS frontend
WORKDIR /srv/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# 2. The image that runs: Python, the API and the built files. No Node.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /srv/backend
COPY backend/.python-version backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev
COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY backend/app ./app
COPY --from=frontend /srv/frontend/dist /srv/frontend/dist

RUN useradd --system app
USER app
ENV PATH="/srv/backend/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PORT=8000

# Migrate, seed, then start. The seed does nothing once employees exist. If a step fails,
# the app does not start and the host keeps the previous version running. This is safe
# because only one instance runs.
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port $PORT --workers 1"]
