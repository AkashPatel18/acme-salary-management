"""SQL for employees, their salaries, and the choices used to describe them."""

from collections.abc import Collection, Sequence
from datetime import date
from decimal import Decimal
from typing import Any, Literal, NamedTuple

from sqlalchemy import (
    Connection,
    FromClause,
    Row,
    Select,
    func,
    insert,
    select,
    true,
    update,
)
from sqlalchemy.dialects import postgresql

from app.models import (
    AppUser,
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


def conditions_for(filters: Filters) -> list[Any]:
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
        select(func.count()).select_from(Employee).where(*conditions_for(filters))
    ).scalar_one()


def current_salary(today: date) -> FromClause:
    """The only definition of current salary: the latest that has started. For someone
    who has left, that is on their last day, so a raise planned for later never counts.
    """
    # LATERAL runs this once per employee, and the index makes it a single lookup.
    last_day = func.least(today, Employee.deactivated_on)  # LEAST ignores NULL
    return (
        select(SalaryRecord.id, SalaryRecord.amount, SalaryRecord.currency_code)
        .where(
            SalaryRecord.employee_id == Employee.id,
            SalaryRecord.effective_on <= last_day,
        )
        .order_by(SalaryRecord.effective_on.desc(), SalaryRecord.id.desc())
        .limit(1)
        .correlate(Employee)  # and not SalaryRecord, which find_salaries also selects
        .lateral("salary")
    )


def _select_employees(salary: FromClause) -> Select[*tuple[Any, ...]]:
    return (
        select(
            Employee.id,
            Employee.employee_code,
            Employee.full_name,
            Country.name.label("country"),
            Employee.department_id,
            Department.name.label("department"),
            Employee.job_title_id,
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
    )


def find_employees(
    connection: Connection,
    filters: Filters,
    sort: Sort,
    limit: int,
    offset: int,
    today: date,
) -> Sequence[Row[*tuple[Any, ...]]]:
    """One page of employees, each with the salary in force today, if there is one."""
    salary = current_salary(today)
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
    page = select(Employee.id).where(*conditions_for(filters))
    if sort in ("salary", "-salary"):
        page = page.outerjoin(salary, true()).outerjoin(
            Currency, Currency.code == salary.c.currency_code
        )
    page = page.order_by(*order).limit(limit).offset(offset).correlate(None)

    return connection.execute(
        _select_employees(salary).where(Employee.id.in_(page)).order_by(*order)
    ).all()


def find_employee(
    connection: Connection, employee_id: int, today: date
) -> Row[*tuple[Any, ...]] | None:
    return connection.execute(
        _select_employees(current_salary(today)).where(Employee.id == employee_id)
    ).one_or_none()


def find_country_currency(connection: Connection, country: str) -> Row[str, int] | None:
    return connection.execute(
        select(Currency.code, Currency.minor_units)
        .join(Country, Country.currency_code == Currency.code)
        .where(Country.code == country)
    ).one_or_none()


def exists(
    connection: Connection, table: type[Department] | type[JobTitle], row_id: int
) -> bool:
    return connection.scalar(select(table.id).where(table.id == row_id)) is not None


def add_employee(connection: Connection, values: dict[str, Any]) -> int | None:
    """The new id, or None if the code is taken, even by a simultaneous request."""
    return connection.scalar(
        postgresql.insert(Employee)
        .values(values)
        .on_conflict_do_nothing(index_elements=[Employee.employee_code])
        .returning(Employee.id)
    )


def find_used_codes(connection: Connection, codes: Collection[str]) -> set[str]:
    return set(
        connection.scalars(
            select(Employee.employee_code).where(Employee.employee_code.in_(codes))
        )
    )


def add_employees(
    connection: Connection, rows: Sequence[dict[str, Any]]
) -> dict[str, int]:
    """The new ids by code, from one statement. A code that is taken, even by a
    simultaneous request, is missing."""
    # Two files with the same codes in another order would each wait for the other. In
    # one order, the second only waits for the first.
    in_order = sorted(rows, key=lambda row: str(row["employee_code"]))
    added = connection.execute(
        postgresql.insert(Employee)
        .values(in_order)
        .on_conflict_do_nothing(index_elements=[Employee.employee_code])
        .returning(Employee.employee_code, Employee.id)
    )
    return {code: employee_id for code, employee_id in added}


def find_salaries(
    connection: Connection, employee_id: int, today: date
) -> Sequence[Row[*tuple[Any, ...]]]:
    """All of one employee's salary records, newest first."""
    current = current_salary(today)
    return connection.execute(
        select(
            SalaryRecord.id,
            SalaryRecord.amount,
            SalaryRecord.currency_code,
            Currency.minor_units,
            SalaryRecord.effective_on,
            SalaryRecord.reason,
            AppUser.email.label("created_by"),
            SalaryRecord.created_at,
            Employee.deactivated_on,
            (SalaryRecord.id == current.c.id).label("is_current"),
        )
        .join(Employee, Employee.id == SalaryRecord.employee_id)
        .join(Currency, Currency.code == SalaryRecord.currency_code)
        .outerjoin(AppUser, AppUser.id == SalaryRecord.created_by)
        .outerjoin(current, true())
        .where(Employee.id == employee_id)
        .order_by(SalaryRecord.effective_on.desc(), SalaryRecord.id.desc())
    ).all()


def lock_employee(
    connection: Connection, employee_id: int
) -> Row[date, date | None, str, int] | None:
    """What a salary change is checked against, locked until the transaction ends."""
    # Without FOR UPDATE, this would not wait for a deactivation in progress, and would
    # read the employee as still active. Adding the record does not wait either: its
    # foreign key takes only a KEY SHARE lock, which such an update does not block.
    # Two changes for one person also queue here, which FOR SHARE would let through
    # together. The second then sees the first, so its answer has the right status.
    return connection.execute(
        select(
            Employee.hired_on,
            Employee.deactivated_on,
            Currency.code.label("currency_code"),
            Currency.minor_units,
        )
        .join(Country, Country.code == Employee.country_code)
        .join(Currency, Currency.code == Country.currency_code)
        .where(Employee.id == employee_id)
        .with_for_update(of=Employee)
    ).one_or_none()


def add_salary(connection: Connection, values: dict[str, Any]) -> int:
    """The new id."""
    return connection.execute(
        insert(SalaryRecord).values(values).returning(SalaryRecord.id)
    ).scalar_one()


def add_salaries(connection: Connection, rows: Sequence[dict[str, Any]]) -> None:
    connection.execute(insert(SalaryRecord).values(rows))


def update_employee(
    connection: Connection, employee_id: int, values: dict[str, Any]
) -> None:
    connection.execute(
        update(Employee).where(Employee.id == employee_id).values(values)
    )


def deactivate_employee(connection: Connection, employee_id: int, day: date) -> bool:
    """False if they had already left, even through a simultaneous request."""
    updated = connection.execute(
        update(Employee)
        .where(Employee.id == employee_id, Employee.deactivated_on.is_(None))
        .values(deactivated_on=day)
    )
    return updated.rowcount == 1
