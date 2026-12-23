"""SQL for the insights. NUMERIC all the way, and nothing here rounds an amount."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any, Literal, NamedTuple

from sqlalchemy import (
    CTE,
    ColumnElement,
    Connection,
    Numeric,
    Row,
    Select,
    func,
    select,
    true,
    type_coerce,
)

from app.models import Country, Currency, Department, Employee, JobTitle
from app.repositories.employees import Filters, conditions_for, current_salary

Grouping = Literal["country", "department", "title"]
Side = Literal["below", "above"]


class OutlierRule(NamedTuple):
    below_percent: int
    above_percent: int
    smallest_group: int


def _people(filters: Filters, today: date) -> CTE:
    """Everyone who counts, with their pay. The inner join to the current salary leaves
    out people whose first salary has not started."""
    salary = current_salary(today)
    return (
        select(
            Employee.id,
            Employee.country_code,
            Employee.department_id,
            Employee.job_title_id,
            salary.c.amount,
            (salary.c.amount * Currency.usd_rate).label("usd"),
        )
        .select_from(Employee)
        .join(salary, true())
        .join(Currency, Currency.code == salary.c.currency_code)
        .where(*conditions_for(filters))
        .cte("people")
    )


def _median(pay: ColumnElement[Decimal]) -> ColumnElement[Decimal]:
    """The average of the two middle values, which are the same one in an odd group."""
    # percentile_disc returns a value from the group, untouched. percentile_cont would
    # find the average itself, but as a float. Counting from the lowest and from the
    # highest gives the two middle values. Multiplying is exact; dividing could round.
    from_lowest = func.percentile_disc(0.5).within_group(pay.asc())
    from_highest = func.percentile_disc(0.5).within_group(pay.desc())
    # It can have more decimals than the column. Without a type of its own, SQLAlchemy
    # would cast it back to NUMERIC(14, 2) before dividing by it.
    return type_coerce((from_lowest + from_highest) * Decimal("0.5"), Numeric())


def find_rate_date(connection: Connection) -> date | None:
    """The oldest, if they ever differ: a total is only as current as that."""
    return connection.scalar(select(func.min(Currency.rate_date)))


def find_totals(
    connection: Connection, filters: Filters, today: date
) -> Row[int, Decimal]:
    people = _people(filters, today)
    return connection.execute(
        select(
            func.count().label("headcount"),
            func.coalesce(func.sum(people.c.usd), 0).label("usd"),
        ).select_from(people)
    ).one()


def find_groups(
    connection: Connection, by: Grouping, filters: Filters, in_usd: bool, today: date
) -> Sequence[Row[*tuple[Any, ...]]]:
    """Pay statistics for each country, department or title that has somebody."""
    people = _people(filters, today)
    pay = people.c.usd if in_usd else people.c.amount
    key, name, group_of_person = {
        "country": (Country.code, Country.name, people.c.country_code),
        "department": (Department.id, Department.name, people.c.department_id),
        "title": (JobTitle.id, JobTitle.name, people.c.job_title_id),
    }[by]
    return connection.execute(
        select(
            key.label("key"),
            name.label("name"),
            func.count().label("headcount"),
            func.min(pay).label("minimum"),
            _median(pay).label("median"),
            func.max(pay).label("maximum"),
            func.sum(pay).label("total"),
        )
        .join_from(people, key.class_, key == group_of_person)
        .group_by(key, name)
        .order_by(name)
    ).all()


def find_pay_range(
    connection: Connection, filters: Filters, today: date
) -> Row[Decimal | None, Decimal | None]:
    """In local currency, so only for one country. Empty if nobody matches."""
    pay = _people(filters, today).c.amount
    return connection.execute(
        select(func.min(pay).label("lowest"), func.max(pay).label("highest"))
    ).one()


def count_by_band(
    connection: Connection, filters: Filters, width: Decimal, today: date
) -> dict[int, int]:
    """Headcounts by band number. Band 0 starts at 0, band 1 at one width, and so on.
    Empty bands are missing."""
    # div() is whole-number division, so an amount on an edge starts the next band.
    band = func.div(_people(filters, today).c.amount, width).label("band")
    rows = connection.execute(select(band, func.count()).group_by(band))
    return {int(number): headcount for number, headcount in rows}


def _outliers(
    filters: Filters, side: Side | None, rule: OutlierRule, today: date
) -> Select[*tuple[Any, ...]]:
    """Not sorted, and without the details that only the page on screen needs."""
    # Medians come from everybody. The filters only choose who is listed, further down.
    people = _people(Filters("", None, None, None, "active"), today)
    medians = (
        select(
            people.c.country_code,
            people.c.job_title_id,
            _median(people.c.amount).label("median"),
        )
        .group_by(people.c.country_code, people.c.job_title_id)
        .having(func.count() >= rule.smallest_group)
        .cte("medians")
    )
    # Multiplying both sides keeps the comparison exact, so 80% itself is never below.
    percent = people.c.amount * 100
    below = percent < medians.c.median * rule.below_percent
    above = percent > medians.c.median * rule.above_percent
    far = {"below": below, "above": above, None: below | above}[side]
    return (
        select(people.c.id, people.c.amount, medians.c.median)
        .join(
            medians,
            (medians.c.country_code == people.c.country_code)
            & (medians.c.job_title_id == people.c.job_title_id),
        )
        .join(Employee, Employee.id == people.c.id)
        .where(far, *conditions_for(filters))
    )


def count_outliers(
    connection: Connection,
    filters: Filters,
    side: Side | None,
    rule: OutlierRule,
    today: date,
) -> int:
    outliers = _outliers(filters, side, rule, today).subquery()
    return connection.execute(select(func.count()).select_from(outliers)).scalar_one()


def find_outliers(
    connection: Connection,
    filters: Filters,
    side: Side | None,
    rule: OutlierRule,
    limit: int,
    offset: int,
    today: date,
) -> Sequence[Row[*tuple[Any, ...]]]:
    """One page, furthest from the median first."""
    outlier = _outliers(filters, side, rule, today).subquery("outlier")
    # A share of the median, because distances in different currencies do not compare.
    # PostgreSQL cuts off endless decimals such as 1.333... at a length that depends on
    # the numbers. Rounding makes equal shares equal again, so that the id decides.
    distance = func.round(
        func.abs(outlier.c.amount - outlier.c.median) / outlier.c.median, 10
    )
    return connection.execute(
        select(
            Employee.id,
            Employee.employee_code,
            Employee.full_name,
            Country.name.label("country"),
            Department.name.label("department"),
            JobTitle.name.label("title"),
            outlier.c.amount,
            outlier.c.median,
            Currency.code.label("currency_code"),
            Currency.minor_units,
        )
        .join(outlier, outlier.c.id == Employee.id)
        .join(Country, Country.code == Employee.country_code)
        .join(Currency, Currency.code == Country.currency_code)
        .join(Department, Department.id == Employee.department_id)
        .join(JobTitle, JobTitle.id == Employee.job_title_id)
        .order_by(distance.desc(), Employee.id)
        .limit(limit)
        .offset(offset)
    ).all()
