from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Currency(Base):
    __tablename__ = "currency"

    code: Mapped[str] = mapped_column(primary_key=True)
    minor_units: Mapped[int]  # decimal places: 2 for EUR, 0 for JPY
    usd_rate: Mapped[Decimal] = mapped_column(Numeric(12, 6))  # USD for one unit
    rate_date: Mapped[date]


class Country(Base):
    __tablename__ = "country"

    code: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    currency_code: Mapped[str] = mapped_column(ForeignKey("currency.code"))


class Department(Base):
    __tablename__ = "department"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)


class JobTitle(Base):
    __tablename__ = "job_title"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)


class Employee(Base):
    __tablename__ = "employee"
    __table_args__ = (
        CheckConstraint(
            "deactivated_on >= hired_on", name="employee_deactivated_after_hired"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_code: Mapped[str] = mapped_column(unique=True)
    full_name: Mapped[str]
    country_code: Mapped[str] = mapped_column(ForeignKey("country.code"))
    department_id: Mapped[int] = mapped_column(ForeignKey("department.id"))
    job_title_id: Mapped[int] = mapped_column(ForeignKey("job_title.id"))
    hired_on: Mapped[date]
    deactivated_on: Mapped[date | None]  # empty means active


class AppUser(Base):
    __tablename__ = "app_user"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)  # always trimmed and lowercase
    password_hash: Mapped[str]


class Session(Base):
    __tablename__ = "session"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SalaryRecord(Base):
    """Append-only. The latest effective_on wins, then the highest id."""

    __tablename__ = "salary_record"
    __table_args__ = (
        CheckConstraint("amount > 0", name="salary_record_amount_positive"),
        Index(
            "salary_record_current_idx",
            "employee_id",
            text("effective_on DESC"),
            text("id DESC"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employee.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency_code: Mapped[str] = mapped_column(ForeignKey("currency.code"))
    effective_on: Mapped[date]
    reason: Mapped[str]
    created_by: Mapped[int | None] = mapped_column(  # empty for seeded records
        ForeignKey("app_user.id")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
