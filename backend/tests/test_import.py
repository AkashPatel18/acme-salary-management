"""Adding employees from a CSV file. Today is 5 January 2026."""

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, insert, text

from app.models import Employee
from tests.conftest import EMAIL, Hire
from tests.helpers import CSV, invalid_fields, wait_for_blocked_requests

HEADER = "code,name,country,department,title,hired_on,salary"
ANA = "E1,Ana Lang,DE,Sales,Engineer,2025-03-01,85000.10"
COLUMNS = HEADER.split(",")


def preview(api: TestClient, *lines: str) -> dict[str, Any]:
    response = api.post(
        "/api/employees/import/preview",
        content="\n".join([HEADER, *lines]),
        headers=CSV,
    )
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def row(**changes: str) -> str:
    """Ana's row with other values, each in quotes."""
    values = dict(zip(COLUMNS, ANA.split(","), strict=True)) | changes
    return ",".join(f'"{value}"' for value in values.values())


def count(engine: Engine, table: str) -> int:
    with engine.connect() as connection:
        number: int = connection.execute(
            text(f"SELECT count(*) FROM {table}")  # noqa: S608
        ).scalar_one()
    return number


# Reading the file


@pytest.mark.parametrize(
    "csv",
    [
        pytest.param(f"{HEADER}\n{ANA}", id="plain"),
        pytest.param(f"\ufeff{HEADER}\r\n{ANA}\r\n", id="from Excel"),
        pytest.param(f"{HEADER}\n{ANA}".replace(",", ";"), id="semicolons"),
        pytest.param(f"{HEADER}\n\n , ,,,,,\n{ANA}\n\n", id="blank lines"),
        pytest.param(
            " Salary,HIRED_ON ,title,department,country,name,code\n"
            ' 85000.10 ,2025-03-01,engineer,SALES,de, "Ana Lang", e1 ',
            id="another order, case and spaces",
        ),
    ],
)
def test_a_preview_shows_who_would_be_added_and_saves_nothing(
    api: TestClient, engine: Engine, csv: str
) -> None:
    response = api.post("/api/employees/import/preview", content=csv, headers=CSV)

    assert response.status_code == 200, response.text
    [person] = response.json()["valid"]
    assert response.json()["invalid"] == []
    assert person.pop("line") >= 2
    assert person == {
        "code": "E1",
        "name": "Ana Lang",
        "country": "DE",
        "department": "Sales",
        "title": "Engineer",
        "hired_on": "2025-03-01",
        "salary": {"amount": "85000.10", "currency": "EUR"},
    }
    assert count(engine, "employee") == 0


@pytest.mark.parametrize("path", ["import", "import/preview"])
@pytest.mark.parametrize(
    ("csv", "reason"),
    [
        pytest.param(" \n", "empty", id="empty"),
        pytest.param(HEADER, "no employees", id="only the header"),
        pytest.param(f"code,name\n{ANA}", "missing", id="missing columns"),
        pytest.param(f"{HEADER}, \n{ANA},", "has no name", id="empty column name"),
        pytest.param(f"{HEADER},Zedbonus\n{ANA},1", "not known", id="unknown column"),
        pytest.param(f"{HEADER},Code\n{ANA},E2", "more than once", id="repeated"),
        pytest.param(f'{HEADER}\n{ANA}\nE2,"Zedquux', "line 3", id="open quote"),
        pytest.param("\n".join([HEADER, *[ANA] * 1001]), "1,000", id="too many rows"),
        pytest.param(HEADER.encode("utf-16"), "UTF-8", id="not UTF-8"),
    ],
)
def test_a_file_that_cannot_be_read_gives_one_reason_and_saves_nothing(
    api: TestClient, engine: Engine, path: str, csv: str | bytes, reason: str
) -> None:
    response = api.post(f"/api/employees/{path}", content=csv, headers=CSV)

    assert invalid_fields(response) == ["csv"]
    assert reason in response.json()["detail"][0]["msg"]
    assert "Zed" not in response.text
    assert count(engine, "employee") == 0


def test_only_the_first_line_decides_the_separator(api: TestClient) -> None:
    # Some programs end lines with a carriage return alone.
    csv = f"{HEADER}\r{row(name='Ana; Lang')}\r"

    response = api.post("/api/employees/import/preview", content=csv, headers=CSV)

    assert [person["name"] for person in response.json()["valid"]] == ["Ana; Lang"]


# Checking the rows


def test_every_problem_is_reported_with_the_line_where_its_row_starts(
    api: TestClient,
) -> None:
    answer = preview(
        api,
        row(name="Ana\nLang", department="Zed"),  # lines 2 and 3
        "",
        "E2,Ben Roth,DE,Sales,Engineer,2025-03-01",  # line 5
        row(code="E3"),
        row(code="", name="", country="XX", title="Zed", hired_on="1.3.2025"),
    )

    assert [person["line"] for person in answer["valid"]] == [6]
    assert [(r["line"], sorted(r["errors"])) for r in answer["invalid"]] == [
        (2, ["department", "name"]),
        (5, ["row"]),
        (7, ["code", "country", "hired_on", "name", "title"]),
    ]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("code", "Zed\x00731"),
        ("code", "Q" * 21),
        ("code", "É731"),
        ("name", "Zed\ufffdQuux"),
        ("name", "Quux" * 26),
        ("country", "XX"),
        ("hired_on", "1949-12-31"),
        ("hired_on", "2027-01-06"),
        ("hired_on", "2025-02-30"),
        ("hired_on", "20250301"),
        ("salary", "0"),
        ("salary", "85,000"),
        ("salary", "731.555"),
        ("salary", "7e3"),
    ],
)
def test_a_file_follows_the_rules_of_the_form_and_never_repeats_a_value(
    api: TestClient, caplog: pytest.LogCaptureFixture, field: str, value: str
) -> None:
    form = dict(zip(COLUMNS, ANA.split(","), strict=True)) | {field: value}
    by_hand = api.post("/api/employees", json=form | {"department": 1, "title": 1})
    caplog.clear()

    with caplog.at_level(logging.DEBUG):
        answer = preview(api, row(**{field: value}))

    [problem] = answer["invalid"]
    assert list(problem["errors"]) == invalid_fields(by_hand) == [field]
    if len(value) > 2:
        assert value not in problem["errors"][field] + caplog.text


