# Campus Service Hub

An integrated, role-based web platform that unifies the essential services of a
college campus — academic information, complaint handling, event management,
lost & found and notices — into a single application.

Submitted to **Crimson College of Technology**, Devinagar, Butwal
(Affiliated to Pokhara University, Department of Science and Technology).

**Team:** Asmita Subedi (24080703) · Bijaya Basyal (24080707) ·
Kamana Koirala (24080714) · Sabina Khanal (24080731)

---

## Technology stack

| Layer | Technology |
|---|---|
| Backend | FastAPI, SQLAlchemy 2.0, Pydantic v2, Passlib (bcrypt), python-jose (JWT), smtplib |
| Frontend | React 18, React Router 6, Bootstrap 5, Chart.js |
| Database | SQLAlchemy 2.0; MySQL 8 by default, PostgreSQL supported through `DATABASE_URL` |
| Reports / QR | ReportLab (PDF), qrcode (QR receipts and tickets) |
| Migrations | Alembic |

The interface uses a strict **crimson red and white** theme — flat surfaces,
1px borders, no gradients, shadows, animations or blur effects.

---

## Repository layout

```
campus-service-hub/
├── backend/
│   ├── app/
│   │   ├── main.py            FastAPI entry point, CORS, static mount
│   │   ├── database.py        Engine, SessionLocal, Base, get_db dependency
│   │   ├── models.py          All 13 entities (SQLAlchemy 2.0 declarative)
│   │   ├── schemas.py         Pydantic request/response contracts
│   │   ├── dependencies.py    get_current_user, RoleChecker, audit helper
│   │   ├── core/
│   │   │   ├── config.py      Env-driven settings
│   │   │   ├── audit.py       Global interceptor + write_audit_log
│   │   │   ├── clock.py       The one source of "now" in the system
│   │   │   ├── throttle.py    Login rate limiting
│   │   │   ├── email.py       SMTP service + every notification template
│   │   │   └── security.py    bcrypt hashing + JWT issue/decode
│   │   ├── api/router.py      Aggregates every feature router under /api
│   │   ├── routers/           auth, users, academics, complaints, events,
│   │   │                      lost_found, notices, analytics, reports, uploads
│   │   ├── services/          qr_service, pdf_service
│   │   └── utils/             storage (secure uploads), matching (lost & found)
│   ├── alembic/               Migration environment + versions
│   ├── scripts/
│   │   ├── seed_db.py         Async seeder — the whole college, ~254k rows
│   │   └── seed_data/         Curriculum catalogue + Nepali name pools
│   ├── tests/                 205 pytest tests + shared fixtures
│   ├── Dockerfile             Multi-stage build
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── api/               axios client + endpoint wrappers
│   │   ├── components/        Layout, ProtectedRoute, Charts, Common
│   │   ├── context/           AuthContext
│   │   ├── pages/             17 route components, incl.
│   │   │                      StudentAcademics, TeacherAcademics,
│   │   │                      ComplaintsPanel
│   │   ├── styles/theme.css   Crimson & white flat design system
│   │   ├── utils/format.js
│   │   ├── App.jsx            Route table with per-route role guards
│   │   └── main.jsx
│   ├── vite.config.js         Dev proxy to the FastAPI server
│   ├── Dockerfile             Build + nginx runtime
│   ├── nginx.conf             Static serving and API reverse proxy
│   └── package.json
├── .github/workflows/ci.yml   Tests, migrations, build, security sweep
├── docs/
├── docker-compose.yml         Full stack: db, migrate, backend, frontend
└── .env.docker.example        Copy to .env before the first compose up
```

---

> **Why is it built this way?** See
> **[ENGINEERING_DECISIONS.md](ENGINEERING_DECISIONS.md)** — every deliberate
> choice, the alternative rejected, and what it would cost to change.
>
> **Looking for the full technical write-up?** See
> **[DOCUMENTATION.md](DOCUMENTATION.md)** — every table, every endpoint, every
> algorithm and every design decision, in one place.
>
> **Just want to run it?**
>
> ```bash
> ./start.sh          # macOS / Linux / Git Bash
> start.bat           # Windows
> ```
>
> One command sets everything up and launches it. See **[RUNNING.md](RUNNING.md)**
> for the details, demo accounts and a ten-minute walkthrough.

## Getting started

### 1. Database

```sql
CREATE DATABASE campus_hub_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 2. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env             # then edit DB_USER / DB_PASSWORD / SECRET_KEY

alembic upgrade head             # create the schema
python scripts/seed_db.py        # optional: load the demo dataset

uvicorn app.main:app --reload
```

* API — <http://localhost:8000>
* Interactive docs — <http://localhost:8000/docs>

Generate a production `SECRET_KEY` with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

### 3. Frontend

