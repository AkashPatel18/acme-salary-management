from asyncio import Semaphore
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.db import MAX_CONNECTIONS, build_engine
from app.frontend import serve_frontend
from app.routes import auth, employees, health
from app.routes.dependencies import require_user
from app.services.login_limiter import LoginLimiter
from app.settings import Settings


def utc_now() -> datetime:
    return datetime.now(UTC)


def create_app(
    settings: Settings | None = None, clock: Callable[[], datetime] = utc_now
) -> FastAPI:
    settings = settings or Settings()
    engine = build_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    app = FastAPI(
        title="ACME Salary Management",
        lifespan=lifespan,
        openapi_url=None,  # also turns off the docs pages: the schema is not public
    )
    app.state.engine = engine
    app.state.clock = clock
    app.state.login_limiter = LoginLimiter()
    app.state.db_slots = Semaphore(MAX_CONNECTIONS)
    app.state.login_slots = Semaphore(2)  # one password check takes 64 MB

    @app.middleware("http")
    async def never_store_api_answers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        if request.url.path.startswith("/api"):
            response.headers["cache-control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    def invalid_input(_: Request, error: RequestValidationError) -> JSONResponse:
        """FastAPI's own 422 repeats the input, which can be a password or a salary."""
        safe = [{key: e[key] for key in ("type", "loc", "msg")} for e in error.errors()]
        return JSONResponse({"detail": safe}, status_code=422)

    # Only these two are public. Add every other router to `private`.
    app.include_router(health.router, prefix="/api")
    app.include_router(auth.public_router, prefix="/api")
    private = APIRouter(prefix="/api", dependencies=[Depends(require_user)])
    private.include_router(auth.router)
    private.include_router(employees.router)
    app.include_router(private)

    serve_frontend(app, settings.static_dir)
    return app
