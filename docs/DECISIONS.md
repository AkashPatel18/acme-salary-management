# Decisions and trade-offs

Status: approved before any code was written.

| # | Decision | Why | Cost |
|---|---|---|---|
| 1 | PostgreSQL rather than SQLite | Built-in median (`percentile_cont`), exact `NUMERIC`, data survives redeploys | Local setup and tests need a database server |
| 2 | Salary is an append-only list of dated records | History, corrections and future raises without overwriting anything | "Current salary" must be worked out in each query |
| 3 | On the same date, the last record entered wins | HR can correct a mistake while the original stays visible | Two entries for one date need a clear label in the UI |
| 4 | Decimal amounts, sent as strings | No rounding errors, including in JavaScript | The frontend formats strings and does no arithmetic |
| 5 | Local currency within a country, fixed USD rates across countries | Exchange rates would distort comparisons between people | Totals are only as current as the rate date shown |
| 6 | Insights cover active employees only | "How do we pay people" is about the present | Past payroll is not reported |
| 7 | An outlier is below 80% or above 120% of the median for the same title and country, in groups of at least 5 | Easy to explain; small groups have no meaningful median | A starting point that ACME should tune. It flags people to look at, not mistakes |
| 8 | Country cannot be edited | It would leave a salary history in mixed currencies | Transfers are out of scope |
| 9 | Server-side sessions rather than JWT | Logout works immediately; nothing sensitive in the browser | One small lookup per request |
| 10 | One role, HR Manager, with one seeded account | The brief names one user; a second role would be guesswork | Read-only access needs a small change later |
| 11 | One app serving API and UI | One deployment, no CORS, a stricter cookie | They cannot be scaled separately, which is not needed here |
| 12 | Limit failed logins per email, for one minute | Slows password guessing without trusting a client address that can be faked behind a proxy | Someone who knows the email can block its login for a minute at a time |
| 13 | Check at most 2 passwords at once; other logins queue | Each check takes 64 MB, and the host has little memory | A flood of logins would make a real one wait |
| 14 | Sorting by salary compares USD values | Amounts in different currencies cannot be ranked as they are | The order depends on the fixed rates, so the page says so |
| 15 | Search, filters, sort and page live in the page address | Refresh, Back and bookmarks all work | Each change adds a step to the browser history |

## Performance
10,000 employees is small for PostgreSQL. The real risks are one query per row, sending every row to the browser, and working out current salaries inefficiently. Plan: paginate, aggregate in SQL, and add the index described in `ARCHITECTURE.md`. Text search starts as a simple `ILIKE`; an extra index is added only if measurements call for it.

No extra index was needed. Measured on a laptop with 10,000 employees, 20 requests each, against the local database:

| Request | Median | Slowest |
|---|---|---|
| Employee list, first page | 12 ms | 31 ms |
| Search by name | 16 ms | 23 ms |
| Search with every filter | 8 ms | 10 ms |
| Last page | 30 ms | 37 ms |
| Sorted by salary | 15 ms | 23 ms |

Search text is limited to 100 characters, because matching a very long text took seconds.
