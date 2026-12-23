"""The employee list. Callers pass in today's date; nothing here reads the clock."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import Connection

from app.repositories import employees
from app.repositories.employees import Filters, Sort
from app.services.money import Money, to_money


@dataclass(frozen=True)
class EmployeeSummary:
    id: int
    code: str
    name: str
    country: str
    department: str
    title: str
    hired_on: date
    deactivated_on: date | None
    salary: Money | None  # None when the first salary has not started yet


@dataclass(frozen=True)
class EmployeePage:
    items: list[EmployeeSummary]
    total: int
    page: int
    page_size: int


def list_employees(
    connection: Connection,
    filters: Filters,
    sort: Sort,
    page: int,
    page_size: int,
    today: date,
) -> EmployeePage:
    rows = employees.find_employees(
        connection,
        filters,
        sort,
        limit=page_size,
        offset=(page - 1) * page_size,
        today=today,
    )
    return EmployeePage(
        items=[
            EmployeeSummary(
                id=row.id,
                code=row.employee_code,
                name=row.full_name,
                country=row.country,
                department=row.department,
                title=row.title,
                hired_on=row.hired_on,
                deactivated_on=row.deactivated_on,
                salary=None
                if row.amount is None
                else to_money(row.amount, row.currency_code, row.minor_units),
            )
            for row in rows
        ],
        total=employees.count_employees(connection, filters),
        page=page,
        page_size=page_size,
    )