```bash
cd frontend
npm install
npm run dev                      # http://localhost:5173
```

Vite proxies `/api` and `/static` to `http://localhost:8000`, so no CORS
configuration is needed in development.

---

## Demo accounts

Created by `python scripts/seed_db.py`. Password for all: **`Campus@123`**

| Role | Email |
|---|---|
| Admin | `admin@crimson.edu.np`, `registrar@crimson.edu.np` |
| Faculty | `hod.bcsit@`, `hod.bca@`, `hod.bba@`, `hod.bpharm@`, `hod.mlt@`, `hod.nursing@`, `hod.bph@`, `hod.bns@` |
| Teacher | name-based, e.g. `bishal.karki@crimson.edu.np` |
| Student | name-based, e.g. `asmita.gurung@crimson.edu.np` |

Teachers and students are named people rather than numbered slots, so the
seeder prints one working address of each when it finishes. Any row's email
works — read one off **User Management** as Admin.

---

## Role-based access control

Permissions attach to roles, and roles form a level hierarchy — the model
described by Sandhu et al. (1996) and cited in the project proposal.

| Level | Role | Capabilities |
|---|---|---|
| 1 | Student | Own profile, schedule, attendance, results, assignments; file complaints; register for events; lost & found; read targeted notices |
| 2 | Teacher | Mark attendance, enter marks (as drafts), post assignments — for their own subjects only; verify QR codes; publish notices; move complaints Pending → In Progress → Resolved |
| 3 | Faculty | Everything above plus subject and timetable management, **publishing results**, reopening resolved complaints, user listing, audit trail |
| 4 | Admin | Full control — user creation, role changes, deletion, system analytics |

Two guard styles are available in `dependencies.py`:

```python
RoleChecker(["Admin", "Faculty"])    # explicit allow-list
require_min_role(UserRole.TEACHER)   # hierarchical: this level or higher
```

The frontend mirrors these rules in `App.jsx` for user experience only — the
server enforces them independently on every request.

---

## Academic module rules

### Result publication is a two-person process

`results.is_published` separates *entering* marks from *releasing* them:

* A **Teacher** enters marks via `POST /api/academics/results`. The row is
  always created with `is_published = False` — the endpoint does not accept a
  publish state from the client, so a teacher cannot self-approve.
* A **Faculty** member releases them via `PUT /api/academics/results/{id}/publish`
  or `PUT /api/academics/results/publish-batch`. `published_at` and
  `published_by` record who released what, and when.
* Any later change to the marks **retracts publication automatically**, so a
  student can never read a stale figure that has since been corrected.
* Students receive only published rows, and that filter is part of the SQL
  `WHERE` clause — an unpublished mark is never loaded into memory for a student
  request.

### Timetable clash detection

`POST /api/academics/schedule` rejects a block that would create any of three
conflicts, returning **400** with every problem listed at once:

1. **Room clash** — two classes in one room at one time.
2. **Teacher clash** — one teacher expected in two places.
3. **Cohort clash** — two subjects of the same semester *and* department in the
   same slot, which would force students to choose.

`POST /api/academics/schedule/check-clash` runs the same validation without
writing, so the UI can warn before the user saves.

### Enrolment is derived, not stored

There is no enrolment table. A student is treated as enrolled in a subject when
the semesters match and the departments match — a subject with
`department IS NULL` is open to every department of that semester. This drives
the role-scoped responses of `/subjects`, `/schedule` and `/assignments`.

### Attendance timeseries

`GET /api/academics/attendance/student/{id}` returns four pre-aggregated series
so the frontend charts nothing itself:

| Field | Shape | Chart |
|---|---|---|
| `by_date` | one point per class date | line |
| `by_month` | semester trend | line |
| `by_subject` | categorical, each with a nested date series | grouped bar |
| `status_split` | Present vs Absent totals | doughnut |

Grouping happens in SQL via `GROUP BY` over a portable `CASE` expression, so no
dialect-specific date function is used anywhere and the same query runs on MySQL
in production and SQLite under test.

---

## Event module rules

### Capacity is enforced by the database, not by application logic

The obvious implementation — count the registrations, compare to capacity,
insert — is a check-then-act race. Two requests arriving together can both read
"one seat left" and both insert.

**This was not theoretical.** A test that released 12 threads simultaneously at
a 4-seat event saw all 12 succeed, leaving `seats_taken = 12` against
`capacity = 4`. `SELECT … FOR UPDATE` alone did not prevent it, because the
lock is only honoured by backends that implement row locking — and a correctness
guarantee should not depend on that.

The fix is two-layered:

1. **The guarantee.** Every registration claims an explicit
   `event_registrations.seat_no`, and the unique constraint
   `(event_id, seat_no)` makes the *database* reject a duplicate claim. A lost
   race raises `IntegrityError`, which the endpoint catches and retries with a
   recomputed seat number, inside a `SAVEPOINT` so the failed attempt does not
   abort the transaction. The retry loop is bounded at 8 attempts.
