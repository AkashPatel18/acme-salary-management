"""Rules for salary history. Records are only ever added, never changed or removed."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Literal

from sqlalchemy import Connection, Row

from app.repositories import employees
from app.services.employees import get_employee
from app.services.errors import Conflict, InvalidFields, NotFound
from app.services.money import Money, parse_amount, to_money
from app.services.rules import check_text, check_year_ahead

SalaryStatus = Literal["replaced", "not_applied", "planned", "current", "past"]


@dataclass(frozen=True)
class SalaryEntry:
    id: int
    salary: Money
    effective_on: date
    reason: str
    created_by: str | None  # None when it was imported
    created_at: datetime
    status: SalaryStatus


def _status(row: Row[*tuple[Any, ...]], replaced: bool, today: date) -> SalaryStatus:
    """The order matters: a planned change can also be replaced, for example."""
    if replaced:
        return "replaced"
    if row.deactivated_on and row.effective_on > row.deactivated_on:
        return "not_applied"
    if row.effective_on > today:
        return "planned"
    return "current" if row.is_current else "past"


def list_salaries(
    connection: Connection, employee_id: int, today: date
) -> list[SalaryEntry]:
    """Newest first."""
    get_employee(connection, employee_id, today)  # 404 if there is no such person
    entries: list[SalaryEntry] = []
    for row in employees.find_salaries(connection, employee_id, today):
        # Of the entries for one date, the last one entered comes first and wins.
        replaced = bool(entries) and entries[-1].effective_on == row.effective_on
        entries.append(
            SalaryEntry(
                id=row.id,
                salary=to_money(row.amount, row.currency_code, row.minor_units),
                effective_on=row.effective_on,
                reason=row.reason,
                created_by=row.created_by,
                created_at=row.created_at,
                status=_status(row, replaced, today),
            )
        )
    return entries


def add_salary(
    connection: Connection,
    employee_id: int,
    *,
    amount: str,
    effective_on: date,
    reason: str,
    created_by: int,
    today: date,
) -> SalaryEntry:
    employee = employees.lock_employee(connection, employee_id)
    if employee is None:
        raise NotFound("Employee not found")
    if employee.deactivated_on:
        raise Conflict("This person has already left")

    errors: dict[str, str] = {}
    try:
        exact_amount = parse_amount(amount, employee.minor_units)
    except ValueError as error:
        errors["amount"] = str(error)
    if effective_on < employee.hired_on:
        errors["effective_on"] = "This is before the hire date"
    check_year_ahead(errors, "effective_on", effective_on, today)
    reason = check_text(errors, "reason", reason, 200)
    if errors:
        raise InvalidFields(errors)

    salary_id = employees.add_salary(
        connection,
        {
            "employee_id": employee_id,
            "amount": exact_amount,
            "currency_code": employee.currency_code,
            "effective_on": effective_on,
            "reason": reason,
            "created_by": created_by,
        },
    )
    # Its status depends on the other records, so read it as part of the history.
    history = list_salaries(connection, employee_id, today)
    return next(entry for entry in history if entry.id == salary_id)
