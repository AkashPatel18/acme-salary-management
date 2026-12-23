"""Employees from a CSV file. Each row follows the rules for adding one employee.

The file holds names and salaries, so no message here may repeat anything from it."""

import csv
import io
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, NamedTuple

from sqlalchemy import Connection

from app.repositories import employees
from app.services.employees import (
    check_code,
    check_hire_date,
    check_name,
    starting_salary,
)
from app.services.errors import Conflict, InvalidFields
from app.services.money import Money, parse_amount, to_money
from app.services.rules import ISO_DATE, tidy

COLUMNS = ["code", "name", "country", "department", "title", "hired_on", "salary"]
MOST_ROWS = 1000


@dataclass(frozen=True)
class ValidRow:
    line: int
    code: str
    name: str
    country: str  # its code
    department: str
    title: str
    hired_on: date
    salary: Money


@dataclass(frozen=True)
class InvalidRow:
    line: int
    code: str  # as in the file, to find the row where Excel numbers the lines otherwise
    errors: dict[str, str]  # by column, or under "row" for the row as a whole


@dataclass(frozen=True)
class Preview:
    valid: list[ValidRow]
    invalid: list[InvalidRow]


@dataclass(frozen=True)
class Import:
    added: int
    invalid: list[InvalidRow]


def _unreadable(reason: str) -> InvalidFields:
    return InvalidFields({"csv": reason})


def _read_records(text: str) -> Iterator[tuple[int, list[str]]]:
    """Each record that is not blank, with the line it starts on."""
    text = text.removeprefix("\ufeff")  # Excel starts UTF-8 files with this mark
    header = "".join(text.strip().splitlines()[:1])
    # Excel separates with ; in countries that write a comma in decimal numbers. None of
    # the column names holds one, so the header shows which it is.
    separator = ";" if ";" in header else ","
    # newline="" keeps line breaks as they are, which the csv module asks for. strict
    # refuses a quote that is never closed, which would swallow the rest of the file.
    # Without skipinitialspace, quotes after a space would become part of the value.
    reader = csv.reader(
        io.StringIO(text, newline=""),
        delimiter=separator,
        skipinitialspace=True,
        strict=True,
    )
    while True:
        line = reader.line_num + 1  # a quoted value can continue on more lines
        try:
            cells = next(reader, None)
        except csv.Error:
            raise _unreadable(
                f"The row on line {line} cannot be read. Check its quotes"
            ) from None
        if cells is None:
            return
        if any(cell.strip() for cell in cells):
            yield line, [cell.strip() for cell in cells]


def _check_header(header: list[str]) -> None:
    if "" in header:
        raise _unreadable("A column has no name. Name it or remove it")
    if set(header) - set(COLUMNS):
        raise _unreadable(
            f"A column name is not known. Use only these: {', '.join(COLUMNS)}"
        )
    if missing := [column for column in COLUMNS if column not in header]:
        raise _unreadable(f"These columns are missing: {', '.join(missing)}")
    if len(header) > len(COLUMNS):
        raise _unreadable("A column appears more than once")


def _read_file(text: str) -> tuple[list[str], list[tuple[int, list[str]]]]:
    records = _read_records(text)
    _, header = next(records, (0, []))
    if not header:
        raise _unreadable("The file is empty")
    header = [name.lower() for name in header]
    _check_header(header)
    rows: list[tuple[int, list[str]]] = []
    for record in records:
        if len(rows) == MOST_ROWS:
            raise _unreadable(f"Use at most {MOST_ROWS:,} rows in one file")
        rows.append(record)
    if not rows:
        raise _unreadable("There are no employees below the column names")
    return header, rows


class Reference(NamedTuple):
    """What rows are compared with, loaded once for the whole file."""

    currencies: dict[str, tuple[str, int]]  # by country: its code and decimal places
    departments: dict[str, tuple[int, str]]  # by name as in _key: id and name
    titles: dict[str, tuple[int, str]]


def _key(name: str) -> str:
    return tidy(name).casefold()


def _load_reference(connection: Connection) -> Reference:
    places = {
        currency.code: currency.minor_units
        for currency in employees.list_currencies(connection)
    }
    return Reference(
        currencies={
            country.code: (country.currency, places[country.currency])
            for country in employees.list_countries(connection)
        },
        departments={
            _key(name): (row_id, name)
            for row_id, name in employees.list_departments(connection)
        },
        titles={
            _key(name): (row_id, name)
            for row_id, name in employees.list_titles(connection)
        },
    )


