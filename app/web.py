"""Serves the finished website and the API together from one address.

Build the website first (npm run build in frontend), then run:
    uvicorn app.web:app
"""

import os
from typing import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.main import app as api

DIST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend", "dist")

HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; img-src 'self' data: blob:; media-src 'self' blob:; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(self), microphone=(), geolocation=()",
}


async def add_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Tells browsers to refuse anything the site does not need."""
    response = await call_next(request)
    for name, value in HEADERS.items():
        response.headers.setdefault(name, value)
    if request.url.path.startswith("/api/"):
        # Personal details must not linger in shared caches
        response.headers.setdefault("Cache-Control", "no-store")
    return response


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lambda _: api.router.lifespan_context(api))
app.add_middleware(BaseHTTPMiddleware, dispatch=add_headers)
app.mount("/api", api)


@app.get("/{path:path}")
def website(path: str) -> Response:
    """A file from the built website, or its main page for addresses the website handles itself."""
    file = os.path.realpath(os.path.join(DIST, path))
    if path and file.startswith(os.path.realpath(DIST) + os.sep) and os.path.isfile(file):
        # Files in assets have a fingerprint in their name, so they never change
        cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
        return FileResponse(file, headers={"Cache-Control": cache})
    index = os.path.join(DIST, "index.html")
    if not os.path.isfile(index):
        return PlainTextResponse("The website hasn't been built yet. Run: npm run build (in the frontend folder)", 503)
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
