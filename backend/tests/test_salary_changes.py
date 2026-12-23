"""One employee's salary history, and changes to it. Today is 5 January 2026."""

import json
import logging
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, text

from app.repositories.accounts import User
from app.routes.dependencies import require_user
from app.services import salaries
from tests.conftest import EMAIL, FakeClock, Hire
from tests.helpers import invalid_fields, wait_for_blocked_requests
from tests.test_access import protected_endpoints

RAISE = {"amount": "61000.50", "effective_on": "2026-01-05", "reason": "Promotion"}


def path_of(employee_id: int) -> str:
    return f"/api/employees/{employee_id}/salaries"


def history(api: TestClient, employee_id: int) -> list[dict[str, Any]]:
    response = api.get(path_of(employee_id))
    assert response.status_code == 200, response.text
    assert response.json().keys() == {"items"}
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def add(api: TestClient, employee_id: int, **changes: str) -> dict[str, Any]:
    response = api.post(path_of(employee_id), json=RAISE | changes)
    assert response.status_code == 201, response.text
    item: dict[str, Any] = response.json()
    return item


def amounts_and_statuses(api: TestClient, employee_id: int) -> list[tuple[str, str]]:
    return [
        (item["salary"]["amount"], item["status"]) for item in history(api, employee_id)
    ]


def shown_salaries(api: TestClient, employee_id: int) -> list[str]:
    """The current salary on the employee's page, and in the list."""
    page = api.get(f"/api/employees/{employee_id}").json()
    listed = api.get("/api/employees").json()["items"]
    in_list = next(person for person in listed if person["id"] == employee_id)
    return [person["salary"]["amount"] for person in (page, in_list)]


def saved_records(engine: Engine) -> list[tuple[Any, ...]]:
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT * FROM salary_record ORDER BY id"))
        return [tuple(row) for row in rows]


def test_a_change_is_recorded_with_its_author_and_the_countrys_currency(
    app: FastAPI, api: TestClient, hire: Hire, engine: Engine
) -> None:
    hire("E1", "Someone Else")
    employee_id = hire("E2", country="JP", salaries=(("2020-01-01", "8000000"),))
    with engine.begin() as connection:
        connection.execute(
            text("INSERT INTO app_user VALUES (2, 'second@acme.example', '')")
        )
    app.dependency_overrides[require_user] = lambda: User(2, "second@acme.example")

    added = add(api, employee_id, amount=" 8250000 ")

    assert datetime.fromisoformat(added["created_at"]).tzinfo is not None
    assert added == {
        "id": added["id"],
        "salary": {"amount": "8250000", "currency": "JPY"},
        "effective_on": "2026-01-05",
        "reason": "Promotion",
        "created_by": "second@acme.example",
        "created_at": added["created_at"],
        "status": "current",
    }
    newest, imported = history(api, employee_id)
    assert newest == added
    assert imported["created_by"] is None
    assert imported["salary"] == {"amount": "8000000", "currency": "JPY"}


@pytest.mark.parametrize(
    ("dates", "entered", "expected"),
    [
        pytest.param(
            {},
            # Not in date order, because a change can be backdated.
            "2022-01-01 2022-01-01 2026-01-06 2026-01-06 2026-01-05 2020-01-01",
            "4 planned, 3 replaced, 5 current, 2 past, 1 replaced, 6 past",
            id="active",
        ),
        pytest.param(
            {"left_on": "2025-06-30"},
            "2020-01-01 2025-06-30 2025-07-01 2025-07-01 2026-03-01",
            "5 not_applied, 4 not_applied, 3 replaced, 2 current, 1 past",
            id="left",
        ),
        pytest.param(
            # Possible because the day begins earlier in the east than in UTC.
            {"left_on": "2026-01-06"},
            "2020-01-01 2026-01-06 2026-01-07",
            "3 not_applied, 2 planned, 1 current",
            id="leaves tomorrow",
        ),
        pytest.param(
            {"hired_on": "2026-02-01"}, "2026-02-01", "1 planned", id="not started"
        ),
    ],
)
def test_history_is_newest_first_and_says_what_became_of_each_record(
    api: TestClient, hire: Hire, dates: dict[str, str], entered: str, expected: str
) -> None:
    """Each amount is the record's place in the order of entry."""
    salaries = tuple((day, str(n)) for n, day in enumerate(entered.split(), start=1))
    employee_id = hire("E1", salaries=salaries, **dates)

    items = history(api, employee_id)

    shown = [f"{float(i['salary']['amount']):.0f} {i['status']}" for i in items]
    assert ", ".join(shown) == expected


