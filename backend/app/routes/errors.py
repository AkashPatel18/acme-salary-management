"""Error answers. None of them repeats a submitted value or a database message."""

import logging

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.services.errors import Conflict, InvalidFields, NotFound

logger = logging.getLogger(__name__)


def handle_errors(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    def invalid_input(_: Request, error: RequestValidationError) -> JSONResponse:
        """FastAPI's own 422 repeats the input, which can be a password or a salary."""
        safe = [{key: e[key] for key in ("type", "loc", "msg")} for e in error.errors()]
        return JSONResponse({"detail": safe}, status_code=422)

    @app.exception_handler(InvalidFields)
    def invalid_fields(_: Request, error: InvalidFields) -> JSONResponse:
        """The same shape as above, for the rules that live in services."""
        errors = [
            {"type": "value_error", "loc": ["body", field], "msg": message}
            for field, message in error.messages.items()
        ]
        return JSONResponse({"detail": errors}, status_code=422)

    @app.exception_handler(NotFound)
    def not_found(_: Request, error: NotFound) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=404)

    @app.exception_handler(Conflict)
    def conflict(_: Request, error: Conflict) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.exception_handler(SQLAlchemyError)
    def database_error(request: Request, error: SQLAlchemyError) -> JSONResponse:
        # Never the message: PostgreSQL can quote a whole row in it, salary included.
        cause = getattr(error, "orig", None) or error
        reason = type(cause).__name__
        if isinstance(cause, psycopg.Error):
            reason += f" {cause.sqlstate} {cause.diag.constraint_name}"
        logger.error("%s %s failed: %s", request.method, request.url.path, reason)
        return JSONResponse({"detail": "Something went wrong"}, status_code=500)
