# Campus Service Hub — Project Document

**Final project defence document**
Version 1.0.0 · Crimson College of Technology · August 2026

> **This file documents the complete system.** For the mid-term build — a
> deliberately reduced version carrying five of the eight modules — see
> `PROJECT.md` in the `CIMS` folder on the Desktop. That document explains what
> was left out of the mid-term and why. This one explains everything that is in.

---

## Table of contents

1. [What this is](#1-what-this-is)
2. [Running it](#2-running-it)
3. [The eight modules](#3-the-eight-modules)
4. [Architecture](#4-architecture)
5. [The database](#5-the-database)
6. [Security](#6-security)
7. [Module deep dives](#7-module-deep-dives)
8. [The frontend](#8-the-frontend)
9. [Operations — migrations, retention, CI](#9-operations--migrations-retention-ci)
10. [Testing](#10-testing)
11. [The codebase, file by file](#11-the-codebase-file-by-file)
12. [Design decisions worth defending](#12-design-decisions-worth-defending)
13. [Known limits and future work](#13-known-limits-and-future-work)
14. [Viva question bank](#14-viva-question-bank)
15. [Demonstration script](#15-demonstration-script)

---

## 1. What this is

Campus Service Hub is a single web platform that replaces the collection of
paper registers, notice boards, WhatsApp groups and spreadsheets a college uses
to run itself. It covers eight areas:

**Academics** — subjects, timetable, attendance, marks, assignments.
**Complaints** — a grievance workflow with QR-verified paper receipts.
**Events** — capacity-limited registration with QR check-in at the door.
**Lost & found** — listings with photographs and automatic match suggestions.
**Notices** — a role- and department-targeted board.
**Analytics** — chart-ready aggregations for every audience.
**Reports** — generated PDFs.
**Audit** — an immutable trail of every privileged action.

Behind all of it: four roles, JWT authentication, hierarchical role-based access
control, and a MySQL database with Alembic migrations.

**Scale.** ~15,200 lines of Python across the backend, ~10,800 lines of
JavaScript and CSS across the frontend, 13 database tables, 6 Alembic revisions,
197 backend tests and 40 frontend tests, run by a four-job CI pipeline.

---

## 2. Running it

The authoritative operational guides are already in this folder:

- **`RUNNING.md`** — running it on this machine, in detail.
- **`HANDOFF.md`** — moving it to another machine, including what *not* to send.
- **`README.md`** — the full reference.
- **`ENGINEERING_DECISIONS.md`** — the decision log.
- **`DOCUMENTATION.md`** — the complete technical documentation.

This section is the short form.

### One command

**Windows** — `start.bat`
**macOS / Linux** — `./start.sh`

Both create the virtual environment, install dependencies, wait for MySQL,
apply migrations, seed if empty, and start both servers.

### Manually

```bat
REM  Terminal 1 — API
cd backend
python -m venv myvenv
myvenv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env                REM  then edit DB_PASSWORD and SECRET_KEY
alembic upgrade head
python scripts/seed_db.py
uvicorn app.main:app --reload
```

```bat
REM  Terminal 2 — web app
cd frontend
npm install
npm run dev
```

- API — <http://localhost:8000>, documentation at `/docs` (DEBUG only).
- App — <http://localhost:5173>.

### What you need

| Requirement | Version | Note |
|---|---|---|
| Python | 3.11+ | Tick "Add Python to PATH" on Windows |
| Node.js | 20+ LTS | |
| MySQL | 8.x | **Not** SQL Server. Port 3306, not 1433 |

Docker Compose is also provided (`docker-compose.yml`) if you would rather not
install MySQL locally.

### Configuration

`backend/.env` — never committed, never shared. `HANDOFF.md` explains why in
detail: it holds the MySQL password and the `SECRET_KEY` that signs every login
token, and sharing the latter means every token the server issues is forgeable.

---

## 3. The eight modules

| # | Module | Endpoints | Highlights |
|---|---|---|---|
| 1 | **Authentication** | 9 | JWT access + refresh, token revocation, password reset by email, login throttling |
| 2 | **Users** | 8 | Four roles, hierarchical RBAC, soft delete, self-service profile |
| 3 | **Academics** | 24 | Subjects, timetable with clash detection, bulk attendance, eligibility maths, marks with publish workflow, assignments |
| 4 | **Complaints** | 8 | State machine, assignment, QR receipt, per-ticket history |
| 5 | **Events** | 14 | Capacity claimed by seat number, QR ticket, scan-and-admit check-in, undo, attendee list, live stats |
| 6 | **Lost & found** | 9 | Multipart upload with image validation, scored match suggestions |
| 7 | **Notices** | 4 | Role + department targeting, pinning |
| 8 | **Analytics & reports** | 12 | Chart-ready aggregations per audience; five generated PDFs |
| — | **Audit** | 5 | Global interceptor + explicit detail entries, Admin-only browse |

---

## 4. Architecture

```
┌────────────────────────────────────────────────────────────────────┐
│  BROWSER — React 18 SPA (Vite)                                     │
│    React.lazy per route  ·  AuthContext  ·  axios interceptors     │
│    Chart.js  ·  qrcode.react  ·  ErrorBoundary per page            │
└──────────────────────────────┬─────────────────────────────────────┘
                               │  HTTPS + JSON · Bearer JWT
┌──────────────────────────────▼─────────────────────────────────────┐
│  FastAPI — middleware stack, outermost first                       │
│                                                                    │
│    CORS              a rejected pre-flight stops here              │
│    SecurityHeaders   nosniff, DENY, CSP, HSTS in production        │
│    RequestContext    assigns X-Request-ID, times the request       │
│    Audit             innermost — sees the real handler outcome     │
│                                                                    │
│    11 routers  ·  dependencies.py (authn + RBAC)                   │
│    schemas.py (Pydantic)  ·  models.py (SQLAlchemy 2.0)            │
│    core/  security · throttle · audit · email · retention · clock  │
│    services/  pdf_service · qr_service                             │
│    utils/  attendance_math · matching · storage                    │
│                                                                    │
│    4 exception handlers → every error is {detail, request_id}      │
└──────────────────────────────┬─────────────────────────────────────┘
                               │  SQLAlchemy 2.0 + PyMySQL
┌──────────────────────────────▼─────────────────────────────────────┐
│  MySQL 8  ·  13 tables  ·  Alembic (6 revisions)                   │
└────────────────────────────────────────────────────────────────────┘
```

### Middleware order is deliberate

Starlette runs middleware in **reverse** registration order, so the last one
added is the outermost. The registration in `main.py` is therefore:

```python
app.add_middleware(AuditMiddleware, ...)      # innermost
app.add_middleware(RequestContextMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(CORSMiddleware)            # outermost
```

CORS outermost, so a rejected pre-flight costs nothing further. Audit innermost,
so it observes the real handler's status code rather than something a later
layer rewrote.

### The request id

`RequestContextMiddleware` assigns a 12-character id to every request, echoes it
in `X-Request-ID`, and includes it in every error response. A user reporting a
problem can quote it and the exact request is findable in the log. Without
correlation, a production log is a pile of unrelated sentences.

---

## 5. The database

13 tables.

```
                          ┌───────────┐
                          │   users   │
                          └─┬─┬─┬─┬─┬─┘
     1:1 ┌──────────────────┘ │ │ │ └──────────────┐
         ▼                    │ │ └────────┐       ▼
┌──────────────────┐          │ │          │  ┌─────────────────────┐
│ student_profiles │          │ │          │  │ password_reset_     │
└─┬──┬──┬──┬───────┘          │ │          │  │        tokens       │
  │  │  │  │                  │ │          │  └─────────────────────┘
  │  │  │  │      teacher_id  ▼ │ posted_by▼         ┌───────────────┐
  │  │  │  │        ┌──────────┐│  ┌─────────┐       │ audit_logs    │
  │  │  │  │        │ subjects ││  │ notices │       └───────────────┘
  │  │  │  │        └┬──┬──┬──┬┘│  └─────────┘       ┌───────────────┐
  │  │  │  │         │  │  │  │ │ created_by         │login_attempts │
  │  │  │  │         ▼  │  │  │ ▼                    │ (by email —   │
  │  │  │  │  ┌─────────┐│  │  ┌────────┐            │  no FK)       │
  │  │  │  │  │class_   ││  │  │ events │            └───────────────┘
  │  │  │  │  │schedules││  │  └───┬────┘
  │  │  │  │  └─────────┘│  │      │
  ▼  ▼  ▼  ▼             ▼  ▼      ▼
┌──────────┐ ┌───────┐ ┌──────────┐ ┌──────────────────┐ ┌──────────────┐
│attendance│ │results│ │assignment│ │event_registration│ │lost_found_   │
└──────────┘ └───────┘ └──────────┘ └──────────────────┘ │    items     │
                                                          └──────────────┘
```

### The conventions, stated once

**Declarative 2.0.** Every column is `Mapped[...] + mapped_column(...)`, so the
editor, mypy and Pydantic's `from_attributes` conversion all have real types.

**Explicit `ON DELETE` on every foreign key.** `CASCADE` where a child is
meaningless without its parent (attendance without a student). `SET NULL` where
history must outlive the parent (an audit entry, a published notice, a created
event). The matching `relationship(cascade=..., passive_deletes=True)` pairs let
MySQL perform the delete rather than having the ORM load every child first.

**Indexing that matches real queries.** Every categorical column (`role`,
`status`, `type`, `department`, `semester`) and every temporal one (`date`,
`created_at`, `timestamp`, `event_date`, `due_date`) is indexed, plus composite
indexes matching the exact filters the dashboard issues — `(subject_id, date)`
for per-subject aggregation, `(email, attempted_at)` for the login throttle.

**Bidirectional relationships.** Every `relationship()` declares
`back_populates`, so both sides stay consistent in the identity map.

**One clock.** Every timestamp column carries a Python-side `default` *as well
as* a `server_default`. The server default alone asks the *database* for the
time, while the application compares those values against its own process
clock. A database container on UTC and an application container on local time
disagree by hours, and every "within the last N minutes" comparison — login
throttling, complaint turnaround, audit date filters — silently stops working.

### Constraints doing real work

| Constraint | What it prevents |
|---|---|
| `UNIQUE (student_id, subject_id, date)` on `attendance` | The same student marked twice for one class |
| `UNIQUE (student_id, subject_id, exam_type)` on `results` | Two conflicting marks for one exam |
| `UNIQUE (event_id, seat_no)` on `event_registrations` | **Overselling an event.** See §7.3 |
| `UNIQUE (subject_id, day_of_week, time_slot)` on `class_schedules` | Two lectures in one slot |
| `UNIQUE` on `users.email`, `student_profiles.roll_no` | Duplicate identities |

Each of these is enforced by the database rather than by a check in a handler,
because a check-then-act in application code is a race that two concurrent
requests can both win.

---

## 6. Security

### Layers

| Layer | Mechanism |
|---|---|
| Transport | HSTS in production; CSP, `X-Frame-Options: DENY`, `nosniff` on every response |
| Authentication | bcrypt (12 rounds); JWT HS256 access + refresh; `jti` on every token |
| Session revocation | `token_version` on the user row, compared on **every** request |
| Brute force | Two-axis throttle — per account and per IP — backed by a table |
| Authorisation | Hierarchical RBAC; horizontal scoping from the token, never from a parameter |
| Input | Pydantic on every body; MIME sniffing on every upload; server-generated filenames |
| Output | Response schemas as allow-lists — `password_hash` is on no schema |
| Audit | Every mutating request recorded, with actor, path and status code |
| Configuration | The app **refuses to boot** in production with a placeholder `SECRET_KEY` |

### Token revocation without a session store

A JWT cannot be un-issued — that is the price of statelessness. The system
solves it with an integer:

```python
class User(Base):
    token_version: Mapped[int] = mapped_column(Integer, default=0)
```

Every token carries the version it was minted under, in a `tv` claim.
`get_current_user` compares it on every request and rejects a mismatch. Bumping
the counter — on a password change, a reset, or an explicit "sign out
everywhere" — invalidates every token issued before, instantly, with no
server-side session storage.

That turns a stolen 7-day refresh token from *"valid until it expires"* into
*"valid until the owner changes their password"*, which is the one action a
victim actually takes.

Tokens issued before the feature existed have no `tv` claim; a missing claim is
read as 0, so shipping the feature did not log everyone out.

### The `jti` claim

Every token carries a random `jti`. Without it, two tokens minted for the same
subject within the same second have identical payloads and therefore identical
signatures — which would make refresh-token *rotation* a no-op, handing back the
very token it was supposed to replace.

### Password reset

The token is **never stored**. Only a SHA-256 digest is:

- A database leak must not hand an attacker a working reset link for every
  pending request. A password reset is a complete account takeover.
- SHA-256 rather than bcrypt here on purpose: bcrypt exists to make *guessing*
  expensive, which matters for a human-chosen password with maybe 40 bits of
  entropy. This token has 256 bits from a CSPRNG — it cannot be guessed, so a
  slow hash buys nothing and only adds latency.
- Spent rows are kept, not deleted, so the audit trail can show a reset
  happened. `used_at` is what makes it single-use.

### Login throttling

Two independent limits, both backed by the `login_attempts` table:

- **Per account** — 5 failures in 15 minutes locks that email for 15 minutes.
  Stops a wordlist attack on one known user.
- **Per IP** — a larger budget across *all* accounts (4×). Catches credential
  stuffing: one failed attempt against each of 200 accounts never trips the
  per-account limit but is obviously an attack.

Both reset on success.

**Why a table rather than memory.** An in-memory counter resets on restart, and
the API runs four uvicorn workers each with their own memory — so an in-memory
limit of 5 would really be 20. A shared table is the only correct answer without
adding Redis to a project that does not otherwise need it. The lookup is one
indexed `COUNT`, negligible beside the bcrypt verification it guards.

The table is keyed by **email, not `user_id`**, because the attempts worth
counting are precisely the ones that did not match a real account.

### Configuration that refuses to be wrong

`config.py` runs a `model_validator` at startup. In production it raises — the
server does not boot — if:

- `SECRET_KEY` is still a placeholder. Every JWT would be forgeable by anyone
  who has read the repository: a complete authentication bypass.
- `SECRET_KEY` is shorter than 32 characters.
- `CORS_ORIGINS` contains a wildcard. The API accepts credentials, and a
  wildcard origin would let any site on the internet make authenticated requests
  on a signed-in user's behalf.

In DEBUG the placeholder is replaced with a random per-process key instead.
Developers get a working server, and tokens stop being valid across restarts —
which is correct, because a development key should never be durable.

---

## 7. Module deep dives

### 7.1 Academics

**Attendance** is bulk: one request per class, one transaction, upsert semantics
so re-saving a corrected register works rather than colliding with the `UNIQUE`
constraint.

**The eligibility arithmetic** (`utils/attendance_math.py`) is the feature that
justifies the module:

```
can miss:      m ≤ (attended × 100 / threshold) − held
must attend:   n ≥ (threshold × held − 100 × attended) / (100 − threshold)
```

Both are exact integer arithmetic. No floating-point comparison decides whether
someone sits an examination. The output is a sentence a student can act on —
*"You can miss 3 more classes and stay eligible"* — because a number of classes
is something a person can hold in their head walking to a lecture, and a
percentage is not.

**Marks** separate entry from release. Entry is per student, by the teacher.
Publishing is per subject+exam, by Faculty, and can be retracted. `is_published`
is filtered in SQL, not in React — a filter that lives only in the client still
puts the data on the wire.

**The timetable** has clash detection backed by
`UNIQUE (subject_id, day_of_week, time_slot)`, with a `check-clash` endpoint so
the UI can warn before the save rather than after the 409.

### 7.2 Complaints

A state machine with QR receipts. Filing generates a tracking token:

```
CMP-<uuid4 hex, 12>-<sha256(uuid + nanosecond timestamp) hex, 10>
```

The random half comes from `os.urandom` so it cannot be enumerated the way a
sequential id could. The digest half ties the token to the instant it was issued
and acts as a checksum, so a token invented by hand will not validate even if
the attacker guesses the random portion. 27–30 characters — short enough to scan
reliably and to print on a paper receipt, and it fits `VARCHAR(64)`.

Status changes go through one endpoint, so the workflow has one entrance and the
rules — legal transitions only, a note required to resolve, `resolved_at` set
from the server's clock — have one place to live.

### 7.3 Events — the capacity race

This is the most interesting piece of concurrency in the project.

**The naive version:** count the registrations, compare to capacity, insert.
That is a check-then-act race. Two students hitting "register" on the last seat
can both count 99 of 100, both pass the check, and both insert. The event is
oversold and nobody finds out until the door.

**What the system does instead:** each registration claims an explicit
`seat_no`, under

```sql
UNIQUE (event_id, seat_no)
```

The **database** rejects the duplicate claim. A lost race surfaces as an
`IntegrityError` that the application retries with the next seat number, rather
than as an oversold event nobody notices. A `SELECT ... FOR UPDATE` on the event
row serialises concurrent registrations under MySQL, so the retry path is rarely
taken at all — but it exists, and it is correct when it is.

**Check-in** is scan-and-admit. The door endpoint returns **200 with a reason**
rather than an error status for a rejection, because "already checked in" and
"wrong event" are answers the door staff need to read, not exceptions. A
separate preview endpoint looks a ticket up *without* spending it, and an undo
endpoint exists because scanning the wrong person happens.

### 7.4 Lost & found

Multipart upload — the row and its photograph arrive in one request. The
`Content-Type` header is deliberately *deleted* rather than set on the client,
because only the browser knows the multipart boundary string.

**The matching heuristic** (`utils/matching.py`) is deliberately kept out of the
router so it can be unit-tested on its own. A candidate matches when *all* of:

1. **Opposite type** — a Lost report is matched against Found listings.
   Like-against-like only ever surfaces duplicates.
2. **Same category** — coarse but reliable; a found calculator is never a lost
   umbrella.
3. **Still open** — an item already claimed cannot be the answer.
4. **Within ±14 days**, applied in *both* directions because reports arrive out
   of order — people often report a loss days after the item was handed in.

Candidates are then scored on shared description tokens, with stopwords removed.
The scoring is a **tie-breaker, not a claim of certainty**: the endpoint returns
suggestions for a human to judge, and every match is confirmed in person.

### 7.5 Audit — two layers on purpose

**The interceptor** catches every mutating request, including routes nobody
remembered to instrument and requests that were rejected. It derives a coarse
action and entity from the method and path. This is the safety net: it cannot be
forgotten, because no router has to remember it.

**Explicit calls** record what actually happened — *"Pending → Resolved"*,
*"seat 4 issued"* — inside the same transaction as the change. This is the
evidence.

They must not both fire, or the trail doubles. A router that writes a detailed
entry sets `request.state.audit_written` and the middleware skips its generic
one. Exactly one row per mutating request: the richest available.

**Failure isolation.** Audit logging never breaks a request. The middleware
writes on its own session, after the response is generated, inside a try/except
that swallows everything into a log line. A system that refuses to serve because
it cannot write a log is worse than one with a gap in the log.

**Sensitive data is never captured.** Request bodies are not recorded.
`POST /auth/login` and `POST /auth/register` both carry plaintext passwords;
recording either would put credentials in a table Admins can read.

---

## 8. The frontend

### Code splitting

Every page is loaded with `React.lazy`. Before that, the entire application —
every panel, Chart.js and the QR library included — was one 553 KB bundle a user
had to download in full just to see the login screen. Login and Register are now
the smallest possible download; everything else arrives on demand.

### Error boundaries

Each page is wrapped in its own `ErrorBoundary`, so a crash in one panel does
not take down the shell and the navigation.

### The axios layer

One instance, with interceptors handling token injection, 401 → logout, and
error normalisation. The backend guarantees `{"detail": ..., "request_id": ...}`
on every error path, so one line turns any failure into a renderable string —
and the request id gives the user something to quote.

### Route guards mirror the backend

Every protected route declares the roles allowed to reach it, matching the
server's dependencies. This is for user experience: the navigation a user sees
matches what the API will permit. The server enforces the same rules
independently, and it is the server's copy that is the security boundary.

`/audit-logs` is Admin-only rather than staff-wide, because the trail reveals
who did what — a Teacher could infer which student filed which complaint.

### Two dashboards

Students get a different home screen entirely, ordered by urgency rather than by
category, because they are asking *"what do I do today?"* not *"how is the
institution doing?"*.

---

## 9. Operations — migrations, retention, CI

### Alembic

Six revisions, each a real schema change with an upgrade and a downgrade:

| Revision | Change |
|---|---|
| `0001` | Initial schema |
| `0002` | `results.is_published`, staff department |
| `0003` | `event_registrations.seat_no` + the capacity constraint |
| `0004` | Audit request context — method, path, status code, user agent |
| `0005` | `login_attempts` |
| `0006` | `users.token_version`, `password_reset_tokens` |

`test_migrations.py` verifies that upgrade-then-downgrade returns the schema to
where it started — a downgrade that has never been run is a downgrade that does
not work.

### Retention

Three tables grow with every use and are never read once old: `audit_logs`,
`login_attempts`, `password_reset_tokens`. Left alone they grow without bound —
slow-motion on a campus system, but still a defect, because the audit table
becomes the largest in the schema within a year and the indexes that make it
fast to query are the same indexes that make it expensive to write.

The windows are not arbitrary. Each is the shortest period after which the data
genuinely has no reader:

| Table | Window | Reasoning |
|---|---|---|
| `audit_logs` | 365 days | An academic year. An investigation into last semester's marks must still find the approval that published them |
| `login_attempts` | 30 days | Nothing reads a row older than the 15-minute lockout; a month is slack for investigating a pattern |
| `password_reset_tokens` | 90 days | Spent permits kept only so the trail shows a reset happened |

Everything is idempotent and supports a dry run, because a job that deletes data
should be observable before it is trusted.

### CI

Four independent jobs, so a failure says *what* broke rather than just "CI
failed": backend tests, migrations up-and-down, the frontend build, and a
security sweep. A new push cancels an in-flight run on the same branch — there
is no value in testing a commit that has already been replaced.

---

## 10. Testing

**197 backend tests** across eight files:

| File | Tests | Covers |
|---|---|---|
| `test_platform.py` | 45 | Middleware, error handling, health, headers |
| `test_academics.py` | 39 | Subjects, attendance, results, publishing |
| `test_account_security.py` | 32 | Throttling, revocation, reset tokens |
| `test_complaints_events.py` | 31 | Workflows, the seat-claim race |
| `test_auth.py` | 29 | Registration, login, tokens |
| `test_attendance_math.py` | 14 | The eligibility arithmetic, exhaustively |
| `test_migrations.py` | 7 | Upgrade / downgrade round trip |

**40 frontend tests** (Vitest + Testing Library) across auth, the scanner and
the student dashboard.

---

## 11. The codebase, file by file

### Backend — `backend/app/`

| Path | Purpose |
|---|---|
| `main.py` | App construction, the four-layer middleware stack, health, exception handlers |
| `database.py` | Engine, session factory, `Base`, `wait_for_database`, `ping` |
| `models.py` | 13 ORM models (854 lines) |
| `schemas.py` | Pydantic contracts (1,071 lines) |
| `dependencies.py` | Authentication, `RoleChecker`, `require_min_role`, student scoping |
| `api/router.py` | Aggregates all 11 routers under `/api` |
| `core/config.py` | Typed settings + the production fail-fast validator |
| `core/security.py` | bcrypt, JWT mint/decode, reset-token generation |
| `core/audit.py` | The interceptor and `write_audit_log` |
| `core/throttle.py` | Two-axis login throttling |
| `core/email.py` | Background SMTP, multipart/alternative |
| `core/retention.py` | Idempotent retention with dry-run |
| `core/clock.py` | One clock for the whole application |
| `routers/academics.py` | 1,511 lines — subjects, timetable, attendance, results, assignments |
| `routers/events.py` | 967 lines — registration, seat claiming, QR check-in |
| `routers/analytics.py` | 675 lines — chart-ready aggregations |
| `routers/complaints.py` | 628 lines — the workflow and QR receipts |
| `routers/auth.py` | 516 lines |
| `routers/lost_found.py` | 419 lines |
| `routers/reports.py` | 358 lines — five PDFs |
| `routers/notices.py`, `audit.py`, `users.py`, `uploads.py` | |
| `services/pdf_service.py` | ReportLab document construction |
| `services/qr_service.py` | Token generation and PNG data-URI rendering |
| `utils/attendance_math.py` | Exact eligibility arithmetic |
| `utils/matching.py` | Lost & found scoring heuristic |
| `utils/storage.py` | Validated upload storage |

### Frontend — `frontend/src/`

21 pages, 5 shared components, the axios layer, `AuthContext`, and a theme
stylesheet — ~10,800 lines in total.

---

## 12. Design decisions worth defending

**MySQL over SQLite** — concurrent writers. A college has many teachers marking
registers at once, and SQLite serialises writes. (The mid-term CIMS build uses
SQLite deliberately, for setup reasons; see its `PROJECT.md` §11.1.)

**The database enforces integrity, not the handler.** Every uniqueness rule is a
constraint. Python checks exist to produce friendly messages, not correctness.

**Seat numbers rather than counting rows** — §7.3. The single clearest example in
the project of choosing the design that cannot be raced.

**One clock.** A Python-side default alongside every server default, so the
application and the database never disagree about "now".

**Deactivate, do not delete.** A hard delete cascades through a semester of
attendance and marks.

**503 for database failure, not 500.** 500 says "this request is broken"; 503
says "temporarily unable", which is accurate and tells the client to retry.

**Audit in two layers.** A safety net that cannot be forgotten, plus explicit
entries that carry the detail.

**Failure isolation for anything non-essential.** Email never blocks or fails a
request; audit logging never breaks one. The database write is the operation
that matters.

**Code splitting.** 553 KB down to a login screen that loads on its own.

---

## 13. Known limits and future work

Stated plainly, because a project document that claims no limits is not
credible.

| Limit | Impact | Direction |
|---|---|---|
| No Redis | Throttling and any future caching go through MySQL | Add Redis when a second API host exists |
| No WebSockets | Notices and check-in counts need a refresh | Server-sent events would be enough |
| Single-tenant | One college per deployment | Multi-tenancy is speculative until a second college exists |
| Local file storage | Uploads live on the API host's disk | S3-compatible object storage behind `utils/storage.py` |
| No full-text search | Lost & found matching is token overlap | MySQL full-text index, or a search engine if it outgrows that |
| Email is fire-and-forget | A failed send is logged, not retried | A task queue (Celery/RQ) with retries |
| No 2FA | Password plus throttling is the whole authentication story | TOTP for Admin accounts first |

---

## 14. Viva question bank

### Architecture

**Q1. Why FastAPI rather than Django?**

Because validation, dependency injection and API documentation come from the
same type annotations, so the three cannot drift apart. Django REST Framework
would bring an ORM, an admin site and a template engine, of which this project
uses one. FastAPI's dependency system is also what makes the RBAC guards
declarative — a route states its own access rule next to itself, and that rule
appears on the generated documentation page.

**Q2. Why is the middleware registered in that order?**

Starlette runs middleware in reverse registration order, so the last registered
is outermost. CORS is registered last so it is outermost, and a rejected
pre-flight stops immediately without waking anything else. Audit is registered
first so it is innermost and observes the real handler's status code, rather
than one a later layer rewrote.

**Q3. What does the request id buy you?**

Correlation. Every log line emitted while handling a request carries it, it is
returned in `X-Request-ID`, and it appears in every error body. A user reporting
a problem quotes twelve characters and the exact request is findable. Without it
a production log is a pile of unrelated sentences, and the alternative to
returning an id is returning a stack trace — which tells an attacker your file
paths and library versions.

### Database

**Q4. Explain the event capacity design and why the obvious version is wrong.**

The obvious version counts registrations, compares to capacity and inserts.
That is check-then-act: two students hitting register on the last seat can both
count 99 of 100, both pass, and both insert. The event is oversold and nobody
finds out until the door. Instead, each registration claims an explicit
`seat_no` under `UNIQUE (event_id, seat_no)`. The database rejects the duplicate
claim, so a lost race is an `IntegrityError` the application retries with the
next seat — not an oversold event. A `SELECT ... FOR UPDATE` on the event row
serialises the common case so the retry is rarely needed, but it is there and it
is correct.

**Q5. Why does every timestamp have both a Python default and a server default?**

Because they read different clocks. The server default asks the *database* for
the time; the application compares those values against `datetime.now()` in its
own process. A database container running UTC and an application container
running local time disagree by hours, and every "within the last N minutes"
comparison — login throttling, complaint turnaround, audit date filters —
silently stops working. The Python default makes ORM inserts and comparisons use
one clock; the server default remains for rows written outside the ORM.

**Q6. Why `SET NULL` on `audit_logs.user_id` rather than `CASCADE`?**

Because deleting an account must never erase the record of what that account
did. That is the entire purpose of an audit trail — if it could be cleared by
deleting the actor, it would be worthless in exactly the situation it exists
for.

### Security

**Q7. A JWT cannot be revoked. How does this system revoke one?**

With an integer. `users.token_version` starts at 0 and is embedded in every
token as a `tv` claim. `get_current_user` compares the claim to the row on every
request and rejects a mismatch. Bumping the counter — on a password change, a
reset, or "sign out everywhere" — invalidates every token issued before,
instantly, with no session store. Tokens minted before the feature existed have
no `tv` claim, and a missing claim is read as 0, so shipping it did not log
everyone out.

**Q8. Why is the reset token stored as a SHA-256 digest, and why not bcrypt?**

Stored as a digest because a database leak must not hand an attacker a working
reset link for every pending request — a password reset is a complete account
takeover. SHA-256 rather than bcrypt because bcrypt exists to make *guessing*
expensive, which matters for a human-chosen password with maybe 40 bits of
entropy. This token has 256 bits from a CSPRNG. It cannot be guessed, so the
slow hash buys nothing and only adds latency to every reset.

**Q9. Why is `login_attempts` keyed by email rather than `user_id`?**

Because the attempts worth counting are precisely the ones that did **not**
match a real account. An attacker guessing addresses generates no `user_id` at
all, and keying by user id would make them invisible to the throttle. It is also
why the table is separate from `audit_logs` — it is written on the hot path of
every login and must stay narrow and cheaply indexed.

**Q10. Why does throttling use the database instead of an in-memory counter?**

Because an in-memory counter resets on restart, and the API runs four uvicorn
workers each with their own memory — so an in-memory limit of five would really
be twenty. A shared table is the only correct answer short of adding Redis to a
project that does not otherwise need it, and the lookup is one indexed `COUNT`,
negligible beside the bcrypt verification it guards.

**Q11. What is the `jti` claim for?**

Uniqueness. Without it, two tokens minted for the same subject within the same
second have identical payloads and therefore identical signatures — which makes
refresh-token *rotation* a no-op, handing back the very token it was supposed to
replace.

**Q12. Why does the server refuse to start with a placeholder `SECRET_KEY`?**

Because a placeholder key is not a warning-level problem. Every JWT the server
issues would be forgeable by anyone who has read the repository, which is a
complete authentication bypass with no exploit required. A warning gets ignored;
refusing to boot means the mistake is found at deploy time rather than after an
incident. In DEBUG the placeholder is swapped for a random per-process key
instead, so developers get a working server and tokens correctly stop working
across restarts.

### Design

**Q13. Why two audit layers rather than one?**

Because they fail in opposite directions. The interceptor cannot be forgotten —
it catches every mutating request, including routes nobody instrumented and
requests that were rejected — but it only knows the method and the path.
Explicit calls know what actually happened, "Pending → Resolved", but a
developer has to remember to write one. Together you get complete coverage with
detail where it exists. They are prevented from doubling up by a flag on
`request.state`.

**Q14. Why does audit logging swallow its own exceptions?**

Because a system that refuses to serve because it cannot write a log is worse
than one with a gap in the log. Auditing is important; it is not more important
than the platform working. It also writes on its own session, after the response
has been generated, so a slow audit write cannot delay a user.

**Q15. Why is the lost & found matcher a heuristic rather than something
smarter?**

Because it returns *suggestions for a human to judge*, and every match is
confirmed in person anyway. The four hard filters — opposite type, same
category, still open, within ±14 days in both directions — do the real work; the
token-overlap score is a tie-breaker for ordering. Something smarter would add
a dependency and a training set to reorder a list a person reads in ten seconds.

**Q16. Why does the check-in endpoint return 200 for a rejected ticket?**

Because "already checked in" and "wrong event" are *answers*, not errors. The
door staff need to read the reason and act on it. Returning 403 or 409 would
push those cases into an error-handling branch in the client and make the reason
harder to display, when the request itself succeeded perfectly — it asked a
question and got an answer.

**Q17. What was the single biggest performance change you made?**

Code splitting the frontend. The whole application, including Chart.js and the
QR library, was one 553 KB bundle that a user had to download in full just to
see the login screen. Moving every page behind `React.lazy` means Login and
Register are the smallest possible first download and everything else arrives
when it is actually opened.

**Q18. What would you add next, and why that?**

Redis. It is the single dependency that unblocks the most: throttling would stop
touching MySQL on the login hot path, caching becomes possible for the analytics
aggregations, and it is a prerequisite for running more than one API host, which
is a prerequisite for everything else in §13.

---

## 15. Demonstration script

**1. Login** — mention throttling and identical error messages.

**2. Student** — dashboard ordered by urgency → attendance with the eligibility
sentence → published results → file a complaint and show the QR receipt.

**3. Teacher** — mark a register (bulk, upsert) → enter marks → note that the
publish control is disabled for this role.

**4. Faculty** — publish the exam → resolve the complaint with a note → show
that Resolved → Pending is refused by the state machine.

**5. Events** — create an event → register as a student → show the QR ticket →
scan it at `/verify` → scan it again and read the rejection reason → undo.

**6. Lost & found** — file a lost item with a photo → open the match suggestions
and explain the four filters and the score.

**7. Admin** — analytics dashboard with charts → generate a PDF report → the
audit log, filtered by action, showing the two-layer trail.

**8. Close** — `/docs`, then `pytest` (197 tests) and `npm test` (40 tests).

---

*Campus Service Hub v1.0.0 — Crimson College of Technology.
Companion document: `CIMS/PROJECT.md`, the mid-term build.*
