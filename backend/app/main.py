"""
Campus Service Hub — FastAPI application entry point.

Run locally:
    uvicorn app.main:app --reload
Interactive docs:
    http://localhost:8000/docs
"""

import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware

from app.services.campus_events import run_worker
from app.api.router import api_router
from app.core.audit import AuditMiddleware
from app.core.config import settings
from app.database import SessionLocal, ping, wait_for_database

# ── Logging ──────────────────────────────────────────────────────────────────
# The request id is carried in the format string so every line emitted while
# handling a request can be tied back to it. Without correlation, a production
# log is a pile of unrelated sentences.
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)-22s | %(message)s",
)

# The engine is created with echo=DEBUG, and SQLAlchemy's echo attaches its own
# handler to `sqlalchemy.engine`. That record then *also* propagates to the root
# handler basicConfig just installed, so every statement was being printed
# twice — doubling the log and making a real traceback harder to spot in it.
# Keeping SQLAlchemy's own handler and stopping the propagation prints it once.
logging.getLogger("sqlalchemy.engine").propagate = False

logger = logging.getLogger("campus-hub")


class CsrfMiddleware(BaseHTTPMiddleware):
    """Require a matching header for unsafe requests using cookie auth."""

    async def dispatch(self, request: Request, call_next):
        unsafe = request.method not in {"GET", "HEAD", "OPTIONS", "TRACE"}
        if unsafe and request.cookies.get("csh_access") and not request.headers.get("Authorization") \
            and not settings.AUTH_EXPOSE_TOKENS:
            cookie_token = request.cookies.get(settings.CSRF_COOKIE_NAME)
            header_token = request.headers.get(settings.CSRF_HEADER_NAME)
            if not cookie_token or not header_token or cookie_token != header_token:
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={"detail": "CSRF validation failed"},
                )
        return await call_next(request)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown hooks."""
    for folder in ("images", "documents", "qr", "reports"):
        Path(settings.UPLOAD_DIR, folder).mkdir(parents=True, exist_ok=True)

    # Containers start in parallel; MySQL is routinely a few seconds behind us.
    # Waiting here converts a crash-on-boot into a short pause.
    try:
        wait_for_database()
    except Exception:
        logger.critical("Database unreachable at startup — the API cannot serve requests")
        raise

    logger.info(
        "%s v%s started (debug=%s, docs=%s)",
        settings.APP_NAME, settings.APP_VERSION, settings.DEBUG,
        "/docs" if settings.DEBUG else "disabled",
    )
    worker = asyncio.create_task(run_worker())
    try:
        yield
    finally:
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker
        logger.info("Shutting down")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Centralised campus service platform — academics, complaints, events, "
        "lost & found and notices, behind JWT authentication and role-based "
        "access control."
    ),
    # Interactive docs are a map of every endpoint and its schema. Useful in
    # development, an unnecessary gift to an attacker in production.
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
    lifespan=lifespan,
)


# ═════════════════════════════════════════════════════════════════════════════
#  MIDDLEWARE
#
#  Starlette runs middleware in reverse registration order, so the LAST one
#  added is the OUTERMOST. Registration order below is therefore deliberate:
#
#      CORS            (outermost — a rejected pre-flight stops here)
#      SecurityHeaders
#      RequestContext  (assigns the request id, times the request)
#      Audit           (innermost — sees the real handler outcome)
# ═════════════════════════════════════════════════════════════════════════════
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    Set defensive headers on every API response.

    nginx sets these for the web app, but the API is also reachable directly —
    in development, from mobile clients, and if anyone ever exposes port 8000.
    Headers that only exist at the proxy protect only the traffic that goes
    through the proxy.
    """

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        # The API returns JSON and files, never HTML that should run scripts.
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        return response


class RequestContextMiddleware(BaseHTTPMiddleware):
    """
    Attach a request id and record how long each request took.

    The id is echoed in ``X-Request-ID`` so a user reporting a problem can quote
    it and the exact request can be found in the log. It is also what an error
    response returns instead of a stack trace.
    """

    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        request.state.request_id = request_id

        started = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - started) * 1000

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time"] = f"{duration_ms:.1f}ms"

        # Slow requests are logged at WARNING so they surface without having to
        # trawl through every successful call.
        log = logger.warning if duration_ms > 1000 else logger.debug
        log("%s %s -> %s in %.1fms [%s]",
            request.method, request.url.path, response.status_code, duration_ms, request_id)
        return response