class _Person(NamedTuple):
    shown: ValidRow
    values: dict[str, Any]  # as the repository saves them


def _parse_date(errors: dict[str, str], text: str, today: date) -> date | None:
    if not ISO_DATE.fullmatch(text):
        errors["hired_on"] = "Enter a date as YYYY-MM-DD"
        return None
    try:
        hired_on = date.fromisoformat(text)
    except ValueError:
        errors["hired_on"] = "This date does not exist"
        return None
    check_hire_date(errors, hired_on, today)
    return hired_on


def _check_row(
    errors: dict[str, str],
    line: int,
    row: dict[str, str],
    reference: Reference,
    today: date,
) -> _Person | None:
    """None if there are errors."""
    code = check_code(errors, row["code"])
    name = check_name(errors, row["name"])
    country = row["country"].upper()
    currency = reference.currencies.get(country)
    if currency is None:
        errors["country"] = "Enter the code of a country in the app, such as DE"
    department = reference.departments.get(_key(row["department"]))
    if department is None:
        errors["department"] = "There is no department with this name"
    title = reference.titles.get(_key(row["title"]))
    if title is None:
        errors["title"] = "There is no job title with this name"
    hired_on = _parse_date(errors, row["hired_on"], today)
    amount = Decimal(0)
    if currency:  # it decides how many decimals are allowed
        try:
            amount = parse_amount(row["salary"], currency[1])
        except ValueError as error:
            errors["salary"] = str(error)
    if errors or not (hired_on and department and title and currency):
        return None

    return _Person(
        shown=ValidRow(
            line=line,
            code=code,
            name=name,
            country=country,
            department=department[1],
            title=title[1],
            hired_on=hired_on,
            salary=to_money(amount, *currency),
        ),
        values={
            "employee_code": code,
            "full_name": name,
            "country_code": country,
            "department_id": department[0],
            "job_title_id": title[0],
            "hired_on": hired_on,
        },
    )


def _check(
    connection: Connection, text: str, today: date
) -> tuple[list[_Person], list[InvalidRow]]:
    header, rows = _read_file(text)
    reference = _load_reference(connection)
    people: dict[int, _Person | None] = {}  # by line, like the errors
    errors: dict[int, dict[str, str]] = {}
    codes: dict[int, str] = {}  # as in the file
    first_line: dict[str, int] = {}  # by code

    for line, cells in rows:
        found = errors[line] = {}
        if len(cells) != len(header):
            values = "1 value" if len(cells) == 1 else f"{len(cells)} values"
            found["row"] = f"This row has {values} instead of {len(header)}"
            continue
        row = dict(zip(header, cells, strict=True))
        codes[line] = row["code"][:20]
        people[line] = _check_row(found, line, row, reference, today)
        if "code" not in found:
            # Even if the row has other problems: once they are fixed, the codes clash.
            first = first_line.setdefault(check_code({}, row["code"]), line)
            if first != line:
                found["code"] = f"The same code as on line {first}"

    for code in employees.find_used_codes(connection, first_line):
        errors[first_line[code]]["code"] = "This code is already used"
    return (
        [person for line, person in people.items() if person and not errors[line]],
        [
            InvalidRow(line, codes.get(line, ""), found)
            for line, found in errors.items()
            if found
        ],
    )


def check_file(connection: Connection, text: str, today: date) -> Preview:
    """What an import would do. Saves nothing."""
    people, problems = _check(connection, text, today)
    return Preview([person.shown for person in people], problems)


def import_file(
    connection: Connection, text: str, *, created_by: int, today: date
) -> Import:
    """Checks the file again, because the data can have changed since the preview."""
    people, problems = _check(connection, text, today)
    if people:
        ids = employees.add_employees(connection, [person.values for person in people])
        if len(ids) < len(people):
            # The transaction of the request is undone, so nobody has been added.
            raise Conflict("Somebody else has just used a code from this file")
        employees.add_salaries(
            connection,
            [
                starting_salary(
                    ids[shown.code],
                    shown.hired_on,
                    shown.salary.amount,
                    shown.salary.currency,
                    created_by,
                )
                for shown, _ in people
            ],
        )
    return Import(added=len(people), invalid=problems)
