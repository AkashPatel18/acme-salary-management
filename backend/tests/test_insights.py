"""What the organisation pays. Today is 5 January 2026, 1 EUR is 1.10 USD and 1 JPY is
0.0067 USD."""

import random
from decimal import Decimal
from fractions import Fraction
from math import floor
from statistics import mean, median
from typing import Any, NamedTuple

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event

from tests.conftest import FakeClock, Hire
from tests.helpers import invalid_fields
from tests.test_access import protected_endpoints

RATE_DATE = "2025-12-01"
START = "2020-01-01"
TOMORROW = "2026-01-06"


def get(api: TestClient, insight: str, **params: str | int) -> dict[str, Any]:
    response = api.get(f"/api/insights/{insight}", params=params)
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def hire_all(hire: Hire, prefix: str, *amounts: str, **details: Any) -> list[int]:
    """One person for each salary, with codes such as A0, A1 and so on."""
    return [
        hire(f"{prefix}{number}", salaries=((START, amount),), **details)
        for number, amount in enumerate(amounts)
    ]


def eur(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "EUR"}


def jpy(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "JPY"}


def usd(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "USD"}


def test_all_four_endpoints_need_a_session(client: TestClient) -> None:
    """test_access.py requests everything in this set without a session."""
    app = client.app
    assert isinstance(app, FastAPI)
    assert protected_endpoints(app) >= {
        ("GET", "/api/insights/summary"),
        ("GET", "/api/insights/breakdown"),
        ("GET", "/api/insights/distribution"),
        ("GET", "/api/insights/outliers"),
    }


# Who counts


def test_only_active_people_with_a_current_salary_count(
    api: TestClient, hire: Hire, clock: FakeClock
) -> None:
    hire("RAISE-PLANNED", salaries=((START, "100"), (TOMORROW, "900")))
    hire("CORRECTED", salaries=((START, "999"), (START, "200")))
    hire("BACKDATED", salaries=(("2025-01-01", "300"), (START, "5")))
    hire("NOT-STARTED", hired_on=TOMORROW, salaries=((TOMORROW, "400"),))
    hire("LEFT", left_on="2025-06-30", salaries=((START, "7000"),))
    hire("LEAVES-TOMORROW", left_on=TOMORROW, salaries=((START, "8000"),))

    def shown() -> tuple[Any, ...]:
        summary = get(api, "summary")
        [germany] = get(api, "breakdown", by="country", country="DE")["items"]
        bands = get(api, "distribution", country="DE")["bands"]
        return (
            summary["headcount"],
            summary["total_payroll"]["amount"],
            germany["headcount"],
            germany["median"]["amount"],
            germany["total"]["amount"],
            sum(band["headcount"] for band in bands),
        )

    assert shown() == (3, "660.00", 3, "200.00", "600.00", 3)
    clock.advance(days=1)
    assert shown() == (4, "1980.00", 4, "350.00", "1800.00", 4)


@pytest.mark.parametrize(
    ("filters", "headcount", "total"),
    [
        ({}, 5, "3306.70"),
        ({"country": "DE"}, 4, "3300.00"),
        ({"department": 2}, 2, "2200.00"),
        ({"title": 2}, 1, "770.00"),
        ({"country": "DE", "department": 1, "title": 1}, 1, "330.00"),
        ({"country": "JP", "department": 2}, 0, "0.00"),
        ({"country": "XX"}, 0, "0.00"),
        ({"department": 999}, 0, "0.00"),
    ],
)
def test_the_summary_follows_the_filters_together(
    api: TestClient,
    hire: Hire,
    filters: dict[str, str | int],
    headcount: int,
    total: str,
) -> None:
    hire_all(hire, "A", "300")
    hire_all(hire, "B", "700", "1300", department=2)
    hire_all(hire, "C", "1000", country="JP")
    hire_all(hire, "D", "700", title=2)
    # 300 + 700 + 1300 + 700 = 3000 EUR, and 1000 JPY.

    assert get(api, "summary", **filters) == {
        "headcount": headcount,
        "total_payroll": usd(total),
        "rate_date": RATE_DATE,
    }


# Breakdown


