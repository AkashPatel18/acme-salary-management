from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.routes.dependencies import CurrentUser, Db, Now
from app.services import imports
from app.services.imports import Import, Preview

MOST_CHARACTERS = 300_000  # about three times a full file of 1,000 rows
# More than the rest of the app allows. JSON can write a character as six bytes.
LARGEST_BODY = 2_000_000

router = APIRouter(prefix="/employees/import")


class CsvFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    csv: Annotated[str, Field(max_length=MOST_CHARACTERS)]


@router.post("/preview", max_body_size=LARGEST_BODY)
def preview(file: CsvFile, db: Db, now: Now) -> Preview:
    return imports.check_file(db, file.csv, now.date())


@router.post("", max_body_size=LARGEST_BODY)
def import_employees(file: CsvFile, db: Db, now: Now, user: CurrentUser) -> Import:
    return imports.import_file(db, file.csv, created_by=user.id, today=now.date())
