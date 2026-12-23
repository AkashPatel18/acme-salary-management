"""The seed runs once for this file, in a transaction that is rolled back at the end."""

from collections import defaultdict
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from statistics import median
from typing import Any

import pytest
from sqlalchemy import Connection, Engine, Row, text

from app.models import Base
from app.seed import AS_OF, FIRST_NAMES, LAST_NAMES, round_to, seed

# Title, country, amount in local currency and in USD, for everyone now employed.
CURRENT_PAY = text("""
    SELECT DISTINCT ON (employee.id)
        job_title.name AS title, country_code AS country, amount,
        amount * usd_rate AS usd
    FROM employee
    JOIN job_title ON job_title.id = job_title_id
    JOIN salary_record ON employee_id = employee.id
    JOIN currency ON currency.code = currency_code
    WHERE deactivated_on IS NULL AND effective_on <= :today
    ORDER BY employee.id, effective_on DESC, salary_record.id DESC
""")


@pytest.fixture(scope="module")
def seeded(engine: Engine) -> Iterator[Connection]:
    with engine.connect() as connection:
        seed(connection)
        # If PostgreSQL measured the tables while they were empty, it would plan for
        # empty tables, and the checks below would take minutes instead of milliseconds.
        connection.execute(text("ANALYZE"))
        yield connection


@pytest.fixture(scope="module")
def pay_groups(seeded: Connection) -> dict[tuple[str, str], list[Row[Any]]]:
    groups = defaultdict(list)
    for row in seeded.execute(CURRENT_PAY, {"today": AS_OF}):
        groups[row.title, row.country].append(row)
    return groups


def count(connection: Connection, sql: str) -> int:
    return connection.execute(text(sql), {"as_of": AS_OF}).scalar_one()


def snapshot(connection: Connection) -> dict[str, list[Row[Any]]]:
    return {
        table.name: list(
            connection.execute(table.select().order_by(*table.primary_key))
        )
        for table in Base.metadata.sorted_tables
    }


def test_dates_are_relative_to_a_fixed_day_not_the_clock() -> None:
    assert AS_OF == date(2026, 12, 1)


def test_pay_is_rounded_half_up_to_the_step() -> None:
    assert round_to(Decimal(250), 100) == 300
    assert round_to(Decimal(249), 100) == 200


@pytest.mark.parametrize(
    "name", ["Diego Costa", "Marco Silva", "Theo Walsh", "Jia Tan"]
)
def test_names_of_known_public_figures_cannot_be_generated(name: str) -> None:
    first, last = name.split()

    assert first not in FIRST_NAMES or last not in LAST_NAMES


def test_there_are_exactly_10_000_employees(seeded: Connection) -> None:
    assert count(seeded, "SELECT count(*) FROM employee") == 10_000


def test_everyone_is_paid_from_the_day_they_were_hired(seeded: Connection) -> None:
    mismatches = """
        SELECT count(*) FROM employee WHERE hired_on IS DISTINCT FROM (
            SELECT min(effective_on) FROM salary_record
            WHERE employee_id = employee.id
        )
    """

    assert count(seeded, mismatches) == 0


def test_many_people_have_had_a_raise(seeded: Connection) -> None:
    raised = """
        SELECT count(DISTINCT employee_id)
        FROM salary_record JOIN employee ON employee.id = employee_id
        WHERE effective_on > hired_on
    """

    assert count(seeded, raised) > 5_000


def test_two_runs_from_empty_give_identical_data(seeded: Connection) -> None:
    first = snapshot(seeded)

    with seeded.begin_nested() as savepoint:
        tables = ", ".join(first)
        seeded.execute(text(f"TRUNCATE {tables}"))
        seed(seeded)
        second = snapshot(seeded)
        savepoint.rollback()

    assert first == second


def test_running_again_changes_nothing(seeded: Connection) -> None:
    before = snapshot(seeded)

    assert seed(seeded) == 0

    assert snapshot(seeded) == before


def test_new_rows_can_be_added_after_the_seed(seeded: Connection) -> None:
    """The seed sets ids itself, so the database must continue after them."""
    with seeded.begin_nested() as savepoint:
        new_id = count(
            seeded,
            """
            INSERT INTO employee (employee_code, full_name, country_code,
                department_id, job_title_id, hired_on)
            VALUES ('NEW', 'New Person', 'DE', 1, 1, '2026-01-01') RETURNING id
            """,
        )
        savepoint.rollback()

    assert new_id > 10_000


def test_pay_is_in_the_currency_of_the_employees_country(seeded: Connection) -> None:
    wrong_currency = """
        SELECT count(*) FROM salary_record
        JOIN employee ON employee.id = employee_id
        JOIN country ON country.code = country_code
        WHERE salary_record.currency_code <> country.currency_code
    """

    assert count(seeded, wrong_currency) == 0


def test_amounts_respect_the_minor_units_of_their_currency(seeded: Connection) -> None:
    too_precise = """
        SELECT count(*) FROM salary_record JOIN currency ON code = currency_code
        WHERE amount <> round(amount, minor_units)
    """
    yen = "SELECT count(*) FROM currency WHERE code = 'JPY' AND minor_units = 0"

    assert count(seeded, too_precise) == 0
    assert count(seeded, yen) == 1


def test_a_few_changes_are_planned_and_some_people_have_left(
    seeded: Connection,
) -> None:
    planned = "SELECT count(*) FROM salary_record WHERE effective_on > :as_of"
    left = "SELECT count(*) FROM employee WHERE deactivated_on <= :as_of"
    paid_after_leaving = """
        SELECT count(*) FROM salary_record JOIN employee ON employee.id = employee_id
        WHERE effective_on > deactivated_on
    """

    assert 10 <= count(seeded, planned) <= 200
    assert 100 <= count(seeded, left) <= 1_000
    assert count(seeded, paid_after_leaving) == 0


def test_every_title_and_country_has_enough_people_for_a_median(
    pay_groups: dict[tuple[str, str], list[Row[Any]]],
) -> None:
    assert min(len(rows) for rows in pay_groups.values()) >= 5


def test_pay_differs_by_country_and_by_title(
    pay_groups: dict[tuple[str, str], list[Row[Any]]],
) -> None:
    usd = {key: median(r.usd for r in rows) for key, rows in pay_groups.items()}
    countries = {country for _, country in usd}

    assert len({usd["Engineer", country] for country in countries}) == len(countries)
    assert usd["Engineer", "US"] > usd["Engineer", "IN"]
    for country in countries:
        assert 20_000 < usd["Engineer", country] < 200_000
        assert (
            usd["Engineer", country]
            < usd["Senior Engineer", country]
            < usd["Lead Engineer", country]
        )


def test_a_few_people_are_paid_far_from_their_median(
    pay_groups: dict[tuple[str, str], list[Row[Any]]],
) -> None:
    low = high = 0
    for rows in pay_groups.values():
        middle = median(r.amount for r in rows)
        low += sum(r.amount < middle * Decimal("0.8") for r in rows)
        high += sum(r.amount > middle * Decimal("1.2") for r in rows)

    assert 10 <= low <= 100
    assert 10 <= high <= 100
