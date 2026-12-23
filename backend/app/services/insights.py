"""Rules for the insights. They cover active employees with a current salary."""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from itertools import count
from typing import TypedDict

from sqlalchemy import Connection

from app.repositories import employees, insights
from app.repositories.employees import Filters
from app.repositories.insights import Grouping, OutlierRule, Side
from app.services.money import Money, to_money

# Strictly below 80% or above 120% of the median of at least 5 people. The page explains
# this rule to the user, in frontend/src/Insights.tsx.
OUTLIER_RULE = OutlierRule(below_percent=80, above_percent=120, smallest_group=5)

MOST_BANDS = 20

# Written here because `currency` lists what people are paid in, which may not be USD.
USD, USD_MINOR_UNITS = "USD", 2


@dataclass(frozen=True)
class Summary:
    headcount: int
    total_payroll: Money
    rate_date: date | None


@dataclass(frozen=True)
class PayGroup:
    key: str
    name: str
    headcount: int
    minimum: Money
    median: Money
    average: Money
    maximum: Money
    total: Money


@dataclass(frozen=True)
class Breakdown:
    currency: str | None  # None for an unknown country
    rate_date: date | None  # None when nothing was converted
    items: list[PayGroup]


# Not a dataclass, because `from` is a reserved word in Python.
Band = TypedDict("Band", {"from": Money, "to": Money, "headcount": int})


@dataclass(frozen=True)
class Distribution:
    currency: str | None  # None for an unknown country
    bands: list[Band]


@dataclass(frozen=True)
class Outlier:
    id: int
    code: str
    name: str
    country: str
    department: str
    title: str
    salary: Money
    median: Money
    percent_of_median: Decimal  # a string in JSON


@dataclass(frozen=True)
class OutlierPage:
    items: list[Outlier]
    total: int
    page: int
    page_size: int


def summarise(connection: Connection, filters: Filters, today: date) -> Summary:
    totals = insights.find_totals(connection, filters, today)
    return Summary(
        headcount=totals.headcount,
        total_payroll=to_money(totals.usd, USD, USD_MINOR_UNITS),
        rate_date=insights.find_rate_date(connection),
    )


def break_down(
    connection: Connection, by: Grouping, filters: Filters, today: date
) -> Breakdown:
    """In local currency within one country, otherwise in USD."""
    in_usd = filters.country is None
    rate_date = None
    if filters.country is None:
        currency, minor_units = USD, USD_MINOR_UNITS
        rate_date = insights.find_rate_date(connection)
    else:
        found = employees.find_country_currency(connection, filters.country)
        if found is None:
            return Breakdown(None, None, [])
        currency, minor_units = found

    def money(amount: Decimal) -> Money:
        return to_money(amount, currency, minor_units)

    return Breakdown(
        currency,
        rate_date,
        [
            PayGroup(
                key=str(row.key),
                name=row.name,
                headcount=row.headcount,
                minimum=money(row.minimum),
                median=money(row.median),
                # Divided here because Decimal keeps 28 digits. PostgreSQL's avg() can
                # keep as few as 16, and rounding that again could be a cent off.
                average=money(row.total / row.headcount),
                maximum=money(row.maximum),
                total=money(row.total),
            )
            for row in insights.find_groups(connection, by, filters, in_usd, today)
        ],
    )


def _band_width(lowest: Decimal, highest: Decimal, minor_units: int) -> Decimal:
    """The narrowest of 1, 2, 5, 10, 20, 50 and so on that needs at most 20 bands."""
    # It starts at the smallest unit, such as 0.01 EUR. Each width is at most 2.5 times
    # the one before, which needed over 20 bands, so there are never fewer than 5
    # unless the smallest unit is already wide enough.
    widths = (
        Decimal(digit).scaleb(power)
        for power in count(-minor_units)
        for digit in (1, 2, 5)
    )
    return next(w for w in widths if highest // w - lowest // w < MOST_BANDS)


def distribute(
    connection: Connection,
    country: str,
    department: int | None,
    title: int | None,
    today: date,
) -> Distribution:
    """How many people earn how much. Different currencies cannot share bands, so this
    covers one country at a time."""
    found = employees.find_country_currency(connection, country)
    if found is None:
        return Distribution(None, [])
    filters = Filters("", country, department, title, "active")
    currency, minor_units = found
    lowest, highest = insights.find_pay_range(connection, filters, today)
    if lowest is None or highest is None:
        return Distribution(currency, [])

    width = _band_width(lowest, highest, minor_units)
    headcounts = insights.count_by_band(connection, filters, width, today)
    return Distribution(
        currency,
        [
            {
                "from": to_money(number * width, currency, minor_units),
                "to": to_money((number + 1) * width, currency, minor_units),
                "headcount": headcounts.get(number, 0),
            }
            for number in range(int(lowest // width), int(highest // width) + 1)
        ],
    )


def list_outliers(
    connection: Connection,
    filters: Filters,
    side: Side | None,
    page: int,
    page_size: int,
    today: date,
) -> OutlierPage:
    """Those on one side of the median, or on both if `side` is None."""
    rows = insights.find_outliers(
        connection,
        filters,
        side,
        OUTLIER_RULE,
        limit=page_size,
        offset=(page - 1) * page_size,
        today=today,
    )
    return OutlierPage(
        items=[
            Outlier(
                id=row.id,
                code=row.employee_code,
                name=row.full_name,
                country=row.country,
                department=row.department,
                title=row.title,
                salary=to_money(row.amount, row.currency_code, row.minor_units),
                median=to_money(row.median, row.currency_code, row.minor_units),
                percent_of_median=(row.amount * 100 / row.median).quantize(
                    Decimal("0.1"), ROUND_HALF_UP
                ),
            )
            for row in rows
        ],
        total=insights.count_outliers(connection, filters, side, OUTLIER_RULE, today),
        page=page,
        page_size=page_size,
    )
