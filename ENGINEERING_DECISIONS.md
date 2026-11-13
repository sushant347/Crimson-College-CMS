# Engineering Decisions

**Campus Service Hub** · Crimson College of Technology

This document is separate from *Known Limitations* on purpose. A limitation is
something we did not get to. A **decision** is something we considered, weighed
against an alternative, and chose. The two say very different things about a
project, and mixing them makes deliberate choices look like oversights.

Each entry below states the decision, the alternative we rejected, and what it
would cost to change our minds.

---

## Table of contents

1. [Data modelling](#1-data-modelling)
2. [Authentication and sessions](#2-authentication-and-sessions)
3. [Authorisation](#3-authorisation)
4. [Concurrency and correctness](#4-concurrency-and-correctness)
5. [API design](#5-api-design)
6. [Time](#6-time)
7. [Frontend](#7-frontend)
8. [Testing](#8-testing)
9. [Operations](#9-operations)
10. [Four bugs, and what they taught us](#10-four-bugs-and-what-they-taught-us)

---

## 1. Data modelling

### 1.1 `VARCHAR` for enumerations, not MySQL `ENUM`

**Decision.** Roles, statuses, categories and item types are stored as
`VARCHAR`, with the permitted values enforced by Python enums through Pydantic
and SQLAlchemy.

**Alternative rejected.** MySQL's native `ENUM` type, which would enforce the
constraint in the database.

**Why.** Adding a fifth role to a native `ENUM` requires `ALTER TABLE`, which
locks the table for the duration. As a `VARCHAR`, adding one is a code change
and a deploy. For a system whose vocabulary is still settling — we added
`Practical` to `ExamType` after the first design — that flexibility is worth
more than the extra layer of enforcement, particularly since the application
layer already rejects an invalid value before it reaches the database.

**Cost to reverse.** One migration per column, plus a maintenance window.

### 1.2 A separate `student_profiles` table

**Decision.** Academic identity lives in its own table, one-to-one with a
`users` row.

**Alternative rejected.** One `users` table with nullable `roll_no`,
`semester`, `department` columns.

**Why.** Three-quarters of accounts are not students. Folding the columns in
would leave a dozen fields that are structurally meaningless for teachers and
admins, and every query touching them would need a role check. The split also
gives academic records their own primary key, so `attendance.student_id`
references the *student*, not the login — which is the correct relationship.

**Cost to reverse.** Substantial. Every academic table's foreign key changes.

### 1.3 `ON DELETE SET NULL` on the audit trail, `CASCADE` elsewhere

**Decision.** Child rows cascade when they are meaningless without their parent
(attendance, results, registrations). References are nulled when the record must
outlive the person (`audit_logs.user_id`, `subjects.teacher_id`,
`complaints.assigned_to`).

**Alternative rejected.** Cascading uniformly, which is simpler to explain.

**Why.** Deleting an account must never erase the record of what that account
did — that is the one thing an audit trail exists to prevent. Equally, deleting
a teacher who has left should not delete the subject they taught, along with
every student's attendance in it.

**Cost to reverse.** One migration; the risk is entirely in the data already
lost if it were ever cascaded by mistake.

### 1.4 Derived enrolment, not an enrolment table

**Decision.** A student is enrolled in a subject when the semesters match and
the departments match. There is no join table.

**Alternative rejected.** An explicit `enrolments` table.

**Why.** At this college, cohorts move through semesters together and take the
same subjects. An enrolment table would have exactly one row per
student-per-subject, entirely derivable — a table that stores no information the
schema does not already contain, plus a synchronisation problem every time a
student changes department.

**When this becomes wrong.** The moment electives or cross-department subjects
exist. This is documented in *Known Limitations* precisely because it is a
decision with a known expiry date, not an oversight.

**Cost to reverse.** One new table, one migration, and a change to four scoping
queries. Deliberately small — the derivation is isolated in one function
(`_enrolled_subject_filter`).

### 1.5 A dedicated `login_attempts` table

**Decision.** Sign-in attempts are recorded in their own narrow table rather
than in `audit_logs`.

**Alternative rejected.** Reusing the audit table with an action of
`LOGIN_FAILED`.

**Why.** Two reasons. It is written on the hot path of every login, so it must
stay narrow and cheaply indexed — `audit_logs` has twelve columns and ten
indexes. And it is keyed by **email**, not `user_id`, because the attempts most
worth counting are the ones that matched no account at all, which have no user
to reference.

**Cost to reverse.** Trivial; the table is disposable by design.

---

## 2. Authentication and sessions

### 2.1 Two tokens rather than one

**Decision.** A 60-minute access token plus a 7-day refresh token.

**Alternative rejected.** A single long-lived token, which is simpler.

**Why.** A stolen token is valid until it expires, so a long-lived token is a
long-lived compromise. But expiring a student's session mid-way through filing a
complaint is hostile. The split resolves the tension: the token sent on every
request is short-lived, and the long-lived one travels once an hour rather than
hundreds of times a day — far less exposure than simply extending the access
token.

**Cost to reverse.** Small. Both are issued by the same function.

### 2.2 Revocation by version counter, not a session store

**Decision.** `users.token_version` is embedded in every token as a `tv` claim
and checked on every request. Bumping it invalidates everything issued before.

**Alternatives rejected.**
- *A server-side session table* — correct, but it reintroduces a database read
  on every request, which is the cost stateless JWTs exist to avoid.
- *A revocation blacklist* — needs its own retention policy and grows with every
  logout.

**Why.** A JWT genuinely cannot be un-issued; that is the price of
statelessness. A single integer gives a kill switch with no new table, no
per-device bookkeeping, and one extra comparison against a user row we were
already loading for the active-account check. The user's natural response to
suspected compromise — change the password — now actually ends the attacker's
session.

**What it does not do.** It cannot revoke *one* device while keeping others. If
per-device revocation is ever needed, a session table becomes the right answer.

**Cost to reverse.** One column, one claim.

### 2.3 SHA-256 for reset tokens, bcrypt for passwords

**Decision.** Password reset tokens are stored as a plain SHA-256 digest.
Passwords use bcrypt at 12 rounds.

**Alternative rejected.** bcrypt for both, on the reasoning that "secrets should
be hashed slowly".

**Why.** bcrypt is slow *on purpose*, to make guessing expensive — which matters
enormously for a human-chosen password with perhaps 40 bits of entropy. A reset
token is 256 bits from a CSPRNG. It cannot be guessed at any speed, so a slow
hash buys nothing and adds latency to every reset attempt. The reason to hash it
at all is different: a database leak must not hand over working reset links, and
SHA-256 achieves that completely.

**Cost to reverse.** One function.

### 2.4 Throttling in the database, not in memory

**Decision.** Login attempt counters live in a table.

**Alternative rejected.** An in-memory dictionary or an LRU cache.

**Why.** The API runs four uvicorn workers, each with its own memory. An
in-memory limit of five failures would really be twenty, and it would reset
entirely on deploy. Redis would work but adds an operational dependency this
project does not otherwise need. The lookup is a single indexed `COUNT`,
negligible next to the bcrypt verification it guards.

**Cost to reverse.** Swapping the two functions in `core/throttle.py`.

### 2.5 The same response for unknown accounts

**Decision.** Login and password reset answer identically whether or not the
address is registered, and both are throttled identically.

**Alternative rejected.** "No account found", which is friendlier.

**Why.** The friendly version is an oracle: an attacker can confirm which
addresses are registered simply by asking, and a campus email format is trivially
guessable. The cost is genuine — a user who mistypes their address gets no
feedback — but confirming which students hold accounts is worse.

---

## 3. Authorisation

### 3.1 Hierarchical roles rather than per-endpoint permissions

**Decision.** Four ordered levels, with `require_min_role` as the primary guard.

**Alternative rejected.** A permissions table mapping roles to named
capabilities.

**Why.** The proposal describes a hierarchy — Faculty oversee Teachers, Admins
oversee everything — and a permission matrix would encode that same hierarchy
in data, with more moving parts and more ways to configure it wrong. Sandhu et
al. (1996), cited in the proposal, describes exactly this level model.

**When this becomes wrong.** If a role ever needs a capability that a *higher*
role should not have. We have one such case already — only a Teacher assigned to
a subject may mark its attendance — and it is handled by an ownership check
inside the handler rather than by the role system, which is the right split.

### 3.2 Row-level scoping in the `WHERE` clause, never after fetching

**Decision.** A student's own-records filter is part of the SQL.

**Alternative rejected.** Fetching then filtering in Python, which is easier to
read.

**Why.** Post-filtering means another student's rows exist in process memory,
however briefly. One forgotten filter in one code path is a data breach. Putting
it in the query means the rows are never selected at all.

### 3.3 Publishing results requires a different person

**Decision.** A Teacher enters marks; only Faculty can publish them. Editing
marks automatically un-publishes.

**Alternative rejected.** Letting the entering teacher publish, with an audit
entry.

**Why.** The proposal specifies that Faculty "approve academic entries". An
approval the author can grant themselves is not an approval. The auto-retraction
on edit is the part that makes it hold: without it, a teacher could publish via
Faculty, then quietly change the mark.

---

## 4. Concurrency and correctness

### 4.1 Event capacity enforced by a unique constraint

**Decision.** Every registration claims an explicit `seat_no`, with
`UNIQUE(event_id, seat_no)`. `SELECT … FOR UPDATE` remains, but only as an
optimisation.

**Alternative rejected.** Row locking alone, which was the original design.

**Why.** We tested it. Twelve threads released simultaneously at a four-seat
event: **all twelve succeeded.** The lock is not honoured by every backend, and a
correctness guarantee that depends on the backend honouring an advisory hint is
not a guarantee. The unique constraint holds unconditionally — the database
physically cannot store two rows claiming seat 3.

After the change: exactly four succeed, eight receive a clean 409, and the seats
allocated are `[1, 2, 3, 4]` — contiguous, no gaps, no duplicates.

**Cost.** One column, one constraint, and a bounded retry loop in one endpoint.

### 4.2 Integer arithmetic for eligibility

**Decision.** Attendance headroom is computed with integer division.

**Alternative rejected.** Floating-point percentages, which read more naturally.

**Why.** `0.1 + 0.2 != 0.3` in floating point. These numbers decide whether a
student is permitted to sit an examination. A rounding error at the boundary is
not an acceptable failure mode, and integers make the boundary exact.

The tests sweep every combination up to 60 classes and assert two properties:
the stated allowance is always **safe**, and always **minimal**.

### 4.3 Idempotent attendance submission

**Decision.** Re-submitting a register for the same subject and date updates the
existing marks rather than failing on the unique constraint.

**Alternative rejected.** Rejecting the duplicate and offering a separate "edit"
endpoint.

**Why.** Correcting a mistake is the common case, not an exception. A teacher who
marks a student absent by accident should fix it through the same screen they
used to create it. A separate endpoint would mean two code paths, two sets of
permissions, and a UI decision the user has to make.

---

## 5. API design

### 5.1 A rejected QR scan returns 200, not 4xx

**Decision.** `POST /events/verify-checkin` returns HTTP 200 for every outcome,
distinguished by a machine-readable `reason` field.

**Alternative rejected.** 409 for a reused ticket, 404 for an unknown one.

**Why.** A rejected scan is a *normal* event at a door — probably the second most
common outcome after success. The scanner UI needs to display a red verdict and
stay ready for the next person, not enter an error-handling branch. Genuine
authorisation failures (a student calling the endpoint) still raise 403, so the
distinction is preserved where it matters: 4xx means "your request was wrong",
200 with `reason: already_used` means "your request was fine, the answer is no".

### 5.2 Status changes have a dedicated endpoint

**Decision.** Complaint status moves only through
`PUT /complaints/{id}/status`. The general-purpose `PUT /complaints/{id}`
explicitly rejects a `status` field.

**Alternative rejected.** Accepting `status` in the general update.

**Why.** The transition rules and the audit entry live in the status endpoint. If
the general update also accepted a status, there would be two paths to the same
change and only one would enforce the workflow. Refusing the field is a louder,
better failure than silently allowing a bypass.

### 5.3 Aggregation in SQL, never in Python

**Decision.** Every dashboard figure comes from `COUNT`, `SUM` or `AVG` under a
`GROUP BY`.

**Alternative rejected.** Loading rows and aggregating with Python
comprehensions, which is easier to write and to read.

**Why.** The seeded demonstration alone has 190,908 attendance rows; a real
department would have hundreds of thousands within a year. Aggregating in Python
means transferring all of them over the wire for every dashboard load. The
composite indexes exist specifically to serve these queries.

### 5.4 Pagination returns a separate total

**Decision.** The audit endpoint returns `total` alongside the page.

**Alternative rejected.** Returning only the rows, and letting the client
request until it gets a short page.

**Why.** A capped page of 50 rows cannot tell you whether there are 50 entries or
12,000. Without the total, the UI cannot show "51–100 of 4,823" or size its
controls, and the client has to make extra requests to find out.

---

## 6. Time

### 6.1 One clock, naive local time

**Decision.** Every timestamp comes from `core/clock.py`. Nothing calls
`datetime.now()` directly.

**Alternative rejected.** Storing UTC everywhere, which is the textbook answer
for a multi-timezone system.

**Why.** The columns are naive `DATETIME` and every existing comparison is
against naive local time. This system serves a single campus in a single
timezone. Consistency is worth far more here than notional correctness — and we
know that because the inconsistency broke three separate features before we
fixed it (see §10.2).

The decision is isolated in one function precisely so it can be revisited by
changing one line.

**The one exception.** JWT `iat` and `exp` are UTC, because RFC 7519 defines
them as UNIX epoch seconds. This is documented in the code where it happens.

---

## 7. Frontend

### 7.1 A separate student dashboard

**Decision.** `StudentDashboard.jsx` shares no layout component with the staff
dashboards.

**Alternative rejected.** One dashboard component with role-conditional
sections, which is less code.

**Why.** The two audiences ask different questions. Staff want institutional
health — a grid of equal-weight metrics is right, because no single figure
outranks the others. A student wants to know whether they are in trouble and
what to do today, which is an ordering by urgency. Sharing one layout meant the
student saw a monitoring dashboard about themselves, which served neither
audience.

The measurable result: the staff dashboard uses `Stat`/`Card` 19 times; the
student dashboard uses them zero times.

### 7.2 A verified palette, with crimson still leading

**Decision.** Crimson owns the sidebar, topbar, login and every primary button.
Alongside it sit eight categorical hues for charts, six module accents, and four
semantic status colours.

**What this revises.** The original brief was "colours MUST be limited to
crimson, white and flat greys", and that was enforced strictly — the admin
dashboard even carried a comment saying "no third hue is introduced anywhere".
That constraint produced one genuine problem: six subjects on a chart were drawn
in six shades of crimson, which is close to unreadable.

**How the colours were chosen.** Not by eye. Every hue was verified before
adoption:

* **Contrast** — the lowest is 4.99:1 against white, clearing WCAG AA for body
  text. All 23 pairings that actually appear in the UI were checked
  programmatically, including each pill's text against its own tint background.
* **Separation** — the closest pair is 31° apart on the hue wheel. Below about
  25°, two series stop being reliably distinguishable.
* **Colour blindness** — crimson sits at position 1 and green at 4, so the
  red/green pair that deuteranopes confuse is never adjacent, and adjacent
  series are the ones most often compared.

One colour failed and was changed: green on its own tint measured 4.47:1, just
under the 4.5 threshold, so it was darkened from `#15803D` to `#166534` — which
also improved it on white, from 5.02:1 to 7.13:1.

**Colour is never the only cue.** The lightness range is deliberately narrow
(26–50%) so no series looks more important than another. That is correct on
screen and useless in a black-and-white printout, so line charts keep their dash
patterns and status pills keep their text labels.

**What did not change.** The flat rule. No gradients, no shadows, no animation —
more colour, same discipline.

### 7.3 A global CSS reset for effects

**Decision.** Shadows, gradients, transitions and animations are disabled with
`!important` on the universal selector.

**Alternative rejected.** Overriding Bootstrap component by component.

**Why.** The flat aesthetic is a hard requirement, and Bootstrap ships effects on
dozens of components. Per-component overrides mean the rule holds only where
someone remembered it — and a new component would silently break it. One reset
makes the constraint structural.

### 7.4 Headroom computed on the backend

**Decision.** "You can miss 3 more classes" is calculated server-side and
returned by the API.

**Alternative rejected.** Computing it in the browser from data already
returned.

**Why.** Three reasons. The threshold is already a single source of truth in
settings, and duplicating it client-side invites drift. The maths is unit-tested
where the tests are. And a browser is the wrong place to decide someone's exam
eligibility.

### 7.5 Route-level code splitting

**Decision.** Every page is loaded with `React.lazy`.

**Why.** The bundle was 553 KB, all of which a user downloaded to see the login
screen — including Chart.js and the QR library, neither of which login uses. Now
233 KB across 21 chunks. On a campus network this is the difference between a
fast and a sluggish first impression.

---

## 8. Testing

### 8.1 SQLite in tests, MySQL in production

**Decision.** The suite runs against in-memory SQLite.

**Alternative rejected.** A MySQL container for tests, which would be identical
to production.

**Why.** Speed and isolation. Every test gets a fresh database in milliseconds,
so tests cannot contaminate each other and the suite is fast enough to run on
every save. A shared MySQL instance means either slow per-test teardown or tests
that pass or fail depending on order.

**How we cover the gap.** Anything genuinely MySQL-specific is asserted by
compiling against the MySQL dialect rather than executing — the `FOR UPDATE`
test does exactly this. The CI `migrations` job applies the full chain against a
real MySQL 8 service container and runs an autogenerate drift check.

**Known residual risk.** Row-locking behaviour is not exercised against real
MySQL. This is stated in *Known Limitations* rather than hidden.

### 8.2 Reduced bcrypt cost in tests

**Decision.** 4 rounds in tests, 12 in production.

**Alternative rejected.** Keeping 12 everywhere, for fidelity.

**Why.** The shared fixture creates nine accounts, and a suite of 200 tests would
spend several minutes on key stretching alone. A test suite too slow to run does
not get run, and that is a worse outcome than the marginal fidelity lost. The
*algorithm* is unchanged, so every code path — hashing, verification, the 72-byte
truncation, the malformed-hash guard — is exercised exactly as in production.
Only the cost parameter differs.

### 8.3 Component tests assert what a user sees

**Decision.** The frontend tests query by accessible role and visible text —
`getByRole('button', { name: /verify & admit/i })` — never by test id or
internal state.

**Alternative rejected.** Shallow rendering with assertions on props and state,
which is faster to write.

**Why.** A test asserting that state changed can pass while the screen is
broken. Querying the way a user perceives the page means the test fails if the
label is wrong, the control is disabled, or the element is not reachable — which
are the failures that actually matter.

The approach paid for itself immediately: writing these tests exposed that
`StudentDashboard` flashed *"No student profile is linked to this account"* on
every page load, because it checked for a profile before the auth context had
resolved. No backend test could have caught that, and no amount of manual
clicking had noticed it.

### 8.4 Property sweeps, not just examples

**Decision.** The attendance-headroom tests iterate every combination up to 60
classes and assert invariants, rather than checking a handful of cases.

**Why.** A spot-check confirms the answer is *plausible*. The sweep proves it is
**safe** (using the full allowance never drops below the line) and **minimal**
(one more always does). Those are the two properties that actually matter, and
neither is visible from three examples.

---

## 9. Operations

### 9.1 Migrations as a separate one-shot container

**Decision.** `docker-compose.yml` runs `alembic upgrade head` in its own
service that exits, with the API waiting on
`service_completed_successfully`.

**Alternative rejected.** Running migrations in the API's start command.

**Why.** The API runs four uvicorn workers. All four would start simultaneously
and race to migrate the same database.

### 9.2 The server refuses to boot on an unsafe configuration

**Decision.** A placeholder `SECRET_KEY`, a key under 32 characters, or wildcard
CORS raises at startup when `DEBUG=False`.

**Alternative rejected.** Logging a warning.

**Why.** A placeholder key means every JWT the server issues is forgeable by
anyone who has read the repository — a complete authentication bypass. That is
not a warning-level problem. Warnings in startup logs are not read; a server that
will not start is.

In development the placeholder is swapped for a random per-process key instead,
so developers get a working server and tokens simply stop surviving a restart —
which is correct behaviour for a development key.

### 9.3 Retention is a scheduled job, not an endpoint

**Decision.** `GET /admin/retention` reports what would be deleted.
`scripts/retention.py` does the deleting.

**Alternative rejected.** A "purge now" button for admins.

**Why.** Irreversible bulk deletion should not be one mistaken click away, and it
should be observable before it is trusted — which is why the script defaults to
requiring an explicit run and supports `--dry-run`.

### 9.4 Reports streamed from memory

**Decision.** PDFs are generated into a `BytesIO` and streamed.

**Alternative rejected.** Writing to a temporary file and serving it.

**Why.** These documents are tens of kilobytes. A temporary file introduces
cleanup, a collision risk between concurrent requests, and a window in which a
report containing student data sits on disk.

---

## 10. Four bugs, and what they taught us

These are the most useful part of this project's history. Each was found by
testing rather than by inspection, and each changed a design rather than
patching a symptom.

### 10.1 The event capacity race

**Symptom.** Twelve concurrent registrations at a four-seat event: all twelve
succeeded.

**How it was found.** A test written specifically to attack the assumption that
`SELECT … FOR UPDATE` made the check-then-act pattern safe.

**Root cause.** The lock is advisory and backend-dependent. The guard was pure
check-then-act with a hint on top.

**Fix.** Moved the guarantee into the database with a unique constraint on
`(event_id, seat_no)`, plus a bounded retry.

**Lesson.** A comment saying code is race-safe is a hypothesis, not a fact. If
correctness depends on concurrency, write the concurrent test.

### 10.2 Three clocks that disagreed

**Symptom.** Login throttling never triggered. Separately, a complaint's
`resolved_at` sorted *before* its `created_at`.

**How it was found.** A throttle test that should have passed and did not.

**Root cause.** `server_default=func.now()` asked the database (UTC),
`datetime.now()` asked the application (local), and `datetime.now(timezone.utc)`
wrote aware UTC into naive columns. At +05:45 these were nearly six hours apart,
so every login attempt looked older than its window.

**Fix.** One `core/clock.py`, one clock, with the JWT exception documented.

**Lesson.** "Now" is not a single thing in a distributed system. Three plausible
ways to get the current time produced three different answers, and nothing
warned us.

### 10.3 Refresh rotation that rotated nothing

**Symptom.** The "new" refresh token was byte-identical to the old one.

**How it was found.** A test asserting the rotated token differed.

**Root cause.** Two JWTs minted for the same subject in the same second have
identical payloads, and therefore identical signatures.

**Fix.** A `jti` claim carrying random data.

**Lesson.** A security feature that appears to work is the most dangerous kind
of broken. Rotation was in the code, in the docs, and doing nothing.

### 10.4 A migration that read the live models

**Symptom.** On the first run against a real MySQL, migration 0002 failed
renaming a column that did not exist.

**How it was found.** Running the chain from scratch on a real database for the
first time — something the SQLite test suite never did.

**Root cause.** Migration 0001 called `Base.metadata.create_all()`, which builds
today's schema. A fresh database received the *final* schema at revision 0001,
so every later revision was applied against the wrong starting point.

**Fix.** 0001 rewritten as explicit `op.create_table` calls. A test now parses
every migration's AST and fails the build if one ever calls `create_all` again.

**Lesson.** A migration is a frozen historical record. The moment it reads
current state, the chain stops being reproducible — and the failure is invisible
until someone deploys to an empty database, which is the worst possible moment.

---

*Campus Service Hub · Engineering Decisions*
