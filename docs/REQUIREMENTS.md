# Requirements: ACME Salary Management

## Goal
Replace the Excel files ACME's HR team uses for 10,000 employees in several countries. The HR Manager should be able to keep salary data correct and answer questions about how the organisation pays people, without building a spreadsheet.

## Users
- **HR Manager** (the main user): full access.
- **HR Viewer**: read-only access to employees, salaries and insights.

## Questions the product answers
1. What does this person earn, and how has it changed?
2. What do we pay in total, and where?
3. What is typical pay for a job title in a country?
4. Who is paid well below or above others with the same title in the same country?

## Scope
| Feature | What it does |
|---|---|
| Login | Two roles, enforced by the API |
| Employee list | Search, filter by country, department and title, sort, paginate |
| Employee record | Add, edit, deactivate |
| Salary changes | Record a new salary with a date and reason; see the full history and who made each change |
| Insights | Headcount and total payroll; minimum, median, average and maximum pay by country, department and title; distribution; outliers |
| Seed data | 10,000 synthetic employees, identical on every run |
| CSV import | Only if everything else is finished |

**Salary** means annual gross pay in the local currency of the employee's country. Cross-country figures are converted to USD using fixed rates, with the rate date shown.

## Deliberately left out
| Left out | Why |
|---|---|
| Payroll, tax, deductions, payslips | A different product, with separate rules in each country |
| Bonus, equity, benefits | Base pay answers the questions above; mixing pay types would blur comparisons |
| Approval workflows | The history already shows who changed what; approvals need ACME's own policy |
| Live exchange rates | Totals would move daily with no change in pay |
| Moving an employee between countries | Changes currency and contract, so it needs its own design |
| Pay analysis by gender or other personal traits | Needs sensitive data and legal review in each country |
| Sign-up, password reset, SSO, user management | Demo accounts are enough here; real use needs SSO |

## Success
- The HR Manager can answer each question above in the app, without exporting data.
- Lists and insights stay responsive with 10,000 employees; measured times go in `DECISIONS.md`.
- A reviewer can use the live app, or run it from a fresh clone with only the README.
