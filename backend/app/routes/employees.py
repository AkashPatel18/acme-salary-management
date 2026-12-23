from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field
from pydantic_core import PydanticCustomError

from app.repositories import employees as repository
from app.repositories.employees import Filters, Sort, Status
from app.routes.dependencies import CurrentUser, Db, Now
from app.services import employees, salaries
from app.services.employees import EmployeeDetails, EmployeePage
from app.services.rules import ISO_DATE
from app.services.salaries import SalaryEntry

router = APIRouter()

# PostgreSQL text cannot hold a null byte. Invalid UTF-8 in a URL becomes U+FFFD.
# Matching very long text is slow enough to hold up other requests.
Text = Annotated[str, Query(max_length=100, pattern="^[^\x00\ufffd]*$")]
Id = Annotated[int, Field(ge=1, le=2**31 - 1)]  # the range of a PostgreSQL integer
PageNumber = Annotated[int, Query(ge=1, le=1_000_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]


BodyId = Annotated[Id, Field(strict=True)]  # a number in JSON, not "1" or true


def _only_iso_text(value: object) -> object:
    """Pydantic alone would also read numbers as seconds since 1970."""
    if isinstance(value, str) and ISO_DATE.fullmatch(value):
        return value
    raise PydanticCustomError("date_format", "Enter a date as YYYY-MM-DD")


Day = Annotated[date, BeforeValidator(_only_iso_text)]


class NewEmployee(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    name: str
    country: Annotated[str, Field(pattern="^[A-Z]{2}$")]
    department: BodyId
    title: BodyId
    hired_on: Day
    salary: str  # a number in JSON would pass through a float


class EmployeeEdit(BaseModel):
    """Anything left out stays as it is. Any other field, such as salary, is refused."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    department: BodyId | None = None
    title: BodyId | None = None


class Deactivation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deactivated_on: Day


class NewSalary(BaseModel):
    model_config = ConfigDict(extra="forbid")  # the currency follows from the country

    amount: str  # a number in JSON would pass through a float
    effective_on: Day
    reason: str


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
    page: PageNumber = 1,
    page_size: PageSize = 25,
) -> EmployeePage:
    filters = Filters(q, country, department, title, status)
    return employees.list_employees(db, filters, sort, page, page_size, now.date())


@router.post("/employees", status_code=201)
def add_employee(
    new: NewEmployee, db: Db, now: Now, user: CurrentUser
) -> EmployeeDetails:
    return employees.add_employee(
        db, **new.model_dump(), created_by=user.id, today=now.date()
    )


@router.get("/employees/{employee_id}")
def get_employee(employee_id: Id, db: Db, now: Now) -> EmployeeDetails:
    return employees.get_employee(db, employee_id, now.date())


@router.patch("/employees/{employee_id}")
def edit_employee(
    employee_id: Id, edit: EmployeeEdit, db: Db, now: Now
) -> EmployeeDetails:
    return employees.edit_employee(
        db, employee_id, **edit.model_dump(), today=now.date()
    )


@router.post("/employees/{employee_id}/deactivate")
def deactivate_employee(
    employee_id: Id, body: Deactivation, db: Db, now: Now
) -> EmployeeDetails:
    return employees.deactivate_employee(db, employee_id, body.deactivated_on, now)


@router.get("/employees/{employee_id}/salaries")
def list_salaries(employee_id: Id, db: Db, now: Now) -> dict[str, list[SalaryEntry]]:
    return {"items": salaries.list_salaries(db, employee_id, now.date())}


@router.post("/employees/{employee_id}/salaries", status_code=201)
def add_salary(
    employee_id: Id, new: NewSalary, db: Db, now: Now, user: CurrentUser
) -> SalaryEntry:
    return salaries.add_salary(
        db, employee_id, **new.model_dump(), created_by=user.id, today=now.date()
    )