2. **The optimisation.** `SELECT … FOR UPDATE` on the event row still serialises
   contenders on MySQL, so the retry path is rarely reached at all.

Re-running the same test after the fix: exactly 4 of 12 succeed, the other 8
receive a clean `409`, and the claimed seats are `[1, 2, 3, 4]` — contiguous,
no gaps, no duplicates. At 30 threads for 10 seats the seats claimed are
`[1 … 10]`.

### Ticket reuse is the only thing a QR code can defend against

A QR code is a bearer token: a photograph of it *is* the ticket. There is no way
to stop a token being copied, so the guarantee is that it is valid exactly once.

`POST /api/events/verify-checkin` returns **HTTP 200** for every outcome and
distinguishes them with a stable `reason` code, because a rejected scan is a
normal event at a door — the scanner UI needs to render a red verdict and stay
on the same screen, not handle an exception:

| `reason` | Meaning |
|---|---|
| `approved` | First valid scan. `checked_in` flips to `True`, `checked_in_at` is stamped. |
| `already_used` | **Rejected.** Reports when the ticket was first used, so gate staff can see it. |
| `unknown_token` | Forged, mistyped or foreign token. |
| `registration_closed` | The event was cancelled after the ticket was issued. |

Genuine authorisation failures (a Student calling this route) still raise `403`.

`POST /api/events/verify-checkin/preview` performs the same lookup **without**
spending the ticket, for a help desk that needs to answer "is this genuine?"
away from the door.

`DELETE /api/events/registrations/{id}/checkin` reverses a mistaken scan, gated
at **Faculty** rather than Teacher: if the gate operator could silently un-spend
a ticket, the single-use guarantee would be worth nothing. The reversal is
audited, so the trail shows both the original scan and the correction.

### Other guard rails

* An event cannot be created in the past, and the same title may not repeat at
  the same venue on the same day.
* Capacity may be **raised** freely but never cut below the seats already
  issued — that would silently invalidate tickets students are holding.
* Closing registration stops new sign-ups but does **not** invalidate issued
  tickets; those attendees can still be admitted.
* A student cannot cancel after checking in, because the record is the
  attendance evidence.

---

## Complaint module rules

### Token generation

`qr_token` is `CMP-<uuid4 hex, 12>-<sha256(uuid+ns) hex, 10>`:

* `uuid.uuid4()` draws from `os.urandom`, so the random half is unguessable and
  the token space cannot be walked to discover other students' tickets.
* The digest half binds the token to the nanosecond it was issued and acts as a
  checksum — a hand-invented token will not validate.
* The token carries no personal data, so a lost paper receipt reveals nothing.

### Status workflow

Transitions are declared explicitly, and anything outside the table is a 400:

| From | May move to |
|---|---|
| Pending | In Progress, Resolved |
| In Progress | Pending, Resolved |
| Resolved | In Progress *(Faculty or Admin only)* |

Resolving requires a `resolution_note`, so a ticket is never closed without a
recorded reason. Status can **only** change through
`PUT /api/complaints/{id}/status` — `PUT /api/complaints/{id}` explicitly
rejects a status field so the transition rules and audit entry cannot be
bypassed.

### Visibility

| Role | Sees |
|---|---|
| Student | Only their own complaints |
| Teacher | Assigned to them, plus their department's complaints |
| Faculty | Assigned to them, plus their whole department |
| Admin | Everything |

Department scoping joins `users.department` against
`student_profiles.department`. A staff account with no department set falls back
to assigned-only visibility — it fails closed, not open.

---

## The student dashboard is not the staff dashboard

They were the same screen with different numbers, and that was wrong. The two
audiences are asking different questions:

* **Staff** — "how is the institution doing?" A dense grid of equal-weight
  metrics is right, because no single figure outranks the others.
* **A student** — "am I in trouble, and what do I do today?" Ordered by
  **urgency**, not by category.

`StudentDashboard.jsx` shares **no layout component** with the staff screens —
no `Stat`, no `Card`, no metric grid. It is built from its own parts, in this
order:

1. **Exam eligibility** — one dominant verdict, because it is the single fact
   with real consequences attached
2. **Today** — a timeline of the day's classes with the current one marked
3. **Attendance per subject** — worst first, with the 75% line drawn *on* the
   meter rather than left implied
4. **Due soon** — a countdown column, overdue first
5. Everything else compressed into links

### Headroom, not percentages

"You are at 78%" leaves a student to work out for themselves whether skipping
tomorrow costs them their exam eligibility. So the API answers the question they
actually have:

> *You can miss 3 more classes and stay eligible.*
> *Attend the next 4 classes without missing any to return above the line.*

