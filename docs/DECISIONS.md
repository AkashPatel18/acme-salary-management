# Decisions and trade-offs

The first 11 were approved before any code was written, and number 10 changed later. The rest were added as the slices were built.

| # | Decision | Why | Cost |
|---|---|---|---|
| 1 | PostgreSQL rather than SQLite | Exact `NUMERIC` arithmetic, medians worked out in SQL, data survives redeploys | Local setup and tests need a database server |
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
| 16 | Employee codes are stored in upper case and are unique in the database | Two people adding the same code at once cannot both succeed | Codes are limited to plain letters, digits and symbols |
| 17 | A salary stops at the leaving date | A raise planned for later must not appear to happen | The planned raise stays visible in the history |
| 18 | Deactivation cannot be undone in the app, and needs a start date that has passed | Rehiring and withdrawn offers need ACME's own rules | A mistake needs a database correction |
| 19 | Hire dates and salary changes can be at most one year ahead | They cannot be edited, so a typing mistake such as 2062 would stay | Earlier planning is not possible |
| 20 | A leaving date is accepted once that day has begun anywhere on Earth; salaries follow the UTC date | Today's date would otherwise be refused in India until 05:30 | A new salary can appear a few hours after local midnight |
| 21 | Salaries with too many decimals are refused, not rounded | The app must not change what someone typed | The user has to correct it |
| 22 | A salary change locks the employee until it is saved | It cannot slip past a deactivation, and two changes at once are saved in a clear order | Changes for one person wait for each other, for milliseconds |
| 23 | Append-only is enforced by the app and its tests, not by the database | The app is the only writer, and it connects as the owner of the tables | Someone with direct database access could still edit history. Add a restricted database user before real use |
| 24 | The median does not use PostgreSQL's `percentile_cont` | It returns a floating-point number, which can be wrong by a cent on large amounts | Slightly longer SQL: `percentile_disc` from the lowest and from the highest gives the two middle salaries, and their average is exact |
| 25 | Insight filters choose which outliers are listed, not who they are compared with | A person's position against their peers must not change with a filter | The median beside an outlier can differ from the one in the filtered breakdown |
| 26 | Distribution bands are 1, 2 or 5 times a power of ten wide: the narrowest that needs at most 20 bands | Round edges in every currency, with no settings | Two countries can have different band widths |
| 27 | Insights hide the old figures while a new filter loads, and show an error when offline | A total under the wrong country is worse than a short wait | Sections are briefly empty |
| 28 | Pay range and band counts are two queries | Simple SQL | If a salary is saved in the milliseconds between them, the chart can miss that person until it is reloaded |
| 29 | An import adds the valid rows and reports the others | HR can correct those and upload the whole file again; people already added are refused by their code | The second upload lists them among the problems, with a note that they can be ignored |
| 30 | An import takes at most 1,000 rows, and dates only as YYYY-MM-DD | Everybody can be seen before saving. 03/04/2026 means two different days | Larger files must be split, and Excel users must set the date format |
| 31 | One theme file sets the whole look: compact, quiet greys and one accent, in light and dark, inspired by Linear | HR works in tables all day, so data should stand out and not the controls | Inter is bundled with the app, which adds up to 224 KB of fonts; a browser loads only the parts it needs |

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
| Insights: totals | 12 ms | 25 ms |
| Insights: breakdown by country | 22 ms | 25 ms |
| Insights: breakdown by title | 20 ms | 30 ms |
| Insights: distribution in India | 13 ms | 17 ms |
| Insights: outliers | 54 ms | 70 ms |
| Import: check 1,000 rows | 22 ms | 38 ms |
| Import: save 1,000 rows | 202 ms | 222 ms |

Outliers are slowest because each request works out the median of every title in every country. That is fast enough for one HR team, so nothing is cached and the figures are always current.

Search text is limited to 100 characters, because matching a very long text took seconds.
