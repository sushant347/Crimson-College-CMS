"""
Shared pytest fixtures.

Isolation strategy
------------------
Each test gets a **fresh in-memory SQLite database**. That choice is deliberate:

* Tests never touch the developer's real MySQL database, so running the suite
  cannot destroy work in progress.
* No test can be affected by rows another test left behind, so failures are
  reproducible and the suite can be reordered freely.
* It runs in milliseconds, so the whole suite is fast enough to run on save.

The trade-off is that SQLite is not MySQL. Two consequences are handled
explicitly rather than ignored:

* ``PRAGMA foreign_keys=ON`` is enabled per connection — SQLite ignores foreign
  keys by default, which would let the cascade tests pass without proving
  anything.
* ``SELECT ... FOR UPDATE`` is a no-op on SQLite. The event capacity guarantee
  therefore rests on a unique constraint rather than the lock, and
  ``test_events.py`` verifies exactly that.

Anything genuinely MySQL-specific (``FOR UPDATE`` semantics, dialect functions)
is asserted by compiling against the MySQL dialect instead of executing, so the
production path is still covered.
"""

from __future__ import annotations

import os
import struct
import tempfile
import zlib
from datetime import date, datetime, timedelta
from typing import Callable, Dict

import pytest

# ── Environment must be set BEFORE app modules are imported ─────────────────
# Settings are read at import time and cached, so a late change has no effect.
os.environ.setdefault("DEBUG", "True")
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-used-in-production-0123456789")
os.environ.setdefault("EMAIL_ENABLED", "False")
os.environ.setdefault("AUTH_EXPOSE_TOKENS", "True")
os.environ.setdefault("UPLOAD_DIR", tempfile.mkdtemp(prefix="csh-test-uploads-"))

import sqlalchemy  # noqa: E402
from sqlalchemy import event as sa_event  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

_real_create_engine = sqlalchemy.create_engine


def _sqlite_engine(url, **kwargs):
    """
    Redirect the application's engine to in-memory SQLite.

    Pool arguments meaningful only to MySQL are stripped, and StaticPool keeps
    every session on one connection so an in-memory database survives between
    them.
    """
    for mysql_only in ("pool_size", "max_overflow", "pool_recycle", "pool_pre_ping"):
        kwargs.pop(mysql_only, None)
    kwargs["connect_args"] = {"check_same_thread": False}
    kwargs["poolclass"] = StaticPool
    return _real_create_engine("sqlite://", **kwargs)


sqlalchemy.create_engine = _sqlite_engine
import app.database as database  # noqa: E402
sqlalchemy.create_engine = _real_create_engine


@sa_event.listens_for(database.engine, "connect")
def _enable_foreign_keys(dbapi_connection, _record):
    """SQLite ignores foreign keys unless asked; the cascade tests need them."""
    dbapi_connection.execute("PRAGMA foreign_keys=ON")


# ── Speed: reduce bcrypt work factor for tests ──────────────────────────────
# Production uses 12 rounds, which is ~250ms per hash — correct there, and
# ruinous here: the `users` fixture alone creates nine accounts, so a suite of
# forty tests would spend several minutes doing nothing but key stretching.
# A test suite that is too slow to run does not get run.
#
# 4 rounds keeps the *algorithm* identical, so every code path — hashing,
# verification, the 72-byte truncation, the malformed-hash guard — is exercised
# exactly as in production. Only the cost parameter changes.
import app.core.security as _security  # noqa: E402
from passlib.context import CryptContext  # noqa: E402

_security.pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=4)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402

PASSWORD = "Campus@123"


# ═════════════════════════════════════════════════════════════════════════════
#  CORE FIXTURES
# ═════════════════════════════════════════════════════════════════════════════
@pytest.fixture(autouse=True)
def _clean_database():
    """
    Rebuild the schema around every test.

    ``autouse`` because isolation should not be something a test has to opt into
    — a test that forgets would pass or fail depending on what ran before it.
    """
    Base.metadata.drop_all(bind=database.engine)
    Base.metadata.create_all(bind=database.engine)
    yield
    Base.metadata.drop_all(bind=database.engine)


