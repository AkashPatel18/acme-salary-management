import logging
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.db import ping
from app.routes.dependencies import db_slot

logger = logging.getLogger(__name__)
router = APIRouter()


class Health(BaseModel):
    status: Literal["ok", "error"]
    database: Literal["ok", "unavailable"]


@router.get(
    "/health",
    responses={503: {"model": Health}},
    dependencies=[Depends(db_slot, scope="function")],
)
def health(request: Request, response: Response) -> Health:
    try:
        ping(request.app.state.engine)
    except SQLAlchemyError as error:
        # Only the error type: the full message can include the host and user name.
        logger.warning("Database health check failed: %s", type(error).__name__)
        response.status_code = 503
        return Health(status="error", database="unavailable")
    return Health(status="ok", database="ok")
