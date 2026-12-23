"""One employee: view, add, edit and deactivate. Today is 5 January 2026."""

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, insert, text

from app.models import Employee
from app.repositories import employees as repository
from tests.conftest import FakeClock, Hire

NEW: dict[str, Any] = {
    "code": "E7",
    "name": "Ana Lang",
    "country": "DE",
    "department": 1,
    "title": 2,
    "hired_on": "2025-03-01",
    "salary": "85000.50",
}


def invalid_fields(response: Any) -> list[str]:
    """The fields named by a 422, after checking that it has the one agreed shape."""
    assert response.status_code == 422, response.text
    errors = response.json()["detail"]
    assert all(error.keys() == {"type", "loc", "msg"} for error in errors)
    return [error["loc"][1] for error in errors]


def count_employees(engine: Engine) -> int:
    with engine.connect() as connection:
        return connection.execute(text("SELECT count(*) FROM employee")).scalar_one()


def wait_for_blocked_requests(engine: Engine, number: int) -> None:
    """Return once this many requests are waiting for a lock in the test database."""
    blocked = text(
        "SELECT count(*) FROM pg_stat_activity"
        " WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        with engine.connect() as connection:  # a new transaction, to see fresh numbers
            if connection.scalar(blocked) == number:
                return
    pytest.fail(f"{number} requests should have been waiting for a lock")


def test_a_leaver_never_gets_a_raise_planned_for_after_they_left(
    api: TestClient, hire: Hire
) -> None:
    employee_id = hire(
        "E1",
        left_on="2025-06-30",
        salaries=(("2020-01-01", "100"), ("2025-06-30", "150"), ("2025-07-01", "200")),
    )

    listed = api.get("/api/employees", params={"status": "all"}).json()["items"]

    assert [person["salary"]["amount"] for person in listed] == ["150.00"]
    assert api.get(f"/api/employees/{employee_id}").json()["salary"] == {
        "amount": "150.00",
        "currency": "EUR",
    }


def test_one_employee_has_the_ids_that_an_edit_form_needs(
    api: TestClient, hire: Hire
) -> None:
    hire("E1", "Someone Else")
    employee_id = hire("E2", "Ana Lang", department=2, title=1)

    response = api.get(f"/api/employees/{employee_id}")

    assert response.status_code == 200
    assert response.json() == {
        "id": employee_id,
        "code": "E2",
        "name": "Ana Lang",
        "country": "Germany",
        "department": "Engineering",
        "title": "Engineer",
        "hired_on": "2020-01-01",
        "deactivated_on": None,
        "salary": {"amount": "50000.00", "currency": "EUR"},
        "department_id": 2,
        "title_id": 1,
    }


def test_adding_someone_records_their_starting_salary(
    api: TestClient, connection: Connection
) -> None:
    response = api.post("/api/employees", json=NEW)

    assert response.status_code == 201, response.text
    added = response.json()
    assert (added["code"], added["name"]) == ("E7", "Ana Lang")
    assert (added["department"], added["title"]) == ("Sales", "Accountant")
    assert added["salary"] == {"amount": "85000.50", "currency": "EUR"}
    assert api.get(f"/api/employees/{added['id']}").json() == added
    records = connection.execute(
        text(
            "SELECT employee_id, amount::text, currency_code, effective_on::text,"
            " reason, created_by FROM salary_record"
        )
    )
    assert [tuple(record) for record in records] == [
        (added["id"], "85000.50", "EUR", "2025-03-01", "Starting salary", 1)
    ]


def test_name_and_code_are_tidied(api: TestClient) -> None:
    added = api.post(
        "/api/employees", json=NEW | {"code": " e7a ", "name": "  Zoë O'Neil\t"}
    ).json()

    assert (added["code"], added["name"]) == ("E7A", "Zoë O'Neil")


@pytest.mark.parametrize(
    ("typed", "saved"),
    [
        ("Zoe\u0308", "Zo\u00eb"),  # e and a separate accent become one character
        ("علی\u200cرضا", "علی\u200cرضا"),  # Persian needs the non-joiner
        ("ක්\u200dය", "ක්\u200dය"),  # and Sinhala the joiner
    ],
)
def test_names_are_saved_in_one_spelling_that_search_finds(
    api: TestClient, typed: str, saved: str
) -> None:
    added = api.post("/api/employees", json=NEW | {"name": typed}).json()

    assert added["name"] == saved
    for q in (typed, saved):
        assert api.get("/api/employees", params={"q": q}).json()["total"] == 1


def test_someone_can_be_hired_up_to_a_year_ahead(api: TestClient) -> None:
    response = api.post("/api/employees", json=NEW | {"hired_on": "2027-01-05"})

    assert response.status_code == 201


def test_someone_can_be_added_before_their_first_day(
    api: TestClient, clock: FakeClock
) -> None:
    added = api.post("/api/employees", json=NEW | {"hired_on": "2026-01-06"}).json()
    assert added["salary"] is None

    clock.advance(days=1)

    assert api.get(f"/api/employees/{added['id']}").json()["salary"] is not None


@pytest.mark.parametrize(
    ("country", "salary", "saved"),
    [
        ("DE", "0.01", "0.01"),
        ("DE", " 999999999999.99 ", "999999999999.99"),
        ("JP", "8250000", "8250000"),
    ],
)
def test_salary_is_saved_exactly(
    api: TestClient, country: str, salary: str, saved: str
) -> None:
    response = api.post(
        "/api/employees", json=NEW | {"country": country, "salary": salary}
    )

    assert response.json()["salary"]["amount"] == saved


@pytest.mark.parametrize(
    ("field", "value"),
    [
        *(
            ("salary", salary)
            for salary in (
                "0",
                "0.00",
                "-731",
                "731.555",
                "731.550",
                "1000000000000",
                "7e3",
                "NaN",
                "Infinity",
                "73,100",
                "٧٣١",  # digits, but not the ones PostgreSQL or a payslip would use
                "",
                73100,
                None,
            )
        ),
        ("name", " \t "),
        ("name", "Zed\x00Quux"),
        ("name", "Zed\nQuux"),
        ("name", "Zed\ud800Quux"),
        ("name", "Zed\ufffdQuux"),
        ("name", "Zed\u202eQuux"),  # shows the rest of the page backwards
        ("name", "Zed\u200bQuux"),  # a space with no width
        ("name", "Quux" * 26),
        ("code", " "),
        ("code", "Zed\x00Q"),
        ("code", "É731"),
        ("code", "eß1"),  # in upper case this would be ESS1
        ("code", "Q" * 21),
        ("country", "XX"),
        ("country", "\x00"),
        ("country", "\ud800"),
        ("department", 731),
        ("department", 99999999999),
        ("department", "1"),
        ("department", True),
        ("title", 731),
        ("title", "1"),
        ("hired_on", "1949-12-31"),
        ("hired_on", "2027-01-06"),  # more than a year away
        ("hired_on", "731"),
        ("hired_on", 1740787200),  # 1 March 2025, in seconds
        ("hired_on", "1740787200"),
        ("hired_on", "2025-03-01T00:00:00"),
        ("hired_on", "2025-02-30"),
        ("password", "hunter2"),
    ],
)
def test_an_invalid_field_is_named_and_its_value_is_not_repeated(
    api: TestClient,
    engine: Engine,
    caplog: pytest.LogCaptureFixture,
    field: str,
    value: Any,
) -> None:
    # Python's own JSON, because the client refuses to send half a character.
    response = api.post(
        "/api/employees",
        content=json.dumps(NEW | {field: value}),
        headers={"content-type": "application/json"},
    )

    assert invalid_fields(response) == [field]
    if len(str(value).strip()) > 2:
        assert str(value) not in response.text + caplog.text
    assert count_employees(engine) == 0


def test_a_yen_salary_has_no_decimals(api: TestClient) -> None:
    response = api.post(
        "/api/employees", json=NEW | {"country": "JP", "salary": "8250000.5"}
    )

    assert invalid_fields(response) == ["salary"]


def test_all_invalid_fields_are_reported_together(api: TestClient) -> None:
    bad = {"name": "", "code": "", "department": 9, "title": 9, "salary": "0"}

    response = api.post("/api/employees", json=NEW | bad | {"hired_on": "1900-01-01"})

    assert sorted(invalid_fields(response)) == sorted([*bad, "hired_on"])


def test_a_code_is_unique_whatever_its_case(
    api: TestClient, hire: Hire, engine: Engine
) -> None:
    hire("E7")

    response = api.post("/api/employees", json=NEW | {"code": "e7"})

    assert response.status_code == 409
    assert count_employees(engine) == 1


def test_a_code_taken_by_a_simultaneous_request_is_409(
    api: TestClient, engine: Engine
) -> None:
    """The other request has added the code but not finished, so no check can see it."""
    rival = {
        "employee_code": "E7",
        "full_name": "Rival",
        "country_code": "DE",
        "department_id": 1,
        "job_title_id": 1,
        "hired_on": "2025-01-01",
    }
    with ThreadPoolExecutor() as threads, engine.connect() as other:
        other.execute(insert(Employee), rival)
        answer = threads.submit(api.post, "/api/employees", json=NEW)
        wait_for_blocked_requests(engine, 1)
        other.commit()

        assert answer.result(timeout=5).status_code == 409
    assert count_employees(engine) == 1


def test_a_database_error_saves_nothing_and_reveals_nothing(
    api: TestClient,
    hire: Hire,
    engine: Engine,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PostgreSQL describes an error by quoting the row, which can hold a salary."""
    hire("SECRET1")

    def fail(connection: Connection, *_: Any) -> None:
        connection.execute(
            text(
                "INSERT INTO employee (employee_code, full_name, country_code,"
                " department_id, job_title_id, hired_on)"
                " SELECT employee_code, full_name, country_code,"
                " department_id, job_title_id, hired_on FROM employee"
            )
        )

    monkeypatch.setattr(repository, "add_salary", fail)
    with caplog.at_level(logging.DEBUG):
        response = api.post("/api/employees", json=NEW)

    assert response.status_code == 500
    assert response.json() == {"detail": "Something went wrong"}
    assert "UniqueViolation" in caplog.text
    assert "23505" in caplog.text
    assert "employee_employee_code_key" in caplog.text
    assert "SECRET1" not in caplog.text
    assert count_employees(engine) == 1


def test_name_department_and_title_can_be_edited(api: TestClient, hire: Hire) -> None:
    other_id = hire("E1", "Someone Else")
    path = f"/api/employees/{hire('E2', 'Ana Lang')}"
    before = api.get(path).json()

    response = api.patch(path, json={"name": " Ana Koh ", "department": 2, "title": 2})

    assert response.status_code == 200
    assert response.json() == before | {
        "name": "Ana Koh",
        "department": "Engineering",
        "department_id": 2,
        "title": "Accountant",
        "title_id": 2,
    }
    assert api.get(path).json() == response.json()
    assert api.get(f"/api/employees/{other_id}").json()["name"] == "Someone Else"


def test_an_edit_changes_only_what_was_sent(api: TestClient, hire: Hire) -> None:
    path = f"/api/employees/{hire('E1', 'Ana Lang')}"
    before = api.get(path).json()

    assert api.patch(path, json={}).json() == before
    assert api.patch(path, json={"name": "Ana Koh"}).json() == before | {
        "name": "Ana Koh"
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("country", "JP"),
        ("code", "E9"),
        ("salary", "99999"),
        ("hired_on", "2021-01-01"),
        ("name", " "),
        ("department", 731),
        ("title", 731),
    ],
)
def test_an_edit_that_is_not_allowed_is_refused_and_changes_nothing(
    api: TestClient, hire: Hire, field: str, value: Any
) -> None:
    path = f"/api/employees/{hire('E1', 'Ana Lang')}"
    before = api.get(path).json()

    response = api.patch(path, json={"name": "Ana Koh", field: value})

    assert invalid_fields(response) == [field]
    assert api.get(path).json() == before


@pytest.mark.parametrize("day", ["2020-01-01", "2026-01-05"], ids=["first", "today"])
def test_deactivating_keeps_the_record_and_its_history(
    api: TestClient, hire: Hire, connection: Connection, day: str
) -> None:
    path = f"/api/employees/{hire('E1', hired_on='2020-01-01')}"
    before = api.get(path).json()

    response = api.post(f"{path}/deactivate", json={"deactivated_on": day})

    assert response.status_code == 200
    assert response.json() == before | {"deactivated_on": day}
    assert api.get(path).json() == response.json()
    records = connection.execute(text("SELECT count(*) FROM salary_record"))
    assert records.scalar_one() == 1


@pytest.mark.parametrize("day", ["2019-12-31", "2026-01-06", "", None])
def test_a_leaving_date_is_between_the_hire_date_and_today(
    api: TestClient, hire: Hire, day: str | None
) -> None:
    path = f"/api/employees/{hire('E1', hired_on='2020-01-01')}"

    response = api.post(f"{path}/deactivate", json={"deactivated_on": day})

    assert invalid_fields(response) == ["deactivated_on"]
    assert api.get(path).json()["deactivated_on"] is None


def test_a_leaving_date_can_be_today_wherever_the_day_has_already_begun(
    api: TestClient, hire: Hire, clock: FakeClock
) -> None:
    raise_tomorrow = (("2020-01-01", "100"), ("2026-01-06", "200"))
    path = f"/api/employees/{hire('E1', salaries=raise_tomorrow)}"
    clock.advance(hours=1)  # 10:00 on the 5th in UTC is midnight on the 6th in UTC+14

    too_late = api.post(f"{path}/deactivate", json={"deactivated_on": "2026-01-07"})
    response = api.post(f"{path}/deactivate", json={"deactivated_on": "2026-01-06"})

    assert invalid_fields(too_late) == ["deactivated_on"]
    assert response.status_code == 200
    assert response.json()["salary"]["amount"] == "100.00"  # salaries still use UTC


def test_of_two_simultaneous_deactivations_the_first_is_kept(
    api: TestClient, hire: Hire, engine: Engine
) -> None:
    path = f"/api/employees/{hire('E1')}"
    lock = text("SELECT id FROM employee FOR UPDATE")
    with ThreadPoolExecutor() as threads, engine.connect() as other:
        other.execute(lock)  # both requests read the employee, then wait to change them
        answers = [
            threads.submit(api.post, f"{path}/deactivate", json={"deactivated_on": day})
            for day in ("2025-06-30", "2025-07-31")
        ]
        wait_for_blocked_requests(engine, 2)
        other.commit()
        responses = [answer.result(timeout=5) for answer in answers]

    responses.sort(key=lambda response: response.status_code)
    assert [response.status_code for response in responses] == [200, 409]
    assert api.get(path).json() == responses[0].json()


def test_someone_who_has_left_cannot_be_deactivated_again(
    api: TestClient, hire: Hire
) -> None:
    path = f"/api/employees/{hire('E1', left_on='2025-06-30')}"

    response = api.post(f"{path}/deactivate", json={"deactivated_on": "2025-07-31"})

    assert response.status_code == 409
    assert api.get(path).json()["deactivated_on"] == "2025-06-30"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "", None),
        ("PATCH", "", {"name": "Ana"}),
        ("POST", "/deactivate", {"deactivated_on": "2025-01-01"}),
    ],
)
def test_an_unknown_employee_is_404(
    api: TestClient, method: str, path: str, body: Any
) -> None:
    response = api.request(method, f"/api/employees/999999{path}", json=body)

    assert response.status_code == 404
    assert response.json() == {"detail": "Employee not found"}
