from typing import Annotated

from fastapi import APIRouter, Depends

from app.repositories.employees import Filters
from app.repositories.insights import Grouping, Side
from app.routes.dependencies import Db, Now
from app.routes.employees import Id, PageNumber, PageSize, Text
from app.services import insights
from app.services.insights import Breakdown, Distribution, OutlierPage, Summary

router = APIRouter(prefix="/insights")


def get_filters(
    country: Text | None = None, department: Id | None = None, title: Id | None = None
) -> Filters:
    return Filters("", country, department, title, "active")


InsightFilters = Annotated[Filters, Depends(get_filters)]


@router.get("/summary")
def summary(db: Db, now: Now, filters: InsightFilters) -> Summary:
    return insights.summarise(db, filters, now.date())


@router.get("/breakdown")
def breakdown(db: Db, now: Now, filters: InsightFilters, by: Grouping) -> Breakdown:
    return insights.break_down(db, by, filters, now.date())


@router.get("/distribution")
def distribution(
    db: Db,
    now: Now,
    country: Text,
    department: Id | None = None,
    title: Id | None = None,
) -> Distribution:
    return insights.distribute(db, country, department, title, now.date())


@router.get("/outliers")
def outliers(
    db: Db,
    now: Now,
    filters: InsightFilters,
    pay: Side | None = None,
    page: PageNumber = 1,
    page_size: PageSize = 25,
) -> OutlierPage:
    return insights.list_outliers(db, filters, pay, page, page_size, now.date())