def test_a_breakdown_within_a_country_is_in_its_own_currency(
    api: TestClient, hire: Hire
) -> None:
    hire_all(hire, "S", "300", "100", "250.50")
    hire_all(hire, "E", "1000", department=2)
    hire_all(hire, "J", "5000000", country="JP")

    assert get(api, "breakdown", by="department", country="DE") == {
        "currency": "EUR",
        "rate_date": None,
        "items": [
            {
                "key": "2",
                "name": "Engineering",
                "headcount": 1,
                "minimum": eur("1000.00"),
                "median": eur("1000.00"),
                "average": eur("1000.00"),
                "maximum": eur("1000.00"),
                "total": eur("1000.00"),
            },
            {
                "key": "1",
                "name": "Sales",
                "headcount": 3,
                "minimum": eur("100.00"),
                "median": eur("250.50"),
                "average": eur("216.83"),
                "maximum": eur("300.00"),
                "total": eur("650.50"),
            },
        ],
    }


def test_amounts_in_usd_are_rounded_once_at_the_end(
    api: TestClient, hire: Hire
) -> None:
    # 50 JPY is 0.335 USD, so three people cost 1.005 USD. Rounded first: 1.02.
    hire_all(hire, "J", "50", "50", "50", country="JP")

    assert get(api, "breakdown", by="country") == {
        "currency": "USD",
        "rate_date": RATE_DATE,
        "items": [
            {
                "key": "JP",
                "name": "Japan",
                "headcount": 3,
                "minimum": usd("0.34"),
                "median": usd("0.34"),
                "average": usd("0.34"),
                "maximum": usd("0.34"),
                "total": usd("1.01"),
            }
        ],
    }
    assert get(api, "summary")["total_payroll"] == usd("1.01")


@pytest.mark.parametrize(
    ("by", "groups"),
    [
        ("country", [("DE", "Germany"), ("JP", "Japan")]),
        ("department", [("2", "Engineering"), ("1", "Sales")]),
        ("title", [("2", "Accountant"), ("1", "Engineer")]),
    ],
)
def test_groups_are_in_name_order_and_empty_ones_are_left_out(
    api: TestClient, hire: Hire, by: str, groups: list[tuple[str, str]]
) -> None:
    hire_all(hire, "A", "100")
    hire_all(hire, "B", "100", country="JP", department=2, title=2)

    def found(**filters: str | int) -> list[tuple[str, str]]:
        items = get(api, "breakdown", by=by, **filters)["items"]
        return [(item["key"], item["name"]) for item in items]

    assert found() == groups
    assert found(country="DE", department=2) == []  # each has somebody, but not both


@pytest.mark.parametrize(
    ("country", "amounts", "expected"),
    [
        pytest.param("DE", ["300", "100", "200.01"], eur("200.01"), id="odd"),
        pytest.param("DE", ["400", "100", "300", "200"], eur("250.00"), id="even"),
        pytest.param("DE", ["100.01", "100"], eur("100.01"), id="even, EUR rounded"),
        pytest.param("JP", ["103", "102"], jpy("103"), id="even, JPY rounded"),
        pytest.param("DE", ["100"], eur("100.00"), id="one"),
    ],
)
def test_median(
    api: TestClient,
    hire: Hire,
    country: str,
    amounts: list[str],
    expected: dict[str, str],
) -> None:
    hire_all(hire, "E", *amounts, country=country)

    [item] = get(api, "breakdown", by="title", country=country)["items"]

    assert item["median"] == expected


def test_very_large_amounts_stay_exact(api: TestClient, hire: Hire) -> None:
    # A float keeps about 16 digits. PostgreSQL's percentile_cont returns one.
    hire_all(hire, "E", "950000000000.55")

    [item] = get(api, "breakdown", by="country")["items"]

    assert item["median"] == usd("1045000000000.61")
    assert item["total"] == usd("1045000000000.61")


@pytest.mark.parametrize(
    ("country", "currency"), [("JP", "JPY"), ("XX", None)], ids=["nobody", "unknown"]
)
def test_a_country_with_nobody_gives_empty_answers(
    api: TestClient, hire: Hire, country: str, currency: str | None
) -> None:
    hire_all(hire, "E", "100")

    assert get(api, "breakdown", by="title", country=country) == {
        "currency": currency,
        "rate_date": None,
        "items": [],
    }
    assert get(api, "distribution", country=country) == {
        "currency": currency,
        "bands": [],
    }


