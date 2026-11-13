# Giving this project to someone else

How to get Campus Service Hub running on another laptop, and what to do about
the database.

> For your own machine, see **[RUNNING.md](RUNNING.md)**. This file is only
> about the handover.

---

## Part 1 — What to send

Send the project folder **without** three things. They are large, they are
rebuilt automatically on the other side, and two of them will actively break
if copied.

| Exclude | Why |
|---|---|
| `backend\myvenv\` | 112 MB. A virtual environment hard-codes the absolute path it was created at, so it does not work on another machine. |
| `frontend\node_modules\` | 86 MB. Rebuilt by `npm install`, and some packages are compiled for the machine that installed them. |
| `backend\.env` | **Contains your database credentials and signing key.** See the warning below. |

That takes the folder from **202 MB to about 3 MB** — small enough to email.

### ⚠ About `backend\.env`

That file currently holds your real database password and the `SECRET_KEY`
that signs every login token. Do not send it. Your friend creates their own
from `backend\.env.example` in step 3 below — it needs *their* MySQL password,
not yours, so sending yours would not help them anyway. For an existing
PostgreSQL deployment, they should use their own `DATABASE_URL` instead.

If you have already sent it to someone, change your MySQL root password.

### Option A — Zip it (simplest)

In PowerShell, from `Desktop\CMS`:

```powershell
$src = "campus-service-hub"
$tmp = "$env:TEMP\csh-send"
Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
robocopy $src $tmp /E /XD node_modules myvenv .git __pycache__ .pytest_cache dist /XF .env | Out-Null
Compress-Archive -Path "$tmp\*" -DestinationPath "$env:USERPROFILE\Desktop\campus-service-hub.zip" -Force
Remove-Item $tmp -Recurse -Force
```

You get `campus-service-hub.zip` on your Desktop, roughly 3 MB. Send it however
you like — email, Drive, a USB stick.

### Option B — GitHub

⚠ **Check this first.** This folder is *not* currently its own git repository —
`C:\Users\Sushant` is. A `git add` / `git commit` / `git push` run from inside
the project would reach up and sweep in your entire home folder: `.ssh\`,
browser profiles, saved credentials, everything. Do not push from here until
the project has a repository of its own.

Make one — `.gitignore` is already written and already excludes all three items
above:

```bat
cd C:\path\to\campus-service-hub
git init
git add .
git status
```

Read that `git status` before committing. It should list a few hundred project
files and **no** `myvenv`, `node_modules` or `.env`. Then:

```bat
git commit -m "Campus Service Hub"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/campus-service-hub.git
git push -u origin main
```

Your friend then runs `git clone <that url>`.

> Separately, and unrelated to this handover: a git repository sitting at
> `C:\Users\Sushant` is worth looking at. If you did not create it deliberately,
> `rmdir /s /q C:\Users\Sushant\.git` removes it — that deletes only the
> repository metadata, never your actual files.

---

## Part 2 — What your friend installs first

Three things, all free, roughly 20 minutes in total.

| Need | Where | Notes |
|---|---|---|
| **Python 3.11+** | <https://www.python.org/downloads/> | **Tick "Add Python to PATH"** on the first installer screen. Missing this is the most common failure. |
| **Node.js 20+** | <https://nodejs.org/> | Take the LTS build, default options. |
| **MySQL 8 or existing PostgreSQL** | MySQL Installer or their PostgreSQL deployment | Fresh setup uses MySQL. Existing PostgreSQL uses `DATABASE_URL` and `-ExistingDatabase`. |
| **Git** *(optional)* | <https://git-scm.com/downloads> | Only needed to use `./dev.sh` / `./start.sh` instead of `start.bat` — it ships Git Bash, the shell those scripts run in. Not required on plain Windows. |

> **For a fresh setup: MySQL, not SQL Server.** They are different products. If your friend opens
> SQL Server Management Studio and sees `.\SQLEXPRESS`, that is the wrong tool
> and the setup will fail with a syntax error. The two can be installed side by
> side without conflict — MySQL uses port 3306, SQL Server uses 1433. This
> The fresh setup uses MySQL (`mysql+pymysql://...`). An existing PostgreSQL
> deployment uses `DATABASE_URL` and does not require MySQL installation.

