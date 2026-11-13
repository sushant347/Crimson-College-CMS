# Campus Service Hub — Complete Technical Documentation

**An Integrated Web Platform for Digital Campus Services**

Crimson College of Technology, Devinagar, Butwal · Affiliated to Pokhara University
Department of Science and Technology · Second Year Project

**Team:** Asmita Subedi (24080703) · Bijaya Basyal (24080707) · Kamana Koirala (24080714) · Sabina Khanal (24080731)

---

## Table of contents

1. [What the system is](#1-what-the-system-is)
2. [How it maps to the proposal](#2-how-it-maps-to-the-proposal)
3. [Technology stack and why each piece](#3-technology-stack-and-why-each-piece)
4. [Architecture](#4-architecture)
5. [Project structure, file by file](#5-project-structure-file-by-file)
6. [The database — every table, every column](#6-the-database--every-table-every-column)
7. [Migrations](#7-migrations)
8. [Authentication](#8-authentication)
9. [Authorisation (RBAC)](#9-authorisation-rbac)
10. [The API — all 111 endpoints](#10-the-api--all-111-endpoints)
11. [Module: Academics](#11-module-academics)
12. [Module: Complaints](#12-module-complaints)
13. [Module: Events](#13-module-events)
14. [Module: Lost & Found](#14-module-lost--found)
15. [Module: Notices](#15-module-notices)
16. [Module: Analytics](#16-module-analytics)
17. [Module: Reports (PDF)](#17-module-reports-pdf)
18. [Module: Audit trail](#18-module-audit-trail)
19. [Email notifications](#19-email-notifications)
20. [The frontend](#20-the-frontend)
21. [The design system](#21-the-design-system)
22. [Key algorithms](#22-key-algorithms)
23. [Security measures](#23-security-measures)
24. [Testing](#24-testing)
25. [Bugs found during development](#25-bugs-found-during-development)
26. [Deployment](#26-deployment)
27. [Configuration reference](#27-configuration-reference)
28. [Known limitations](#28-known-limitations)
29. [Glossary](#29-glossary)

---

## 1. What the system is

Campus Service Hub replaces five separate manual processes with one web
application:

| Was | Now |
|---|---|
| Attendance on paper registers | Digital register, marked in one submission per class |
| Results pinned to a notice board | Published to each student's account after Faculty approval |
| Complaints made verbally, untracked | Ticketed with a QR receipt and a status workflow |
| Event sign-up sheets | Registration with a single-use QR ticket, scanned at the door |
| Lost items announced by word of mouth | Searchable listings with automatic match suggestions |

Four roles use it, each with permissions matched to their responsibilities:
**Student**, **Teacher**, **Faculty**, **Admin**.

### By the numbers

| | |
|---|---|
| API endpoints | 111 |
| Database tables | 15 |
| Database columns | 128 |
| Migrations | 6 |
| Backend Python files | 49 (13,107 lines) |
| Frontend files | 32 (9,162 lines) |
| Automated tests | 244 (205 backend + 39 frontend) |
| Test code | 1,804 lines |

---

## 2. How it maps to the proposal

Every feature promised in the project proposal, and where it lives.

| Proposal requirement | Implemented in | Status |
|---|---|---|
| Secure authentication, four roles | `core/security.py`, `dependencies.py` | Done |
| Student profile | `routers/users.py` → `/users/me/profile` | Done |
| Day-wise class schedule | `routers/academics.py` → `/academics/schedule` | Done |
| Subject-wise attendance with graphs | `/academics/attendance/student/{id}` + Chart.js | Done |
| Assignments | `/academics/assignments` | Done |
| Internal and semester results | `/academics/results` with `exam_type` | Done |
| Performance trends | `/academics/results/student/{id}` | Done |
| Teachers mark attendance | `POST /academics/attendance` | Done |
| Teachers upload assignments | `POST /academics/assignments` | Done |
| Teachers enter marks | `POST /academics/results` | Done |
| Faculty approve academic entries | `PUT /academics/results/{id}/publish` | Done |
| Faculty handle escalated complaints | Department-scoped complaint visibility | Done |
| Admin manages user accounts | `routers/users.py` | Done |
| Admin analytics dashboard | `routers/analytics.py` + `AdminDashboard.jsx` | Done |
| Complaint management with QR receipts | `routers/complaints.py` | Done |
| Complaint status workflow | `PUT /complaints/{id}/status` | Done |
| Event registration with QR | `POST /events/{id}/register` | Done |
| QR check-in verification | `POST /events/verify-checkin` | Done |
| Lost and found with image upload | `POST /lost-found` (multipart) | Done |
| Lost and found matching | `utils/matching.py` | Done |
| Notice board with role/dept targeting | `routers/notices.py` | Done |
| Automated email notifications | `core/email.py` + `BackgroundTasks` | Done |
| Downloadable PDF reports | `routers/reports.py` (ReportLab) | Done |
| Responsive web application | CSS breakpoints at 992px and 576px | Done |
| Audit log | `core/audit.py` + `routers/audit.py` | Done |

### Explicitly out of scope (as stated in the proposal)

Native mobile applications · online fee/payment processing · live video or chat ·
biometric attendance. None of these are implemented, by design.

---

## 3. Technology stack and why each piece

### Backend

| Technology | Version | Why this one |
|---|---|---|
| **FastAPI** | 0.115.6 | Generates OpenAPI docs automatically from type hints, so `/docs` is always accurate. Validates request bodies before the handler runs. |
| **SQLAlchemy** | 2.0.36 | The 2.0 `Mapped[...]` syntax gives real static types, so an editor catches a typo'd column name before runtime. |
| **Pydantic** | 2.10.4 | Every request and response is validated against a schema. A field the API does not declare cannot leak. |
| **PyMySQL** | 1.1.1 | Pure-Python MySQL driver; no C compiler needed to install. |
| **aiomysql** | 0.2.0 | Async driver, used only by the seeding script. |
| **Alembic** | 1.14.0 | Versioned schema migrations, so the database can be rebuilt from nothing. |
| **Passlib + bcrypt** | 1.7.4 / 4.0.1 | Deliberately slow password hashing with automatic per-password salting. |
| **python-jose** | 3.3.0 | JWT signing and verification. |
| **qrcode** | 8.0 | Server-side QR image generation. |
| **ReportLab** | 4.2.5 | PDF generation without a headless browser. |

> **Why bcrypt is pinned to 4.0.1:** version 4.1 changed an internal attribute
> that passlib reads to detect the backend version, which produces a warning on
> every hash. Pinning avoids it.

### Frontend

| Technology | Version | Why this one |
|---|---|---|
| **React** | 18.3.1 | Component reuse across four role-specific interfaces. |
| **React Router** | 6.28.0 | Client-side routing with per-route guards. |
| **Bootstrap** | 5.3.3 | Grid and form primitives only — all decoration is overridden. |
| **Chart.js + react-chartjs-2** | 4.4.7 / 5.2.0 | Canvas charts; every animation is switched off. |
| **qrcode.react** | 4.2.0 | Renders QR codes client-side so they stay sharp when printed. |
| **axios** | 1.7.9 | Request/response interceptors, which is how token renewal works. |
| **Vite** | 5.4.11 | Fast dev server and code-splitting build. |

---

## 4. Architecture

Three tiers, as described in the proposal.

```
┌─────────────────────────────────────────────────────────────────┐
│  PRESENTATION TIER                          React 18 + Vite     │
│                                                                 │
│   StudentDashboard   TeacherAcademics   AdminDashboard          │
│   StudentAcademics   ComplaintsPanel    AuditLogPanel           │
│   EventsPanel        LostFoundPanel     NoticesPanel            │
│                                                                 │
│   AuthContext (JWT)  ·  axios client (auto-renewal)             │
│   ErrorBoundary      ·  ProtectedRoute (role guards)            │
└───────────────────────────┬─────────────────────────────────────┘
                            │  HTTPS / JSON  ·  Bearer token
┌───────────────────────────▼─────────────────────────────────────┐
│  APPLICATION TIER                              FastAPI          │
│                                                                 │
│   Middleware (outermost → innermost)                            │
│     CORS → SecurityHeaders → RequestContext → Audit             │
│                                                                 │
│   Routers    auth · users · academics · complaints · events     │
│              lost_found · notices · analytics · reports         │
│              audit · uploads                                    │
│                                                                 │
│   Core       security (bcrypt, JWT) · audit · email · clock     │
│              throttle · config                                  │
│                                                                 │
│   Utils      storage (uploads) · matching · attendance_math     │
│   Services   qr_service · pdf_service                           │
└───────────────────────────┬─────────────────────────────────────┘
                            │  SQLAlchemy 2.0 ORM
┌───────────────────────────▼─────────────────────────────────────┐
│  DATA TIER                                     MySQL 8          │
│   15 tables · 128 columns · foreign keys with ON DELETE rules   │
│   File store: uploads/images, uploads/documents                 │
└─────────────────────────────────────────────────────────────────┘
```

### Request lifecycle

A `PUT /api/complaints/3/status` from a Faculty member, step by step:

1. **nginx** (production) receives it, adds `X-Forwarded-For`, proxies to uvicorn
2. **CORS middleware** — checks the Origin header against the allow-list
3. **SecurityHeaders middleware** — will add `X-Frame-Options` etc. on the way out
4. **RequestContext middleware** — assigns a request id, starts a timer
5. **Audit middleware** — notes this is a mutating method, waits for the outcome
6. **FastAPI routing** — matches the path, extracts `complaint_id = 3`
7. **Dependency injection** —
   - `get_db` opens a session
   - `require_min_role(TEACHER)` decodes the JWT, loads the user, checks the level
8. **Pydantic** validates the body against `ComplaintStatusUpdate`
9. **Handler** runs: loads the complaint, checks the transition is legal, updates,
   writes an audit entry inside the same transaction, commits
10. **BackgroundTasks** queues the notification email
11. **Response** serialised through `ComplaintResponse` — only declared fields
12. **Audit middleware** stamps the status code on the entry the router wrote
13. **RequestContext** adds `X-Request-ID` and `X-Response-Time`
14. **SecurityHeaders** adds the defensive headers
15. Response returns; **only then** does the email actually send

---

## 5. Project structure, file by file

```
campus-service-hub/
│
├── start.sh / start.bat          One-command setup and launch
├── stop.sh  / stop.bat           Shutdown
├── docker-compose.yml            Four services: db, migrate, backend, frontend
├── .env.docker.example           Template for the Docker stack
├── README.md                     Architecture and design decisions
├── RUNNING.md                    Step-by-step run instructions
├── DOCUMENTATION.md              This file
│
├── .github/workflows/ci.yml      Tests, migrations, build, security sweep
│
├── scripts/
│   └── db_setup.py               Database bootstrap helper used by launchers
│
├── docs/
│   └── DATABASE.md               ER diagram and schema reference
│
├── backend/
│   ├── Dockerfile                Multi-stage build (wheels → slim runtime)
│   ├── requirements.txt          Pinned dependencies
│   ├── alembic.ini               Migration configuration
│   ├── pytest.ini                Test configuration and markers
│   ├── .env.example              Configuration template
│   │
│   ├── alembic/
│   │   ├── env.py                Wires migrations to the app's settings
│   │   └── versions/             0001 … 0005
│   │
│   ├── scripts/
│   │   ├── seed_db.py            Async seeder - the whole college
│   │   └── seed_data/            Curriculum catalogue + Nepali name pools
│   │
│   ├── tests/                    173 tests
│   │   ├── conftest.py           Fixtures: isolated DB, client, role tokens
│   │   ├── test_auth.py          31 — login, throttling, refresh, RBAC
│   │   ├── test_academics.py     35 — subjects, clashes, attendance, publishing
│   │   ├── test_complaints_events.py  31 — QR receipts, capacity, ticket reuse
│   │   ├── test_platform.py      46 — notices, uploads, analytics, audit
│   │   ├── test_attendance_math.py    23 — headroom arithmetic
│   │   └── test_migrations.py    7  — chain applies and matches the ORM
│   │
│   └── app/
│       ├── main.py               App, middleware, error handlers, health probes
│       ├── database.py           Engine, session factory, retry, ping
│       ├── models.py             All 15 ORM models
│       ├── schemas.py            All Pydantic request/response contracts
│       ├── dependencies.py       get_current_user, RoleChecker, require_min_role
│       │
│       ├── core/
│       │   ├── config.py         Settings with production guards
│       │   ├── security.py       bcrypt hashing, JWT issue/decode
│       │   ├── audit.py          Global interceptor + write_audit_log
│       │   ├── email.py          SMTP service and every notification
│       │   ├── clock.py          The single source of "now"
│       │   └── throttle.py       Login rate limiting
│       │
│       ├── api/router.py         Aggregates every router under /api
│       │
│       ├── routers/
│       │   ├── auth.py           Register, login, refresh, me, password
│       │   ├── users.py          User and profile administration
│       │   ├── academics.py      Subjects, schedule, attendance, results, assignments
│       │   ├── complaints.py     Filing, workflow, QR receipts, history
│       │   ├── events.py         Events, registration, QR check-in
│       │   ├── lost_found.py     Listings, multipart upload, matching
│       │   ├── notices.py        Targeted notice board
│       │   ├── analytics.py      Chart-ready aggregations
│       │   ├── reports.py        PDF generation
│       │   ├── audit.py          Admin-only audit trail API
│       │   └── uploads.py        Standalone file upload
│       │
│       ├── services/
│       │   ├── qr_service.py     Token generation and QR rendering
│       │   └── pdf_service.py    ReportLab document builders
│       │
│       └── utils/
│           ├── storage.py        Secure file handling
│           ├── matching.py       Lost & Found match heuristic
│           └── attendance_math.py  Headroom calculations
│
└── frontend/
    ├── Dockerfile                Build stage → nginx runtime
    ├── nginx.conf                Static serving + API reverse proxy
    ├── vite.config.js            Dev proxy, build output
    ├── package.json
    │
    └── src/
        ├── main.jsx              Entry point, providers, outer ErrorBoundary
        ├── App.jsx               Route table with lazy loading and role guards
        │
        ├── api/
        │   ├── client.js         axios instance, token renewal, error shaping
        │   └── endpoints.js      Typed wrappers for every backend route
        │
        ├── context/AuthContext.jsx    Session state
        │
        ├── components/
        │   ├── Layout.jsx        Sidebar, topbar, page outlet
        │   ├── ProtectedRoute.jsx     Role guard
        │   ├── Common.jsx        Card, Stat, Modal, Field, Alert, Loader
        │   ├── Charts.jsx        Flat Chart.js wrappers
        │   └── ErrorBoundary.jsx Catches render errors
        │
        ├── pages/                17 route components
        ├── styles/theme.css      957 lines — the entire design system
        └── utils/
            ├── format.js         Dates, constants, status pills
            └── download.js       Binary blob download handling
```

---

## 6. The database — every table, every column

15 tables, 128 columns. Database name: `campus_hub_db`, charset `utf8mb4`,
collation `utf8mb4_unicode_ci`.

### Entity relationship overview

```
                              ┌──────────────┐
                              │    USERS     │
                              │ user_id (PK) │
                              └──────┬───────┘
        ┌────────────┬───────────────┼──────────────┬──────────────┐
        │ 1:1        │ 1:N           │ 1:N          │ 1:N          │ 1:N
        ▼            ▼               ▼              ▼              ▼
┌───────────────┐ ┌─────────┐ ┌────────────┐ ┌────────────┐ ┌───────────┐
│STUDENT_PROFILE│ │SUBJECTS │ │   EVENTS   │ │LOST_FOUND  │ │  NOTICES  │
└───────┬───────┘ └────┬────┘ └─────┬──────┘ └────────────┘ └───────────┘
        │              │            │ 1:N
        │              │            ▼
        │              │      ┌────────────────────┐    ┌────────────┐
        │              │      │EVENT_REGISTRATIONS │    │ AUDIT_LOGS │
        │              │      └────────────────────┘    └────────────┘
        │              │
        │              ├──────────────┬──────────────┬───────────────┐
        │              ▼              ▼              ▼               ▼
        │      ┌───────────────┐ ┌──────────┐ ┌───────────┐ ┌──────────────┐
        │      │CLASS_SCHEDULES│ │ATTENDANCE│ │  RESULTS  │ │ ASSIGNMENTS  │
        │      └───────────────┘ └────┬─────┘ └─────┬─────┘ └──────────────┘
        │                             │             │
        └─────────────────────────────┴─────────────┴──── 1:N
                                      │
                          ┌───────────┴────────────┐          ┌────────────────┐
                          │      COMPLAINTS        │          │ LOGIN_ATTEMPTS │
                          └────────────────────────┘          │  (no FK — keyed│
                                                              │   by email)    │
                                                              └────────────────┘
```

### 6.1 `users` — 9 columns

Every actor in the system. Students, teachers, faculty and admins are all rows
here; what differs is the `role` and what hangs off it.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `user_id` | INTEGER | PK, auto-increment | |
| `email` | VARCHAR(255) | NOT NULL, UNIQUE, indexed | Always stored lower-cased so login is case-insensitive |
| `password_hash` | VARCHAR(255) | NOT NULL | bcrypt digest. Never returned by any endpoint |
| `role` | VARCHAR(20) | NOT NULL, indexed | `Student` / `Teacher` / `Faculty` / `Admin` |
| `is_active` | BOOLEAN | NOT NULL, indexed | False blocks login immediately, without deleting history |
| `department` | VARCHAR(80) | NULL, indexed | Which department a **staff** member oversees. NULL for students (theirs is on the profile) and admins (not scoped) |
| `token_version` | INTEGER | NOT NULL, default 0 | **The session kill switch.** Embedded in every token; bumping it invalidates everything issued before |
| `created_at` | DATETIME | NOT NULL, indexed | |
| `updated_at` | DATETIME | NULL | Auto-updated on change |

**Composite index:** `(role, is_active)` — serves "list all active teachers".

**Why `role` is VARCHAR, not a native ENUM:** adding a fifth role to a MySQL
`ENUM` requires an `ALTER TABLE` that locks the table. As a VARCHAR with the
values enforced by Pydantic and SQLAlchemy, adding one is a code change only.

### 6.2 `student_profiles` — 9 columns

The academic identity of a student. One-to-one with a `users` row of role
Student.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `student_id` | INTEGER | PK | Separate from `user_id`, because academic records reference the *student*, not the login |
| `user_id` | INTEGER | NOT NULL, UNIQUE, FK → users **CASCADE** | Deleting the account deletes the profile |
| `roll_no` | VARCHAR(30) | NOT NULL, UNIQUE, indexed | |
| `full_name` | VARCHAR(120) | NOT NULL, indexed | |
| `semester` | INTEGER | NOT NULL, indexed | 1–8 |
| `department` | VARCHAR(80) | NOT NULL, indexed | BCSIT / BCA / BBA / B.Pharm / B.Sc.MLT / B.Sc.Nursing / BPH / BNS |
| `phone` | VARCHAR(20) | NULL | |
| `batch_year` | INTEGER | NULL, indexed | |
| `created_at` | DATETIME | NOT NULL, indexed | |

**Composite index:** `(department, semester)` — the exact filter used to load a
class roster.

**Why the split from `users`:** an account and an academic record have different
lifetimes and different owners. A teacher's account has no roll number; forcing
one table would mean a dozen nullable columns that are meaningless for
three-quarters of the rows.

### 6.3 `subjects` — 8 columns

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `subject_id` | INTEGER | PK | |
| `name` | VARCHAR(120) | NOT NULL, indexed | |
| `code` | VARCHAR(30) | NOT NULL, UNIQUE, indexed | e.g. `CMP202` |
| `semester` | INTEGER | NOT NULL, indexed | |
| `department` | VARCHAR(80) | NULL, indexed | NULL means open to all departments |
| `credit_hours` | INTEGER | NULL | |
| `teacher_id` | INTEGER | NULL, FK → users **SET NULL** | Teacher may leave; the subject survives |
| `created_at` | DATETIME | NOT NULL, indexed | |

**Composite index:** `(semester, department)`.

### 6.4 `class_schedules` — 5 columns

| Column | Type | Constraints |
|---|---|---|
| `schedule_id` | INTEGER | PK |
| `subject_id` | INTEGER | NOT NULL, FK → subjects **CASCADE** |
| `day_of_week` | VARCHAR(12) | NOT NULL, indexed |
| `time_slot` | VARCHAR(40) | NOT NULL, indexed — e.g. `"10:15 - 11:15"` |
| `room` | VARCHAR(40) | NOT NULL |

**Unique:** `uq_schedule_slot(subject_id, day_of_week, time_slot)` — a subject
cannot be scheduled twice in the same slot.
**Composite index:** `(day_of_week, time_slot)` — serves clash detection.

### 6.5 `attendance` — 7 columns

| Column | Type | Constraints |
|---|---|---|
| `attendance_id` | INTEGER | PK |
| `student_id` | INTEGER | NOT NULL, FK → student_profiles **CASCADE** |
| `subject_id` | INTEGER | NOT NULL, FK → subjects **CASCADE** |
| `date` | DATE | NOT NULL, indexed |
| `status` | VARCHAR(10) | NOT NULL, indexed — `Present` / `Absent` |
| `marked_by` | INTEGER | NULL, FK → users **SET NULL** |
| `created_at` | DATETIME | NOT NULL, indexed |

**Unique:** `uq_attendance_unique_mark(student_id, subject_id, date)` — one mark
per student per subject per day. This is what makes re-submitting a register an
*update* rather than a duplicate.

**Composite indexes:**
- `(subject_id, date)` — per-subject aggregation for the dashboard
- `(student_id, subject_id)` — a student's record in one subject
- `(status, date)` — "how many absences this week"

### 6.6 `results` — 10 columns

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `result_id` | INTEGER | PK | |
| `student_id` | INTEGER | NOT NULL, FK → student_profiles **CASCADE** | |
| `subject_id` | INTEGER | NOT NULL, FK → subjects **CASCADE** | |
| `exam_type` | VARCHAR(20) | NOT NULL, indexed | `Internal 1` / `Internal 2` / `Practical` / `Semester` |
| `marks` | FLOAT | NOT NULL | |
| `max_marks` | FLOAT | NOT NULL | Stored per row, so `Internal 1` out of 20 and `Semester` out of 80 coexist |
| `is_published` | BOOLEAN | NOT NULL, indexed | **The approval gate.** False means invisible to the student |
| `published_at` | DATETIME | NULL | |
| `published_by` | INTEGER | NULL, FK → users **SET NULL** | Who approved it |
| `created_at` | DATETIME | NOT NULL, indexed | |

**Unique:** `uq_result_unique_entry(student_id, subject_id, exam_type)`.
**Composite indexes:** `(subject_id, exam_type)`, `(student_id, exam_type)`,
`(is_published, created_at)`.

### 6.7 `assignments` — 7 columns

`assignment_id` PK · `subject_id` FK **CASCADE** · `title` · `description` TEXT ·
`due_date` DATE indexed · `file_url` VARCHAR(500) · `created_at`.
**Composite index:** `(subject_id, due_date)`.

### 6.8 `complaints` — 12 columns

| Column | Type | Notes |
|---|---|---|
| `complaint_id` | INTEGER PK | |
| `student_id` | FK → student_profiles **CASCADE** | |
| `assigned_to` | FK → users **SET NULL** | Handler may leave; ticket survives |
| `category` | VARCHAR(30) | Academic / Infrastructure / Hostel / Canteen / Library / Administration / Other |
| `title` | VARCHAR(200) | |
| `description` | TEXT | |
| `status` | VARCHAR(20), indexed | Pending / In Progress / Resolved |
| `qr_token` | VARCHAR(64), UNIQUE, indexed | The tracking receipt |
| `resolution_note` | TEXT | Required before a ticket can be Resolved |
| `created_at` | DATETIME, indexed | |
| `updated_at` | DATETIME | |
| `resolved_at` | DATETIME, indexed | Stamped on entering Resolved, cleared on reopen |

**Composite indexes:** `(status, created_at)`, `(category, status)`,
`(assigned_to, status)`.

### 6.9 `events` — 9 columns

`event_id` PK · `title` · `description` · `event_date` DATETIME indexed · `venue` ·
`capacity` INTEGER · `is_open` BOOLEAN · `created_by` FK **SET NULL** · `created_at`.
**Composite index:** `(event_date, venue)`.

### 6.10 `event_registrations` — 8 columns

| Column | Type | Notes |
|---|---|---|
| `reg_id` | INTEGER PK | |
| `event_id` | FK → events **CASCADE** | |
| `student_id` | FK → student_profiles **CASCADE** | |
| `seat_no` | INTEGER NOT NULL | **1-based seat index — this is what enforces capacity** |
| `qr_token` | VARCHAR(64) UNIQUE | The ticket |
| `checked_in` | BOOLEAN indexed | Single-use flag |
| `checked_in_at` | DATETIME | |
| `registered_at` | DATETIME | |

**Unique constraints (two, and both matter):**
- `uq_registration_unique(event_id, student_id)` — one seat per student
- `uq_registration_seat(event_id, seat_no)` — **the capacity guarantee**

**Composite index:** `(event_id, checked_in)` — the door count.

### 6.11 `lost_found_items` — 11 columns

`item_id` PK · `reported_by` FK → users **CASCADE** · `type` (Lost/Found) ·
`title` · `category` · `description` TEXT · `location` · `image_url` ·
`status` (Open/Claimed/Returned/Closed) · `reported_date` DATE · `created_at`.
**Composite indexes:** `(type, status)`, `(category, reported_date)` — the exact
filter the matcher runs.

### 6.12 `notices` — 8 columns

| Column | Type | Notes |
|---|---|---|
| `notice_id` | INTEGER PK | |
| `posted_by` | FK → users **SET NULL** | |
| `title` | VARCHAR(200) | |
| `body` | TEXT | |
| `target_role` | VARCHAR(20) NULL, indexed | **NULL means everyone** |
| `target_dept` | VARCHAR(80) NULL, indexed | **NULL means everyone** |
| `is_pinned` | BOOLEAN indexed | |
| `created_at` | DATETIME indexed | |

**Composite indexes:** `(target_role, created_at)`, `(target_dept, created_at)`.

### 6.13 `login_attempts` — 6 columns

`attempt_id` PK · `email` VARCHAR(255) indexed · `ip_address` VARCHAR(45) indexed ·
`successful` BOOLEAN indexed · `user_agent` · `attempted_at` DATETIME indexed.

**No foreign key**, deliberately: the attempts most worth counting are the ones
that matched no account at all.
**Composite indexes:** `(email, attempted_at)`, `(ip_address, attempted_at)`.

### 6.14 `password_reset_tokens` — 7 columns

A single-use, time-limited permit to set a new password.

| Column | Type | Notes |
|---|---|---|
| `token_id` | INTEGER PK | |
| `user_id` | FK → users **CASCADE** | |
| `token_hash` | VARCHAR(64) UNIQUE, indexed | **SHA-256 digest — never the token itself** |
| `expires_at` | DATETIME indexed | 30 minutes from issue |
| `used_at` | DATETIME NULL, indexed | Non-null means spent |
| `requested_ip` | VARCHAR(45) | Who asked |
| `created_at` | DATETIME indexed | |

**The plaintext token is never stored.** A database leak must not hand an
attacker a working reset link for every pending request — a password reset is a
complete account takeover. The plaintext exists exactly once, in the email.

**Composite indexes:** `(token_hash, expires_at)` — the exact lookup a reset
attempt performs — and `(user_id, created_at)`.

### 6.15 `audit_logs` — 12 columns

| Column | Type | Notes |
|---|---|---|
| `log_id` | INTEGER PK | |
| `user_id` | FK → users **SET NULL** | **Never CASCADE** — deleting an account must not erase what it did |
| `action` | VARCHAR(80) indexed | e.g. `FILE_COMPLAINT`, `PUBLISH_RESULT` |
| `entity` | VARCHAR(60) indexed | e.g. `Complaint`, `Result` |
| `entity_id` | INTEGER indexed | |
| `detail` | TEXT | Human-readable specifics |
| `ip_address` | VARCHAR(45) | |
| `method` | VARCHAR(10) indexed | POST / PUT / PATCH / DELETE |
| `path` | VARCHAR(255) | |
| `status_code` | INTEGER indexed | **Distinguishes a delete that succeeded from one that was rejected** |
| `user_agent` | VARCHAR(255) | |
| `timestamp` | DATETIME indexed | |

**Composite indexes:** `(entity, timestamp)`, `(user_id, timestamp)`,
`(action, timestamp)`.

### Cascade rules, and the reasoning

| Behaviour | Applied to | Why |
|---|---|---|
| `ON DELETE CASCADE` | student_profiles, attendance, results, assignments, class_schedules, complaints, event_registrations, lost_found_items | The child row is meaningless without its parent. A student's attendance cannot outlive the student. |
| `ON DELETE SET NULL` | subjects.teacher_id, complaints.assigned_to, events.created_by, notices.posted_by, attendance.marked_by, results.published_by, **audit_logs.user_id** | The record must outlive the person. Deleting a teacher must not delete the subject; deleting an account must never erase its audit trail. |

MySQL performs the cascade, not the ORM: every relationship declares
`passive_deletes=True`, so deleting a user with 800 attendance rows is one
`DELETE` statement rather than 801.

---

## 7. Migrations

Six revisions, applied with `alembic upgrade head`.

| Revision | What it does | Why |
|---|---|---|
| **0001** | Creates all 13 original tables explicitly | The frozen starting point |
| **0002** | Renames `results.published` → `is_published`; adds `published_at`, `published_by`, `users.department` | Splits entering marks from approving them; lets Faculty be department-scoped |
| **0003** | Adds `event_registrations.seat_no` + `uq_registration_seat` | Makes the **database** enforce event capacity |
| **0004** | Adds `method`, `path`, `status_code`, `user_agent` to `audit_logs` | Audit became global; without a status code the trail cannot tell success from rejection |
| **0005** | Creates `login_attempts` | Brute-force protection |
| **0006** | Adds `users.token_version`; creates `password_reset_tokens` | A stolen refresh token had no kill switch; only an Admin could reset a password |

### An important lesson recorded here

Migration 0001 originally called `Base.metadata.create_all()`. That is wrong in a
way that only appears when the chain runs from scratch: `create_all` builds
whatever the models look like **today**, not what they looked like at revision
0001. So a fresh database received the final schema, and 0002 then failed trying
to rename a column that had never existed.

**A migration is a frozen snapshot.** The moment it reads the live models the
chain stops being reproducible. 0001 is now 13 explicit `op.create_table` calls,
and `tests/test_migrations.py` fails the build if any migration ever calls
`create_all` again.

Migrations 0002 and 0003 use `op.batch_alter_table` for constraint changes.
MySQL issues a plain `ALTER` and ignores the wrapper; SQLite cannot alter
constraints at all and rebuilds the table instead. This is what allows the whole
chain to be tested without a MySQL server.

---

## 8. Authentication

### Password storage

`core/security.py` uses **bcrypt at 12 rounds** through passlib.

- bcrypt is deliberately slow (~250 ms per hash), which makes offline cracking
  expensive
- Every hash is automatically salted, so two users with the same password have
  different digests
- Passwords are truncated to 72 bytes explicitly — bcrypt does this silently
  otherwise, and silent truncation is a surprise waiting to happen
- `verify_password` returns `False` rather than raising on a malformed hash, so a
  corrupt row cannot turn a failed login into a 500

### Tokens

Two JWTs, both HS256:

| Token | Lifetime | Used for | Claims |
|---|---|---|---|
| **Access** | 60 minutes | Every API request | `sub`, `role`, `type=access`, `iat`, `exp`, `jti` |
| **Refresh** | 7 days | Only `POST /auth/refresh` | `sub`, `type=refresh`, `iat`, `exp`, `jti` |

**Why two:** a short access token limits the damage from theft, but expiring a
session every hour mid-task is hostile. The refresh token is long-lived but sent
once an hour rather than on every request — far less exposure than simply making
the access token last a week.

**The `type` claim** prevents an access token being replayed at `/auth/refresh`
to renew itself indefinitely.

**The `jti` claim** exists because without it, two tokens minted for the same
subject within the same second had byte-identical payloads — which made refresh
*rotation* a no-op that handed back the very token it was replacing.

**JWT timestamps are UTC**, unlike the rest of the system, because RFC 7519
defines `iat`/`exp` as UNIX epoch seconds. This is the one documented exception
to the shared clock.

### Login rate limiting

`core/throttle.py`. Two independent limits:

| Limit | Threshold | Catches |
|---|---|---|
| Per account | 5 failures in 15 min → 15 min lock | A wordlist attack on one known user |
| Per IP address | 20 failures in 15 min | Credential stuffing across many accounts |

Details that matter:

- The check runs **before** the password is verified, so a locked account costs
  an indexed lookup rather than a bcrypt hash — a lockout cannot be used to burn
  server CPU
- Unknown emails are throttled **identically**, so the endpoint cannot be used to
  discover which accounts exist
- A successful login resets the counter — failures are only counted *after* the
  most recent success, so a user who mistypes four times then succeeds starts
  clean
- Counters live in the database, not memory: the API runs four uvicorn workers,
  so an in-memory limit of five would really be twenty

### Session flow

```
Login  →  {access_token, refresh_token}  →  localStorage
   │
   ├─ every request: Authorization: Bearer <access>
   │
   └─ on 401:  axios interceptor
         ├─ first failure starts ONE refresh
         ├─ every other in-flight 401 queues behind it
         ├─ success → all queued requests replay with the new token
         └─ failure → session cleared, redirect to /login
```

The single-flight queue matters because a dashboard fires several requests at
once. Refreshing per failure would fire a burst of refresh calls, and with
rotation enabled each invalidates the last, so most would fail.

---

## 9. Authorisation (RBAC)

Based on Sandhu et al. (1996), cited in the proposal: permissions attach to
**roles**, users acquire permissions only by holding a role, and the roles form a
level hierarchy.

| Level | Role | Can do |
|---|---|---|
| 1 | **Student** | Own profile, schedule, attendance, results, assignments; file complaints; register for events; lost & found; read targeted notices |
| 2 | **Teacher** | All of the above scope for their own subjects: mark attendance, enter marks (as drafts), post assignments; scan event tickets; move complaints through the workflow |
| 3 | **Faculty** | Plus subject and timetable management, **publishing results**, reopening resolved complaints, publishing notices, user listing |
| 4 | **Admin** | Everything, plus user creation/deletion, role changes, and the audit trail |

### Two guard styles

```python
# Explicit allow-list
RoleChecker(["Admin", "Faculty"])

# Hierarchical — this level or above
require_min_role(UserRole.FACULTY)
```

`require_min_role` is preferred, because an Admin who cannot open a page they
administer is a bug, not security.

### Three layers of enforcement

1. **Route guard** — the role check, before the handler runs
2. **Ownership check** — a Teacher may only write against subjects assigned to
   them (`_assert_can_edit_subject`)
3. **Row-level scoping** — a Student's own-records filter is built **into the
   SQL `WHERE` clause**, never applied after fetching. There is no window in
   which another student's rows sit in memory.

The frontend mirrors these rules in `App.jsx` for user experience only. The
server enforces them independently.

---

## 10. The API — all 111 endpoints

Base path: `/api`. Interactive documentation at `/docs` when `DEBUG=True`.

### Authentication (9)

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/auth/register` | Public | Create an account; creates a StudentProfile atomically when role is Student |
| POST | `/auth/login` | Public | Credentials → token pair |
| POST | `/auth/login/token` | Public | OAuth2 form variant, for Swagger's Authorize button |
| POST | `/auth/refresh` | Public (valid refresh token) | New access token, refresh rotated |
| GET | `/auth/me` | Any | Current user with profile |
| PUT | `/auth/password` | Any | Change own password; revokes all other sessions |
| POST | `/auth/forgot-password` | Public | Request a reset link; identical answer either way |
| POST | `/auth/reset-password` | Public (valid permit) | Redeem a single-use permit |
| POST | `/auth/logout-everywhere` | Any | Invalidate every token for this account |

### Users (9)

| Method | Path | Access |
|---|---|---|
| GET | `/users` | Faculty+ |
| POST | `/users` | Admin |
| GET | `/users/teachers` | Any authenticated |
| GET | `/users/students` | Any authenticated |
| GET | `/users/me/profile` | Student |
| PUT | `/users/me/profile` | Student |
| GET | `/users/{id}` | Faculty+ |
| PUT | `/users/{id}` | Admin |
| DELETE | `/users/{id}` | Admin |

Guard rails: an Admin cannot deactivate or delete their own account, and the
last active Admin cannot be deleted.

### Academics (27)

**Subjects** — `GET/POST /academics/subjects`, `GET/PUT/DELETE /academics/subjects/{id}`
**Schedule** — `GET/POST /academics/schedule`, `POST /academics/schedule/check-clash`, `PUT/DELETE /academics/schedule/{id}`
**Attendance** — `POST /academics/attendance` (bulk), `GET /academics/attendance`, `GET /academics/attendance/summary`, `GET /academics/attendance/student/{id}`, `PUT /academics/attendance/{id}`
**Results** — `POST/GET /academics/results`, `GET /academics/results/student/{id}`, `PUT /academics/results/{id}`, `PUT /academics/results/{id}/publish`, `PUT /academics/results/publish-batch`, `DELETE /academics/results/{id}`
**Assignments** — `GET/POST /academics/assignments`, `GET/PUT/DELETE /academics/assignments/{id}`

### Complaints (9)

`POST /complaints` · `GET /complaints` · `GET /complaints/{id}` ·
`GET /complaints/{id}/receipt` · `GET /complaints/{id}/history` ·
`PUT /complaints/{id}/status` · `PUT /complaints/{id}` ·
`POST /complaints/verify` · `DELETE /complaints/{id}`

### Events (16)

`GET/POST /events` · `GET/PUT/DELETE /events/{id}` ·
`PUT /events/{id}/registration` · `POST/DELETE /events/{id}/register` ·
`GET /events/me/registrations` · `GET /events/registrations/{id}/ticket` ·
`POST /events/verify-checkin` · `POST /events/verify-checkin/preview` ·
`DELETE /events/registrations/{id}/checkin` ·
`GET /events/{id}/registrations` · `GET /events/{id}/stats` ·
`GET /events/{id}/checkin-log`

### Lost & Found (9)

`GET/POST /lost-found` · `GET /lost-found/categories` ·
`GET/PUT/DELETE /lost-found/{id}` · `PUT /lost-found/{id}/image` ·
`PUT /lost-found/{id}/status` · `GET /lost-found/{id}/matches`

### Notices (5)

`GET/POST /notices` · `GET/PUT/DELETE /notices/{id}`

### Analytics (7)

`GET /analytics/admin` · `/student` · `/teacher` · `/attendance-trends` ·
`/complaint-resolution` · `/event-participation` · `/system-summary`

### Reports (5)

`GET /reports/system-summary` (Admin) · `/attendance` · `/complaints` ·
`/events` · `/my-result` (Student)

### Audit (6)

`GET /admin/audit-logs` · `/stats` · `/actions` · `/entities` · `/{id}` ·
`GET /admin/retention` — all Admin only

### Uploads (2)

`POST /uploads/image` · `POST /uploads/document`

### Health (2)

`GET /health` — liveness (does **not** touch the database)
`GET /health/ready` — readiness (does, returns 503 when down)

---

## 11. Module: Academics

### Subject scoping

`GET /academics/subjects` returns different rows depending on who asks:

| Role | Sees |
|---|---|
| Student | Subjects for their semester where the department matches or is NULL |
| Teacher | Only subjects assigned to them |
| Faculty | Their department by default; everything with `all_subjects=true` |
| Admin | Everything |

**Enrolment is derived, not stored.** There is no enrolment table; a student is
enrolled in a subject when the semesters match and the departments match. A
subject with `department IS NULL` is open to every department of that semester.

### Timetable clash detection

`POST /academics/schedule` rejects a block causing any of **three** conflicts,
returning **400** with all of them listed at once:

1. **Room clash** — two classes in one room at one time
2. **Teacher clash** — one teacher expected in two places
3. **Cohort clash** — two subjects of the same semester *and* department in the
   same slot, which would force students to choose

`POST /academics/schedule/check-clash` runs the same validation without writing,
so the UI can warn before the user saves.

### Attendance marking

`POST /academics/attendance` is an **idempotent bulk upsert**. Re-submitting the
same subject and date overwrites the previous marks rather than failing on the
unique constraint — so a teacher corrects a mistake through the same route they
used to create it.

Validation: no future dates, no duplicate student ids in the payload, every
student id verified in **one** query rather than one per student.

After committing, any student pushed below the threshold gets a warning email via
`BackgroundTasks`.

### Result publication — a two-person process

This is the approval workflow the proposal describes.

```
Teacher enters marks         →  is_published = False  (always)
                                Student sees nothing
Faculty publishes            →  is_published = True
                                published_at, published_by stamped
                                Student can now see them
Teacher edits the marks      →  is_published = False  (automatically)
                                Student loses visibility until re-approved
```

`POST /academics/results` does **not accept** a publish state from the client, so
a teacher cannot self-approve. Students receive only published rows, and that
filter is part of the SQL — an unpublished mark is never loaded into memory for
a student request.

### Attendance timeseries

`GET /academics/attendance/student/{id}` returns four pre-aggregated series so
the frontend charts nothing itself:

| Field | Shape | Chart |
|---|---|---|
| `by_date` | one point per class date | line |
| `by_month` | semester trend | line |
| `by_subject` | categorical, each with a nested date series | grouped bar |
| `status_split` | Present vs Absent totals | doughnut |

Every per-subject series is **zero-padded to the same length as the shared
axis**, so a subject with no class on a given day produces a zero point rather
than a shorter array that would silently misalign the chart.

Each subject also carries `can_miss`, `must_attend` and `note` — see
[Key algorithms](#22-key-algorithms).

---

## 12. Module: Complaints

### Token generation

```
CMP-<uuid4 hex, 12 chars>-<sha256(uuid + nanoseconds) hex, 10 chars>
```

Example: `CMP-e5f091db53f3-fbf76d4300` (27 characters)

- `uuid.uuid4()` draws from `os.urandom`, so the random half is unguessable and
  the space cannot be walked to discover other students' tickets
- The digest half binds the token to the nanosecond it was issued and acts as a
  checksum — a hand-invented token will not validate
- It carries **no personal data**, so a lost paper receipt reveals nothing

### Status workflow

Transitions are declared explicitly; anything outside the table is a **400**:

| From | May move to |
|---|---|
| Pending | In Progress, Resolved |
| In Progress | Pending, Resolved |
| Resolved | In Progress *(Faculty or Admin only)* |

Additional rules:
- Resolving **requires** a `resolution_note` — a ticket is never closed without a
  recorded reason
- Resolving stamps `resolved_at` and auto-assigns the closer if unassigned
- Reopening clears `resolved_at`
- A Teacher **cannot** reopen a resolved ticket; Faculty can
- Status can only change through `PUT /complaints/{id}/status` — the generic
  `PUT /complaints/{id}` explicitly **rejects** a status field, so the transition
  rules and audit entry cannot be bypassed

### Visibility

| Role | Sees |
|---|---|
| Student | Only their own |
| Teacher | Assigned to them, plus their department's |
| Faculty | Assigned to them, plus their whole department |
| Admin | Everything |

Department scoping joins `users.department` against
`student_profiles.department`. A staff account with **no** department set falls
back to assigned-only — it fails closed, not open.

### History

`GET /complaints/{id}/history` assembles a dated trail from the complaint's own
timestamps plus every `audit_logs` row for it. Because `audit_logs.user_id` is
`SET NULL`, the trail survives the deletion of the account that acted — an entry
then reads "deleted account" rather than vanishing.

---

## 13. Module: Events

### The capacity race — and why the obvious fix was not enough

Counting registrations then inserting is a check-then-act race. Two requests
arriving together can both read "one seat left" and both insert.

**This was not theoretical.** A test releasing 12 threads simultaneously at a
4-seat event saw **all 12 succeed**, leaving `seats_taken = 12` against
`capacity = 4`.

`SELECT … FOR UPDATE` alone did not fix it, because the lock is only honoured by
backends that implement row locking — and a correctness guarantee should not
depend on that.

**The two-layer fix:**

1. **The guarantee.** Every registration claims an explicit `seat_no`, and
   `uq_registration_seat(event_id, seat_no)` makes the **database** reject a
   duplicate claim. A lost race raises `IntegrityError`, which the endpoint
   catches inside a `SAVEPOINT` and retries with a recomputed seat. Bounded at 8
   attempts.
2. **The optimisation.** `SELECT … FOR UPDATE` on the event row still serialises
   contenders on MySQL, so the retry path is rarely reached.

Re-running the test after the fix: exactly 4 of 12 succeed, 8 receive a clean
409, and the claimed seats are `[1, 2, 3, 4]` — contiguous, no gaps, no
duplicates. At 30 threads for 10 seats: `[1 … 10]`.

### Ticket reuse

A QR code is a **bearer token** — a photograph of it *is* the ticket. There is no
way to stop it being copied, so the guarantee is that it is valid exactly once.

`POST /events/verify-checkin` returns **HTTP 200 for every outcome** and
distinguishes them with a stable `reason` code:

| `reason` | Meaning |
|---|---|
| `approved` | First valid scan. `checked_in` flips, `checked_in_at` stamped |
| `already_used` | **Rejected.** Reports when it was first used |
| `unknown_token` | Forged, mistyped or foreign token |
| `registration_closed` | The event was cancelled after the ticket was issued |

**Why 200 and not 4xx:** a rejected scan is a normal event at a door. The scanner
UI needs to render a red verdict and stay on the same screen, not handle an
exception. Genuine authorisation failures (a Student calling this route) still
raise 403.

`POST /events/verify-checkin/preview` performs the same lookup **without**
spending the ticket.

`DELETE /events/registrations/{id}/checkin` reverses a mistaken scan, gated at
**Faculty** rather than Teacher: if the gate operator could silently un-spend a
ticket, the single-use guarantee would be worth nothing.

### Other guard rails

- An event cannot be created in the past
- The same title cannot repeat at the same venue on the same day
- Capacity may be **raised** freely but never cut below seats already issued —
  that would silently invalidate tickets students hold
- Closing registration stops new sign-ups but does **not** invalidate issued
  tickets
- A student cannot cancel after checking in — the record is the attendance
  evidence

---

## 14. Module: Lost & Found

### Multipart upload

`POST /lost-found` takes `multipart/form-data` so the listing and its photo
arrive in one request. The two-step alternative (upload → get URL → post JSON)
leaks an orphaned file every time the second request never arrives.

### File security — `utils/storage.py`

| Threat | Mitigation |
|---|---|
| Path traversal (`../../etc/passwd`) | The client filename is **discarded**; storage uses a fresh UUID. The resolved destination is asserted to be inside the upload root |
| Content-type spoofing | The `content_type` header is a hint only. The real check is **magic bytes** — a `.png` starting with `MZ` is rejected |
| Stored XSS | SVG is excluded entirely; it can carry `<script>` and would execute if served inline from our origin |
| Disk exhaustion | Copied in 64 KB chunks, aborted the moment it exceeds 5 MB — never buffered whole |
| Orphaned files | Deleted if the database insert fails, and when the listing is later deleted |

Accepted image types: JPEG, PNG, GIF, WEBP. Documents: PDF, DOC(X), PPT(X),
XLS(X), TXT, ZIP.

### Matching — `utils/matching.py`

A candidate matches when **all** hold:

1. **Opposite type** — a Lost report is matched against Found listings
2. **Same category** — a found calculator is never a lost umbrella
3. **Still open** — a claimed item cannot be the answer
4. **Within ±14 days** — applied in *both* directions, because reports arrive out
   of order

Candidates are then scored 0–100 as a tie-breaker:

| Weight | Signal |
|---|---|
| 50 | Shared significant words across title and description (Jaccard, stop-words removed) |
| 30 | Date proximity, decaying linearly across the window |
| 20 | Matching location (10 for a partial match) |

Posting a "Found" item returns the matching loss reports **in the same
response**, and emails each reporter in the background.

The endpoint returns *suggestions* for a human to judge, never a verdict.

---

## 15. Module: Notices

### Targeting model

Two optional targets, and **NULL means "everyone"** in each:

| `target_role` | `target_dept` | Reaches |
|---|---|---|
| NULL | NULL | Every user |
| Student | NULL | Every student, any department |
| NULL | BCA | Everyone attached to BCA |
| Student | BCA | BCA students only |

### Resolving the reader's department

Department lives in two places because students and staff are modelled
differently:

- A **Student's** is on `student_profiles.department`
- A **Teacher's or Faculty's** is on `users.department`

`_reader_department()` resolves whichever applies, so a department-targeted
notice reaches that department's staff as well as its students.

A reader with **no** department resolves to `None` and matches only
`target_dept IS NULL`. It **fails closed**: an unscoped account never sees another
department's notices. This is why an Admin's *filtered* view shows only global
notices — `all_notices=true` is the deliberate way to see everything, and it is
honoured for Faculty and Admin only.

### Faculty confinement

A Faculty member may only publish into **their own** department. Leaving
`target_dept` blank as Faculty means "my department", not "campus-wide" —
addressing the whole institution should be a deliberate Admin act, not an
omission.

---

## 16. Module: Analytics

Every figure is a SQL aggregate — `func.count`, `func.sum` over a portable
`CASE`, `func.avg` under a `GROUP BY`. **No endpoint loads a table into Python to
count it.**

| Endpoint | Grouping | Chart |
|---|---|---|
| `/analytics/attendance-trends` | `GROUP BY date` and `GROUP BY subject_id, date` | Line |
| `/analytics/complaint-resolution` | `GROUP BY status`, plus `func.avg` turnaround | Bar |
| `/analytics/event-participation` | `GROUP BY event_id` over a **LEFT OUTER JOIN** | Pie |

Two details worth stating:

- **Series are padded to a shared axis.** A subject with no class on a given day
  produces a zero point, not a shorter array
- **The event join is an outer join.** An event with zero registrations still
  appears with a zero — a 0% turnout is a finding, not a gap in the data

`/analytics/system-summary` and the PDF report share **one function**
(`build_system_summary`), so the document and the dashboard can never quote
different values for the same metric.

---

## 17. Module: Reports (PDF)

Five reports, all generated with ReportLab and streamed via `StreamingResponse`.

| Endpoint | Access | Contents |
|---|---|---|
| `/reports/system-summary` | **Admin** | Users, academics, complaints, events, lost & found totals |
| `/reports/attendance` | Teacher+ | Subject-wise classes held, attended, percentage |
| `/reports/complaints` | Teacher+ | The complaint register |
| `/reports/events` | Faculty+ | Registrations vs check-ins per event |
| `/reports/my-result` | Student | Own published results only |

**Streamed from memory, never written to disk:** nothing to clean up, no stale
copy to leak, and concurrent requests cannot collide over a shared filename.

Headers set: `Content-Disposition: attachment` (triggers the Save dialog),
`Cache-Control: no-store` (reports are point-in-time snapshots),
`Content-Length` (lets the browser show a progress bar).

Styling is deliberately plain: a solid crimson rule under the title, hairline
grey table borders, no gradients or shadows, Helvetica throughout.

### Downloading a blob in React

`utils/download.js` handles two things that are easy to get wrong:

1. **Object URL cleanup.** `createObjectURL` pins the blob in memory for the
   document's lifetime; without `revokeObjectURL` every download leaks
2. **Errors arrive as blobs.** With `responseType: 'blob'`, axios wraps a JSON
   error body in a Blob too — so `error.response.data.detail` is a Blob and the
   user would see `[object Blob]`. `readBlobError` reads it back as text and
   parses it

---

## 18. Module: Audit trail

Every state-changing request — POST, PUT, PATCH, DELETE — is recorded. Reads are
not: a GET changes nothing, and logging it would bury the entries that matter.

### Two layers, one row

| Layer | Catches |
|---|---|
| `AuditMiddleware` (`core/audit.py`) | **Everything** mutating, including routes nobody instrumented and requests that were *rejected*. Derives action and entity from method and path |
| `write_audit_log(...)` | The domain detail a router knows: `"Pending -> Resolved"`, `"seat 4 issued"`. Written inside the same transaction as the change |

They must not both fire, or the trail doubles. A router that writes a detailed
entry sets `request.state.audit_written`; the middleware skips its generic row
and merely stamps the status code. **Exactly one row per mutating request.**

### What is never recorded

Request bodies. `POST /auth/login` carries a plaintext password and
`/auth/register` carries another; storing either would put credentials in a table
Admins can read. Only method, path, actor and outcome are kept. **A test scans
every `detail` field for the demo password.**

### Failure isolation

Audit logging runs on its own session, after the response is generated, inside a
try/except that swallows everything into a log line. If the audit table is
unreachable the platform keeps serving — a system that refuses to work because it
cannot write a log is worse than one with a gap in the log. **A test makes the
audit layer throw and asserts the request still returns 201.**

### Read-only by design

Admin only, because the trail reveals who did what — a Teacher could infer which
student filed which complaint from the entity ids. There is **no** endpoint to
edit or delete an entry: a log its subjects can rewrite is not an audit log.

Pagination returns `total` separately from the page, because a capped page of 50
rows cannot otherwise tell you whether there are 50 entries or 12,000. Ordering
is `timestamp DESC, log_id DESC` — the second key matters, or rows written in the
same second would shuffle between pages.

---

## 19. Email notifications

`core/email.py` is the single SMTP service. Three properties:

1. **Never blocks the request** — every call site dispatches through FastAPI
   `BackgroundTasks`, so the response is already sent before the socket opens
2. **Never fails the request** — `send_email` returns a bool and swallows
   transport errors into a log line. A complaint must not fail to save because
   the mail relay is down
3. **Never sends in development** — with `EMAIL_ENABLED=False` (the default) it
   logs what it *would* have sent, so tests need no mock

Messages are `multipart/alternative` with both parts generated from the same
source lines, so plain-text and HTML cannot drift apart.

| Notification | Trigger |
|---|---|
| Complaint filed | `POST /complaints` |
| **Complaint resolved** | Only the transition *into* Resolved — reopening and re-resolving does not send a duplicate |
| Complaint status changed | Any other transition |
| **Event registration** | Carries the **raw QR token string** — the fallback when a phone dies at the gate |
| Low attendance warning | A mark that drops a student below threshold |
| Lost & Found match | A counterpart listing is posted |

---

## 20. The frontend

### Routing

Every page is loaded with `React.lazy`, so the browser downloads only the route
it is showing. Before this the entire application was one 553 KB bundle a user
had to download just to see the login screen. Now: **233 KB entry across 21
chunks**.

### Pages (17)

| File | Lines | Who | What |
|---|---|---|---|
| `Login.jsx` | 97 | Public | Sign-in with demo account shortcuts |
| `Register.jsx` | 123 | Public | Student self-registration |
| **`StudentDashboard.jsx`** | 454 | Student | Eligibility verdict, today's timeline, headroom, deadlines |
| `Dashboard.jsx` | 170 | Staff | Teacher and Admin overviews |
| `StudentAcademics.jsx` | 668 | Student | Timetable, Chart.js charts, assignments feed |
| `TeacherAcademics.jsx` | 664 | Staff | Attendance register, marks entry |
| `AdminDashboard.jsx` | 573 | Faculty+ | Three flat charts, PDF download |
| `AuditLogPanel.jsx` | 425 | Admin | Paginated audit table with filters |
| `ComplaintsPanel.jsx` | 686 | All | Filing, QR ticket, workflow, trail |
| `EventsPanel.jsx` | 1110 | All | Student registration + organizer scanner |
| `LostFoundPanel.jsx` | 581 | All | Grid, upload form, match suggestions |
| `NoticesPanel.jsx` | 365 | All | Flat notice list |
| `Schedule.jsx` | 173 | All | Weekly timetable grid |
| `Assignments.jsx` | 156 | All | Assignment list and posting |
| `Subjects.jsx` | 181 | Faculty+ | Course catalogue |
| `Users.jsx` | 274 | Faculty+ | Account management |
| `Verify.jsx` | 112 | Staff | Complaint receipt lookup |

### The student dashboard is not the staff dashboard

They were the same screen with different numbers, and that was wrong. The two
audiences ask different questions:

- **Staff** — "how is the institution doing?" A dense grid of equal-weight
  metrics, because no single figure outranks the others
- **A student** — "am I in trouble, and what do I do today?" Ordered by
  **urgency**, not category

`StudentDashboard.jsx` shares **no layout component** with the staff screens — no
`Stat`, no `Card`, no metric grid. Its order:

1. **Exam eligibility** — one dominant verdict, the only fact with real
   consequences attached
2. **Today** — a timeline of the day's classes, current one marked `NOW`, past
   ones dimmed
3. **Attendance per subject** — worst first, with the 75% line drawn *on* the
   meter rather than left implied
4. **Due soon** — a countdown column, overdue first
5. Everything else compressed into links

---

## 21. The design system

`styles/theme.css` — 957 lines, the entire visual language.

### The rule

Crimson `#C8102E` on white. Flat borders only. **Zero** shadows, gradients,
transitions or animations.

This is enforced globally rather than by discipline:

```css
*, *::before, *::after {
  box-shadow: none !important;
  text-shadow: none !important;
  transition: none !important;
  animation: none !important;
  background-image: none !important;
}
```

Bootstrap ships all of these; this neutralises them in one place so no component
can reintroduce one by accident.

### Palette

| Token | Value | Used for |
|---|---|---|
| `--crimson` | `#C8102E` | Primary — headers, buttons, active states |
| `--crimson-dark` | `#9E0C24` | Hover |
| `--crimson-darker` | `#7A091B` | Borders on crimson |
| `--crimson-tint` | `#FDECEF` | Table stripes, alert backgrounds |
| `--white` | `#FFFFFF` | Surfaces |
| `--ink` | `#1A1A1A` | Body text |
| `--muted` | `#6B6B6B` | Secondary text |
| `--border` | `#E2E2E2` | Hairlines |
| `--ok` | `#166534` | Success only |
| `--warn` | `#B45309` | Warning only |
| `--info` | `#1D4ED8` | In progress / informational |
| `--cat-1` … `--cat-8` | 8 hues | Chart series — 31°+ apart, all AA on white |
| `--mod-*` | 6 hues | Module accents: academics teal, complaints amber, events violet, lost & found blue, notices green, admin slate |

### Flat chart contract

Applied through a shared `FLAT_BASE` so the charts cannot drift apart:

```js
animation: false                    // no draw-in, no morph
animations: {colors,x,y}: false     // no per-property easing
transitions.active.animation: 0     // no hover transition
hover.animationDuration: 0          // no hover easing
elements.line.tension: 0            // straight segments, never curved
elements.{bar,arc}.borderRadius: 0  // square bars and arcs
tooltip.animation: false            // instant tooltips
tooltip.cornerRadius: 0             // square tooltips
tooltip.displayColors: false        // no colour-swatch chrome
```

No third hue appears anywhere: the absent line is distinguished by a **dash
pattern**, resolved complaints by **grey**.

### Accessibility

- Every input bound to its label via `htmlFor`/`id` (21 were previously orphaned)
- `Field` clones its child to inject the id and wire `aria-describedby` to the hint
- Skip-to-content link, visible on focus
- Hard 2px `:focus-visible` outline, not a soft glow
- `role="alert"` / `role="status"` with `aria-live` on alerts and loaders
- Modals use `aria-modal` and `aria-labelledby`
- Decorative icons marked `aria-hidden`

### Responsive breakpoints

| Width | Behaviour |
|---|---|
| > 992px | Fixed sidebar, full layout |
| ≤ 992px | Sidebar becomes an overlay with a backdrop; closes on navigation |
| ≤ 576px | Smaller stats and tables, larger touch targets (44px minimum) |

---

## 22. Key algorithms

### 22.1 Attendance headroom

A percentage tells a student where they stand; it does not tell them what to do.
`utils/attendance_math.py` answers the question they actually have.

**How many more can I miss?**

```
attended / (held + m) >= threshold / 100
m <= (attended × 100 / threshold) − held
```

**How many must I attend to recover?**

```
(attended + n) / (held + n) >= threshold / 100
n >= (threshold × held − 100 × attended) / (100 − threshold)
```

Both use **integer arithmetic** — no floating-point comparison decides whether
someone sits an examination.

Worked example: 14 of 20 = 70%. Recovery needs 4 → 18/24 = exactly 75%. ✓

Output is a sentence: *"You can miss 3 more classes and stay eligible."*

The tests sweep **every combination up to 60 classes** and assert two properties:
taking the full allowance always stays at or above the line, **and** one more
always falls below — so the number is both safe and minimal.

### 22.2 Attendance percentage

```sql
SELECT subject_id,
       COUNT(attendance_id)                              AS held,
       SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END) AS present
FROM attendance
WHERE student_id = ?
GROUP BY subject_id
```

A portable `CASE` rather than MySQL's `IF()`, so the same query runs on SQLite
under test.

### 22.3 Seat allocation with retry

```
for attempt in 1..8:
    seats_taken = COUNT(*) WHERE event_id = ?
    if seats_taken >= capacity: → 409 Full
    seat_no = seats_taken + 1
    SAVEPOINT
    try:    INSERT ... seat_no
            break
    except IntegrityError:
            ROLLBACK TO SAVEPOINT
            if the (event, student) pair exists: → 409 Already registered
            continue          # seat collision — recount
```

The `SAVEPOINT` matters: a failed attempt must not abort the whole transaction.

### 22.4 Lost & Found scoring

```
score = 50 × jaccard(words(item), words(candidate))
      + 30 × max(0, 1 − |days_apart| / 14)
      + 20 (exact location) or 10 (partial)
```

Capped at 100.

### 22.5 Grade bands

| ≥ | Grade | | ≥ | Grade |
|---|---|---|---|---|
| 90 | A | | 60 | C |
| 85 | A− | | 55 | C− |
| 80 | B+ | | 50 | D+ |
| 75 | B | | 45 | D |
| 70 | B− | | 0 | F |
| 65 | C+ | | | |

---

## 23. Security measures

### Summary table

| Concern | Measure |
|---|---|
| Password storage | bcrypt, 12 rounds, auto-salted |
| Session tokens | HS256 JWT with `exp`, `iat`, `type`, `jti` |
| Token theft window | 60-minute access token; refresh rotated on every use |
| Revocation | `get_current_user` re-reads the database every request, so deactivation is immediate |
| Brute force | 5 failures/account, 20/IP, both in a 15-minute window |
| Account enumeration | One generic message for unknown email and wrong password; both throttled identically |
| QR forgery | CSPRNG tokens, not sequential ids |
| Ticket reuse | Single-use check-in, enforced in the database |
| Event overselling | Unique constraint on `(event_id, seat_no)` |
| Path traversal | Client filename discarded; destination asserted inside the upload root |
| Content spoofing | Magic-byte verification against the extension |
| Stored XSS | SVG excluded from the image allow-list |
| Disk exhaustion | Streaming size cap, partial files removed |
| Data scoping | Students confined by the SQL `WHERE`, never post-filtered |
| Credential logging | Request bodies never recorded; verified by test |
| Audit tampering | No edit or delete endpoint exists |
| Unsafe production config | Server **refuses to boot** on a placeholder key, a short key, or wildcard CORS |
| Error leakage | Stack traces logged, never returned; clients get a request id |
| Clickjacking | `X-Frame-Options: DENY` |
| MIME sniffing | `X-Content-Type-Options: nosniff` |
| Doc exposure | `/docs` disabled when `DEBUG=False` |

### The production boot guard

```python
if SECRET_KEY is a placeholder and not DEBUG:
    raise ValueError("SECRET_KEY is still the placeholder value...")
```

A placeholder key is not a warning-level problem: every JWT the server issues
would be forgeable by anyone who has read the repository — a complete
authentication bypass. The only safe response is to refuse to boot, so the
mistake is found at deploy time rather than after an incident.

In `DEBUG` the placeholder is swapped for a random per-process key instead, so
developers get a working server and tokens simply stop surviving a restart.

---

## 24. Testing

```bash
cd backend
PYTHONPATH=. pytest              # 205 backend tests, ~75 seconds
PYTHONPATH=. pytest -m security  # authorisation and validation only
PYTHONPATH=. pytest --cov=app    # with coverage
```

| File | Tests | Covers |
|---|---|---|
| `test_auth.py` | 31 | Registration, login, throttling, refresh rotation, RBAC |
| `test_academics.py` | 35 | Subject scoping, clashes, attendance, publishing |
| `test_complaints_events.py` | 31 | QR receipts, workflow, capacity, ticket reuse |
| `test_platform.py` | 46 | Notice targeting, uploads, matching, analytics, audit, config |
| `test_attendance_math.py` | 23 | Headroom arithmetic, swept at every boundary |
| `test_migrations.py` | 7 | The chain applies from nothing and matches the ORM |
| `test_account_security.py` | 32 | Session revocation, password reset, data retention |

**Frontend — 39 tests** (`npm test`, Vitest + React Testing Library):

| File | Tests | Covers |
|---|---|---|
| `auth.test.jsx` | 14 | Login, token storage, enumeration-safe reset flow, password rules |
| `scanner.test.jsx` | 9 | QR verdicts — approved, reused ticket rejected, unknown token |
| `studentDashboard.test.jsx` | 16 | Eligibility verdict, headroom sentences, deadlines, role guard |

These assert what a **user** sees and can click, never internal component
state. A test that passes while the screen is unusable is worse than no test.

### Three decisions behind the suite

1. **A fresh in-memory database per test**, applied with an `autouse` fixture.
   Isolation should not be something a test opts into — one that forgot would
   pass or fail depending on what ran before it.
2. **bcrypt reduced to 4 rounds in tests.** Production uses 12, correct there and
   ruinous here: the shared fixture alone creates nine accounts. The *algorithm*
   is unchanged so every code path is still exercised; only the cost parameter
   differs. A suite too slow to run does not get run.
3. **What SQLite cannot prove is proved another way.** `FOR UPDATE` is a no-op
   there, so the capacity test asserts the unique constraint exists **and**
   compiles the query against the MySQL dialect to confirm the lock reaches
   production.

### CI

`.github/workflows/ci.yml` — four independent jobs so a failure says *what*
broke:

| Job | Does |
|---|---|
| `backend-tests` | pytest with coverage |
| `migrations` | Applies the chain against a **real MySQL 8** service container, then runs an autogenerate drift check and the seeder |
| `frontend-build` | `npm ci` + `vite build`, reports bundle sizes |
| `security` | `pip-audit`, `bandit`, and a scan for committed credentials |

---

## 25. Bugs found during development

Recorded because how they were found matters as much as the fix.

### 25.1 The event capacity race — *found by writing a concurrency test*

The guard was `SELECT ... FOR UPDATE` plus count-then-insert, and it was
described in comments as race-safe. A test releasing 12 threads at a 4-seat event
saw **all 12 succeed**. The lock is a no-op on SQLite, which exposed that the
guard was pure check-then-act with a hint on top. Fixed with a seat-number unique
constraint (migration 0003).

### 25.2 The clock disagreement — *found by a failing throttle test*

Three different notions of "now" coexisted:

| Source | Returned |
|---|---|
| `server_default=func.now()` | the **database's** time — UTC in a container |
| `datetime.now()` | the **application's** local time |
| `datetime.now(timezone.utc)` | aware UTC, written into a *naive* column |

At +05:45 these were nearly six hours apart. Consequences: **login throttling
never triggered** because every attempt looked older than its window; a
complaint's `resolved_at` sorted *before* its `created_at`; turnaround averages
spanned a six-hour phantom gap.

Fixed with `core/clock.py` — one function, one clock. The single documented
exception is JWT `iat`/`exp`, which RFC 7519 defines as UTC.

### 25.3 Refresh rotation was a no-op — *found by a rotation test*

Two JWTs minted for the same subject in the same second had byte-identical
payloads, so "rotation" returned the token it claimed to replace. Fixed with a
`jti` claim.

### 25.4 Migration 0001 read the live models — *found on the first real MySQL run*

`Base.metadata.create_all()` in a migration builds today's schema at yesterday's
revision. A fresh database got the final schema and 0002 failed renaming a column
that never existed. Fixed by writing 0001 out explicitly, and `test_migrations.py`
now fails the build if any migration calls `create_all` again.

### 25.5 Dialect-specific SQL

`func.if_` and `func.date_format` are MySQL-only and would have made the code
untestable elsewhere. Replaced with portable `CASE` expressions and Python-side
grouping.

---

## 26. Deployment

### Docker (recommended)

```bash
cp .env.docker.example .env      # set real passwords and SECRET_KEY
docker compose up -d --build
```

| Service | Role |
|---|---|
| `db` | MySQL 8 with a healthcheck that **authenticates**, not just pings |
| `migrate` | Runs `alembic upgrade head`, then exits |
| `backend` | uvicorn, 4 workers, `--proxy-headers` |
| `frontend` | nginx serving the bundle and proxying the API |

Decisions:

- **Migrations are a separate one-shot service.** In the API's start command,
  four uvicorn workers would race to migrate the same database
- **Healthcheck ordering, not just `depends_on`.** MySQL reports "started" long
  before it accepts connections
- **Compose fails fast on missing secrets** — `${SECRET_KEY:?...}` refuses to
  start rather than booting with a default
- **Only nginx is published.** Database and API are internal-network only
- **Same origin in production**, so CORS never applies
- **Non-root containers**, with the compiler toolchain confined to the build stage
- **Uploads in a named volume**, so a rebuild does not delete student photographs

### One-command launchers

`start.bat` (Windows) and `start.sh` (Git Bash / Linux / macOS) check
prerequisites, create the venv, install packages, generate a real `SECRET_KEY`,
create the database, migrate, seed, start both servers and open the browser.
Idempotent — a stamp file keyed on a hash of `requirements.txt` means packages
reinstall only when that file changes.

Flags: `--reset`, `--fresh`, `--setup-only`, `--test`, `--docker`.

### Seeding

```bash
python scripts/seed_db.py --reset
```

| | |
|---|---|
| Users | 64 — 1 Admin, 3 Faculty, 10 Teachers, 50 Students |
| Subjects / schedules | 12 / 36 (no room clashes) |
| **Attendance marks** | **190,908** = 2,476 students × their semester's lecture courses × 18 teaching days |
| **Result entries** | **108** = 12 students × 3 subjects × 3 exams |

The counts are asserted in Python before the commit **and** re-counted from the
database afterwards. Edit a constant and the script fails loudly rather than
quietly seeding 863.

Students carry different attendance probabilities (55%–97%), so percentages
spread across the 75% threshold instead of clustering — which is what makes the
eligibility flag mean anything.

---

## 27. Configuration reference

`backend/.env`:

| Variable | Default | Purpose |
|---|---|---|
| `APP_NAME` | Campus Service Hub | Shown in docs and emails |
| `DEBUG` | False | True enables `/docs` and an ephemeral key |
| `API_V1_PREFIX` | /api | Route prefix |
| `DB_USER` / `DB_PASSWORD` | root / root | MySQL credentials |
| `DB_HOST` / `DB_PORT` | localhost / 3306 | |
| `DB_NAME` | campus_hub_db | |
| `SECRET_KEY` | *(must be set)* | JWT signing key |
| `ALGORITHM` | HS256 | |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 60 | |
| `REFRESH_TOKEN_EXPIRE_DAYS` | 7 | |
| `LOGIN_MAX_ATTEMPTS` | 5 | Failures before lockout |
| `LOGIN_LOCKOUT_MINUTES` | 15 | Lockout duration |
| `LOGIN_ATTEMPT_WINDOW_MINUTES` | 15 | Counting window |
| `CORS_ORIGINS` | http://localhost:5173 | Comma-separated |
| `SMTP_HOST` / `PORT` / `USER` / `PASSWORD` | gmail defaults | |
| `EMAIL_ENABLED` | False | True actually sends |
| `UPLOAD_DIR` | uploads | File storage root |
| `ATTENDANCE_THRESHOLD` | 75 | Exam eligibility percentage |

---

## 28. Known limitations

Stated plainly, because a system's boundaries are part of its documentation.

### Scale

- **No caching layer.** Every dashboard request hits the database. Correct at
  campus scale; a public service would need Redis in front of the aggregates
- **No read replicas.** One MySQL instance serves reads and writes
- ~~The audit table needs a retention job~~ — **implemented**:
  `app/core/retention.py` and `scripts/retention.py` cover all three growing
  tables, with a dry-run mode and an Admin status endpoint
- **List endpoints paginate on the server**, but most screens fetch a generous
  page rather than scrolling infinitely

### Functional

- **Enrolment is derived, not stored.** A student cannot be enrolled in a subject
  outside their semester and department. A real enrolment table would be needed
  for electives
- ~~No password reset~~ — **implemented**: `/auth/forgot-password` and
  `/auth/reset-password`, single-use and time-limited
- **No file virus scanning.** Type and size are validated; contents are not
- **Email delivery is fire-and-forget.** A failed send is logged, never retried
- **No soft delete.** Deleting a user cascades permanently

### Verification

- **The Docker stack has never been run end to end.** The compose file and
  Dockerfiles are conventional and the YAML parses, but the first real build is
  unverified
- **The backend suite runs on SQLite, not MySQL.** The CI `migrations` job
  exists to catch anything MySQL would reject, but it has not been executed
- **`start.bat` is verified by inspection**, not execution — there is no Windows
  machine in the development environment
- **No load testing.** Performance claims rest on query design, not measurement

---

## 28a. Engineering decisions

Deliberate choices are documented separately in
**[ENGINEERING_DECISIONS.md](ENGINEERING_DECISIONS.md)** — 36 decisions across
data modelling, sessions, concurrency, API design, testing and operations, each
with the alternative that was rejected and the cost of reversing it.

It also carries the four bug post-mortems in full: the event capacity race, the
three disagreeing clocks, the refresh rotation that rotated nothing, and the
migration that read the live models.

---

## 29. Glossary

| Term | Meaning |
|---|---|
| **Alembic** | Migration tool; versions the database schema |
| **BackgroundTasks** | FastAPI mechanism that runs work after the response is sent |
| **bcrypt** | Deliberately slow password hashing algorithm |
| **CASCADE** | Foreign key rule: delete the child when the parent goes |
| **CSPRNG** | Cryptographically secure random number generator |
| **Fixture** | A pytest helper that prepares state for a test |
| **Idempotent** | Safe to repeat; the second run has the same effect as the first |
| **JWT** | JSON Web Token — a signed, self-contained credential |
| **`jti`** | JWT ID; a unique identifier per token |
| **Migration** | A versioned, reversible schema change |
| **ORM** | Object-Relational Mapper; Python classes ↔ database tables |
| **Pydantic** | Validates and serialises request/response data |
| **RBAC** | Role-Based Access Control |
| **SAVEPOINT** | A nested transaction marker that can be rolled back alone |
| **SET NULL** | Foreign key rule: null the reference, keep the row |
| **SQLAlchemy** | The ORM and SQL toolkit used here |
| **Upsert** | Insert, or update if it already exists |
| **uvicorn** | The ASGI server that runs FastAPI |

---

*Campus Service Hub · Crimson College of Technology*
