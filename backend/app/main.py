from asyncio import Semaphore
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, FastAPI, Request, Response

from app.db import MAX_CONNECTIONS, build_engine
from app.frontend import serve_frontend
from app.routes import auth, employees, health, imports, insights
from app.routes.dependencies import require_user
from app.routes.errors import handle_errors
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
        # FastAPI reads the body before the session is checked. Without a limit, anybody
        # could use up the memory with one large request.
        max_body_size=64_000,  # in bytes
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

    handle_errors(app)

    # Only these two are public. Add every other router to `private`.
    app.include_router(health.router, prefix="/api")
    app.include_router(auth.public_router, prefix="/api")
    private = APIRouter(prefix="/api", dependencies=[Depends(require_user)])
    private.include_router(auth.router)
    private.include_router(employees.router)
    private.include_router(imports.router)
    private.include_router(insights.router)
    app.include_router(private)

    serve_frontend(app, settings.static_dir)
    return app