Both come from `app/utils/attendance_math.py`, computed with **integer**
arithmetic — no floating-point comparison decides whether someone sits an
examination — and returned by `/academics/attendance/summary` and
`/academics/attendance/student/{id}`.

It lives on the backend, not in the browser, for three reasons: the threshold is
already a single source of truth in settings, the maths is unit-tested there,
and any future client gets it for free.

`tests/test_attendance_math.py` sweeps every combination up to 60 classes and
asserts two properties that a spot-check would miss: taking the full stated
allowance always stays at or above the line, and one more always falls below —
so the number is both **safe** and **minimal**.

---

## Testing

```bash
cd backend
pip install pytest pytest-cov
PYTHONPATH=. pytest                       # 205 backend tests, ~75 seconds
PYTHONPATH=. pytest -m security           # authorisation and input validation
PYTHONPATH=. pytest --cov=app             # with coverage
```

| File | Covers |
|---|---|
| `test_auth.py` | Registration, login, throttling, refresh rotation, RBAC |
| `test_academics.py` | Subject scoping, timetable clashes, attendance, publishing |
| `test_complaints_events.py` | QR receipts, complaint workflow, capacity, ticket reuse |
| `test_platform.py` | Notice targeting, uploads, matching, analytics, audit, config |
| `test_attendance_math.py` | Headroom arithmetic, swept exhaustively at the boundaries |
| `test_migrations.py` | The chain applies from nothing and matches the ORM |

Three decisions behind the suite:

* **A fresh in-memory database per test**, applied with an `autouse` fixture.
  Isolation should not be something a test has to opt into — one that forgot
  would pass or fail depending on what ran before it.
* **bcrypt is reduced to 4 rounds in tests.** Production uses 12, which is
  correct there and ruinous here: the shared fixture alone creates nine
  accounts, so the suite would spend minutes on key stretching. The *algorithm*
  is unchanged, so every code path is still exercised — only the cost parameter
  differs. A suite too slow to run does not get run.
* **What SQLite cannot prove is proved another way.** `SELECT … FOR UPDATE` is a
  no-op there, so the event-capacity test asserts the unique constraint exists
  *and* compiles the query against the MySQL dialect to confirm the lock really
  reaches production.

---

## The clock

Every timestamp comes from `app/core/clock.py`. That module exists because the
codebase previously had three different notions of "now" and they disagreed:

| Source | Returned |
|---|---|
| `server_default=func.now()` | the **database's** time — UTC in a container |
| `datetime.now()` | the **application's** local time |
| `datetime.now(timezone.utc)` | aware UTC, written into a *naive* column |

At +05:45 these were nearly six hours apart, and the consequences were real:

* **login throttling never triggered** — every attempt looked older than the
  window, so the rate limit counted zero failures forever;
* a complaint's `resolved_at` sorted **before** its `created_at` in the audit
  history;
* turnaround averages were computed across a six-hour phantom gap.

The rule now: one function, one clock, naive local time matching the naive
`DATETIME` columns. Nothing calls `datetime.now()` directly. The single
exception is JWT `iat`/`exp`, which RFC 7519 defines as UTC epoch seconds —
`core/security.py` uses explicit UTC there and says why.

---

## Hardening

### The server refuses to start unsafely

`Settings` validates itself, and in production (`DEBUG=False`) raises rather
than boots when:

* `SECRET_KEY` is still a placeholder — every JWT would be forgeable by anyone
  who has read the repository, which is a complete authentication bypass;
* `SECRET_KEY` is under 32 characters;
* `CORS_ORIGINS` contains a wildcard while the API accepts credentials.

In development the placeholder is swapped for a random per-process key instead,
so tokens simply stop surviving a restart — which is correct for a dev key.

### Login throttling

Five failures in fifteen minutes locks an account; one IP address gets four
times that budget across all accounts, which catches credential stuffing that
never trips a per-account limit. Counters live in `login_attempts` rather than
memory: the API runs four uvicorn workers, so an in-memory limit of five would
really be twenty.

The check runs **before** the password is verified, so a locked account costs an
indexed lookup rather than a bcrypt hash — a lockout cannot be used to burn CPU.
A successful login resets the counter, so a user who mistypes four times and
then succeeds starts clean.

### Refresh tokens

Access tokens last an hour; refresh tokens last a week and are used only at
`POST /auth/refresh`. Rotation issues a new refresh token on every use, so a
captured one has a bounded life.

Two details that were bugs before they were features:

* **The rotated token was identical to the old one.** Two JWTs minted for the
  same subject in the same second had byte-identical payloads. A `jti` claim
  fixes it — without it, rotation was a no-op that handed back the very token it
  claimed to replace.