app.add_middleware(AuditMiddleware, session_factory=SessionLocal)
app.add_middleware(CsrfMiddleware)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(SecurityHeadersMiddleware)

# Origins come from configuration; a wildcard is never used because the API
# accepts credentials, and the settings validator refuses to start if one is
# configured in production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "Content-Disposition", "X-Total-Count"],
)

# ── Public static files ──────────────────────────────────────────────────────
Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
for public_folder in ("images", "qr"):
    folder = Path(settings.UPLOAD_DIR, public_folder)
    folder.mkdir(parents=True, exist_ok=True)
    app.mount(
        f"/static/{public_folder}",
        StaticFiles(directory=folder),
        name=f"static-{public_folder}",
    )

# ── Routes ───────────────────────────────────────────────────────────────────
app.include_router(api_router, prefix=settings.API_V1_PREFIX)


# ═════════════════════════════════════════════════════════════════════════════
#  HEALTH
# ═════════════════════════════════════════════════════════════════════════════
@app.get("/", tags=["Health"], summary="Service banner")
def root():
    return {
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs" if settings.DEBUG else "disabled in production",
        "status": "running",
    }


@app.get("/health", tags=["Health"], summary="Liveness probe")
def health():
    """
    Is the process alive?

    Deliberately does **not** touch the database. A liveness probe that fails on
    a database blip would have the orchestrator restart a perfectly healthy API
    — which does nothing to fix the database and drops every in-flight request.
    """
    return {"status": "healthy", "service": settings.APP_NAME}


@app.get("/health/ready", tags=["Health"], summary="Readiness probe")
def readiness():
    """
    Can this instance actually serve traffic?

    This one *does* check the database, because an API that cannot reach its
    database should be taken out of the load balancer rather than left to return
    500s. Returns 503 when the dependency is down, which is what a load balancer
    reads to stop routing here.
    """
    database_ok = ping()
    payload = {
        "status": "ready" if database_ok else "not ready",
        "checks": {"database": "up" if database_ok else "down"},
    }
    return JSONResponse(
        content=payload,
        status_code=status.HTTP_200_OK if database_ok
        else status.HTTP_503_SERVICE_UNAVAILABLE,
    )


# ═════════════════════════════════════════════════════════════════════════════
#  ERROR HANDLING
#
#  Every handler returns the same shape — {"detail": str, "request_id": str} —
#  so the frontend has exactly one error format to parse, and the id gives a
#  user something to quote when reporting a problem.
# ═════════════════════════════════════════════════════════════════════════════
def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "-")


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Flatten Pydantic's nested error structure into one displayable sentence."""
    messages = [
        f"{'.'.join(str(part) for part in error['loc'][1:])}: {error['msg']}"
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "detail": "; ".join(messages) or "Invalid request",
            "request_id": _request_id(request),
        },
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    """Preserve intentional HTTPExceptions, adding the request id and headers."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "request_id": _request_id(request)},
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(SQLAlchemyError)
async def database_exception_handler(request: Request, exc: SQLAlchemyError):
    """
    Turn a database failure into a 503, not a 500.

    The distinction matters: 500 says "this request is broken", 503 says "the
    service is temporarily unable" — which is both more accurate and tells a
    client it is worth retrying. The exception text is logged, never returned:
    SQLAlchemy errors quote the failing statement, which would leak the schema.
    """
    logger.error(
        "Database error on %s %s [%s]: %s",
        request.method, request.url.path, _request_id(request), exc, exc_info=True,
    )
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "detail": "The service is temporarily unavailable. Please try again.",
            "request_id": _request_id(request),
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """
    Last resort for anything unanticipated.

    Without this, an unexpected exception returns FastAPI's default 500 — which
    in a misconfigured deployment can include a traceback showing file paths,
    library versions and local variables. The trace goes to the log where it is
    useful; the client gets a sentence and an id to quote.
    """
    logger.exception(
        "Unhandled %s on %s %s [%s]",
        type(exc).__name__, request.method, request.url.path, _request_id(request),
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": "An unexpected error occurred. Quote this reference if you "
                      "report the problem.",
            "request_id": _request_id(request),
        },
    )
