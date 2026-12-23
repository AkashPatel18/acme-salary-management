# Working agreement

Salary management for ACME's HR Manager: 10,000 employees, several countries.
Read `docs/REQUIREMENTS.md` and your slice in `docs/PLAN.md` before changing anything.

## Stack
- `backend/`: Python 3.12, uv, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, pytest, ruff, mypy
- `frontend/`: React, TypeScript, Vite, MUI, TanStack Query, Vitest, Testing Library, Playwright

## Commands (created in S1; correct this list if they change)
- Backend: `uv run pytest -q`, `uv run ruff check .`, `uv run mypy app`
- Frontend: `npm test -- --run`, `npm run lint`, `npm run typecheck`, `npm run build`
- End to end: `npm run e2e`

## Architecture rules
- Routes parse, authorise and respond. Business rules live in services. SQL lives in repositories.
- Search, filtering, sorting, pagination and aggregation run in the database.
- Every endpoint except health and login requires a session. The API enforces this; hiding pages is not enough. There is one role, HR Manager.
- Business logic takes "today" as an argument and never reads the clock itself.

## Money rules
- `Decimal` in Python, `NUMERIC` in PostgreSQL, strings in JSON. Never float.
- An amount always travels with its currency. Round half up, to the currency's minor unit.
- Salary records are append-only.
- Compare people in local currency within one country. Convert only for cross-country totals, and show the rate date.

## Data rules
- Synthetic data only. No gender, birth date, health, national ID, bank or home address fields.
- Never log salaries, passwords, session tokens or request bodies. No secrets in git.

## Tests
- The failing test is committed before the implementation, and must fail for the right reason.
- Tests are fast, deterministic, independent and named after behaviour.
- Backend database tests use PostgreSQL, because that is what production runs.
- Never weaken a test to make it pass. Take disputes to the orchestrator.

## Commits
- Small and real: `test:`, `feat:`, `refactor:`, `fix:`, `docs:`, `chore:`. Never squash, rewrite or backdate.
- Do not push, deploy, submit or email without the owner's approval.

## Done means
Tests, lint, types and CI pass; no review blockers; browser check passes where there is UI;
deployed; `PLAN.md` and `AI_WORKFLOW.md` updated. Never claim a pass without running it.
