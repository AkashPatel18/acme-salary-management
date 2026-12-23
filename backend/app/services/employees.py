"""Rules for employees. Callers pass in today's date; nothing here reads the clock."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import Connection, Row

from app.models import Department, JobTitle
from app.repositories import employees
from app.repositories.employees import Filters, Sort
from app.services.errors import Conflict, InvalidFields, NotFound
from app.services.money import Money, parse_amount, to_money
from app.services.rules import check_text, check_year_ahead, tidy

EARLIEST_HIRE = date(1950, 1, 1)  # anything before this is a typing mistake
EARLIEST_TIME_ZONE = timezone(timedelta(hours=14))  # where each day begins first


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
class EmployeeDetails(EmployeeSummary):
    department_id: int
    title_id: int


@dataclass(frozen=True)
class EmployeePage:
    items: list[EmployeeSummary]
    total: int
    page: int
    page_size: int


def _to_summary(row: Row[*tuple[Any, ...]]) -> EmployeeSummary:
    return EmployeeSummary(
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


def list_employees(
    connection: Connection,
    filters: Filters,
    sort: Sort,
    page: int,
    page_size: int,
    today: date,
) -> EmployeePage:
    filters = filters._replace(q=tidy(filters.q))
    rows = employees.find_employees(
        connection,
        filters,
        sort,
        limit=page_size,
        offset=(page - 1) * page_size,
        today=today,
    )
    return EmployeePage(
        items=[_to_summary(row) for row in rows],
        total=employees.count_employees(connection, filters),
        page=page,
        page_size=page_size,
    )


def get_employee(
    connection: Connection, employee_id: int, today: date
) -> EmployeeDetails:
    row = employees.find_employee(connection, employee_id, today)
    if row is None:
        raise NotFound("Employee not found")
    return EmployeeDetails(
        **vars(_to_summary(row)),
        department_id=row.department_id,
        title_id=row.job_title_id,
    )


def check_code(errors: dict[str, str], code: str) -> str:
    code = code.strip()
    if not any(map(str.isalnum, code)):
        errors["code"] = "Enter a code"
    elif len(code) > 20:
        errors["code"] = "Use at most 20 characters"
    elif not (code.isascii() and code.isprintable()):
        errors["code"] = "Use only the letters A to Z, digits and simple symbols"
    # One spelling for each code lets the unique constraint ignore case.
    return code.upper()


def check_name(errors: dict[str, str], name: str) -> str:
    return check_text(errors, "name", name, 100)


def check_hire_date(errors: dict[str, str], hired_on: date, today: date) -> None:
    if hired_on < EARLIEST_HIRE:
        errors["hired_on"] = "Enter a date from 1950 onwards"
    check_year_ahead(errors, "hired_on", hired_on, today)


def starting_salary(
    employee_id: int, hired_on: date, amount: Decimal, currency: str, created_by: int
) -> dict[str, Any]:
    """The first salary record, as the repository saves it."""
    return {
        "employee_id": employee_id,
        "amount": amount,
        "currency_code": currency,
        "effective_on": hired_on,
        "reason": "Starting salary",
        "created_by": created_by,
    }


def _check_job(
    connection: Connection,
    errors: dict[str, str],
    department: int | None,
    title: int | None,
) -> None:
    if department and not employees.exists(connection, Department, department):
        errors["department"] = "Choose a department from the list"
    if title and not employees.exists(connection, JobTitle, title):
        errors["title"] = "Choose a job title from the list"


def add_employee(
    connection: Connection,
    *,
    code: str,
    name: str,
    country: str,
    department: int,
    title: int,
    hired_on: date,
    salary: str,
    created_by: int,
    today: date,
) -> EmployeeDetails:
    errors: dict[str, str] = {}
    code = check_code(errors, code)
    name = check_name(errors, name)
    _check_job(connection, errors, department, title)
    check_hire_date(errors, hired_on, today)
    currency = employees.find_country_currency(connection, country)
    if currency is None:
        errors["country"] = "Choose a country from the list"
    else:
        try:
            amount = parse_amount(salary, currency.minor_units)
        except ValueError as error:
            errors["salary"] = str(error)
    if errors or currency is None:
        raise InvalidFields(errors)

    employee_id = employees.add_employee(
        connection,
        {
            "employee_code": code,
            "full_name": name,
            "country_code": country,
            "department_id": department,
            "job_title_id": title,
            "hired_on": hired_on,
        },
    )
    if employee_id is None:
        raise Conflict("This code is already used")
    employees.add_salary(
        connection,
        starting_salary(employee_id, hired_on, amount, currency.code, created_by),
    )
    return get_employee(connection, employee_id, today)


def edit_employee(
    connection: Connection,
    employee_id: int,
    *,
    name: str | None,
    department: int | None,
    title: int | None,
    today: date,
) -> EmployeeDetails:
    """None leaves a value as it is."""
    get_employee(connection, employee_id, today)  # 404 comes before 422
    errors: dict[str, str] = {}
    if name is not None:
        name = check_name(errors, name)
    _check_job(connection, errors, department, title)
    if errors:
        raise InvalidFields(errors)

    values = {"full_name": name, "department_id": department, "job_title_id": title}
    changes = {column: value for column, value in values.items() if value is not None}
    if changes:
        employees.update_employee(connection, employee_id, changes)
    return get_employee(connection, employee_id, today)


def deactivate_employee(
    connection: Connection, employee_id: int, last_day: date, now: datetime
) -> EmployeeDetails:
    today = now.date()
    employee = get_employee(connection, employee_id, today)
    if last_day < employee.hired_on:
        raise InvalidFields({"deactivated_on": "This is before the hire date"})
    # In UTC it can still be yesterday for the user or the person leaving. So accept
    # any date that has begun somewhere on Earth. Salaries still follow the UTC date.
    if last_day > now.astimezone(EARLIEST_TIME_ZONE).date():
        raise InvalidFields({"deactivated_on": "This date is in the future"})
    if not employees.deactivate_employee(connection, employee_id, last_day):
        raise Conflict("This person has already left")
    return get_employee(connection, employee_id, today)
