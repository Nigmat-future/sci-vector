"""Serve a private application on an ephemeral loopback socket."""

from __future__ import annotations

import re
import secrets
import socket
import webbrowser
from pathlib import Path
from typing import Final
from zipfile import BadZipFile

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pypdf.errors import PyPdfError
from starlette.middleware.base import RequestResponseEndpoint

from .routes import api

ASSETS: Final = Path(__file__).resolve().parent / "web"
MAX_UPLOAD: Final = 72_000_000
POLICY: Final = (
    "default-src 'self'; connect-src 'self'; script-src 'self'; "
    "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; media-src 'self' blob:"
)


def application(folder: Path) -> FastAPI:
    """Local files stay offline. Fetch structure sends the requested PDB ID to RCSB."""
    root = folder.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    from .jobs import Job, current

    tasks = {}

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    from .updates import Controller

    app.state.tasks = tasks
    app.state.updates = Controller(root)
    app.state.writers = 0
    app.state.closing = False

    @app.middleware("http")
    async def local(request: Request, call_next: RequestResponseEndpoint) -> Response:
        h = request.headers
        host = h.get("host", "")
        origin = h.get("origin")
        if (
            not re.fullmatch(r"(?:127\.0\.0\.1|localhost)(?::\d{1,5})?", host)
            or origin is not None
            and origin != "http://" + host
            or h.get("sec-fetch-site") == "cross-site"
        ):
            return JSONResponse({"detail": "Local requests only."}, 403)
        if request.url.path.startswith("/api/") and not secrets.compare_digest(
            h.get("x-sci-vector", "").encode(), token.encode()
        ):
            return JSONResponse({"detail": "Reload this local session."}, 403)
        if request.method == "POST":
            size = h.get("content-length", "")
            if (
                "transfer-encoding" in h
                or not re.fullmatch(r"\d{1,9}", size)
                or int(size) > MAX_UPLOAD
            ):
                return JSONResponse({"detail": "Use one local file up to 72 MB."}, 413)
        writing = request.method == "POST" and not request.url.path.startswith(
            "/api/updates/"
        )
        if app.state.closing and request.method == "POST":
            return JSONResponse({"detail": "Studio is restarting."}, 409)
        if writing:
            app.state.writers += 1
        try:
            response = await dispatch(request, call_next)
        finally:
            if writing:
                app.state.writers -= 1
        return response

    async def dispatch(request, call_next):
        job_id = request.headers.get("x-sv-job", "")
        if job_id and re.fullmatch("[a-f0-9]{32}", job_id) and request.method == "POST":
            if job_id in tasks:
                return JSONResponse({"detail": "Task already running."}, 409)
            tasks[job_id] = job = Job()
            token_job = current.set(job)
            try:
                response = await call_next(request)
            finally:
                tasks.pop(job_id, None)
                current.reset(token_job)
        else:
            response = await call_next(request)
        response.headers.update(
            {
                "Content-Security-Policy": POLICY,
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store",
                "Cross-Origin-Resource-Policy": "same-origin",
            }
        )
        return response

    @app.get("/api/jobs/{key}")
    async def status(key: str):
        return {"stage": tasks[key].stage if key in tasks else ""}

    @app.post("/api/jobs/{key}/cancel")
    async def cancel(key: str):
        if key in tasks:
            tasks[key].cancelled = True
        return {"active": key in tasks}

    @app.get("/")
    def index() -> HTMLResponse:
        html = (ASSETS / "index.html").read_text(encoding="utf8")
        return HTMLResponse(html.replace("{{token}}", token))

    @app.exception_handler(RequestValidationError)
    def validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        msg = " ".join(item["msg"] for item in exc.errors()[:3])
        return JSONResponse({"detail": msg}, 422)

    def failure(request: Request, exc: Exception) -> JSONResponse:
        if isinstance(exc, FileNotFoundError):
            return JSONResponse({"detail": "Project or file unavailable."}, 404)
        if isinstance(exc, OSError):
            return JSONResponse(
                {"detail": "The file is unreadable or the output is unavailable."}, 400
            )
        return JSONResponse({"detail": str(exc)[:550]}, 400)

    for kind in (
        ValueError,
        OSError,
        PyPdfError,
        BadZipFile,
        Image.DecompressionBombError,
        RuntimeError,
    ):
        app.add_exception_handler(kind, failure)
    tools = APIRouter()
    app.include_router(api(root, tools))
    app.include_router(tools)
    app.mount("/assets", StaticFiles(directory=ASSETS), name="assets")
    return app


def serve(
    workspace: Path,
    port: int = 0,
    browser: bool = True,
    *,
    swarm: bool = False,
    resume: bool = False,
) -> int:
    import uvicorn

    if not 0 <= port <= 65535:
        raise ValueError("Invalid port.")
    app = application(workspace)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            if not resume:
                raise
            sock.bind(("127.0.0.1", 0))
            browser = True
        app.state.port = sock.getsockname()[1]
        sock.listen(128)
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/"
        if swarm:
            url += "?swarm=1"
        print(f"Sci Vector   {url}\n{workspace.resolve()}", flush=True)
        if browser:
            webbrowser.open(url, new=2)
        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            proxy_headers=False,
            access_log=False,
            log_level="warning",
            ws="none",
            timeout_keep_alive=4,
            timeout_graceful_shutdown=15,
        )
        app.state.server = uvicorn.Server(config)
        app.state.updates.start()
        try:
            app.state.server.run(sockets=[sock])
        finally:
            app.state.updates.stop.set()
            app.state.updates.discard()
    return 0
