# ACME Salary Management

Salary records and pay insights for ACME's HR Manager. One app: FastAPI serves the JSON API and the built React files, backed by PostgreSQL.

**Live app:** https://acme-salary-ru74.onrender.com. It runs on a free plan that sleeps when idle, so the first page can take about a minute. Sign in as `hr.manager@acme.example`; the password is shared separately. All employees are invented.

## What it does
- **Employees:** search, filter and sort 10,000 people; add, edit and deactivate them.
- **Salaries:** record changes with a date and a reason. Nothing is overwritten, so corrections and planned raises stay visible.
- **CSV import:** add up to 1,000 people from a file. Every problem is listed by line before anything is saved.
- **Insights:** total payroll, typical pay by country, department and title, how pay is spread, and who is paid far from others in the same job and country.

## Documents
| Document | What is in it |
|---|---|
| [Requirements](docs/REQUIREMENTS.md) | One page, written before the code: the user, their questions, and what is left out |
| [Architecture](docs/ARCHITECTURE.md) | Diagrams, data model, API and security |
| [Decisions](docs/DECISIONS.md) | Trade-offs and measured response times |
| [Plan](docs/PLAN.md) | The slices, and what each had to prove |
| [How AI was used](docs/AI_WORKFLOW.md) | A log of what the AI did and what was changed or rejected. Its instructions are in [CLAUDE.md](CLAUDE.md) and [.claude/agents](.claude/agents) |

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

Open http://localhost:8000 and sign in as `hr.manager@acme.example` with the `DEMO_PASSWORD` from your `.env`. Use Chrome: the session cookie is Secure, and Safari may not accept it over plain `http://localhost`.

To work on the frontend with live reload, keep that running, run `npm run dev` in `frontend/`, and open http://localhost:5173.

## Test
From the repository root:

```sh
(cd backend && uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy app)
(cd frontend && npm test -- --run && npm run lint && npm run typecheck && npm run build)
```

Last measured on 24 December 2026, the tests cover 99% of the backend and 98% of the frontend, by lines and branches together for the backend and by statements for the frontend.

Backend tests use `salary_test` and refuse any database whose name does not end in `_test`.

With the app running on port 8000, `(cd frontend && npm run e2e)` checks the main flows in Google Chrome. Two tests add a person each time, so they only run against localhost.

## Docker and deployment
`docker compose up --build` runs the production image with its own database; its `DEMO_PASSWORD` is in `docker-compose.yml`. On Render the password is generated: find it under the service's environment variables. `render.yaml` describes the Render deployment. Each time the container starts, it applies migrations and runs the seed before the app.

## Known limits
- One role and one account. Real use needs single sign-on and separate accounts.
- The login limit and the request queues are kept in memory, so they are correct only while one instance runs.
- An import accepts dates only as YYYY-MM-DD. It has not been tried with a file saved by Excel itself.
- Exchange rates are fixed, not live.
- Deactivation cannot be undone in the app.
- "Back to insights" returns to the top of the page, not to the row you left.
- Checked in Google Chrome. Firefox, Safari, a real phone and a screen reader have not been tried.
