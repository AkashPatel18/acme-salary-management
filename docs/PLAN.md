# Plan

- **Full loop** (S3, S6, S7): tester, developer, reviewer, browser check.
- **Light loop** (S2, S4, S5, S8): developer writes the failing test first, reviewer, browser check where there is UI.
- After two failed review rounds, stop and ask the owner.
- If time is short, cut S8, then outliers in S7. Never cut tests, access checks or deployment.

## [x] S1 Foundation (devops, then reviewer)
- `/api/health` reports app and database status; the React shell loads from the same origin.
- One passing test per app. CI runs lint, types, tests, frontend build and image build.
- The app is deployed and its health check passes on the live URL.

## [x] S2 Data (light)
- Migrations build the schema from an empty database.
- The seed creates exactly 10,000 employees, each with at least one salary record.
- Two runs from empty give identical data; running it again does not create duplicates.
- Pay varies believably by country and title, with a few deliberate outliers.

## [x] S3 Login (full)
- Valid login sets the cookie; wrong email and wrong password give the same error.
- Expired or logged-out sessions are rejected. Repeated failures return 429.
- A test covers every endpoint: no session gives 401, except health and login.
- The page shows the login form until signed in, and returns to it when the session ends.

## [x] S4 Employee list (light)
- Search by name or code; filters combine; sorting is stable across pages.
- Shows current salary in local currency, using a fixed number of queries per page.
- Loading, empty and error states; filters survive a page refresh.

## [x] S5 Employee record (light)
- Add with a starting salary, edit, deactivate. Duplicate code gives 409.
- Invalid input shows a message beside the field.

## [x] S6 Salary changes (full)
- A change needs a positive amount, a date on or after the hire date, and a reason.
- Future changes appear in the history but do not affect current salary until their date.
- For two changes on one date, the last entered wins and both remain visible.
- Amounts follow the currency's minor unit (none for JPY). The history shows who made each change.
- A deactivated employee cannot be given a change.

## [ ] S7 Insights (full)
- Headcount, and total payroll in USD with the rate date.
- Minimum, median, average and maximum by country, department and title; local currency within a country, USD across countries.
- Medians are correct for odd, even and empty groups. Distribution covers one country at a time.
- Outliers follow decision 7 and link to the employee.

## [ ] S8 CSV import (light, optional)
- Valid rows are previewed before saving; every invalid row is reported with its line number and reason.

## [ ] Ship
- Live app seeded, and every flow checked on the live URL.
- Response times measured with 10,000 employees and added to `DECISIONS.md`.
- README, demo script, setup verified from a fresh clone, and a final check of every line of the brief.
