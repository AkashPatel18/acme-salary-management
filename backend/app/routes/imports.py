from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.routes.dependencies import CurrentUser, Db, Now
from app.services import imports
from app.services.imports import Import, Preview

router = APIRouter(prefix="/employees/import")


class CsvFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    csv: Annotated[str, Field(max_length=1_000_000)]


@router.post("/preview")
def preview(file: CsvFile, db: Db, now: Now) -> Preview:
    return imports.check_file(db, file.csv, now.date())


@router.post("")
def import_employees(file: CsvFile, db: Db, now: Now, user: CurrentUser) -> Import:
    return imports.import_file(db, file.csv, created_by=user.id, today=now.date())