# Distribution


def check_bands(answer: dict[str, Any], currency: str, salaries: list[Decimal]) -> int:
    """Check every rule except the number of bands, and return that number."""
    assert answer.keys() == {"currency", "bands"}
    assert answer["currency"] == currency
    bands = answer["bands"]
    edges = []
    for band in bands:
        assert band.keys() == {"from", "to", "headcount"}
        assert band["from"]["currency"] == band["to"]["currency"] == currency
        assert isinstance(band["from"]["amount"], str)
        edges.append((Decimal(band["from"]["amount"]), Decimal(band["to"]["amount"])))

    [width] = {upper - lower for lower, upper in edges}
    assert width.normalize().as_tuple().digits in {(1,), (2,), (5,)}, width
    assert all(lower % width == 0 for lower, _ in edges)
    assert [lower for lower, _ in edges[1:]] == [upper for _, upper in edges[:-1]]
    assert [band["headcount"] for band in bands] == [
        sum(lower <= salary < upper for salary in salaries) for lower, upper in edges
    ]
    assert sum(band["headcount"] for band in bands) == len(salaries)
    assert bands[0]["headcount"] and bands[-1]["headcount"], "empty band at an end"
    return len(bands)


@pytest.mark.parametrize(
    ("country", "amounts"),
    [
        pytest.param("DE", "40000 50000 50000 60000 79999.99 80000", id="round"),
        pytest.param("DE", "1.10 1.20 1.30 1.40 1.60 1.70 1.90 2.00", id="cents"),
        pytest.param("DE", "30000 31000 32000 9000000", id="gap in the middle"),
        pytest.param("DE", "0.01 999999999999.99", id="widest possible"),
        pytest.param("DE", "99999.99 100000", id="one cent apart at a round number"),
        pytest.param("JP", "4100000 8250000 8250001 12000000", id="yen"),
    ],
)
def test_bands_are_even_round_and_hold_everyone_once(
    api: TestClient, hire: Hire, country: str, amounts: str
) -> None:
    hire_all(hire, "E", *amounts.split(), country=country)
    currency = {"DE": "EUR", "JP": "JPY"}[country]

    answer = get(api, "distribution", country=country)

    number = check_bands(answer, currency, [Decimal(a) for a in amounts.split()])
    if amounts != "99999.99 100000":  # five bands would need fractions of a cent
        assert 5 <= number <= 20


@pytest.mark.parametrize("amounts", [["50000"], ["47123.45"] * 3])
def test_one_salary_value_gives_one_band(
    api: TestClient, hire: Hire, amounts: list[str]
) -> None:
    hire_all(hire, "E", *amounts)

    answer = get(api, "distribution", country="DE")

    assert check_bands(answer, "EUR", [Decimal(a) for a in amounts]) == 1


def test_the_distribution_follows_the_other_filters(
    api: TestClient, hire: Hire
) -> None:
    hire_all(hire, "A", "100", "200", department=2, title=2)
    hire_all(hire, "B", "5000", department=2)
    hire_all(hire, "C", "6000", title=2)
    hire_all(hire, "D", "150", country="JP", department=2, title=2)

    answer = get(api, "distribution", country="DE", department=2, title=2)

    assert check_bands(answer, "EUR", [Decimal(100), Decimal(200)]) >= 5


# Outliers


def percentages(api: TestClient, **params: str | int) -> list[str]:
    return [i["percent_of_median"] for i in get(api, "outliers", **params)["items"]]


def test_an_outlier_is_shown_with_the_median_they_are_compared_to(
    api: TestClient, hire: Hire
) -> None:
    hire_all(hire, "E", "100000", "100000", "100000", "100000")
    ana = hire("LOW", "Ana Lang", department=2, salaries=((START, "62450"),))

    assert get(api, "outliers") == {
        "items": [
            {
                "id": ana,
                "code": "LOW",
                "name": "Ana Lang",
                "country": "Germany",
                "department": "Engineering",
                "title": "Engineer",
                "salary": eur("62450.00"),
                "median": eur("100000.00"),
                "percent_of_median": "62.5",  # 62.45, half up
            }
        ],
        "total": 1,
        "page": 1,
        "page_size": 25,
    }