def test_a_planned_change_counts_from_its_date_and_not_before(
    api: TestClient, hire: Hire, clock: FakeClock
) -> None:
    employee_id = hire("E1")

    assert add(api, employee_id, effective_on="2026-01-06")["status"] == "planned"
    assert shown_salaries(api, employee_id) == ["50000.00"] * 2

    clock.advance(days=1)

    assert shown_salaries(api, employee_id) == ["61000.50"] * 2
    assert amounts_and_statuses(api, employee_id) == [
        ("61000.50", "current"),
        ("50000.00", "past"),
    ]


def test_a_backdated_change_does_not_displace_a_later_one(
    api: TestClient, hire: Hire
) -> None:
    employee_id = hire("E1", salaries=(("2020-01-01", "100"), ("2025-09-01", "300")))

    assert add(api, employee_id, effective_on="2025-06-01")["status"] == "past"

    assert shown_salaries(api, employee_id) == ["300.00"] * 2


def test_a_correction_on_the_hire_date_wins_and_the_original_is_kept_unchanged(
    api: TestClient, hire: Hire, engine: Engine
) -> None:
    employee_id = hire("E1")
    before = saved_records(engine)

    add(api, employee_id, effective_on="2020-01-01")

    assert shown_salaries(api, employee_id) == ["61000.50"] * 2
    assert amounts_and_statuses(api, employee_id) == [
        ("61000.50", "current"),
        ("50000.00", "replaced"),
    ]
    assert saved_records(engine)[:-1] == before


def test_salary_records_can_only_be_read_and_added_and_only_with_a_session(
    app: FastAPI,
) -> None:
    """test_access.py then proves that each of these answers 401 without a session."""
    endpoints = {key for key in protected_endpoints(app) if "salar" in key[1]}

    path = "/api/employees/{employee_id}/salaries"
    assert endpoints == {("GET", path), ("POST", path)}


@pytest.mark.parametrize(
    ("today", "last_day", "too_late"),
    [
        ("2026-01-05", "2027-01-05", "2027-01-06"),
        ("2028-02-29", "2029-02-28", "2029-03-01"),  # 29 February 2029 does not exist
    ],
)
def test_a_change_can_be_planned_up_to_a_year_ahead(
    api: TestClient,
    hire: Hire,
    clock: FakeClock,
    today: str,
    last_day: str,
    too_late: str,
) -> None:
    clock.now = datetime.fromisoformat(today).replace(tzinfo=UTC)
    employee_id = hire("E1")

    refused = api.post(path_of(employee_id), json=RAISE | {"effective_on": too_late})

    assert invalid_fields(refused) == ["effective_on"]
    assert add(api, employee_id, effective_on=last_day)["status"] == "planned"


def test_a_reason_is_tidied_before_its_length_is_checked(
    api: TestClient, hire: Hire
) -> None:
    typed = "e\u0308" * 200  # an e and a separate accent, which become one character

    added = add(api, hire("E1"), reason=f" {typed}\t")

    assert added["reason"] == "\u00eb" * 200


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("amount", "0"),
        ("amount", "-731"),
        ("amount", "731.555"),
        ("amount", "73,100"),
        ("amount", 73100),
        ("effective_on", "2019-12-31"),  # the day before they were hired
        ("effective_on", "9999-12-31"),
        ("effective_on", "2025-02-30"),
        ("effective_on", 1740787200),  # 1 March 2025, in seconds
        ("reason", " \t "),
        ("reason", "Q" * 201),
        ("reason", "Zed\nQuux"),
        ("reason", "Zed\x00Quux"),
        ("reason", "Zed\ud800Quux"),
        ("reason", "Zed\u202eQuux"),  # shows the rest of the page backwards
        ("reason", None),
        ("currency", "USD"),
        ("created_by", 987654),
    ],
)
def test_an_invalid_field_is_named_and_its_value_is_not_repeated(
    api: TestClient,
    hire: Hire,
    engine: Engine,
    caplog: pytest.LogCaptureFixture,
    field: str,
    value: Any,
) -> None:
    employee_id = hire("E1")

    # Python's own JSON, because the client refuses to send half a character.
    with caplog.at_level(logging.DEBUG):
        response = api.post(
            path_of(employee_id),
            content=json.dumps(RAISE | {field: value}),
            headers={"content-type": "application/json"},
        )

    assert invalid_fields(response) == [field]
    if len(str(value).strip()) > 2:
        assert str(value) not in response.text + caplog.text
    assert len(saved_records(engine)) == 1


