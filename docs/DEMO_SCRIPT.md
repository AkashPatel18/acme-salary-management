# Demo script

About 4 minutes, recorded on the live app.

**Before recording:** open the live app a minute early, because the free host sleeps when idle. Sign in once to check the password, then sign out. Do not show the password or the Render dashboard.

| Time | Show | Say |
|---|---|---|
| 0:00 | Login page | "ACME's HR team keeps salaries for 10,000 people in Excel. This replaces those files and answers questions about pay. Nobody sees anything without signing in." |
| 0:20 | Employee list. Choose a country and a title, sort by salary, then refresh | "Search, filters and sorting run in the database. They live in the address, so a refresh or Back keeps them. Pay is in local currency." |
| 0:50 | Insights | "This is what we pay in total, and where. Totals are in dollars at fixed rates, with the rate date shown, so they change only when pay changes." |
| 1:15 | Country: India. Group by: Job title | "Within one country the figures are in local currency. This is typical pay for each title. I show the median because a few high salaries would pull the average up." |
| 1:40 | Outliers. Show: Below the median | "Who is paid well below others in the same job and country? Below 80% of the median, in groups of at least five. These are people to look at, not mistakes." |
| 2:05 | Open the first Engineer in the list. Record a salary change from today, with a reason | "I can act on it straight away. Every change needs a date and a reason." |
| 2:30 | Record a second change for today with another amount, then a raise dated next month | "Nothing is overwritten. The correction counts and the first entry stays visible. The planned raise does not affect current pay until its date." |
| 3:00 | Back to insights | "The insights already use the new salary." |
| 3:15 | `docs/ARCHITECTURE.md` diagram, then the commit list | "One app serves the API and the page, on PostgreSQL. Tests were committed before the code they check." |
| 3:35 | `docs/AI_WORKFLOW.md` | "I used AI agents in separate roles: one wrote tests, one wrote code, one reviewed. The reviewer found that 100 requests at once froze the app, although every test passed. This log records what I changed and why." |
| 3:55 | `docs/DECISIONS.md` | "I left out payroll, tax and approvals on purpose. Before real use I would add single sign-on, a restricted database user and paid hosting." |
