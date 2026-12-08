"""
Global audit logging.

Every state-changing request — POST, PUT, PATCH, DELETE — is recorded, whoever
made it. Read requests are not: a GET changes nothing, and logging them would
bury the entries that matter under noise nobody reads.

Two layers, deliberately
------------------------
1. **The interceptor** (``AuditMiddleware``). Catches *everything* mutating,
   including routes nobody remembered to instrument and requests that were
   rejected. It derives a coarse action and entity from the method and path.
   This is the safety net: it cannot be forgotten, because no router has to
   remember it.

2. **Explicit calls** (``write_audit_log``). A router that knows *what actually
   happened* — "Pending -> Resolved", "seat 4 issued" — records that detail
   itself, inside the same transaction as the change. This is the evidence.

They must not both fire for one request, or the trail doubles up. A router that
writes a detailed entry sets ``request.state.audit_written``, and the middleware
skips the generic one. The result is exactly one row per mutating request: the
richest available.

Failure isolation
-----------------
Audit logging never breaks a request. The middleware writes on its own session,
after the response has been generated, inside a try/except that swallows
everything into a log line. If the audit table is unreachable, the platform
keeps working — a system that refuses to serve because it cannot write a log is
worse than one with a gap in the log.

Sensitive data
--------------
Request bodies are **never** captured. ``POST /auth/login`` carries a plaintext
password and ``POST /auth/register`` carries another; recording either would put
credentials in a table Admins can read. Only the method, path, actor and outcome
are stored.
"""

from __future__ import annotations

import logging
import re
from typing import Final, Optional

from fastapi import Request
from sqlalchemy.orm import Session
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.core.security import decode_token
from app.models import AuditLog

logger = logging.getLogger("campus-hub.audit")

# Only these methods change state and are therefore worth recording.
MUTATING_METHODS: Final[frozenset[str]] = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# Paths that are never audited by the interceptor.
#   /auth/login    — the router records LOGIN itself, with the outcome
#   /auth/register — likewise, and the body holds a plaintext password
#   /docs, /openapi.json — documentation, not campus data
SKIP_PATHS: Final[tuple[str, ...]] = (
    "/docs", "/redoc", "/openapi.json", "/health", "/static",
)

# URL segment -> the entity it represents. Order matters: the first match wins,
# so longer, more specific prefixes are listed before shorter ones.
ENTITY_MAP: Final[tuple[tuple[str, str], ...]] = (
    ("academics/subjects", "Subject"),
    ("academics/schedule", "ClassSchedule"),
    ("academics/attendance", "Attendance"),
    ("academics/results", "Result"),
    ("academics/assignments", "Assignment"),
    ("events/verify-checkin", "EventCheckIn"),
    ("events", "Event"),
    ("complaints", "Complaint"),
    ("lost-found", "LostFoundItem"),
    ("notices", "Notice"),
    ("users", "User"),
    ("auth", "Auth"),
    ("uploads", "Upload"),
    ("reports", "Report"),
    ("admin", "Admin"),
)

# Method -> verb, used when the path gives no better hint.
VERB_MAP: Final[dict[str, str]] = {
    "POST": "CREATE",
    "PUT": "UPDATE",
    "PATCH": "UPDATE",
    "DELETE": "DELETE",
}

_ID_SEGMENT = re.compile(r"^\d+$")


# ═════════════════════════════════════════════════════════════════════════════
#  DERIVATION
# ═════════════════════════════════════════════════════════════════════════════
def resolve_entity(path: str) -> str:
    """Map a request path onto the domain entity it touches."""
    for fragment, entity in ENTITY_MAP:
        if f"/{fragment}" in path:
            return entity
    return "Unknown"


def resolve_entity_id(path: str) -> Optional[int]:
    """
    Pull the resource id out of the path.

    The **last** numeric segment is used, because that is the resource being
    acted on: ``/events/7/registrations`` acts on event 7, while
    ``/events/registrations/12/checkin`` acts on registration 12.
    """
    segments = [segment for segment in path.split("/") if _ID_SEGMENT.match(segment)]
    return int(segments[-1]) if segments else None


def resolve_action(method: str, path: str) -> str:
    """
    Build a readable action name from the method and the path's trailing verb.

    ``PUT /complaints/3/status`` becomes ``UPDATE_STATUS`` rather than a bare
    ``UPDATE``, which makes the trail far easier to scan.
    """
    verb = VERB_MAP.get(method, method)
    tail = [segment for segment in path.split("/") if segment and not _ID_SEGMENT.match(segment)]
    if tail:
        last = tail[-1].replace("-", "_").upper()
        # Skip a trailing plural collection name — CREATE_COMPLAINTS reads worse
        # than CREATE, and the entity column already says what was touched.
        if last not in {"", "API"} and not last.endswith("S"):
            return f"{verb}_{last}"
    return verb


