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
| `app_user` | `id`, `email`, `password_hash` |
| `session` | `token_hash`, `user_id`, `expires_at` |

**Current salary:** the record with the latest `effective_on` that is not after today, or not after the leaving date for someone who has left. If two share a date, the one entered last wins. An index on `(employee_id, effective_on DESC, id DESC)` supports this.

**Salary history:** each record gets the first status that fits:

| Status | Meaning |
|---|---|
| `replaced` | A later entry has the same date |
| `not_applied` | It starts after the person's leaving date |
| `planned` | It starts after today |
| `current` | It is the current salary, or the last one for someone who has left |
| `past` | It was in force before |

## API
All paths start with `/api`. Everything except health and login needs a session.

| Method and path | Access | Purpose |
|---|---|---|
| `GET /health` | Public | App and database check |
| `POST /auth/login` | Public | Start a session |
| `POST /auth/logout`, `GET /auth/me` | Signed in | End or read the session |
| `GET /reference` | Signed in | Countries, departments, titles, currencies |
| `GET /employees` | Signed in | `q`, `country`, `department`, `title`, `status`, `sort`, `page`, `page_size` (at most 100) |
| `GET /employees/{id}` | Signed in | Details and current salary |
| `POST /employees` | Signed in | Add an employee with a starting salary |
| `PATCH /employees/{id}` | Signed in | Edit name, department or title |
| `POST /employees/{id}/deactivate` | Signed in | Mark as having left; the record is kept |
| `GET /employees/{id}/salaries` | Signed in | History, including future changes |
| `POST /employees/{id}/salaries` | Signed in | Record a change |
| `POST /employees/import/preview` | Signed in | Check a CSV file: the valid rows, and every other row with its line and reasons. Saves nothing |
| `POST /employees/import` | Signed in | Check the file again and add its valid rows, in one transaction |
| `GET /insights/summary` | Signed in | Headcount and total payroll in USD, with rate date. Every insight takes `country`, `department` and `title` |
| `GET /insights/breakdown` | Signed in | Pay statistics, with `by` set to `country`, `department` or `title`. Local currency when a country is chosen; otherwise USD with a rate date |
| `GET /insights/distribution` | Signed in | Salary bands within one country, so `country` is required |
| `GET /insights/outliers` | Signed in | People far from the median for their title and country: `pay` (`below` or `above`), `page`, `page_size` |

Money is sent as a string with a currency code: `{"amount": "85000.00", "currency": "EUR"}`.
Errors: 401 not signed in, 404 not found, 409 conflict, 413 request too large, 415 not a CSV file, 422 invalid input, 429 too many login attempts. A 422 names each invalid field but never repeats its value.

## Security
- Passwords are hashed with Argon2. The session token is random, and only its hash is stored.
- The cookie is HttpOnly, Secure and SameSite=Strict. The app cannot be shown inside another site's frame.
- After 5 failed logins for an email within a minute, further attempts get 429 until the minute has passed. The count is in memory, which is correct only while one instance runs.
- The demo account's password comes from the `DEMO_PASSWORD` environment variable, never from git.
- Requests over 16 KB are refused, because FastAPI reads JSON before the session is checked. An import takes a CSV file of up to 300 KB, and reads it only after the check.
- Logs never contain salaries, credentials or request bodies.
- Sessions last a fixed 8 hours. Salary records from the seed have no author, so their `created_by` is empty.

## Under load
Requests wait in a queue before they take a worker thread or a database connection: at most 15 use the database and 2 check a password at once (each check takes 64 MB). Without this, a burst of about 100 requests could freeze the app, with threads and connections waiting for each other. Like the login limit, the queues are per instance.