def test_exactly_80_and_120_percent_are_not_outliers(
    api: TestClient, hire: Hire
) -> None:
    amounts = "79999.99 80000 100000 100000 100000 120000 120000.01"
    ids = hire_all(hire, "E", *amounts.split())

    items = get(api, "outliers")["items"]

    assert [(item["id"], item["percent_of_median"]) for item in items] == [
        (ids[0], "80.0"),  # below 80% before rounding
        (ids[-1], "120.0"),
    ]


def test_people_are_compared_with_the_median_before_it_is_rounded(
    api: TestClient, hire: Hire
) -> None:
    # The median is 12.5, so 10 and 15 are exactly 80% and 120%. Of 13, 10 is 77%.
    hire_all(hire, "A", "10", "12", "12", "13", "13", "15", country="JP")
    # The median is 14.5, and 18 is 124% of it. Of 15, it is exactly 120%.
    hire_all(hire, "B", "14", "14", "14", "15", "15", "18", country="JP", title=2)

    [item] = get(api, "outliers")["items"]

    assert item["salary"] == jpy("18")
    assert item["median"] == jpy("15")
    assert item["percent_of_median"] == "124.1"


def test_groups_under_five_counted_people_are_ignored(
    api: TestClient, hire: Hire
) -> None:
    hire_all(hire, "E", "100", "100", "100", "10")
    hire_all(hire, "LEFT", "100", left_on="2025-06-30")
    hire("NOT-STARTED", salaries=((TOMORROW, "100"),))
    hire_all(hire, "OTHER-COUNTRY", "100", country="JP")
    hire_all(hire, "OTHER-TITLE", "100", title=2)
    assert get(api, "outliers") == {
        "items": [],
        "total": 0,
        "page": 1,
        "page_size": 25,
    }

    hire_all(hire, "FIFTH", "100", department=2)

    assert percentages(api) == ["10.0"]


def test_filters_choose_who_is_listed_but_not_who_they_are_compared_with(
    api: TestClient, hire: Hire
) -> None:
    hire_all(hire, "A", "100", "100", "100", "100")
    hire_all(hire, "B", "50", department=2)

    assert percentages(api, country="DE", department=2, title=1) == ["50.0"]
    for elsewhere in ({"country": "JP"}, {"department": 1}, {"title": 2}):
        assert get(api, "outliers", **elsewhere)["total"] == 0


def test_the_furthest_from_the_median_come_first_on_every_page(
    api: TestClient, hire: Hire
) -> None:
    normal = ["1000", "1000", "1000", "1000"]
    # The same distance above and below, so the id decides between these two.
    above, below = hire_all(hire, "A", "1400", "600")
    # Furthest in yen, but not as a share of the median.
    [in_yen] = hire_all(hire, "B", "13000000", country="JP")
    [lowest] = hire_all(hire, "C", "500")
    hire_all(hire, "D", *normal)
    hire_all(hire, "E", *["10000000"] * 4, country="JP")

    pages = [get(api, "outliers", page=page, page_size=2) for page in (1, 2, 3)]

    assert [[item["id"] for item in page["items"]] for page in pages] == [
        [lowest, above],
        [below, in_yen],
        [],
    ]
    assert [(p["total"], p["page"], p["page_size"]) for p in pages] == [
        (4, 1, 2),
        (4, 2, 2),
        (4, 3, 2),
    ]


def test_the_order_uses_the_median_before_it_is_rounded(
    api: TestClient, hire: Hire
) -> None:
    [b, *_] = hire_all(hire, "B", "49.80", "100", "100", "100", "100", title=2)
    # The median is 1.005, so 0.50 is 50.2% away from it. Of 1.01, it would be 50.0%.
    [a, *_] = hire_all(hire, "A", "0.50", "1.00", "1.00", "1.01", "1.01", "1.01")

    assert [item["id"] for item in get(api, "outliers")["items"]] == [a, b]