def actor_from_request(request: Request) -> Optional[int]:
    """
    Identify the caller from a signed bearer token or browser session cookie.

    The JWT is decoded rather than looked up: the signature is verified locally,
    so this costs no database round trip on the request path. An unsigned,
    expired or absent token yields ``None`` — an anonymous mutation, which is
    itself worth recording.
    """
    header = request.headers.get("Authorization", "")
    token = header[7:].strip() if header.lower().startswith("bearer ") else request.cookies.get("csh_access")
    if not token:
        return None
    payload = decode_token(token)
    if not payload:
        return None
    try:
        return int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        return None


def client_ip(request: Request) -> Optional[str]:
    """
    Best-effort client address.

    ``X-Forwarded-For`` is honoured because the app runs behind nginx in
    production, where ``request.client`` would otherwise be the proxy. The
    header is spoofable by a direct caller, so it is evidence rather than proof.
    """
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()[:45]
    return request.client.host if request.client else None


# ═════════════════════════════════════════════════════════════════════════════
#  EXPLICIT LOGGING  (called from routers)
# ═════════════════════════════════════════════════════════════════════════════
def write_audit_log(
    db: Session,
    user,
    action: str,
    entity: str,
    entity_id: Optional[int] = None,
    detail: Optional[str] = None,
    request: Optional[Request] = None,
) -> None:
    """
    Append a detailed entry from inside a router.

    Flushes but does **not** commit: the caller's transaction owns the commit,
    so the log entry and the change it describes succeed or fail together. There
    is no window in which a change is visible but unlogged.

    Marks ``request.state.audit_written`` so the middleware does not add a
    second, coarser row for the same request.
    """
    log = AuditLog(
        user_id=getattr(user, "user_id", None) if user else None,
        action=action,
        entity=entity,
        entity_id=entity_id,
        detail=detail,
        ip_address=client_ip(request) if request else None,
        method=request.method if request else None,
        path=str(request.url.path)[:255] if request else None,
        user_agent=(request.headers.get("User-Agent") or "")[:255] if request else None,
    )
    db.add(log)
    db.flush()

    if request is not None:
        # Suppress the interceptor's generic entry for this request.
        request.state.audit_written = True
        # The router knows the real outcome; carry it so the middleware can
        # stamp the status code once the response exists.
        request.state.audit_log_id = log.log_id


# ═════════════════════════════════════════════════════════════════════════════
#  THE INTERCEPTOR
# ═════════════════════════════════════════════════════════════════════════════
class AuditMiddleware(BaseHTTPMiddleware):
    """
    Records every mutating request that no router logged in detail.

    Runs *after* the endpoint so the status code is known — an attempt that was
    rejected with 403 is exactly the kind of entry an audit exists to capture,
    and it can only be recorded once the outcome is decided.
    """

    def __init__(self, app, session_factory):
        super().__init__(app)
        self._session_factory = session_factory

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        # Default; a router may flip this while handling the request.
        request.state.audit_written = False
        request.state.audit_log_id = None

        response = await call_next(request)

        if request.method not in MUTATING_METHODS:
            return response
        path = request.url.path
        if any(path.startswith(prefix) for prefix in SKIP_PATHS):
            return response

        try:
            self._record(request, response, path)
        except Exception as exc:  # pragma: no cover — must never break a request
            # A failure to audit is logged and swallowed. Refusing to serve
            # because the log is unwritable would be a worse outcome than a gap.
            logger.error("Audit logging failed for %s %s: %s", request.method, path, exc)

        return response

    def _record(self, request: Request, response: Response, path: str) -> None:
        """Write the entry on a dedicated session, isolated from the request's."""
        status_code = response.status_code

        with self._session_factory() as session:
            # A router already recorded the detail — just stamp the outcome.
            if getattr(request.state, "audit_written", False):
                log_id = getattr(request.state, "audit_log_id", None)
                if log_id is not None:
                    entry = session.get(AuditLog, log_id)
                    if entry is not None:
                        entry.status_code = status_code
                        session.commit()
                return

            # Nothing detailed was written: fall back to the derived entry.
            session.add(AuditLog(
                user_id=actor_from_request(request),
                action=resolve_action(request.method, path),
                entity=resolve_entity(path),
                entity_id=resolve_entity_id(path),
                detail=None,
                ip_address=client_ip(request),
                method=request.method,
                path=path[:255],
                status_code=status_code,
                user_agent=(request.headers.get("User-Agent") or "")[:255] or None,
            ))
            session.commit()
