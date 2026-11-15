"""
Database configuration and session management.

Exposes:
    * `engine`       — the SQLAlchemy Engine bound to the configured database.
    * `SessionLocal` — a configured session factory.
    * `Base`         — the SQLAlchemy 2.0 DeclarativeBase all models inherit.
    * `get_db`       — a FastAPI dependency yielding a scoped session.

Session strategy
----------------
One session per request.  `get_db` yields the session inside a try/finally so
the connection is *always* returned to the pool, and rolls back on error so a
failed request can never leak a dirty transaction into the next one.
"""

import logging
import time
from typing import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger("campus-hub.database")

# ── Engine ───────────────────────────────────────────────────────────────────
# pool_pre_ping  : transparently discards connections dropped by the database.
# pool_recycle   : recycle long-lived connections before server timeouts.
# echo           : log emitted SQL while DEBUG is on.
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_recycle=3600,
    pool_size=10,
    max_overflow=20,
    echo=settings.DEBUG,
    future=True,
)

# ── Session factory ──────────────────────────────────────────────────────────
# expire_on_commit=False keeps ORM objects usable after commit, which lets a
# router return the model it just saved without triggering a second SELECT.
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)


class Base(DeclarativeBase):
    """SQLAlchemy 2.0 declarative base shared by every ORM model."""

    pass


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency that provides a database session.

    Usage:
        @router.get("/items")
        def read_items(db: Session = Depends(get_db)):
            ...
    """
    db = SessionLocal()
    try:
        yield db
    except Exception:
        # Never let a half-applied transaction survive a failed request.
        db.rollback()
        raise
    finally:
        db.close()


def ping(timeout_seconds: int = 2) -> bool:
    """
    Return True when the database answers a trivial query.

    Used by the readiness probe. ``SELECT 1`` is deliberately the cheapest thing
    that still proves the whole path works — pool, socket, authentication and
    the server's willingness to execute — which a TCP connect alone does not.
    """
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.warning("Database ping failed: %s", exc)
        return False


def wait_for_database(max_attempts: int = 30, base_delay: float = 0.5) -> None:
    """
    Block until the database accepts connections, or give up loudly.

    Containers start in parallel. MySQL reports "started" long before it is
    ready to serve, so an API that connects once at import time crashes on a
    cold boot and takes a restart to recover. Retrying with exponential backoff
    turns a startup race into a few seconds of waiting.

    The delay is capped at 5 seconds so a genuinely dead database is reported
    within a bounded time rather than after minutes of doubling.
    """
    delay = base_delay
    for attempt in range(1, max_attempts + 1):
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            if attempt > 1:
                logger.info("Database reachable after %d attempt(s)", attempt)
            return
        except OperationalError as exc:
            if attempt == max_attempts:
                logger.error(
                    "Database unreachable after %d attempts: %s", max_attempts, exc
                )
                raise
            logger.warning(
                "Database not ready (attempt %d/%d), retrying in %.1fs",
                attempt, max_attempts, delay,
            )
            time.sleep(delay)
            delay = min(delay * 2, 5.0)


def init_db() -> None:
    """
    Create every table declared on `Base.metadata`.

    Convenient for local development and tests.  In production prefer the
    Alembic migrations (`alembic upgrade head`).
    """
    from app import models  # noqa: F401  — ensures all models are registered

    Base.metadata.create_all(bind=engine)