def test_the_same_share_of_different_medians_is_a_tie_that_the_id_decides(
    api: TestClient, hire: Hire
) -> None:
    # Both are 7/3 of the median, which no decimal number can hold exactly.
    [first, *_] = hire_all(hire, "A", "70000", *["30000"] * 4)
    [second, *_] = hire_all(hire, "B", "28000", *["12000"] * 4, title=2)

    items = get(api, "outliers")["items"]

    assert [(item["id"], item["percent_of_median"]) for item in items] == [
        (first, "233.3"),
        (second, "233.3"),
    ]


def test_outliers_can_be_limited_to_one_side_of_the_median(
    api: TestClient, hire: Hire
) -> None:
    low, *_, high = hire_all(hire, "A", "50", "100", "100", "100", "160")
    yen = ["10", "100", "100", "100", "180"]
    low_yen, *_, high_yen = hire_all(hire, "B", *yen, country="JP")

    def found(**params: str) -> tuple[list[int], int]:
        answer = get(api, "outliers", **params)
        return [item["id"] for item in answer["items"]], answer["total"]

    assert found() == ([low_yen, high_yen, high, low], 4)
    assert found(pay="below") == ([low_yen, low], 2)
    assert found(pay="above") == ([high_yen, high], 2)
    assert found(pay="below", country="DE") == ([low], 1)


# Every endpoint

ENDPOINTS = [
    "summary?",
    "breakdown?by=title&",
    "distribution?country=DE&",
    "outliers?",
]


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize(
    "query",
    [
        "country=%00&department=x&title=0",
        # Half a character, which is not valid text, and numbers that are too large.
        "country=%ED%A0%80&department=99999999999&title=99999999999",
    ],
)
def test_invalid_filters_are_422(api: TestClient, endpoint: str, query: str) -> None:
    # The last value of a repeated parameter counts, as in the list.
    response = api.get(f"/api/insights/{endpoint}{query}")

    assert sorted(invalid_fields(response)) == ["country", "department", "title"]


@pytest.mark.parametrize(
    ("query", "field"),
    [
        ("breakdown", "by"),
        ("breakdown?by=password", "by"),
        ("distribution", "country"),
        ("outliers?page=0", "page"),
        ("outliers?page=99999999999999999999", "page"),
        ("outliers?page_size=0", "page_size"),
        ("outliers?page_size=101", "page_size"),
        ("outliers?pay=all", "pay"),
        ("outliers?pay=", "pay"),
    ],
)
def test_a_missing_or_invalid_choice_is_422(
    api: TestClient, query: str, field: str
) -> None:
    assert invalid_fields(api.get(f"/api/insights/{query}")) == [field]


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_the_number_of_queries_does_not_grow_with_the_data(
    app: FastAPI, api: TestClient, hire: Hire, endpoint: str
) -> None:
    queries: list[str] = []

    @event.listens_for(app.state.engine, "before_cursor_execute")
    def record(_connection: Any, _cursor: Any, sql: str, *_: Any) -> None:
        queries.append(sql)

    def count() -> int:
        queries.clear()
        assert api.get(f"/api/insights/{endpoint}").status_code == 200
        return len(queries)

    hire_all(hire, "A", "100")
    with_one_person = count()
    for number, (country, title) in enumerate([("DE", 1), ("DE", 2), ("JP", 1)]):
        amounts = ["10", "100", "100", "100", "100", "900"]
        hire_all(hire, f"B{number}-", *amounts, country=country, title=title)

    assert count() == with_one_person <= 3


# The same answers from plain Python

CURRENCIES = {"DE": "EUR", "JP": "JPY"}
PLACES = {"EUR": 2, "USD": 2, "JPY": 0}
RATES = {"DE": Fraction("1.10"), "JP": Fraction("0.0067")}
NAMES = {
    "country": {"DE": "Germany", "JP": "Japan"},
    "department": {1: "Sales", 2: "Engineering"},
    "title": {1: "Engineer", 2: "Accountant"},
}


class Person(NamedTuple):
    id: int
    country: str
    department: int
    title: int
    salary: Fraction


def half_up(value: Fraction, places: int) -> str:
    return str(Decimal(floor(value * 10**places + Fraction(1, 2))).scaleb(-places))


def money(value: Fraction, currency: str) -> dict[str, str]:
    return {"amount": half_up(value, PLACES[currency]), "currency": currency}


