"""The file is the request body itself. FastAPI would read a body parameter before the
session check, so anybody could use up the memory with it."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.requests import ClientDisconnect

from app.repositories.accounts import User
from app.routes.dependencies import CurrentUser, Db, Now, require_user_before_upload
from app.services import imports
from app.services.errors import InvalidFields
from app.services.imports import Import, Preview

LARGEST_FILE = 300_000  # bytes, about three times a full file of 1,000 rows

router = APIRouter(prefix="/employees/import")

Uploader = Annotated[User, Depends(require_user_before_upload)]


async def read_file(request: Request, _: Uploader) -> str:
    # A page of another origin can send plain text in the user's name. For CSV, the
    # browser asks this app first, which never agrees.
    if request.headers.get("content-type", "").partition(";")[0].strip() != "text/csv":
        raise HTTPException(415, "Send the file as text/csv")
    try:
        return (await request.body()).decode()
    except UnicodeDecodeError:
        raise InvalidFields({"csv": "This file is not UTF-8 text"}) from None
    except ClientDisconnect:  # nobody is left to answer, and it is not an error to log
        raise HTTPException(400) from None


CsvFile = Annotated[str, Depends(read_file)]


# FastAPI fills in the parameters in this order. The file comes before the database, so
# that a slow upload does not hold a connection.
@router.post("/preview", max_body_size=LARGEST_FILE)
def preview(csv: CsvFile, db: Db, now: Now) -> Preview:
    return imports.check_file(db, csv, now.date())


# CurrentUser checks the session again, in case the user signed out during the upload.
@router.post("", max_body_size=LARGEST_FILE)
def import_employees(csv: CsvFile, db: Db, now: Now, user: CurrentUser) -> Import:
    return imports.import_file(db, csv, created_by=user.id, today=now.date())