* **The browser refreshes once, not once per request.** A dashboard fires
  several calls at once, so an expired token produces a burst of 401s.
  `api/client.js` starts a single refresh and queues the rest against it —
  otherwise each would trigger its own refresh, and with rotation each would
  invalidate the last.

### Health probes

`/health` is liveness and deliberately does **not** touch the database: a
liveness probe failing on a database blip would have the orchestrator restart a
healthy API, which fixes nothing and drops in-flight requests. `/health/ready`
does check, returning 503 so a load balancer stops routing here.

### Error handling

Four handlers, all returning `{detail, request_id}` so the frontend has one
shape to parse. A database failure becomes 503 rather than 500 — more accurate,
and it tells the client to retry. Unhandled exceptions log the trace and return
a sentence: a default 500 can otherwise leak file paths and local variables.

---

## Audit trail

Every state-changing request — POST, PUT, PATCH, DELETE — is recorded. Reads are
not: a GET changes nothing, and logging it would bury the entries that matter.

### Two layers, one row

| Layer | What it catches |
|---|---|
| `AuditMiddleware` (`core/audit.py`) | **Everything** mutating, including routes nobody instrumented and requests that were *rejected*. Derives the action and entity from the method and path. The safety net — it cannot be forgotten. |
| `write_audit_log(...)` | The domain detail a router actually knows: `"Pending -> Resolved"`, `"seat 4 issued"`. Written inside the same transaction as the change. The evidence. |

They must not both fire, or the trail doubles. A router that writes a detailed
entry sets `request.state.audit_written`, and the middleware skips its generic
row and merely stamps the status code. **Exactly one row per mutating request** —
the richest available.

### Why the status code matters

The middleware runs *after* the endpoint, so the outcome is known. Without
`status_code` an audit trail cannot distinguish a delete that succeeded from one
the server rejected — which is precisely the question an audit is asked. A
student's failed attempt to publish a notice is recorded as `403`, an
unauthenticated deletion attempt as `401` with a NULL actor.

### What is never recorded

Request bodies. `POST /auth/login` carries a plaintext password and
`/auth/register` carries another; storing either would put credentials in a table
Admins can read. Only method, path, actor and outcome are kept. This is verified
by a test that scans every `detail` field for the demo password.

### Failure isolation

Audit logging runs on its own session, after the response is generated, inside a
try/except that swallows everything into a log line. If the audit table is
unreachable the platform keeps serving — a system that refuses to work because it
cannot write a log is worse than one with a gap in the log. There is a test that
makes the audit layer throw and asserts the request still returns 201.

### Read-only by design

`GET /api/admin/audit-logs` is **Admin only** — the trail reveals who did what,
so a Teacher could infer which student filed which complaint from the entity ids.
There is no endpoint to edit or delete an entry: a log its subjects can rewrite
is not an audit log.

Pagination is server-side and returns `total` separately from the page, because
a capped page of 50 rows cannot otherwise tell you whether there are 50 entries
or 12,000. Ordering is `timestamp DESC, log_id DESC` — the second key matters,
or rows written in the same second would shuffle between pages and one could be
shown twice while another was skipped.

---

## Seeding for the demonstration

```bash
cd backend
python scripts/seed_db.py --reset
```

Async SQLAlchemy 2.0 throughout. The seed is the college as it actually
runs — the eight Pokhara University programmes CCT offers, every semester of
each, and the published syllabus behind them:

| | |
|---|---|
| Programmes | 8 — BCSIT, BCA, BBA, B.Pharm, B.Sc.MLT, B.Sc.Nursing, BPH, BNS |
| Users | 2,560 — 2 Admin, 8 department heads, 74 Teachers, 2,476 Students |
| Subjects / schedules | 377 / 783 (no room, teacher or cohort clash) |
| **Attendance marks** | **190,908** |
| **Result entries** | **53,990** (43,384 published, 10,606 in draft) |
| Everything else | 522 assignments, 260 complaints, 14 events with 2,210 registrations, 60 lost & found, 36 notices, 420 audit entries |

About 254,000 rows in half a minute. `--scale medium` halves the roll and
`--scale demo` cuts it to a tenth; the curriculum is identical at every scale,
because it is the real syllabus rather than something generated.

Course names, codes and credits come from the programme pages at
<https://cct.edu.np>. Where Pokhara University publishes only a semester
credit total, per-course credits follow its stated rule — theory three,
practicals and seminars one — and `scripts/seed_data/curriculum.py` says so at
the top rather than leaving the reader to wonder.

Four properties worth knowing:

* **It re-counts from the database.** Every table is counted after the commit,
  from the database rather than from the script's own tallies, and an empty
  table fails the run.
* **The timetable is solved, not sprayed.** Three weekly slots per lecture
  course, allocated against three constraints at once — a cohort cannot be in
  two places, a teacher cannot teach two classes at one hour, and a room holds
  one class. The API enforces the same rules on manual edits, so a seeded
  timetable that broke them would be one the application itself would reject.