def test_all_invalid_fields_are_reported_together(api: TestClient, hire: Hire) -> None:
    path = path_of(hire("E1", country="JP"))
    bad = {"amount": "8250000.5", "effective_on": "2019-12-31", "reason": ""}

    response = api.post(path, json=bad)

    assert sorted(invalid_fields(response)) == sorted(bad)


def test_someone_who_has_left_cannot_be_given_a_change(
    api: TestClient, hire: Hire, engine: Engine
) -> None:
    employee_id = hire("E1", left_on="2025-06-30")

    response = api.post(
        path_of(employee_id), json=RAISE | {"effective_on": "2025-06-01"}
    )

    assert response.status_code == 409
    assert isinstance(response.json()["detail"], str)
    assert len(saved_records(engine)) == 1


@pytest.mark.parametrize(("method", "body"), [("GET", None), ("POST", RAISE)])
def test_an_unknown_employee_is_404(api: TestClient, method: str, body: Any) -> None:
    response = api.request(method, path_of(999999), json=body)

    assert response.status_code == 404
    assert response.json() == {"detail": "Employee not found"}


def test_a_change_waits_for_a_simultaneous_deactivation_and_is_then_refused(
    api: TestClient, hire: Hire, engine: Engine
) -> None:
    """The deactivation has been sent but not finished, so no check can see it yet."""
    employee_id = hire("E1")
    deactivate = text("UPDATE employee SET deactivated_on = '2026-01-05'")
    with ThreadPoolExecutor() as threads, engine.connect() as other:
        other.execute(deactivate)
        answer = threads.submit(api.post, path_of(employee_id), json=RAISE)
        wait_for_blocked_requests(engine, 1)
        other.commit()

        assert answer.result(timeout=5).status_code == 409
    assert len(saved_records(engine)) == 1


def test_a_change_waits_for_another_one_and_takes_it_into_account(
    api: TestClient, hire: Hire, engine: Engine
) -> None:
    employee_id = hire("E1")
    day = date(2026, 1, 5)
    with ThreadPoolExecutor() as threads, engine.connect() as other:
        first = salaries.add_salary(
            other,
            employee_id,
            amount="60000",
            effective_on=day,
            reason="Promotion",
            created_by=1,
            today=day,
        )
        answer = threads.submit(add, api, employee_id)
        wait_for_blocked_requests(engine, 1)
        other.commit()

        assert answer.result(timeout=5)["status"] == "current"
    assert first.status == "current"  # it was, until the second one
    assert amounts_and_statuses(api, employee_id) == [
        ("61000.50", "current"),
        ("60000.00", "replaced"),
        ("50000.00", "past"),
    ]


def test_the_number_of_queries_does_not_grow_with_the_history(
    app: FastAPI, api: TestClient, hire: Hire, engine: Engine
) -> None:
    short = hire("E1")
    long = hire("E2", salaries=tuple((f"202{n}-01-01", "100") for n in range(6)))
    with engine.begin() as connection:  # authors must not be looked up one by one
        connection.execute(text("UPDATE salary_record SET created_by = 1"))
    queries: list[str] = []

    @event.listens_for(app.state.engine, "before_cursor_execute")
    def record(_connection: Any, _cursor: Any, sql: str, *_: Any) -> None:
        queries.append(sql)

    counts = []
    for employee_id, length in ((short, 1), (long, 6)):
        queries.clear()
        items = history(api, employee_id)
        assert [item["created_by"] for item in items] == [EMAIL] * length
        counts.append(len(queries))

    assert counts[0] == counts[1]


@pytest.fixture
def refuse_61000_50(app: FastAPI, engine: Engine) -> Iterator[None]:
    """Makes the database refuse one amount, and quote the whole row in its error."""
    table = "ALTER TABLE salary_record"
    with engine.begin() as connection:
        connection.execute(
            text(f"{table} ADD CONSTRAINT refused CHECK (amount <> 61000.50)")
        )
    yield
    with engine.begin() as connection:
        connection.execute(text(f"{table} DROP CONSTRAINT refused"))


def test_amounts_and_reasons_are_never_logged(
    api: TestClient,
    hire: Hire,
    refuse_61000_50: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    employee_id = hire("E1")

    with caplog.at_level(logging.DEBUG):
        add(api, employee_id, amount="62000.75")
        failed = api.post(path_of(employee_id), json=RAISE)

    assert failed.status_code == 500
    assert failed.json() == {"detail": "Something went wrong"}
    assert "CheckViolation" in caplog.text  # so the log did receive the error
    for secret in ("62000.75", "61000.5", "Promotion"):
        assert secret not in caplog.text