def test_a_code_can_be_used_only_once_whatever_its_case(
    api: TestClient, hire: Hire
) -> None:
    hire("E7")

    answer = preview(api, row(code="e8"), row(code="E7"), row(code="E8"))

    assert [person["code"] for person in answer["valid"]] == ["E8"]
    assert answer["invalid"] == [
        {"line": 3, "code": "E7", "errors": {"code": "This code is already used"}},
        {"line": 4, "code": "E8", "errors": {"code": "The same code as on line 2"}},
    ]


def test_a_problem_comes_with_the_code_as_it_was_read(api: TestClient) -> None:
    answer = preview(
        api, row(code="e1", salary="0"), row(code="Q" * 21), "Zed", row(code="")
    )

    assert [(r["code"], list(r["errors"])) for r in answer["invalid"]] == [
        ("e1", ["salary"]),
        ("Q" * 20, ["code"]),
        ("", ["row"]),
        ("", ["code"]),
    ]
    assert answer["invalid"][2]["errors"]["row"].startswith("This row has 1 value ")


def test_a_date_that_does_not_exist_is_told_apart_from_another_format(
    api: TestClient,
) -> None:
    answer = preview(api, row(hired_on="2026-02-30"), row(hired_on="03/04/2026"))

    assert [problem["errors"]["hired_on"] for problem in answer["invalid"]] == [
        "This date does not exist",
        "Enter a date as YYYY-MM-DD",
    ]


# Saving


def test_an_import_adds_the_valid_rows_as_the_form_would(
    api: TestClient, engine: Engine
) -> None:
    yen = row(code="E2", country="JP", salary="5400000", department="engineering")
    csv = "\n".join([HEADER, row(code="E3"), yen, row(code="E4", salary="0")])

    response = api.post("/api/employees/import", content=csv, headers=CSV)

    assert response.status_code == 200, response.text
    assert response.json()["added"] == 2
    assert [problem["line"] for problem in response.json()["invalid"]] == [4]

    form = dict(zip(COLUMNS, ANA.split(","), strict=True))
    by_hand = api.post("/api/employees", json=form | {"department": 1, "title": 1})
    people = api.get("/api/employees?sort=code").json()["items"]
    assert [person["code"] for person in people] == ["E1", "E2", "E3"]
    assert people[1]["salary"] == {"amount": "5400000", "currency": "JPY"}
    assert people[1]["department"] == "Engineering"

    def everything(person_id: int) -> tuple[Any, ...]:
        person = api.get(f"/api/employees/{person_id}").json()
        [salary] = api.get(f"/api/employees/{person_id}/salaries").json()["items"]
        for changing in ("id", "code"):
            person.pop(changing)
        for changing in ("id", "created_at"):
            salary.pop(changing)
        assert salary["created_by"] == EMAIL
        assert salary["reason"] == "Starting salary"
        return person, salary

    assert everything(people[2]["id"]) == everything(by_hand.json()["id"])

    again = api.post("/api/employees/import", content=csv, headers=CSV)
    assert again.json()["added"] == 0
    assert count(engine, "employee") == count(engine, "salary_record") == 3


def test_a_code_taken_during_the_import_is_409_and_saves_nothing(
    api: TestClient, engine: Engine
) -> None:
    """The other request has added the code but not finished, so no check can see it."""
    rival = {
        "employee_code": "E2",
        "full_name": "Rival",
        "country_code": "DE",
        "department_id": 1,
        "job_title_id": 1,
        "hired_on": "2025-01-01",
    }
    csv = "\n".join([HEADER, row(code="E1"), row(code="E2"), row(code="E3")])
    with ThreadPoolExecutor() as threads, engine.connect() as other:
        other.execute(insert(Employee), rival)
        answer = threads.submit(
            api.post, "/api/employees/import", content=csv, headers=CSV
        )
        wait_for_blocked_requests(engine, 1)
        other.commit()

        assert answer.result(timeout=5).status_code == 409
    assert count(engine, "employee") == 1
    assert count(engine, "salary_record") == 0


@pytest.mark.parametrize("path", ["import/preview", "import"])
def test_the_number_of_queries_does_not_grow_with_the_file(
    app: FastAPI, api: TestClient, path: str
) -> None:
    queries: list[str] = []

    @event.listens_for(app.state.engine, "before_cursor_execute")
    def record(*_: Any) -> None:
        queries.append("")

    def used_for(prefix: str, rows: int) -> int:
        queries.clear()
        lines = [row(code=f"{prefix}{number}") for number in range(rows)]
        response = api.post(
            f"/api/employees/{path}", content="\n".join([HEADER, *lines]), headers=CSV
        )
        assert response.json()["invalid"] == []
        return len(queries)

    assert used_for("A", 1) == used_for("B", 1000) <= 7