* **One transaction.** A failure anywhere leaves the database untouched rather
  than half-populated. Inserts go parents-first with a flush between batches, so
  no foreign key is ever written from a guessed id.
* **Reproducible.** A fixed random seed means a rehearsal and the defence itself
  show identical figures.

Each student carries a fixed attendance propensity, so percentages spread from
39% to 100% across the 75% threshold rather than clustering — 16% of the roll
sits below the line, which is what makes the eligibility flag on the dashboard
mean anything. Marks are drawn around the same propensity, so attendance
predicts results the way a viewer expects.

Publication is left mid-workflow on purpose: the previous semester is
published in full, the current semester's first internal is out, and every
second internal sits in draft waiting for a department head — so the Faculty
approval screen always has something to approve.

Nobody real appears in the data. The college publishes its department heads by
name; those names are not used. Every person is assembled from Nepali name
pools spanning the communities a Rupandehi roll actually contains.

---

## Deployment

```bash
cp .env.docker.example .env      # then edit: set real passwords and SECRET_KEY
docker compose up -d --build
```

The app is then on <http://localhost>, with the API proxied at `/api`.

| Service | Role |
|---|---|
| `db` | MySQL 8 with a healthcheck that *authenticates* rather than just pinging |
| `migrate` | Runs `alembic upgrade head`, then exits |
| `backend` | uvicorn, 4 workers, `--proxy-headers` |
| `frontend` | nginx serving the built bundle and reverse-proxying the API |

Decisions behind the compose file:

* **Migrations are a separate one-shot service.** Putting `alembic upgrade` in
  the API's start command would have four uvicorn workers racing to migrate the
  same database simultaneously. `service_completed_successfully` makes the API
  wait for it.
* **Healthcheck ordering, not just `depends_on`.** A MySQL container reports
  "started" long before it accepts connections, so the migration would lose the
  race on a cold boot.
* **Compose fails fast on missing secrets.** `${SECRET_KEY:?...}` refuses to
  start without a real key rather than silently booting with a default.
* **Only nginx is published.** The database and API are reachable only on the
  internal network.
* **Same origin in production.** The bundle calls `/api` on its own origin and
  nginx proxies it, so CORS never applies and no credentialed cross-origin
  request has to be permitted.
* **Non-root containers.** Both images run as an unprivileged user, and the
  backend's compiler toolchain stays in the build stage.
* **Uploads live in a named volume**, so rebuilding the image does not delete
  every photograph students have posted.

---

## Notice targeting

A notice carries two optional targets, and **NULL means "everyone"** in each:

| `target_role` | `target_dept` | Reaches |
|---|---|---|
| NULL | NULL | every user |
| Student | NULL | every student, any department |
| NULL | BCA | everyone attached to BCA |
| Student | BCA | BCA students only |

Department lives in two tables because students and staff are modelled
differently — a student's is on `student_profiles.department`, a teacher's or
faculty member's is on `users.department`. The reader's department is resolved
from whichever applies, so a department-targeted notice reaches that
department's staff as well as its students.

A reader with **no** department resolves to `None` and therefore matches only
`target_dept IS NULL`. It fails closed: an unscoped account never sees another
department's notices. (This is why an Admin's *filtered* view shows only global
notices — `all_notices=true` is the deliberate way to see everything.)

Faculty are confined to their own department when publishing: leaving
`target_dept` blank is interpreted as "my department", not "campus-wide",
because addressing the whole institution should be a deliberate Admin act rather
than an omission.

All of this is expressed inside the `select()`, so a notice the reader is not
entitled to is never loaded into the process.

---

## Lost & Found

### Uploads are multipart, and the file is not trusted

`POST /api/lost-found` takes `multipart/form-data` so the listing and its photo
arrive together. The two-step alternative (upload, get URL, then post JSON)
leaks an orphaned file every time the second request never arrives.

`app/utils/storage.py` handles the file, and treats everything the client sends
as hostile:

| Threat | Mitigation |
|---|---|
| Path traversal (`../../etc/passwd`) | The client filename is **discarded**; storage uses a fresh UUID. The resolved destination is asserted to sit inside the upload root. |
| Content-type spoofing | The `content_type` header is a hint only. The real check is **magic bytes** — a `.png` starting with `MZ` is rejected. |
| Stored XSS | SVG is excluded from the allow-list entirely; it can carry `<script>` and would execute if served inline from our own origin. |
| Disk exhaustion | The stream is copied in 64 KB chunks and aborted the moment it exceeds 5 MB — never buffered whole. |
| Orphaned files | The upload is deleted if the database insert fails, and when the listing is later deleted. |

### Matching