def hire_at_random(hire: Hire, number: int) -> list[Person]:
    """Hire people with all kinds of histories, and return those who count today."""
    rng = random.Random(7)  # noqa: S311 - the same people on every run
    counted = []
    for index in range(number):
        country = rng.choice(["DE", "DE", "JP"])
        department, title = rng.choice([1, 2]), rng.choice([1, 1, 2])
        records = []
        for _ in range(rng.randint(1, 3)):
            day = rng.choice([START, "2024-01-01", "2026-01-05", TOMORROW])
            usual = rng.random() < 0.8
            cents = rng.randint(*((4_000_000, 6_000_000) if usual else (1, 9_999_999)))
            amount = f"{cents / 100:.2f}" if country == "DE" else str(cents)
            records.append((day, amount))
        left_on = rng.choice([None] * 9 + ["2025-06-30"])
        person_id = hire(
            f"R{index}",
            country=country,
            department=department,
            title=title,
            left_on=left_on,
            salaries=tuple(records),
        )
        started = [record for record in records if record[0] < TOMORROW]
        if started and not left_on:
            latest = max(day for day, _ in started)
            salary = [amount for day, amount in started if day == latest][-1]
            counted.append(
                Person(person_id, country, department, title, Fraction(salary))
            )
    return counted


def expected_breakdown(
    people: list[Person], by: str, country: str | None
) -> dict[str, Any]:
    currency = CURRENCIES[country] if country else "USD"
    items = []
    for key, name in sorted(NAMES[by].items(), key=lambda choice: choice[1]):
        pay = [
            person.salary * (1 if country else RATES[person.country])
            for person in people
            if getattr(person, by) == key
        ]
        if pay:
            items.append(
                {
                    "key": str(key),
                    "name": name,
                    "headcount": len(pay),
                    "minimum": money(min(pay), currency),
                    "median": money(median(pay), currency),
                    "average": money(mean(pay), currency),
                    "maximum": money(max(pay), currency),
                    "total": money(sum(pay, Fraction()), currency),
                }
            )
    rate_date = None if country else RATE_DATE
    return {"currency": currency, "rate_date": rate_date, "items": items}


def expected_outliers(
    everyone: list[Person], listed: list[Person]
) -> list[tuple[int, dict[str, str], str]]:
    found = []
    for person in listed:
        group = [
            other.salary
            for other in everyone
            if (other.title, other.country) == (person.title, person.country)
        ]
        share = person.salary / median(group)
        if len(group) >= 5 and not Fraction("0.8") <= share <= Fraction("1.2"):
            middle = money(median(group), CURRENCIES[person.country])
            found.append((-abs(share - 1), person.id, middle, half_up(share * 100, 1)))
    return [
        (person_id, middle, percent)
        for _, person_id, middle, percent in sorted(found, key=lambda row: row[:2])
    ]


def test_everything_agrees_with_plain_python(api: TestClient, hire: Hire) -> None:
    everyone = hire_at_random(hire, 300)

    for filters in (
        {},
        {"country": "DE"},
        {"department": 2, "title": 1},
        {"country": "JP", "department": 1},
    ):
        people = [
            person
            for person in everyone
            if all(getattr(person, name) == value for name, value in filters.items())
        ]
        country = filters.get("country")

        total = sum((p.salary * RATES[p.country] for p in people), Fraction())
        assert get(api, "summary", **filters) == {
            "headcount": len(people),
            "total_payroll": money(total, "USD"),
            "rate_date": RATE_DATE,
        }
        for by in NAMES:
            expected = expected_breakdown(people, by, country)
            assert get(api, "breakdown", by=by, **filters) == expected
        outliers = get(api, "outliers", page_size=100, **filters)
        shown = [
            (item["id"], item["median"], item["percent_of_median"])
            for item in outliers["items"]
        ]
        assert len(shown) > 5
        assert shown == expected_outliers(everyone, people)
        if country:
            salaries = [
                Decimal(p.salary.numerator) / p.salary.denominator for p in people
            ]
            bands = get(api, "distribution", **filters)
            assert 5 <= check_bands(bands, CURRENCIES[country], salaries) <= 20
