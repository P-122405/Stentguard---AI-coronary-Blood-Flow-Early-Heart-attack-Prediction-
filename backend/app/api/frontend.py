"""Serves the production frontend build from the same origin as the API.

After ``npm run build`` the frontend lives in ``frontend/dist``. This module
lets FastAPI serve it at "/", so one process and one port
(http://127.0.0.1:8000) serve both the dashboard and the API.

Routing rules:

- Every API route, the WebSocket stream and ``/docs`` keep their paths. They
  are registered before the catch-all below, so they are matched first.
- A GET for any other path returns the requested file from the build when one
  exists, and otherwise ``index.html``, so a page refresh on any address shows
  the dashboard rather than a 404.
- A GET under an API prefix that matches no route still returns a JSON 404,
  never ``index.html``.
- If the build is missing, "/" and the fallback return HTTP 503 with a message
  telling the user to build the frontend. The API keeps working.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

DEFAULT_DIST_DIR = Path(__file__).resolve().parents[3] / "frontend" / "dist"

# First path segment of every API route family, plus the FastAPI docs routes.
API_PREFIXES: frozenset[str] = frozenset(
    {
        "docs",
        "redoc",
        "openapi.json",
        "health",
        "scenarios",
        "simulation",
        "metrics",
        "ml",
        "datasets",
        "patients",
        "procedures",
        "vessels",
        "monitoring",
    }
)

MISSING_BUILD_MESSAGE = (
    "The StentGuard frontend has not been built yet, so there is no dashboard to show.\n"
    "To build it, run start.bat (Windows) or start.sh (Linux/macOS) from the repository root,\n"
    "or run 'npm install' and then 'npm run build' inside the frontend folder.\n"
    "The API is running: see /docs for the interactive API reference.\n"
)


def _is_api_path(full_path: str) -> bool:
    return full_path.split("/", 1)[0] in API_PREFIXES


def register_frontend(app: FastAPI, dist_dir: Path = DEFAULT_DIST_DIR) -> None:
    """Serve the build at "/" and fall back to index.html for other non-API paths.

    The fallback is an exception handler for "not found", not a catch-all route.
    Starlette answers a path that matches a route for another method with 405,
    and a path that matches no route with 404, before this handler runs. So
    wrong-method answers and API 404s keep their usual status codes. Only a
    GET or HEAD for a non-API path that matches nothing is served the build.
    """
    dist = dist_dir.resolve()
    index = dist / "index.html"

    def build_missing() -> bool:
        return not index.is_file()

    @app.get("/", include_in_schema=False)
    async def serve_index() -> Response:
        if build_missing():
            return PlainTextResponse(MISSING_BUILD_MESSAGE, status_code=503)
        return FileResponse(index)

    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> Response:
        is_routing_not_found = exc.status_code == 404 and exc.detail == "Not Found"
        full_path = request.url.path.lstrip("/")
        if (
            is_routing_not_found
            and request.method in ("GET", "HEAD")
            and not _is_api_path(full_path)
        ):
            if build_missing():
                return PlainTextResponse(MISSING_BUILD_MESSAGE, status_code=503)
            candidate = (dist / full_path).resolve()
            if full_path and candidate.is_file() and dist in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(index)
        # Same response FastAPI gives by default for an HTTPException.
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers)

    app.add_exception_handler(StarletteHTTPException, handle_http_exception)
