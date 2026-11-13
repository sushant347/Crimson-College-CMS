# Running Campus Service Hub

> For what the system *does* and how it is built, see
> **[DOCUMENTATION.md](DOCUMENTATION.md)**. This file is only about getting it
> running.
>
> To set it up on **someone else's** laptop, or to send them your database, see
> **[HANDOFF.md](HANDOFF.md)**.

## The short version

**Windows** — double-click **`start.bat`**, or from a terminal:

```bat
start.bat
```

**macOS, Linux, or Git Bash on Windows:**

```bash
./start.sh
```

That is the whole thing. The script checks what you have, creates the virtual
environment, installs both sets of packages, generates a real `SECRET_KEY`,
creates the database, applies the migrations, loads the demo data, starts both
servers and opens the browser.

It is safe to run again — every step checks whether it is already done, so the
second run takes a few seconds rather than a few minutes.

| Command | Does |
|---|---|
| `start.bat` / `./start.sh` | Set up anything missing, then run |
| `--reset` | Wipe and reload the demo data first |
| `--setup-only` | Prepare everything but do not start |
| `--test` | Run the 205 tests and exit |
| `-ExistingDatabase` | Use an existing database from `backend/.env`; skip create, reset, migrations and seed |
| `--docker` | Run the whole stack in containers instead |
| `./dev.sh` | Run both servers **in the current terminal**, setting up first if needed |
| `stop.bat` / `./stop.sh` | Stop everything |

### Day-to-day: `./dev.sh`

`./dev.sh` is the one to use while working, and it is also a valid *first*
command — it does not require `./start.sh` to have been run beforehand:

```bash
./dev.sh            # both servers, output in this terminal
./dev.sh --api      # the API only
./dev.sh --web      # the web app only
./dev.sh --logs     # also copy the output to logs/
./dev.sh --no-setup # skip the first-run check even if something is missing
```

It streams both servers into the terminal you ran it from — each line prefixed
`[api]` or `[web]`, so a traceback is attributable at a glance. `start.bat`
hides that output in two separate console windows; `start.sh` sends it to log
files. Ctrl+C stops both.

The first time it runs — no virtual environment, no `backend/.env`, no
database tables, whatever a fresh clone looks like — it notices and runs
`./start.sh --setup-only` itself before starting anything, so the database
schema (every table and column, via Alembic) and the demo data get created
automatically. Every later run detects setup is already done, in well under a
second, and skips straight to launching. Pass `--no-setup` to skip that check
outright, e.g. if MySQL is intentionally offline and you only want `--web`.

**The only thing you need beforehand** is MySQL, Python 3.11 and Node 20. If
MySQL is not installed, use `--docker` instead — that needs none of them except
Docker Desktop.

If the script cannot connect to MySQL it asks for the password once and saves it
to `backend/.env`, so you are not asked again.

### Existing PostgreSQL database

The repository keeps its legacy MySQL bootstrap for fresh local installations,
but the application also accepts an explicit SQLAlchemy URL. A friend with an
already-provisioned PostgreSQL database should provide their own `backend/.env`
with, for example:

```ini
DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/campus_hub_db
```

Then run `.start.ps1 -ExistingDatabase` from PowerShell. This installs code
dependencies and starts the application without creating, dropping, migrating,
or seeding their database. The PostgreSQL schema must already match the checked-
out Alembic head.

---

## Doing it by hand

Everything below is what the script automates. Useful if a step fails and you
want to run it yourself, or if you would rather see each part.

Two ways: **Docker** (one command, needs Docker Desktop) or **manual** (needs
MySQL + Python + Node installed). Manual is better for development because the
code reloads as you edit it.

---

## Option A — Manual (recommended for development)

### Prerequisites

