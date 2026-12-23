from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict

from app.repositories import employees as repository
from app.repositories.employees import Filters, Sort, Status
from app.routes.dependencies import Db, Now
from app.services import employees
from app.services.employees import EmployeePage

router = APIRouter()

# PostgreSQL text cannot hold a null byte. Invalid UTF-8 in a URL becomes U+FFFD.
# Matching very long text is slow enough to hold up other requests.
Text = Annotated[str, Query(max_length=100, pattern="^[^\x00\ufffd]*$")]
Id = Annotated[int, Query(ge=1, le=2**31 - 1)]  # the range of a PostgreSQL integer


class Row(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CountryChoice(Row):
    code: str
    name: str
    currency: str


class Choice(Row):
    id: int
    name: str


class CurrencyRate(Row):
    code: str
    minor_units: int
    usd_rate: Decimal  # a string in JSON
    rate_date: date


class Reference(Row):
    countries: list[CountryChoice]
    departments: list[Choice]
    titles: list[Choice]
    currencies: list[CurrencyRate]


@router.get("/reference")
def reference(db: Db) -> Reference:
    return Reference.model_validate(
        {
            "countries": repository.list_countries(db),
            "departments": repository.list_departments(db),
            "titles": repository.list_titles(db),
            "currencies": repository.list_currencies(db),
        }
    )


@router.get("/employees")
def list_employees(
    db: Db,
    now: Now,
    q: Text = "",
    country: Text | None = None,
    department: Id | None = None,
    title: Id | None = None,
    status: Status = "active",
    sort: Sort = "name",
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> EmployeePage:
    filters = Filters(q.strip(), country, department, title, status)
    return employees.list_employees(db, filters, sort, page, page_size, now.date())