**No MySQL, and don't want to install it?** Skip to
[Docker](#if-they-would-rather-use-docker) — it brings its own.

To check everything landed, in a **new** terminal:

```bat
python --version
node --version
```

---

## Part 3 — Running it

Unzip the folder somewhere simple — `C:\Users\<name>\Desktop\campus-service-hub`
is fine. Avoid a path with `#` or `&` in it.

### 1. Create the config file

In the `backend` folder, copy `.env.example` to `.env`, then open `.env` in
Notepad and change **one** line — the MySQL root password chosen during the
MySQL install:

```ini
DB_PASSWORD=whatever_they_chose
```

```bat
copy backend\.env.example backend\.env
notepad backend\.env
```

Optionally also replace `SECRET_KEY` with a real value, which keeps logins
alive across restarts:

```bat
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

While `DEBUG=True` the placeholder works fine, so this is not required to get
going.

### 2. Double-click `start.bat` — or run `./dev.sh` in a bash shell

That is the whole thing. Either one checks the prerequisites, creates the
virtual environment, installs both sets of packages, creates the database,
applies every migration (every table and column — Alembic builds the schema
from scratch), loads the demo data, and starts both servers.

**On plain Windows (cmd / double-click):** use `start.bat`. It also opens the
browser for you.

**In a bash shell — Git Bash, WSL, macOS or Linux Terminal:** `./dev.sh` does
the same job, in one window, with both servers' output streamed into it
(prefixed `[api]` / `[web]`) instead of two separate console windows. The
first time it runs, it notices there is no virtual environment yet, no
`backend/.env`, and no database tables, and runs the full setup automatically
— **creating every row and column** (the schema, via Alembic, plus the demo
dataset) — before starting anything. Every run after that recognises setup is
already done and skips straight to launching, typically in a couple of
seconds. Git Bash ships with Git for Windows, so if `git` was used to receive
this project, `./dev.sh` already works without installing anything extra.

First run takes **5–10 minutes** either way, almost all of it `pip install`
and `npm install`. Later runs take seconds, because every step checks whether
it is already done.

The app opens at **<http://localhost:5173>**.

Sign in with any account the seeder prints at the end of its run. The password
for every demo account is **`Campus@123`**, and `admin@crimson.edu.np` is
always present.

| Command | Does |
|---|---|
| `start.bat` | Set up anything missing, then run (two console windows) |
| `start.bat --reset` | Reload the demo data |
| `start.bat --fresh` | Drop the database and rebuild it from scratch |
| `start.bat --test` | Run the test suite and exit |
| `stop.bat` | Stop both servers |
| `./dev.sh` | Set up anything missing, then run (one window, streamed output) |
| `./dev.sh --api` / `--web` | Run only the API, or only the web app |
| `./dev.sh --no-setup` | Skip the automatic first-run setup check |
| `./start.sh` | The bash equivalent of `start.bat`, same flags (`--reset`, `--fresh`, `--test`, `--docker`) |
| `./stop.sh` | Stop both servers (bash equivalent of `stop.bat`) |

### If they would rather use Docker

Needs only Docker Desktop — no Python, Node or MySQL:

```bat
copy .env.docker.example .env
```

Edit that `.env` to set `DB_PASSWORD`, `DB_ROOT_PASSWORD` and `SECRET_KEY`, then:

```bat
docker compose up -d --build
docker compose exec backend python scripts/seed_db.py --reset
```

Open <http://localhost>.

---

## Part 4 — The database

**Read this first: in most cases you do not need to send the database at all.**

The project builds its own. `start.bat` runs `scripts\seed_db.py`, which creates
all 254,616 rows — 2,476 students across eight Pokhara University programmes,
377 subjects, 190,908 attendance marks, 53,990 results — in about thirty
seconds, from the real syllabus data committed in `backend\scripts\seed_data\`.

So your friend gets a full, working, populated system with no file transfer.

Send the actual database only if you need it to be **identical** to yours —
because you have entered your own records, or because a demo or presentation
depends on specific names, emails or IDs. The seeder generates people from
Nepali name pools, so their generated students will have different names from
yours.

### Sending it: export, transfer, import

Two scripts are included for this.

**On your laptop** — export:

```bat
scripts\db_export.bat
```

It finds `mysqldump` for you, asks for your MySQL password, and writes
`campus_hub_db.sql` into the project folder. Expect roughly 30–60 MB.

**Zip it before sending** — the file is plain text and compresses to about a
tenth of its size:

```powershell
Compress-Archive campus_hub_db.sql campus_hub_db.zip
```

Send that (Drive, WeTransfer, USB — most email limits are 25 MB).

**On your friend's laptop** — unzip it, then, after MySQL is installed:

```bat
scripts\db_import.bat
```

Or pass the path if the file is elsewhere:

```bat
scripts\db_import.bat C:\Users\Them\Downloads\campus_hub_db.sql
```

It creates `campus_hub_db` if needed, asks before replacing anything, and loads
the file. It will ask for the MySQL password twice — that is two separate
client calls, not a mistake.

Then they set `DB_PASSWORD` in `backend\.env` to *their own* MySQL password and
run `start.bat` as usual. The launcher notices the database already has tables
and skips the seeding step.

> Your `.sql` export carries the password *hashes* for every demo account, so
> `Campus@123` keeps working on their machine. It does not carry your MySQL
> root password — that lives in `.env`, which you are not sending.

### Doing it by hand instead

If the scripts fail for some reason, they wrap exactly these two commands.
Export:

```bat
"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe" -u root -p --single-transaction --default-character-set=utf8mb4 campus_hub_db > campus_hub_db.sql
```

Import:

```bat
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS campus_hub_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
mysql -u root -p --default-character-set=utf8mb4 campus_hub_db < campus_hub_db.sql
```

`--default-character-set=utf8mb4` in both directions is what keeps the Nepali
names intact. Leave it out and they arrive as `???`.

---

## When something goes wrong

| Symptom | Cause and fix |
|---|---|
| `'python' is not recognized` | Python was installed without **Add to PATH**. Re-run the installer, choose *Modify*, and tick it. Then open a **new** terminal. |
| `Can't connect to MySQL server` | The MySQL service is not running. Press `Win+R`, type `services.msc`, find **MySQL80**, right-click → Start. |
| `Access denied for user 'root'@'localhost'` | `DB_PASSWORD` in `backend\.env` does not match the MySQL root password. |
| `Unknown database 'campus_hub_db'` | Run `start.bat --fresh`, which creates it. |
| Port 5173 or 8000 already in use | An old server is still running. Run `stop.bat` (or `./stop.sh`). |
| `./dev.sh` says "Automatic setup failed" | It ran `./start.sh --setup-only` for you and that step failed — scroll up in the same output for the actual reason (usually one of the rows in this table). Fix that, then run `./dev.sh` again; it re-checks rather than assuming the first attempt worked. |
| Browser shows the page but nothing loads | The API is not up. Look at the second console window, or open <http://localhost:8000/health> — it should return `{"status":"healthy"}`. |
| Nepali names show as `???` | The dump was taken or loaded without `--default-character-set=utf8mb4`. Redo the export. |

The interactive API docs at **<http://localhost:8000/docs>** list every endpoint
and let you call each one from the browser — the quickest way to tell whether a
problem is in the API or in the web app.
