"""FastAPI app with the NiceGUI UI mounted on it (one process, one container)."""

import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from app.api.v1.routes import router
from app.core.config import get_settings
from app.core.logging import log_event, request_id_var, setup_logging
from app.core.ratelimit import limiter

setup_logging()
logger = logging.getLogger("promedic")
settings = get_settings()

app = FastAPI(
    title="ProMedic+ API",
    version="1.0.0",
    description=(
        "Read handwritten prescriptions: quality check, handwriting reading with Gemini vision, matching to real Indian "
        "medicines, dose rules and human confirmation. Not medical advice. Photos are never stored."
    ),
)
app.state.limiter = limiter
if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET", "POST"], allow_headers=["*"]
    )


@app.middleware("http")
async def request_context(request: Request, call_next):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    token = request_id_var.set(rid)
    t0 = time.perf_counter()
    try:
        response = await call_next(request)
    finally:
        request_id_var.reset(token)
    if request.url.path.startswith("/api") or request.url.path == "/health":
        log_event(
            logger,
            "request",
            path=request.url.path,
            method=request.method,
            status=response.status_code,
            ms=int((time.perf_counter() - t0) * 1000),
            request_id=rid,
        )
    response.headers["x-request-id"] = rid
    return response


@app.exception_handler(RateLimitExceeded)
async def rate_limited(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return JSONResponse({"detail": "Too many requests. Please wait a minute and try again."}, status_code=429)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Something went wrong on our side. Please try again."}, status_code=500)


@app.get("/health", tags=["meta"], summary="Liveness check")
def health() -> dict:
    return {"status": "ok"}


app.include_router(router)


def _mount_ui() -> None:
    from nicegui import ui

    from app.ui import theme
    from app.ui.config import product_config
    from app.ui.pages import accuracy, documents, home, pharmacies, scan  # noqa: F401  (registers pages)

    theme.configure(product_config())
    ui.run_with(
        app,
        title="ProMedic+",
        storage_secret=settings.storage_secret,
        show_welcome_message=False,
        favicon="💊",
        reconnect_timeout=20,
    )


_mount_ui()
