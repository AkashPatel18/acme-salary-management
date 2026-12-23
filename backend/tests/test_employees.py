"""The employee list, against a few people added by each test and removed after it."""

from collections.abc import Callable, Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, insert, text

from app.main import create_app
from app.models import Employee, SalaryRecord
from app.repositories.accounts import User
from app.routes.dependencies import require_user
from app.services.money import Money, to_money
from app.settings import Settings
from tests.conftest import EMAIL, FakeClock

REFERENCE_ROWS = """
INSERT INTO currency (code, minor_units, usd_rate, rate_date) VALUES
    ('EUR', 2, 1.10, '2025-12-01'),
    ('JPY', 0, 0.0067, '2025-12-01');
INSERT INTO country (code, name, currency_code) VALUES
    ('JP', 'Japan', 'JPY'), ('DE', 'Germany', 'EUR');
INSERT INTO department (id, name) VALUES (1, 'Sales'), (2, 'Engineering');
INSERT INTO job_title (id, name) VALUES (1, 'Engineer'), (2, 'Accountant');
"""
TABLES = "salary_record employee country currency department job_title".split()

Hire = Callable[..., None]


@pytest.fixture
def app(engine: Engine, database_url: str, clock: FakeClock) -> Iterator[FastAPI]:
    """Signed in, without the slow password check. test_access.py covers sessions."""
    app = create_app(Settings(database_url=database_url, static_dir=Path()), clock)
    app.dependency_overrides[require_user] = lambda: User(1, EMAIL)
    with engine.begin() as connection:
        connection.execute(text(REFERENCE_ROWS))
    yield app
    with engine.begin() as connection:
        for table in TABLES:
            connection.execute(text(f"DELETE FROM {table}"))  # noqa: S608


@pytest.fixture
def api(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


@pytest.fixture
def hire(app: FastAPI, engine: Engine) -> Hire:
    """Add someone. Salaries are (first day, amount) pairs, in the order entered."""

    def hire(
        code: str,
        name: str = "Test Person",
        *,
        country: str = "DE",
        department: int = 1,
        title: int = 1,
        hired_on: str = "2020-01-01",
        left_on: str | None = None,
        salaries: tuple[tuple[str, str], ...] = (("2020-01-01", "50000"),),
    ) -> None:
        with engine.begin() as connection:
            employee_id = connection.scalar(
                insert(Employee).returning(Employee.id),
                {
                    "employee_code": code,
                    "full_name": name,
                    "country_code": country,
                    "department_id": department,
                    "job_title_id": title,
                    "hired_on": date.fromisoformat(hired_on),
                    "deactivated_on": left_on and date.fromisoformat(left_on),
                },
            )
            for effective_on, amount in salaries:
                connection.execute(
                    insert(SalaryRecord),
                    {
                        "employee_id": employee_id,
                        "amount": amount,
                        "currency_code": {"DE": "EUR", "JP": "JPY"}[country],
                        "effective_on": date.fromisoformat(effective_on),
                        "reason": "Test",
                    },
                )

    return hire


def get_page(api: TestClient, **params: str | int) -> dict[str, Any]:
    response = api.get("/api/employees", params=params)
    assert response.status_code == 200, response.text
    page: dict[str, Any] = response.json()
    return page


def codes(api: TestClient, **params: str | int) -> list[str]:
    return [item["code"] for item in get_page(api, **params)["items"]]


def test_reference_lists_the_choices_in_name_order(api: TestClient) -> None:
    response = api.get("/api/reference")

    assert response.status_code == 200
    assert response.json() == {
        "countries": [
            {"code": "DE", "name": "Germany", "currency": "EUR"},
            {"code": "JP", "name": "Japan", "currency": "JPY"},
        ],
        "departments": [{"id": 2, "name": "Engineering"}, {"id": 1, "name": "Sales"}],
        "titles": [{"id": 2, "name": "Accountant"}, {"id": 1, "name": "Engineer"}],
        "currencies": [
            {
                "code": "EUR",
                "minor_units": 2,
                "usd_rate": "1.100000",
                "rate_date": "2025-12-01",
            },
            {
                "code": "JPY",
                "minor_units": 0,
                "usd_rate": "0.006700",
                "rate_date": "2025-12-01",
            },
        ],
    }


def test_each_person_has_their_details_and_salary(api: TestClient, hire: Hire) -> None:
    hire("E1", "Ana Lang", salaries=(("2020-01-01", "85000"),))
    hire(
        "E2",
        "Kenji Ito",
        country="JP",
        department=2,
        title=2,
        hired_on="2021-04-01",
        left_on="2025-06-30",
        salaries=(("2021-04-01", "8250000"),),
    )

    page = get_page(api, status="all")

    assert all(isinstance(item.pop("id"), int) for item in page["items"])
    assert page == {
        "items": [
            {
                "code": "E1",
                "name": "Ana Lang",
                "country": "Germany",
                "department": "Sales",
                "title": "Engineer",
                "hired_on": "2020-01-01",
                "deactivated_on": None,
                "salary": {"amount": "85000.00", "currency": "EUR"},
            },
            {
                "code": "E2",
                "name": "Kenji Ito",
                "country": "Japan",
                "department": "Engineering",
                "title": "Accountant",
                "hired_on": "2021-04-01",
                "deactivated_on": "2025-06-30",
                "salary": {"amount": "8250000", "currency": "JPY"},
            },
        ],
        "total": 2,
        "page": 1,
        "page_size": 25,
    }


def test_current_salary_is_the_latest_that_has_started(
    api: TestClient, hire: Hire, clock: FakeClock
) -> None:
    today, tomorrow = "2026-01-05", "2026-01-06"
    hire("E1", salaries=((today, "300"), ("2024-01-01", "200"), (tomorrow, "400")))
    hire("E2", salaries=(("2024-01-01", "999"), ("2024-01-01", "500")))
    hire("E3", salaries=((tomorrow, "600"),))

    def salaries() -> list[str | None]:
        items = get_page(api, sort="code")["items"]
        return [item["salary"] and item["salary"]["amount"] for item in items]

    assert salaries() == ["300.00", "500.00", None]
    clock.advance(days=1)
    assert salaries() == ["400.00", "500.00", "600.00"]


@pytest.mark.parametrize(
    ("q", "found"),
    [
        ("ana", ["E10", "E20"]),
        ("ANA L", ["E10"]),
        ("e2", ["E20"]),
        ("  lang ", ["E10"]),
        ("%", ["X%1"]),
        ("_", ["X_2"]),
        ("\\", ["X\\3"]),
        ("/", []),
        ("nobody", []),
    ],
)
def test_search_matches_part_of_a_name_or_code_literally(
    api: TestClient, hire: Hire, q: str, found: list[str]
) -> None:
    hire("E10", "Ana Lang")
    hire("E20", "Mariana Koh")
    for code in ("X%1", "X_2", "X\\3"):
        hire(code, "Zed")

    assert codes(api, q=q, sort="code") == found


def test_filters_work_alone_and_together(api: TestClient, hire: Hire) -> None:
    hire("E1", "Ana")
    hire("E2", "Ana", country="JP")
    hire("E3", "Ana", department=2)
    hire("E4", "Ana", title=2)
    hire("E5", "Bo")
    hire("E6", "Ana", left_on="2025-01-01")

    assert codes(api) == ["E1", "E2", "E3", "E4", "E5"]
    assert codes(api, status="inactive") == ["E6"]
    assert codes(api, status="all", sort="code") == ["E1", "E2", "E3", "E4", "E5", "E6"]
    assert codes(api, country="JP") == ["E2"]
    assert codes(api, department=2) == ["E3"]
    assert codes(api, title=2) == ["E4"]
    together = get_page(api, q="ana", country="DE", department=1, title=1)
    assert [item["code"] for item in together["items"]] == ["E1"]
    assert together["total"] == 1


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("name", ["E3", "E1", "E2", "E4"]),
        ("-name", ["E4", "E2", "E1", "E3"]),
        ("code", ["E1", "E2", "E3", "E4"]),
        ("-code", ["E4", "E3", "E2", "E1"]),
        ("hired_on", ["E2", "E3", "E1", "E4"]),
        ("-hired_on", ["E4", "E1", "E3", "E2"]),
        # In USD: E1 67, E3 110, E2 6,700. Nobody knows E4's yet, so they come last.
        ("salary", ["E1", "E3", "E2", "E4"]),
        ("-salary", ["E2", "E3", "E1", "E4"]),
    ],
)
def test_sorting(api: TestClient, hire: Hire, sort: str, expected: list[str]) -> None:
    start = "2020-01-01"
    hire("E1", "Bo", country="JP", hired_on="2022-01-01", salaries=((start, "10000"),))
    hire(
        "E2", "Cy", country="JP", hired_on="2020-01-01", salaries=((start, "1000000"),)
    )
    hire("E3", "Al", hired_on="2021-01-01", salaries=((start, "100"),))
    hire("E4", "Di", hired_on="2023-01-01", salaries=(("2027-01-01", "1"),))

    assert codes(api, sort=sort) == expected


