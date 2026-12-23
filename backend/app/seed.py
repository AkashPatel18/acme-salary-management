"""Add 10,000 synthetic employees and the demo account: `python -m app.seed`.

Everyone here is invented. The same data is produced on every run, because the random
numbers start from a fixed seed and every date is relative to AS_OF, not to the clock.
"""

from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from random import Random
from typing import Any

from sqlalchemy import Connection, func, insert, select

from app.db import Base, build_engine
from app.models import (
    Country,
    Currency,
    Department,
    Employee,
    JobTitle,
    SalaryRecord,
)
from app.repositories import accounts
from app.services import auth
from app.settings import Settings

AS_OF = date(2026, 12, 1)
RANDOM_SEED = 2026
EMPLOYEE_COUNT = 10_000

# Illustrative round rates in USD for one unit. They are not market data.
RATE_DATE = date(2026, 12, 1)
CURRENCIES = [  # code, minor units, USD rate
    ("USD", 2, Decimal("1")),
    ("INR", 2, Decimal("0.0115")),
    ("GBP", 2, Decimal("1.30")),
    ("EUR", 2, Decimal("1.10")),
    ("JPY", 0, Decimal("0.0067")),
    ("SGD", 2, Decimal("0.76")),
]

# Pay level is local pay for a job that pays 1 USD in the United States.
# Amounts are rounded to the step, which is always a whole number of units.
COUNTRIES = [  # code, name, currency, share of staff, pay level, rounding step
    ("US", "United States", "USD", 30, Decimal("1"), 100),
    ("IN", "India", "INR", 25, Decimal("24"), 1_000),
    ("GB", "United Kingdom", "GBP", 15, Decimal("0.60"), 100),
    ("DE", "Germany", "EUR", 13, Decimal("0.68"), 100),
    ("JP", "Japan", "JPY", 9, Decimal("75"), 10_000),
    ("SG", "Singapore", "SGD", 8, Decimal("0.95"), 100),
]
DEPARTMENTS = [  # name, job, share of staff, typical US pay
    ("Engineering", "Engineer", 30, 110_000),
    ("Sales", "Account Executive", 20, 82_000),
    ("Customer Support", "Support Specialist", 18, 52_000),
    ("Operations", "Operations Analyst", 14, 66_000),
    ("Finance", "Accountant", 10, 72_000),
    ("People", "HR Partner", 8, 76_000),
]
LEVELS = [  # prefix, share of staff, pay compared with the first level
    ("", 50, Decimal("1")),
    ("Senior ", 35, Decimal("1.35")),
    ("Lead ", 15, Decimal("1.75")),
]
RAISES = [  # reason, share of raises, smallest and largest raise in percent
    ("Annual review", 75, 3, 5),
    ("Market adjustment", 15, 4, 8),
    ("Promotion", 10, 10, 18),
]

FIRST_NAMES = """
    Aiko Amara Anders Anika Arjun Bela Bruno Carmen Chen Clara Daniel Deepa Diego Elena
    Emre Farah Felix Grace Hana Haruto Ines Isaac Ivan Jonas Juno Kavya Kenji Lara Leo
    Lina Marco Maya Mei Nadia Nikhil Noor Omar Oscar Priya Rahul Rosa Sana Simon Sofia
    Tara Theo Uma Victor Wei Yuki
""".split()
LAST_NAMES = """
    Abbott Adeyemi Bauer Becker Bose Castillo Chandra Corbin Dalton Das Ellis Endo
    Fischer Fraser Garcia Goh Gupta Hayashi Hughes Ito Iyer Jansen Joshi Kaur Keller
    Khan Koh Kumar Lang Lim Marsh Mehta Mori Nair Nakano Novak Okafor Ong Park Patil
    Quinn Rao Reyes Saito Schmitt Shah Sinclair Sorensen Tan Teo Thorne Ueda Vance
    Varga Waldron Weber Wong Yamada Young Zimmer
""".split()

Rows = list[dict[str, Any]]


def round_to(amount: Decimal, step: int) -> Decimal:
    return (amount / step).quantize(Decimal(1), ROUND_HALF_UP) * step


def build_history(
    rng: Random, hired_on: date, last_day: date, pay: Decimal, step: int
) -> list[tuple[date, Decimal, str]]:
    """Work backwards from today's pay, so that raises cannot create outliers."""
    changes = []
    for year in range(last_day.year, hired_on.year, -1):
        review_day = date(year, 4, 1)
        if review_day <= last_day and rng.randrange(100) < 60:
            reason, _, low, high = rng.choices(RAISES, [r[1] for r in RAISES])[0]
            changes.append((review_day, round_to(pay, step), reason))
            pay /= 1 + Decimal(rng.randint(low, high)) / 100
    changes.append((hired_on, round_to(pay, step), "Starting salary"))
    return changes[::-1]


