# Architecture

One deployable app: FastAPI serves the JSON API and the built React files from the same origin, backed by PostgreSQL.

```mermaid
flowchart LR
  B[Browser: React, MUI, TanStack Query] -->|same origin, session cookie| R[Routes: validation, auth]
  subgraph FastAPI
    R --> S[Services: business rules]
    S --> D[Repositories: SQL]
  end
  D --> P[(PostgreSQL)]
  C[Seed script] --> P
```

## Data model

```mermaid
erDiagram
  COUNTRY ||--o{ EMPLOYEE : "works in"
  CURRENCY ||--o{ COUNTRY : uses
  DEPARTMENT ||--o{ EMPLOYEE : has
  JOB_TITLE ||--o{ EMPLOYEE : has
  EMPLOYEE ||--|{ SALARY_RECORD : "is paid"
  USER ||--o{ SALARY_RECORD : records
  USER ||--o{ SESSION : opens
```

| Table | Main columns |
|---|---|
| `currency` | `code`, `minor_units`, `usd_rate`, `rate_date` |
| `country` | `code`, `name`, `currency_code` |
| `department`, `job_title` | `id`, `name` (titles include the level, such as "Senior Engineer") |
| `employee` | `id`, `employee_code` (unique), `full_name`, `country_code`, `department_id`, `job_title_id`, `hired_on`, `deactivated_on` (empty means active) |
| `salary_record` | `id`, `employee_id`, `amount NUMERIC(14,2)`, `currency_code`, `effective_on`, `reason`, `created_by`, `created_at` |
| `app_user` | `id`, `email`, `password_hash`, `role` |
| `session` | `token_hash`, `user_id`, `expires_at` |

**Current salary:** the record with the latest `effective_on` that is not after today. If two share a date, the one entered last wins. An index on `(employee_id, effective_on DESC, id DESC)` supports this.

## API
All paths start with `/api`. "Any" means any logged-in user.

| Method and path | Role | Purpose |
|---|---|---|
| `GET /health` | Public | App and database check |
| `POST /auth/login` | Public | Start a session |
| `POST /auth/logout`, `GET /auth/me` | Any | End or read the session |
| `GET /reference` | Any | Countries, departments, titles, currencies |
| `GET /employees` | Any | `q`, `country`, `department`, `title`, `status`, `sort`, `page`, `page_size` (at most 100) |
| `GET /employees/{id}` | Any | Details and current salary |
| `POST /employees` | Manager | Add an employee with a starting salary |
| `PATCH /employees/{id}` | Manager | Edit name, department or title |
| `POST /employees/{id}/deactivate` | Manager | Mark as having left; the record is kept |
| `GET /employees/{id}/salaries` | Any | History, including future changes |
| `POST /employees/{id}/salaries` | Manager | Record a change |
| `GET /insights/summary` | Any | Headcount and total payroll in USD, with rate date |
| `GET /insights/breakdown` | Any | Pay statistics by country, department or title |
| `GET /insights/distribution` | Any | Salary bands within one country |
| `GET /insights/outliers` | Any | People far from the median for their title and country |

Money is sent as a string with a currency code: `{"amount": "85000.00", "currency": "EUR"}`.
Errors: 401 not logged in, 403 wrong role, 404 not found, 409 conflict, 422 invalid input, 429 too many login attempts.

## Security
- Passwords are hashed with Argon2. The session token is random, and only its hash is stored.
- The cookie is HttpOnly, Secure and SameSite=Strict.
- Login attempts are limited in memory, which is correct only while one instance runs.
- Logs never contain salaries, credentials or request bodies.