@pytest.mark.parametrize("sort", ["name", "-name", "hired_on", "salary", "-salary"])
def test_pages_never_overlap_or_skip_people_who_tie(
    api: TestClient, hire: Hire, sort: str
) -> None:
    everyone = [f"E{number}" for number in range(7)]
    for code in everyone:
        hire(code)

    pages = [codes(api, sort=sort, page_size=3, page=page) for page in (1, 2, 3)]

    assert [len(page) for page in pages] == [3, 3, 1]
    assert sum(pages, []) == everyone


def test_money_is_rounded_half_up_to_the_minor_unit() -> None:
    assert to_money(Decimal("100.50"), "JPY", 0) == Money(Decimal("101"), "JPY")
    assert to_money(Decimal("100.5"), "EUR", 2) == Money(Decimal("100.50"), "EUR")


def test_a_page_past_the_end_is_empty_with_the_true_total(
    api: TestClient, hire: Hire
) -> None:
    hire("E1")

    assert get_page(api, page=1_000_000, page_size=100) == {
        "items": [],
        "total": 1,
        "page": 1_000_000,
        "page_size": 100,
    }


@pytest.mark.parametrize(
    "query",
    [
        "sort=password",
        "sort=--name",
        "status=retired",
        "page=0",
        "page=x",
        "page=99999999999999999999",
        "page_size=0",
        "page_size=101",
        "department=99999999999",
        "title=x",
        "q=%00",
        "q=" + "a" * 101,
        "q=%ED%A0%80",  # half a character, which is not valid text
        "country=%00",
    ],
)
def test_invalid_input_is_422(api: TestClient, query: str) -> None:
    assert api.get(f"/api/employees?{query}").status_code == 422


def test_the_number_of_queries_does_not_grow_with_the_page(
    app: FastAPI, api: TestClient, hire: Hire
) -> None:
    for number in range(6):
        hire(f"E{number}")
    queries: list[str] = []

    @event.listens_for(app.state.engine, "before_cursor_execute")
    def record(_connection: Any, _cursor: Any, sql: str, *_: Any) -> None:
        queries.append(sql)

    counts = []
    for page_size in (1, 6):
        queries.clear()
        assert len(codes(api, page_size=page_size)) == page_size
        counts.append(len(queries))

    assert counts == [2, 2]  # the total, and the page itself