`app/utils/matching.py` is a standalone utility so it can be tested on its own.
A candidate matches when **all** of: opposite type, same category, still open,
and reported within **±14 days** — the window applies in both directions because
reports arrive out of order.

Candidates are then scored 0–100 as a tie-breaker: **50** for shared significant
words across title and description (Jaccard, stop-words removed), **30** for
date proximity decaying across the window, **20** for a matching location. The
endpoint returns *suggestions* for a human to judge, never a verdict.

Posting a "Found" item returns the matching loss reports **in the same
response**, so whoever handed in a wallet immediately sees who lost it.

---

## Analytics

Three endpoints return payloads already shaped for Chart.js. Every figure is a
SQL aggregate — `func.count`, `func.sum` over a portable `CASE`, `func.avg`
under a `GROUP BY`. No endpoint loads a table into Python to count it.

| Endpoint | Grouping | Chart |
|---|---|---|
| `/analytics/attendance-trends` | `GROUP BY date` and `GROUP BY subject_id, date` | line |
| `/analytics/complaint-resolution` | `GROUP BY status`, plus `func.avg` turnaround | bar |
| `/analytics/event-participation` | `GROUP BY event_id` over a LEFT OUTER JOIN | pie |

Two details worth stating:

* **Series are padded to a shared axis.** Every per-subject series is
  zero-filled to the same length as `labels`, so a subject with no class on a
  given day produces a zero point rather than a shorter array — which would
  silently misalign the chart.
* **The event join is an outer join.** An event with zero registrations still
  appears with a zero. A 0% turnout is a finding, not a gap in the data.

### Flat chart contract

`AdminDashboard.jsx` applies these through a single shared `FLAT_BASE`, so the
three charts cannot drift apart:

```js
animation: false                    // no draw-in, no morph on update
animations: {colors,x,y}: false     // no per-property easing
transitions.active.animation: 0     // no hover transition
hover.animationDuration: 0          // no hover easing
elements.line.tension: 0            // straight segments, never curved
elements.{bar,arc}.borderRadius: 0  // square bars and arcs
tooltip.animation: false            // tooltips appear instantly
tooltip.cornerRadius: 0             // square tooltips
tooltip.displayColors: false        // no colour-swatch chrome
```

The palette is crimson `#C8102E`, its two darker shades, white, and flat
greys/black. No third hue appears anywhere: the absent-percentage line is
distinguished by a **dash pattern**, and resolved complaints by **grey**, rather
than by introducing a new colour.

---

## Notifications and reports

### Email

`app/core/email.py` is the single SMTP service. Three properties matter:

* **Never blocks the request.** Every call site dispatches through FastAPI
  `BackgroundTasks`, so the response is already sent before the socket opens.
* **Never fails the request.** `send_email` returns a bool and swallows
  transport errors into a log line — a complaint must not fail to save because
  the mail relay is down.
* **Never sends in development.** With `EMAIL_ENABLED=False` (the default) it
  logs what it *would* have sent, so tests need no mock.

Messages are `multipart/alternative` with both parts generated from the same
source lines, so the plain-text and HTML bodies cannot drift apart.

Two triggers are wired as specified:

* **Complaint resolved** — fires only on the transition *into* `Resolved`, not
  on every status change, so reopening and re-resolving does not send a duplicate
  closure notice. Other transitions use the generic status email.
* **Event registration** — carries the **raw QR token string** deliberately. It
  is the fallback when an attendee cannot open the app at the gate: staff can key
  the token into the scanner by hand, so a flat battery does not cost someone
  their seat.

### PDF reports

`GET /api/reports/system-summary` (Admin only) streams a flat PDF of the
headline totals. The numbers come from `build_system_summary`, the same function
behind `GET /api/analytics/system-summary` — so the document and the dashboard
can never quote different values for the same metric.

Reports are streamed from memory via `StreamingResponse`, never written to disk:
nothing to clean up, no stale copy to leak, and concurrent requests cannot
collide over a shared filename.

### Downloading a PDF in React

`frontend/src/utils/download.js` handles two things that are easy to get wrong:

1. **Object URL cleanup.** `createObjectURL` pins the blob in memory for the
   document's lifetime; without the matching `revokeObjectURL` every download
   leaks, which adds up on a dashboard left open all day.
2. **Errors arrive as blobs.** With `responseType: 'blob'`, axios wraps a JSON
   error body in a Blob too — so `error.response.data.detail` is a Blob and the
   user would see `[object Blob]`. `readBlobError` reads it back as text and
   parses it, so a 403 still surfaces a readable sentence.

---

## Database design notes

* **Cascades.** `ON DELETE CASCADE` is used where a child row is meaningless
  without its parent (attendance, results, registrations). `ON DELETE SET NULL`
  is used where history must survive the parent — most importantly on
  `audit_logs.user_id`, so deleting an account never erases the record of what
  it did.
