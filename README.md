# ACME Salary Management

Salary records and pay insights for ACME's HR Manager. One app: FastAPI serves the JSON API and the built React files, backed by PostgreSQL.

[Requirements](docs/REQUIREMENTS.md) · [Architecture](docs/ARCHITECTURE.md) · [Decisions](docs/DECISIONS.md) · [Plan](docs/PLAN.md)

## You need
[uv](https://docs.astral.sh/uv/), Node 24, and PostgreSQL 17 running on `localhost:5432` where your OS user can log in without a password. Otherwise put your own URL in `.env` and set `TEST_DATABASE_URL`.

## Set up
From the repository root:

```sh
createdb salary_dev
createdb salary_test
cp .env.example .env
(cd backend && uv sync && uv run alembic upgrade head && uv run python -m app.seed)
(cd frontend && npm ci && npm run build)
```

The seed adds 10,000 invented employees, the same ones every time. It skips them if employees already exist. It also creates the account you sign in with, using `DEMO_PASSWORD` from `.env`; if the account exists, its password stays as it is.

## Run
```sh
(cd backend && uv run uvicorn app.main:create_app --factory --port 8000)
```

Open http://localhost:8000 and sign in as `hr.manager@acme.example` with the `DEMO_PASSWORD` from your `.env`. Use Chrome or Firefox: the session cookie is Secure, and Safari may not accept it over plain `http://localhost`.

To work on the frontend with live reload, keep that running, run `npm run dev` in `frontend/`, and open http://localhost:5173.

## Test
From the repository root:

```sh
(cd backend && uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy app)
(cd frontend && npm test -- --run && npm run lint && npm run typecheck && npm run build)
```

Backend tests use `salary_test` and refuse any database whose name does not end in `_test`.

With the app running on port 8000, `(cd frontend && npm run e2e)` checks the main flows in Google Chrome. One test adds a person each time, so it only runs against localhost.

## Docker and deployment
`docker compose up --build` runs the production image with its own database; its `DEMO_PASSWORD` is in `docker-compose.yml`. On Render the password is generated: find it under the service's environment variables. `render.yaml` describes the Render deployment. Each time the container starts, it applies migrations and runs the seed before the app.