def build_rows() -> dict[type[Base], Rows]:
    """Every row to insert, by table, parents before children."""
    rng = Random(RANDOM_SEED)  # noqa: S311 - repeatable on purpose, not for security
    jobs = [  # title, department id, share of staff, typical US pay
        (prefix + job, department_id, staff * level_staff, usd * level_pay)
        for department_id, (_, job, staff, usd) in enumerate(DEPARTMENTS, start=1)
        for prefix, level_staff, level_pay in LEVELS
    ]
    employees: Rows = []
    salaries: Rows = []

    for employee_id in range(1, EMPLOYEE_COUNT + 1):
        country = rng.choices(COUNTRIES, [c[3] for c in COUNTRIES])[0]
        country_code, _, currency_code, _, pay_level, step = country
        title_index = rng.choices(range(len(jobs)), [j[2] for j in jobs])[0]
        _, department_id, _, us_pay = jobs[title_index]

        days_since_hired = rng.randint(30, 3650)
        hired_on = AS_OF - timedelta(days=days_since_hired)
        deactivated_on = None
        if rng.randrange(100) < 5:
            deactivated_on = AS_OF - timedelta(days=rng.randrange(days_since_hired))

        # Most people are within 10% of typical pay. A few are deliberate outliers,
        # well past the 80% and 120% limits in decision 7.
        percent = 90 + Decimal(rng.randint(0, 100) + rng.randint(0, 100)) / 10
        if rng.randrange(1000) < 8:
            low, high = rng.randint(55, 70), rng.randint(135, 160)
            percent = Decimal(rng.choice((low, high)))
        pay = us_pay * pay_level * percent / 100

        history = build_history(rng, hired_on, deactivated_on or AS_OF, pay, step)
        if deactivated_on is None and rng.randrange(1000) < 5:
            starts_on = rng.choice((date(2027, 1, 1), date(2027, 4, 1)))
            raised = round_to(pay * Decimal("1.05"), step)
            history.append((starts_on, raised, "Annual review"))

        employees.append(
            {
                "id": employee_id,
                "employee_code": f"E{employee_id:05}",
                "full_name": f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}",
                "country_code": country_code,
                "department_id": department_id,
                "job_title_id": title_index + 1,
                "hired_on": hired_on,
                "deactivated_on": deactivated_on,
            }
        )
        for effective_on, amount, reason in history:
            entered_on = min(effective_on, AS_OF)
            salaries.append(
                {
                    "id": len(salaries) + 1,
                    "employee_id": employee_id,
                    "amount": amount,
                    "currency_code": currency_code,
                    "effective_on": effective_on,
                    "reason": reason,
                    "created_at": datetime.combine(entered_on, time(), UTC),
                }
            )

    return {
        Currency: [
            {"code": c, "minor_units": units, "usd_rate": rate, "rate_date": RATE_DATE}
            for c, units, rate in CURRENCIES
        ],
        Country: [
            {"code": c[0], "name": c[1], "currency_code": c[2]} for c in COUNTRIES
        ],
        Department: [{"id": i, "name": d[0]} for i, d in enumerate(DEPARTMENTS, 1)],
        JobTitle: [{"id": i, "name": job[0]} for i, job in enumerate(jobs, 1)],
        Employee: employees,
        SalaryRecord: salaries,
    }


def seed(connection: Connection) -> int:
    """Add the synthetic data unless employees exist. Return how many were added."""
    if connection.scalar(select(Employee.id).limit(1)) is not None:
        return 0

    for model, rows in build_rows().items():
        connection.execute(insert(model), rows)
    # The ids were set above, so tell the database where to continue from.
    for table in (Department, JobTitle, Employee, SalaryRecord):
        sequence = func.pg_get_serial_sequence(table.__tablename__, "id")
        connection.execute(select(func.setval(sequence, func.max(table.id))))
    return EMPLOYEE_COUNT


def ensure_demo_user(connection: Connection, email: str, password: str) -> None:
    """Create the account if it is missing. An existing password is never changed."""
    accounts.add_user_if_missing(
        connection, auth.normalise_email(email), auth.hash_password(password)
    )


def main() -> None:
    settings = Settings()
    with build_engine(settings.database_url).begin() as connection:
        added = seed(connection)
        if settings.demo_password:
            ensure_demo_user(
                connection,
                settings.demo_email,
                settings.demo_password.get_secret_value(),
            )
    print(
        f"Added {added} synthetic employees."
        if added
        else "Employees already exist. Nothing was added."
    )
    print(
        f"The demo account is {settings.demo_email}."
        if settings.demo_password
        else "DEMO_PASSWORD is not set, so no demo account was added."
    )


if __name__ == "__main__":
    main()
