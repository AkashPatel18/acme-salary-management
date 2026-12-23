"""SQL for the employee list and the choices used to filter it."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any, Literal, NamedTuple

from sqlalchemy import Connection, Row, func, select, true

from app.models import (
    Country,
    Currency,
    Department,
    Employee,
    JobTitle,
    SalaryRecord,
)

Status = Literal["active", "inactive", "all"]
Sort = Literal[
    "name", "-name", "code", "-code", "hired_on", "-hired_on", "salary", "-salary"
]


class Filters(NamedTuple):
    q: str
    country: str | None
    department: int | None
    title: int | None
    status: Status


def list_countries(connection: Connection) -> Sequence[Row[str, str, str]]:
    return connection.execute(
        select(
            Country.code, Country.name, Country.currency_code.label("currency")
        ).order_by(Country.name)
    ).all()


def list_departments(connection: Connection) -> Sequence[Row[int, str]]:
    return connection.execute(
        select(Department.id, Department.name).order_by(Department.name)
    ).all()


def list_titles(connection: Connection) -> Sequence[Row[int, str]]:
    return connection.execute(
        select(JobTitle.id, JobTitle.name).order_by(JobTitle.name)
    ).all()


def list_currencies(connection: Connection) -> Sequence[Row[str, int, Decimal, date]]:
    return connection.execute(
        select(
            Currency.code, Currency.minor_units, Currency.usd_rate, Currency.rate_date
        ).order_by(Currency.code)
    ).all()


def _conditions(filters: Filters) -> list[Any]:
    conditions: list[Any] = []
    if filters.q:
        # autoescape makes %, _ and the escape character match only themselves.
        conditions.append(
            Employee.full_name.icontains(filters.q, autoescape=True)
            | Employee.employee_code.icontains(filters.q, autoescape=True)
        )
    if filters.country is not None:
        conditions.append(Employee.country_code == filters.country)
    if filters.department is not None:
        conditions.append(Employee.department_id == filters.department)
    if filters.title is not None:
        conditions.append(Employee.job_title_id == filters.title)
    if filters.status == "active":
        conditions.append(Employee.deactivated_on.is_(None))
    elif filters.status == "inactive":
        conditions.append(Employee.deactivated_on.is_not(None))
    return conditions


def count_employees(connection: Connection, filters: Filters) -> int:
    return connection.execute(
        select(func.count()).select_from(Employee).where(*_conditions(filters))
    ).scalar_one()


def find_employees(
    connection: Connection,
    filters: Filters,
    sort: Sort,
    limit: int,
    offset: int,
    today: date,
) -> Sequence[Row[*tuple[Any, ...]]]:
    """One page of employees, each with the salary in force today, if there is one."""
    # LATERAL runs this once per employee, and the index makes it a single lookup.
    salary = (
        select(SalaryRecord.amount, SalaryRecord.currency_code)
        .where(
            SalaryRecord.employee_id == Employee.id, SalaryRecord.effective_on <= today
        )
        .order_by(SalaryRecord.effective_on.desc(), SalaryRecord.id.desc())
        .limit(1)
        .lateral("salary")
    )
    column: Any = {
        "name": Employee.full_name,
        "code": Employee.employee_code,
        "hired_on": Employee.hired_on,
        # Different currencies can only be ranked after converting them.
        "salary": salary.c.amount * Currency.usd_rate,
    }[sort.removeprefix("-")]
    direction = column.desc() if sort.startswith("-") else column.asc()
    # The id decides between equals, so that pages never overlap or skip anyone.
    order = (direction.nulls_last(), Employee.id)

    # First choose who is on the page. Only sorting by salary needs everyone's salary.
    page = select(Employee.id).where(*_conditions(filters))
    if sort in ("salary", "-salary"):
        page = page.outerjoin(salary, true()).outerjoin(
            Currency, Currency.code == salary.c.currency_code
        )
    page = page.order_by(*order).limit(limit).offset(offset).correlate(None)

    return connection.execute(
        select(
            Employee.id,
            Employee.employee_code,
            Employee.full_name,
            Country.name.label("country"),
            Department.name.label("department"),
            JobTitle.name.label("title"),
            Employee.hired_on,
            Employee.deactivated_on,
            salary.c.amount,
            salary.c.currency_code,
            Currency.minor_units,
        )
        .join(Country, Country.code == Employee.country_code)
        .join(Department, Department.id == Employee.department_id)
        .join(JobTitle, JobTitle.id == Employee.job_title_id)
        .outerjoin(salary, true())
        .outerjoin(Currency, Currency.code == salary.c.currency_code)
        .where(Employee.id.in_(page))
        .order_by(*order)
    ).all()
