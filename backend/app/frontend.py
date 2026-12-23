from pathlib import Path

from fastapi import FastAPI, HTTPException
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

ALL_METHODS = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]


class FrontendFiles(StaticFiles):
    """Serve built files, and index.html for any path that is a page in the React app.

    Asset names change with every build, so index.html must be rechecked each time,
    and a missing asset must be a 404 rather than a page of HTML. StaticFiles itself
    refuses paths that lead outside its directory.
    """

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException as error:
            if error.status_code != 404 or path.startswith("assets/"):
                raise
            response = await super().get_response("index.html", scope)
        if response.headers.get("content-type", "").startswith("text/html"):
            response.headers["cache-control"] = "no-cache"
        return response


def serve_frontend(app: FastAPI, static_dir: Path) -> None:
    """Call this after adding the API routes: the first matching route wins."""

    @app.api_route("/api", methods=ALL_METHODS, include_in_schema=False)
    @app.api_route("/api/{path:path}", methods=ALL_METHODS, include_in_schema=False)
    def unknown_api_path() -> None:
        raise HTTPException(status_code=404)

    if static_dir.is_dir():
        app.mount("/", FrontendFiles(directory=static_dir, html=True))