* **Indexing.** Every categorical column (`role`, `status`, `type`,
  `department`, `semester`) and every temporal column (`date`, `created_at`,
  `timestamp`, `event_date`, `due_date`) is indexed, plus composite indexes
  matching the exact filters the dashboard issues — `(subject_id, date)`,
  `(status, created_at)`, `(event_id, checked_in)`.
* **Uniqueness.** Natural keys are enforced at the database level:
  one attendance mark per student/subject/date, one result per
  student/subject/exam, one registration per student/event.
* **Bidirectional relationships.** Every `relationship()` declares
  `back_populates`, with `passive_deletes=True` so MySQL performs cascading
  deletes rather than the ORM loading every child first.

---

## Security

| Concern | Measure |
|---|---|
| Password storage | bcrypt (12 rounds) via passlib; plaintext never stored or logged |
| Sessions | Stateless HS256 JWTs with `exp`, `iat` and a `type` claim so an access token cannot be replayed as a refresh token |
| Revocation | `get_current_user` re-reads the database on every request, so a deactivated account loses access immediately |
| Account enumeration | Login returns one generic message for both unknown email and wrong password |
| QR tokens | `secrets.token_urlsafe` (CSPRNG), not sequential ids — receipts cannot be forged or enumerated |
| Ticket reuse | Check-in is single-use; a re-scanned token is rejected |
| Uploads | Extension allow-list, 5 MB cap, stored under a fresh UUID filename — path traversal and overwrite are impossible |
| Data scoping | Students are hard-scoped to their own rows in the query itself, not by filtering after the fact |
| Auditing | Every privileged action is written to `audit_logs` inside the same transaction as the action |
| CORS | Explicit origin list; never a wildcard, because the API accepts credentials |

---

## API summary

| Group | Endpoints |
|---|---|
| Authentication | `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `PUT /api/auth/password` |
| Users | `GET/POST /api/users`, `GET/PUT/DELETE /api/users/{id}`, `/users/teachers`, `/users/students`, `/users/me/profile` |
| Academics | `/api/academics/subjects`, `/api/academics/schedule` (+ `/check-clash`), `/api/academics/attendance` (+ `/summary`, `/student/{id}`), `/api/academics/results` (+ `/student/{id}`, `/{id}/publish`, `/publish-batch`), `/api/academics/assignments` |
| Complaints | `POST /api/complaints`, `GET /api/complaints`, `/{id}/receipt`, `/{id}/history`, `PUT /{id}/status`, `PUT /{id}`, `POST /api/complaints/verify` |
| Events | `/api/events`, `/{id}/register`, `/{id}/registration`, `/me/registrations`, `/registrations/{id}/ticket`, `/{id}/stats`, `/{id}/checkin-log`, `POST /api/events/verify-checkin` (+ `/preview`), `DELETE /registrations/{id}/checkin` |
| Lost & Found | `POST /api/lost-found` (multipart), `GET /api/lost-found`, `/categories`, `/{id}/matches`, `/{id}/image`, `/{id}/status` |
| Notices | `/api/notices` (Faculty/Admin to publish; reads are role- and department-filtered) |
| Audit trail | `/api/admin/audit-logs` (+ `/stats`, `/actions`, `/entities`, `/{id}`) — Admin only |
| Analytics | `/api/analytics/admin`, `/student`, `/teacher`, `/audit-logs`, `/attendance-trends`, `/complaint-resolution`, `/event-participation`, `/system-summary` |
| Reports (PDF) | `/api/reports/system-summary`, `/attendance`, `/complaints`, `/events`, `/my-result` |
| Uploads | `/api/uploads/image`, `/api/uploads/document` |

Full interactive documentation is generated automatically at `/docs`.

---

## Key algorithms

* **Attendance percentage** — classes attended ÷ classes held, per student per
  subject, computed with a SQL aggregate. Anything below the configurable
  threshold (default 75%) is flagged and triggers an email warning.
* **QR generation and verification** — a CSPRNG token is generated, encoded as
  a PNG data URI, and stored. On verification the token is looked up; a valid,
  unused token confirms the complaint or checks the attendee in, and an invalid
  or already-used token is rejected.
* **Lost & found matching** — a new report is matched against listings of the
  opposite type, in the same category, still open, reported within ±14 days.
* **Analytics aggregation** — attendance by subject, complaints by status and
  category, and event participation are all produced by grouped SQL queries and
  rendered with Chart.js.

---

## Production notes

```bash
# Backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4

# Frontend
npm run build          # emits frontend/dist — serve behind nginx or any CDN
```

Before deploying: set `DEBUG=False`, replace `SECRET_KEY`, restrict
`CORS_ORIGINS` to the real frontend origin, and configure SMTP credentials with
`EMAIL_ENABLED=True`.