| Need | Check with | If missing |
|---|---|---|
| Python 3.11+ | `python --version` | python.org |
| Node 20+ | `node --version` | nodejs.org |
| **MySQL 8** (not SQL Server) | `mysql --version` | [MySQL Installer](https://dev.mysql.com/downloads/installer/) or XAMPP |

### 1. Create the database

> **This must be MySQL, not SQL Server.** They are different products with
> different SQL dialects. If you have SQL Server Management Studio (SSMS) open
> and see `.\SQLEXPRESS` in the Object Explorer, you are in the wrong tool —
> the statement below will fail with *"Incorrect syntax near the keyword
> 'SET'"*, because `CHARACTER SET utf8mb4` is MySQL-only syntax.
>
> Use the **MySQL Command Line Client** or **MySQL Workbench** instead. Both
> can be installed alongside SQL Server without conflict — MySQL uses port 3306,
> SQL Server uses 1433.

Open MySQL Workbench, or the MySQL command line:

```bat
mysql -u root -p
```

```sql
CREATE DATABASE campus_hub_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

(`EXIT;` just closes the MySQL client — it is not part of the statement, and it
is not valid in any other tool.)

**Don't have MySQL yet?** Download the
[MySQL Installer for Windows](https://dev.mysql.com/downloads/installer/),
choose **Server only**, set a root password and keep the default port 3306.
Roughly ten minutes. Alternatively skip it entirely and use
[Option B — Docker](#option-b--docker-one-command), which brings its own MySQL.

### 2. Backend — install and migrate

Open a terminal in the project folder:

```bat
cd backend
myvenv\Scripts\activate
pip install -r requirements-dev.txt
```

The development file includes the runtime packages plus `pytest`, coverage,
the FastAPI test client, and Ruff. CI uses the same file, so local validation
matches pull-request validation.

Run the backend checks from `backend`:

```bat
python -m ruff check app tests --select E9,F63,F7,F82
python -m pytest
```

Check `backend\.env` — the `DB_PASSWORD` must match your MySQL root password:

```ini
DB_USER=root
DB_PASSWORD=your_actual_mysql_password
DB_NAME=campus_hub_db
DEBUG=True
```

> **On SECRET_KEY:** while `DEBUG=True` the app generates a random key at
> startup, so the placeholder is fine — but every restart invalidates existing
> logins. To stay logged in across restarts, generate a real one:
> ```bat
> python -c "import secrets; print(secrets.token_urlsafe(64))"
> ```
> and paste it into `.env`. This is **required** before ever setting
> `DEBUG=False` — the app refuses to start in production with the placeholder.

Create the tables and load the demo data:

```bat
alembic upgrade head
python scripts\seed_db.py --reset
```

You should see roughly this — about half a minute, and a quarter of a million
rows:

```
  staff: 2 admin, 8 department heads, 74 teachers
  students: 2,476 across 8 programmes
  subjects: 377 (261 lecture courses, 116 labs, projects, seminars ...)
  class schedules: 783, no clashes
  attendance marks: 190,908 (2,476 students over 18 teaching days)
  result entries: 53,990 - 43,384 published, 10,606 awaiting a department head
  ...
  total rows             254,616
```

The seeder finishes by printing the accounts to sign in with. **Read that
block** — teachers and students get name-based addresses, so they differ from
the examples in this file if you change `--scale`.

`--scale` is the one knob: `full` (default) fills every published seat,
`medium` half of them, `demo` a tenth and a shorter register for when you just
want the app populated in a few seconds. The curriculum is identical at every
scale, because it is the real Pokhara University syllabus rather than
something generated.

```bat
python scripts\seed_db.py --reset --scale demo
```

### 3. Start the API

```bat
uvicorn app.main:app --reload
```

- API: <http://localhost:8000>
- **Interactive docs: <http://localhost:8000/docs>** — every endpoint, testable
  in the browser
- Health: <http://localhost:8000/health/ready>

### 4. Start the frontend

In a **second** terminal:

```bat
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>.

---

## Option B — Docker (one command)

Needs Docker Desktop running.

```bat
copy .env.docker.example .env
```

Edit `.env` and set real values for `DB_PASSWORD`, `DB_ROOT_PASSWORD` and
`SECRET_KEY`, then:

```bat
docker compose up -d --build
```

Open <http://localhost>. Compose starts MySQL, waits for it to be genuinely
ready, applies the migrations, then starts the API and web server.

```bat
docker compose logs -f backend    :: follow the API log
docker compose down               :: stop (data survives)
docker compose down -v            :: stop and delete the database
```

To load demo data into the Docker stack:

```bat
docker compose exec backend python scripts/seed_db.py --reset
```

---

## The dataset

The seed is Crimson College of Technology as it actually runs: eight Pokhara
University bachelor programmes, every semester of each, and the real syllabus
behind them.

| Programme | | Semesters | Students |
|---|---|---|---|
| **BBA** | Bachelor of Business Administration | 8 | 768 |
| **BCSIT** | Bachelor of Computer Systems & Information Technology | 8 | 384 |
| **BCA** | Bachelor of Computer Applications | 8 | 384 |
| **B.Pharm** | Bachelor of Pharmacy | 8 | 320 |
| **B.Sc.Nursing** | B.Sc. Nursing | 8 | 320 |
| **B.Sc.MLT** | B.Sc. Medical Laboratory Technology | 8 | 160 |
| **BPH** | Bachelor of Public Health | 8 | 80 |
| **BNS** | Bachelor of Nursing Science (Oncology) | 6 | 60 |

2,476 students, 84 staff, 377 subjects, 190,908 attendance marks and 53,990
result entries. Course names, codes and credits come from the syllabus pages
at <https://cct.edu.np>; the people are generated from Nepali name pools, and
no real member of staff appears in the data.

## Demo accounts

All use the password **`Campus@123`**

| Role | Email | What to look at |
|---|---|---|
| **Admin** | `admin@crimson.edu.np` | Analytics dashboard, user management, audit trail |
| **Faculty** | `hod.bcsit@crimson.edu.np` | Publish results, subjects, department notices |
| **Teacher** | *printed by the seeder* | Mark attendance, enter marks, scan tickets |
| **Student** | *printed by the seeder* | Attendance charts, results, complaints, events |

There is one department head per programme — `hod.bcsit`, `hod.bca`,
`hod.bba`, `hod.bpharm`, `hod.mlt`, `hod.nursing`, `hod.bph`, `hod.bns` — and
a second administrator at `registrar@crimson.edu.np`.

Teachers and students are named people, so their addresses are name-based
(`bishal.karki@crimson.edu.np`). The seeder prints a working teacher and a
working student at the end of its run; that block is the authority, because
the names change with `--scale`. Any student row's email works — read one off
**User Management** as Admin if you want a different one.

Every student has a register and marks for the semester they are sitting.
Students past their first semester also have a published previous semester
behind them, which is what makes the results screens worth looking at.

---

## A walkthrough that shows everything working

Roughly ten minutes, and it exercises every module.

### 1. Student view — sign in as the student the seeder printed

- **My Academics** — timetable grid, attendance trend line, per-subject bars,
  result charts. Some subjects sit below the 75% line on purpose.
- **Complaints → File a complaint** — submit one and a **QR receipt** appears.
  Press *Print receipt* to see the printable ticket.
- **Events → Register** — you get an **"Admit One"** ticket with a QR code.
  Keep this tab open.
- **Lost & Found → Report item** — choose *Found*, category *Electronics*,
  title "Casio calculator". On submit it shows **matching loss reports** with a
  confidence score.

### 2. Teacher view — the teacher the seeder printed

- **Attendance & Marks → Attendance register** — pick a subject and date; the
  roster loads with Present/Absent toggles. Save, then reopen the same date —
  your marks are pre-loaded, so corrections use the same screen.
- **Marks entry** tab — enter marks. Note the banner: they save as **drafts**.
  A Teacher cannot publish them.
- **Events → QR scanner** — paste the student's token from step 1. First scan
  is a green **APPROVED**. Scan the same token again — hard red **REJECTED**,
  because one ticket admits one person.

### 3. Faculty view — `hod.bcsit@crimson.edu.np`

- **Attendance & Marks → Marks entry** — the same screen now shows
  *Publish all*. The seed leaves every second internal in draft on purpose, so
  there is always something waiting. Publish, then go back to the student
  account: the results are visible. That two-person approval is the point.
- **Complaints** — take the student's complaint through
  *Pending → In Progress → Resolved*. Resolving requires a note. Press *Trail*
  to see the dated audit history.

### 4. Admin view — `admin@crimson.edu.np`

- **Analytics** — three flat charts (attendance line, complaints bar, events
  pie) plus **Download System Report (PDF)**.
- **Audit Trail** — every action you just performed, plus 420 seeded entries
  going back six weeks, with actor, entity and status code. Filter by
  *Rejected actions only* to see the permission denials.
- **User Management** — 2,560 accounts across eight programmes. Set a
  Teacher's department and watch which complaints they can see change.

---

## Checking it actually works

```bat
cd backend
myvenv\Scripts\activate
pip install pytest pytest-cov
set PYTHONPATH=.
pytest
```

205 tests, about 85 seconds. Useful subsets:

```bat
pytest -m security          :: authorisation and input validation only
pytest --cov=app            :: with a coverage report
pytest -v                   :: one line per test, readable in a viva
```

---

## Performance, honestly

This is sized for a college, not a public web service. What has been done:

- Every aggregate (attendance percentages, complaint counts, event turnout) is
  computed by **SQL `GROUP BY`**, not by loading rows into Python — so the
  dashboard cost is governed by indexes, not table size.
- Composite indexes match the exact queries: `(subject_id, date)`,
  `(status, created_at)`, `(event_id, checked_in)`.
- The frontend is **code-split** — 233 KB entry instead of 553 KB, with each
  page loaded on demand.
- Slow requests (>1s) are logged at WARNING with a request id.

What has **not** been done, and would matter at real scale: no caching layer, no
read replicas, and list endpoints paginate on the server but most screens fetch
a generous page rather than scrolling infinitely. The audit table grows with
every write and needs a retention job before it becomes large.

---

## When something goes wrong

| Symptom | Cause | Fix |
|---|---|---|
| `Incorrect syntax near the keyword 'SET'` | You are in **SQL Server**, not MySQL | Open the MySQL client instead — see the note in step 1 |
| `Msg 156, Level 15` (any Msg number) | Same — that error format is SQL Server's | This project needs MySQL |
| `Can't connect to MySQL server` | MySQL not running | Start the MySQL service (`services.msc` → MySQL80) or XAMPP |
| `Access denied for user 'root'` | Wrong password | Fix `DB_PASSWORD` in `backend\.env` |
| `Unknown database 'campus_hub_db'` | Database not created | Run the `CREATE DATABASE` above |
| `ModuleNotFoundError: No module named 'app'` | Wrong folder / no PYTHONPATH | Run from `backend\`, `set PYTHONPATH=.` |
| `No module named 'aiomysql'` | Seeder dependency missing | `pip install -r requirements.txt` |
| Frontend loads but every call fails | API not running | Start `uvicorn` in the other terminal |
| `Failed to load PostCSS config … Cannot find module '@tailwindcss/postcss'` | A `postcss.config.*` belonging to an unrelated project sits in a **parent** folder (often `C:\Users\<you>\`), and Vite's config search walks upward into it | Already handled — `vite.config.js` declares `css: { postcss: {} }`, which stops the search at the project root. If you still see it, delete the stray config from your home folder |
| `Port 5173 is already in use` | A dev server from a previous run was orphaned | `./stop.sh`. The port is pinned (`strictPort`), so Vite reports this instead of quietly moving to 5174 |
| A newly added npm package is "not found" | `node_modules` exists but predates the `package.json` change | `cd frontend && npm install` |
| Logged out after every restart | Placeholder `SECRET_KEY` | Set a real key in `.env` |
| `SECRET_KEY is still the placeholder` | `DEBUG=False` without a key | Generate one — this guard is deliberate |
| Login says "Too many failed attempts" | Rate limiter tripped | Wait 15 minutes, or `DELETE FROM login_attempts;` |
