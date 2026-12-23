"""Every API endpoint needs a session, including the ones added in later slices."""

import re

from fastapi import FastAPI
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient

# Adding to this set makes an endpoint public. Think twice.
PUBLIC = {
    ("GET", "/api/health"),
    ("POST", "/api/auth/login"),
}
UNKNOWN_PATHS = {"/api", "/api/{path:path}"}  # these only ever answer 404


def protected_endpoints(app: FastAPI) -> set[tuple[str, str]]:
    # app.routes alone is not enough: FastAPI nests the routes of included routers.
    return {
        (method, route.path)
        for route in iter_route_contexts(app.routes)
        if route.path and route.path.startswith("/api")
        if route.path not in UNKNOWN_PATHS
        for method in route.methods or ()
    } - PUBLIC


def test_every_endpoint_except_health_and_login_needs_a_session(
    client: TestClient,
) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    endpoints = protected_endpoints(app)
    assert endpoints, "No protected endpoints were found, so nothing was checked"

    answers = {
        (method, path): client.request(method, re.sub(r"{[^}]+}", "1", path))
        for method, path in endpoints
    }

    assert {
        key: answer.status_code for key, answer in answers.items()
    } == dict.fromkeys(endpoints, 401)