@pytest.fixture
def client() -> TestClient:
    """An HTTP client bound to the application."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db():
    """A session for asserting directly against the database."""
    with database.SessionLocal() as session:
        yield session


# ═════════════════════════════════════════════════════════════════════════════
#  ACCOUNT HELPERS
# ═════════════════════════════════════════════════════════════════════════════
class _FakeResponse:
    """Response-shaped wrapper so direct-provisioned accounts still satisfy
    ``response.status_code`` / ``response.json()`` / ``response.text`` call
    sites written against the real HTTP client."""

    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        return self._payload

    @property
    def text(self) -> str:
        import json as _json
        return _json.dumps(self._payload)


@pytest.fixture
def register(client, db) -> Callable:
    """
    Create an account and return a response-shaped object.

    ``POST /auth/register`` is public and only ever mints Students — it has no
    ``role`` field to accept. Staff and Admin accounts are provisioned by an
    administrator in the real application, so a non-Student role here is
    created with a direct insert instead of exploiting the (now closed)
    public endpoint. This keeps every existing call site working unchanged
    while no longer relying on the vulnerability the fixture used to lean on.
    """
    def _register(email: str, role: str, **profile):
        if role == "Student":
            return client.post(
                "/api/auth/register",
                json={"email": email, "password": PASSWORD, **profile},
            )

        from app.core.security import hash_password
        from app.models import User, UserRole

        normalised = email.lower().strip()
        if db.execute(
            sqlalchemy.select(User).where(User.email == normalised)
        ).scalar_one_or_none():
            return _FakeResponse(409, {"detail": "An account with this email already exists"})

        user = User(
            email=normalised,
            password_hash=hash_password(PASSWORD),
            role=UserRole(role),
            is_active=True,
            full_name=profile.get("full_name"),
            department=profile.get("department") if role in ("Teacher", "Faculty") else None,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return _FakeResponse(201, {
            "user_id": user.user_id,
            "email": user.email,
            "role": user.role.value,
            "department": user.department,
            "full_name": user.full_name,
            "is_active": user.is_active,
        })
    return _register


@pytest.fixture
def auth_header(client) -> Callable:
    """Log in and return an Authorization header."""
    def _auth(email: str, password: str = PASSWORD) -> Dict[str, str]:
        response = client.post("/api/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, (
            f"login failed for {email}: {response.status_code} {response.text}"
        )
        # This fixture hands out bearer identities. Keep the shared client anonymous.
        client.cookies.clear()
        return {"Authorization": f"Bearer {response.json()['access_token']}"}
    return _auth


@pytest.fixture
def users(client, register, auth_header) -> Dict[str, object]:
    """
    A populated campus: one of each staff role plus four students.

    Returned as a dict of ready-to-use Authorization headers, because that is
    what almost every test needs, alongside the raw ids for the few that assert
    on them.

    Departments are assigned so cross-department scoping can be tested:
    ``faculty`` and ``teacher`` are BCA; ``teacher_other`` is BCIS.
    """
    register("admin@test.np", "Admin")
    admin = auth_header("admin@test.np")

    register("faculty@test.np", "Faculty")
    register("faculty2@test.np", "Faculty")
    register("teacher@test.np", "Teacher")
    register("teacher2@test.np", "Teacher")

    # Departments are set by the Admin, mirroring the real workflow.
    client.put("/api/users/2", headers=admin, json={"department": "BCA"})
    client.put("/api/users/3", headers=admin, json={"department": "BCIS"})
    client.put("/api/users/4", headers=admin, json={"department": "BCA"})
    client.put("/api/users/5", headers=admin, json={"department": "BCIS"})

    students = [
        ("student1@test.np", "24080001", "BCA", 3),
        ("student2@test.np", "24080002", "BCA", 3),
        ("student3@test.np", "24080003", "BCIS", 3),
        ("student4@test.np", "24080004", "BCA", 4),
    ]
    for index, (email, roll, department, semester) in enumerate(students, start=1):
        register(
            email, "Student",
            full_name=f"Student {index}", roll_no=roll,
            semester=semester, department=department,
        )

    return {
        "admin": admin,
        "faculty": auth_header("faculty@test.np"),
        "faculty_other": auth_header("faculty2@test.np"),
        "teacher": auth_header("teacher@test.np"),
        "teacher_other": auth_header("teacher2@test.np"),
        "student": auth_header("student1@test.np"),
        "student2": auth_header("student2@test.np"),
        "student_other_dept": auth_header("student3@test.np"),
        "student_other_sem": auth_header("student4@test.np"),
        "ids": {
            "admin": 1, "faculty": 2, "faculty_other": 3,
            "teacher": 4, "teacher_other": 5,
            "student": 6, "student2": 7,
            "student_other_dept": 8, "student_other_sem": 9,
        },
        "student_ids": {"student": 1, "student2": 2,
                        "student_other_dept": 3, "student_other_sem": 4},
    }


# ═════════════════════════════════════════════════════════════════════════════
#  DOMAIN HELPERS
# ═════════════════════════════════════════════════════════════════════════════
@pytest.fixture
def subject(client, users) -> Callable:
    """
    Create a subject, defaulting to one the fixture teacher owns.

    Created as Admin rather than the fixture Faculty: Faculty is now confined
    to their own department (mirroring notices.py), and this fixture is
    routinely asked to set up subjects across departments (BCA vs BCIS) to
    exercise cross-department scoping — a job that belongs to an
    administrator, not a department head.
    """
    def _subject(code: str = "CMP202", name: str = "DBMS",
                 semester: int = 3, department: str = "BCA", teacher_id: int = 4):
        response = client.post(
            "/api/academics/subjects",
            headers=users["admin"],
            json={"name": name, "code": code, "semester": semester,
                  "department": department, "teacher_id": teacher_id},
        )
        assert response.status_code == 201, response.text
        return response.json()
    return _subject


@pytest.fixture
def future_datetime() -> Callable:
    def _future(days: int = 7) -> str:
        return (datetime.now() + timedelta(days=days)).isoformat(timespec="seconds")
    return _future


@pytest.fixture
def past_date() -> Callable:
    def _past(days: int = 1) -> str:
        return (date.today() - timedelta(days=days)).isoformat()
    return _past


# ═════════════════════════════════════════════════════════════════════════════
#  BINARY FIXTURES
# ═════════════════════════════════════════════════════════════════════════════
@pytest.fixture
def png_bytes() -> Callable:
    """
    A genuinely valid PNG.

    Built byte by byte rather than shipped as a test asset so the upload
    validator is exercised against real magic bytes and a real zlib stream —
    a file of zeros with a .png name would not prove anything.
    """
    def _png(width: int = 4, height: int = 4) -> bytes:
        def chunk(tag: bytes, payload: bytes) -> bytes:
            return (
                struct.pack(">I", len(payload)) + tag + payload
                + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
            )
        header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
        scanlines = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(scanlines))
            + chunk(b"IEND", b"")
        )
    return _png


@pytest.fixture
def gif_bytes() -> bytes:
    """A minimal but structurally valid GIF89a."""
    return b"GIF89a" + b"\x01\x00\x01\x00\x80\x00\x00" + b"\x00" * 20


@pytest.fixture
def captured_email(monkeypatch) -> list:
    """
    Capture outbound email instead of sending it.

    Patches the lowest-level ``send_email`` so every templated notification above
    it is exercised for real — a test that stubbed the templates would not catch
    a broken one.
    """
    import app.core.email as email_module

    sent: list = []

    def _capture(to, subject, body_text, body_html=None):
        sent.append({"to": to, "subject": subject, "text": body_text, "html": body_html})
        return True

    monkeypatch.setattr(email_module, "send_email", _capture)
    return sent
