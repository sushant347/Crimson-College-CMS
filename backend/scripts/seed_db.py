#!/usr/bin/env python3
"""
Campus Service Hub — demonstration seeder.

Builds a whole college: the eight bachelor programmes Crimson College of
Technology actually runs, every semester of each, the Pokhara University
courses that make them up, the staff who teach them and the students who sit
in them — then a term's worth of attendance, marks, complaints, events,
notices and audit history on top.

Usage
-----
    python scripts/seed_db.py                    # full college (default)
    python scripts/seed_db.py --reset            # drop every table first
    python scripts/seed_db.py --scale demo       # a tenth of the roll, fast
    python scripts/seed_db.py --url sqlite+aiosqlite:///demo.db

Requires an async driver: ``aiomysql`` for MySQL, ``aiosqlite`` for SQLite.

Scale
-----
``--scale`` changes how many students sit in each semester, and nothing else.
The catalogue — programmes, semesters, courses, codes — is identical at every
scale, because it is the real curriculum rather than something generated.

    full    every published seat filled          ~2,500 students, ~270k rows
    medium  half the seats                       ~1,250 students
    demo    a tenth, and a shorter register        ~250 students, seconds

Shape of the data
-----------------
Rows are inserted parents-first and every batch is flushed, so no foreign key
is ever written from a guessed id. The large tables — attendance, results —
go in through Core ``executemany`` rather than the ORM, which is the
difference between a seed that takes a minute and one that takes twenty.

The whole run is one transaction. If any statement fails, nothing is committed.

What the numbers mean
---------------------
Attendance is generated per student from a fixed personal propensity, so the
percentages spread either side of the 75% eligibility line instead of
clustering — which is what makes that threshold mean something on the
dashboard. Marks correlate with attendance, loosely, plus noise.

Results follow the two-person rule the application enforces: the previous
semester is published, the current semester's first internal is published, and
the second internal sits in draft waiting for a department head. That is what
the Faculty approval screen is for, so the seed leaves it something to do.
"""

from __future__ import annotations

import argparse
import asyncio
import random
import re
import sys
import time
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Final, List, Sequence, Tuple

# Make both `app` and `seed_data` importable however the script is invoked.
_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
sys.path.insert(0, str(_HERE))

from sqlalchemy import func, insert, select                     # noqa: E402
from sqlalchemy.ext.asyncio import (                            # noqa: E402
    AsyncSession, async_sessionmaker, create_async_engine,
)

from app.core.config import settings                            # noqa: E402
from app.core.security import hash_password                     # noqa: E402
from app.models import (                                        # noqa: E402
    Assignment, Attendance, AttendanceStatus, AuditLog, Base, ClassSchedule,
    Complaint, ComplaintCategory, ComplaintStatus, DayOfWeek, Event,
    EventRegistration, ExamType, ItemStatus, ItemType, LostFoundItem, Notice,
    Result, StudentProfile, Subject, User, UserRole,
)
from app.services.qr_service import generate_tracking_token     # noqa: E402
from seed_data import curriculum as CUR                         # noqa: E402
from seed_data import nepali as NP                              # noqa: E402

# ═════════════════════════════════════════════════════════════════════════════
#  CONFIGURATION
# ═════════════════════════════════════════════════════════════════════════════
DEMO_PASSWORD: Final[str] = "Campus@123"

# Reproducible: the same seed produces the same college every run, so a
# rehearsal and the defence itself show identical figures.
RANDOM_SEED: Final[int] = 20260802

SCALES: Final[Dict[str, Dict[str, float]]] = {
    "full":   {"intake": 1.00, "class_days": 18, "complaints": 260, "lost_found": 60},
    "medium": {"intake": 0.50, "class_days": 15, "complaints": 160, "lost_found": 45},
    "demo":   {"intake": 0.10, "class_days": 10, "complaints": 60,  "lost_found": 24},
}

# Weekly lecture slots per subject, and the days classes run. Saturday is the
# weekend in Nepal, so it is the one day off.
SESSIONS_PER_SUBJECT: Final[int] = 3
WEEKDAYS: Final[Sequence[DayOfWeek]] = (
    DayOfWeek.SUNDAY, DayOfWeek.MONDAY, DayOfWeek.TUESDAY,
    DayOfWeek.WEDNESDAY, DayOfWeek.THURSDAY, DayOfWeek.FRIDAY,
)

# Full marks by exam, as Pokhara University weights them.
FULL_MARKS: Final[Dict[ExamType, float]] = {
    ExamType.INTERNAL_1: 20.0,
    ExamType.INTERNAL_2: 20.0,
    ExamType.PRACTICAL: 25.0,
    ExamType.SEMESTER: 80.0,
}

# Nepali calendar offset. An August admission in 2026 AD is the 2083 BS intake.
BS_OFFSET: Final[int] = 57

INSERT_CHUNK: Final[int] = 1000


def log(message: str) -> None:
    print(f"  {message}", flush=True)


def step(message: str) -> None:
    print(f"\n{message}", flush=True)


# ═════════════════════════════════════════════════════════════════════════════
#  SMALL HELPERS
# ═════════════════════════════════════════════════════════════════════════════
def async_database_url(override: str | None) -> str:
    """
    Translate the app's synchronous URL into an async one.

    The application uses ``mysql+pymysql``; SQLAlchemy's async engine needs an
    async driver, so the dialect is swapped rather than asking the operator to
    maintain a second URL that could drift out of step with the first.
    """
    if override:
        return override
    url = settings.DATABASE_URL
    if url.startswith("mysql+pymysql://"):
        return url.replace("mysql+pymysql://", "mysql+aiomysql://", 1)
    if url.startswith("sqlite://") and "+aiosqlite" not in url:
        return url.replace("sqlite://", "sqlite+aiosqlite://", 1)
    return url


def slug(text: str) -> str:
    """`Rana Magar` -> `rana.magar`, safe for the local part of an address."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", ".", ascii_text.lower()).strip(".")


class EmailBook:
    """Hands out addresses, appending a number only when one is already taken."""

    def __init__(self, domain: str) -> None:
        self._domain = domain
        self._used: set[str] = set()

    def take(self, local: str) -> str:
        base = slug(local) or "user"
        candidate, n = base, 1
        while candidate in self._used:
            n += 1
            candidate = f"{base}{n}"
        self._used.add(candidate)
        return f"{candidate}@{self._domain}"

    def reserve(self, address: str) -> str:
        """Claim an exact address — for the accounts the documentation names."""
        self._used.add(address.split("@", 1)[0])
        return address


def person_name(rng: random.Random) -> Tuple[str, str]:
    """A Nepali full name and the gender it was drawn from."""
    if rng.random() < 0.52:
        first = rng.choice(NP.FEMALE_NAMES)
        middles, gender = NP.FEMALE_MIDDLE_NAMES, "F"
    else:
        first = rng.choice(NP.MALE_NAMES)
        middles, gender = NP.MALE_MIDDLE_NAMES, "M"
    last = rng.choice(NP.SURNAMES)
    # A middle name about a third of the time, as Nepali records carry one,
    # drawn from the list that matches the given name.
    if rng.random() < 0.30:
        return f"{first} {rng.choice(middles)} {last}", gender
    return f"{first} {last}", gender


def phone(rng: random.Random) -> str:
    return f"{rng.choice(NP.PHONE_PREFIXES)}{rng.randint(1000000, 9999999)}"


def working_days(count: int, ending: date) -> List[date]:
    """The last `count` teaching days up to `ending`, skipping Saturdays."""
    days: List[date] = []
    cursor = ending
    while len(days) < count:
        if cursor.weekday() != 5:          # 5 == Saturday, the Nepali weekend
            days.append(cursor)
        cursor -= timedelta(days=1)
    days.reverse()
    return days


async def bulk_insert(
    session: AsyncSession, model: Any, rows: List[dict], label: str
) -> int:
    """
    Insert through Core ``executemany``.

    The ORM would build an object per row and hold it in the identity map;
    for two hundred thousand attendance marks that is minutes of work and a
    great deal of memory for records nothing will read back. Every dict must
    carry the same keys — SQLAlchemy batches on that assumption.
    """
    if not rows:
        return 0
    total = len(rows)
    for start in range(0, total, INSERT_CHUNK):
        await session.execute(insert(model), rows[start:start + INSERT_CHUNK])
        done = min(start + INSERT_CHUNK, total)
        if total > 20_000 and done % 20_000 == 0:
            log(f"  {label}: {done:,} / {total:,}")
    return total


# ═════════════════════════════════════════════════════════════════════════════
#  1. PEOPLE
# ═════════════════════════════════════════════════════════════════════════════
async def create_staff(
    session: AsyncSession, rng: random.Random, book: EmailBook, pw_hash: str
) -> dict:
    """
    Administrators, one department head per programme, and the teaching staff.

    Every staff account carries a real name in ``users.full_name``, so a
    timetable, a subject list or a marks screen can print the lecturer rather
    than their email address.

    **One address per department is a role address, on purpose.** The head of
    department is published as ``hod.bca@``, and the first teacher of each
    department as ``teacher.bca@``, exactly as a college publishes its own
    contacts — and, more to the point, so that there is a teacher login anyone
    can find. The remaining staff get personal addresses drawn from their name.
    Both role addresses are derived from ``Programme.mail_slug``, so adding a
    programme adds its logins automatically; there is no list to keep in step.
    """
    def named(local: str, name: str, role: UserRole, dept: str | None) -> User:
        return User(email=book.reserve(f"{local}@{CUR.MAIL_DOMAIN}"),
                    password_hash=pw_hash, full_name=name, role=role,
                    department=dept, is_active=True)

    admins = [
        named("admin", person_name(rng)[0], UserRole.ADMIN, None),
        named("registrar", person_name(rng)[0], UserRole.ADMIN, None),
    ]

    heads: Dict[str, User] = {
        programme.code: named(f"hod.{programme.mail_slug}", person_name(rng)[0],
                              UserRole.FACULTY, programme.code)
        for programme in CUR.PROGRAMMES
    }

    # Enough teachers that nobody carries more than about four subjects.
    teachers: Dict[str, List[User]] = {}
    for programme in CUR.PROGRAMMES:
        taught = sum(len(programme.taught(s)) for s in range(1, programme.semesters + 1))
        headcount = max(4, round(taught / 3.5))
        pool: List[User] = []
        for index in range(headcount):
            name, _gender = person_name(rng)
            if index == 0:
                pool.append(named(f"teacher.{programme.mail_slug}", name,
                                  UserRole.TEACHER, programme.code))
            else:
                pool.append(User(email=book.take(name), password_hash=pw_hash,
                                 full_name=name, role=UserRole.TEACHER,
                                 department=programme.code, is_active=True))
        teachers[programme.code] = pool

    session.add_all([*admins, *heads.values(), *[t for p in teachers.values() for t in p]])
    await session.flush()

    total_teachers = sum(len(p) for p in teachers.values())
    log(f"staff: {len(admins)} admin, {len(heads)} department heads, "
        f"{total_teachers} teachers "
        f"({len(heads)} hod.* and {len(heads)} teacher.* role addresses)")
    return {"admins": admins, "heads": heads, "teachers": teachers}


async def create_students(
    session: AsyncSession, rng: random.Random, book: EmailBook,
    pw_hash: str, intake: float,
) -> Tuple[List[StudentProfile], Dict[int, float]]:
    """
    One account and one academic profile per student, in every running semester
    of every programme.

    Roll numbers
    ------------
    ``BCA-2083F-001`` — programme, intake batch, serial. **The serial restarts
    at 001 for every batch**, because that is what a roll number is: a
    student's position in the group they were admitted with. It is issued once,
    on admission, and follows them to graduation.

    The batch is an intake, not a year, and the college takes two a year —
    Baishakh (``S``) and Shrawan (``F``). That is not decoration: eight
    semesters can only be running at the same time if there were eight separate
    intakes behind them, and the season is what tells the first-semester batch
    apart from the second-semester one when both were admitted inside the same
    Bikram Sambat year. Six months per semester, so a student in semester *n*
    was admitted *n-1* intakes ago.

    Email addresses are derived from the roll number — ``bca2083f001@`` — the
    convention most colleges here use. Any student's login can be worked out
    from their roll number and nothing else, which is the whole point: an
    address invented from a name is one nobody can guess.

    Each student also gets a fixed attendance propensity, returned alongside,
    so their register and their marks agree with each other later on.
    """
    today = date.today()
    users: List[User] = []
    pending: List[dict] = []          # profile fields, waiting on a user_id

    for programme in CUR.PROGRAMMES:
        per_semester = max(4, round(programme.seats * intake))
        for semester in range(1, programme.semesters + 1):
            intakes_ago = semester - 1
            years_ago = intakes_ago // 2
            ad_batch = today.year - years_ago
            bs_batch = ad_batch + BS_OFFSET
            # Odd semesters sit in the Shrawan intake, even ones in Baishakh.
            season = "F" if semester % 2 else "S"
            batch = f"{bs_batch}{season}"

            for serial in range(1, per_semester + 1):
                roll_no = f"{programme.roll_code}-{batch}-{serial:03d}"
                full_name, _gender = person_name(rng)
                # Reserved, not taken: the address is a function of the roll
                # number, so it is already unique and must not be renumbered.
                email = book.reserve(
                    f"{roll_no.replace('-', '').lower()}@{CUR.MAIL_DOMAIN}"
                )
                # A couple of accounts per programme are deactivated, so the
                # admin panel has real cases to show rather than a clean sweep.
                active = rng.random() > 0.012
                users.append(User(email=email, password_hash=pw_hash,
                                  full_name=full_name, role=UserRole.STUDENT,
                                  department=None, is_active=active))
                pending.append({
                    "roll_no": roll_no,
                    "full_name": full_name,
                    "semester": semester,
                    "department": programme.code,
                    "phone": phone(rng),
                    "batch_year": ad_batch,
                })

    session.add_all(users)
    await session.flush()             # ids assigned before profiles reference them

    profiles = [
        StudentProfile(user_id=user.user_id, **fields)
        for user, fields in zip(users, pending)
    ]
    session.add_all(profiles)
    await session.flush()

    # Attendance propensity: most students attend most classes, a tail does
    # not. The spread is what puts students either side of the 75% line.
    propensity = {
        p.student_id: min(max(rng.gauss(0.855, 0.105), 0.42), 0.995)
        for p in profiles
    }

    inactive = sum(1 for u in users if not u.is_active)
    log(f"students: {len(profiles):,} across {len(CUR.PROGRAMMES)} programmes "
        f"({inactive} inactive accounts)")
    return profiles, propensity


# ═════════════════════════════════════════════════════════════════════════════
#  2. SUBJECTS AND TIMETABLE
# ═════════════════════════════════════════════════════════════════════════════
async def create_subjects(
    session: AsyncSession, rng: random.Random, teachers: Dict[str, List[User]]
) -> Dict[Tuple[str, int], List[Tuple[Subject, CUR.Course]]]:
    """
    Every course of every semester of every programme, as its own row.

    Returned grouped by cohort — (department, semester) — because that is the
    unit everything downstream works in: a timetable belongs to a cohort, an
    attendance register is taken for a cohort, marks are entered per cohort.
    """
    by_cohort: Dict[Tuple[str, int], List[Tuple[Subject, CUR.Course]]] = {}
    rows: List[Subject] = []

    for programme in CUR.PROGRAMMES:
        pool = teachers[programme.code]
        # Spread the load: walk the pool rather than picking at random, so no
        # teacher ends up with nine subjects and another with one.
        index = 0
        for semester in range(1, programme.semesters + 1):
            cohort: List[Tuple[Subject, CUR.Course]] = []
            for course in programme.courses.get(semester, ()):
                teacher = pool[index % len(pool)]
                index += 1
                subject = Subject(
                    name=course.name,
                    code=CUR.subject_code(programme, course),
                    semester=semester,
                    department=programme.code,
                    credit_hours=course.credits,
                    teacher_id=teacher.user_id,
                )
                rows.append(subject)
                cohort.append((subject, course))
            by_cohort[(programme.code, semester)] = cohort

    session.add_all(rows)
    await session.flush()

    taught = sum(1 for c in by_cohort.values() for _s, course in c if course.is_taught)
    log(f"subjects: {len(rows)} ({taught} lecture courses, "
        f"{len(rows) - taught} labs, projects, seminars and internships)")
    return by_cohort


async def create_timetable(
    session: AsyncSession, rng: random.Random,
    by_cohort: Dict[Tuple[str, int], List[Tuple[Subject, CUR.Course]]],
) -> int:
    """
    Three weekly slots for every lecture course, allocated against three real
    constraints at once: a cohort cannot be in two places, a teacher cannot
    teach two classes at the same hour, and a room holds one class at a time.

    The API enforces the same rules when a timetable is edited by hand, so a
    seeded timetable that broke them would be one the application itself would
    reject.
    """
    cohort_busy: Dict[Tuple[str, int], set] = {}
    teacher_busy: Dict[int, set] = {}
    room_busy: Dict[Tuple[str, str], set] = {}
    schedules: List[dict] = []
    skipped = 0

    all_slots = [(day, slot) for day in WEEKDAYS for slot in NP.TIME_SLOTS]

    for cohort_key, entries in sorted(by_cohort.items()):
        taken = cohort_busy.setdefault(cohort_key, set())
        for subject, course in entries:
            if not course.is_taught:
                continue
            rooms = list(NP.LECTURE_ROOMS)
            rng.shuffle(rooms)
            candidates = all_slots[:]
            rng.shuffle(candidates)

            placed = 0
            for day, slot in candidates:
                if placed == SESSIONS_PER_SUBJECT:
                    break
                key = (day.value, slot)
                if key in taken:
                    continue
                if key in teacher_busy.setdefault(subject.teacher_id, set()):
                    continue
                occupied = room_busy.setdefault(key, set())
                free_room = next((r for r in rooms if r not in occupied), None)
                if free_room is None:
                    continue

                taken.add(key)
                teacher_busy[subject.teacher_id].add(key)
                occupied.add(free_room)
                schedules.append({
                    "subject_id": subject.subject_id,
                    "day_of_week": day,
                    "time_slot": slot,
                    "room": free_room,
                })
                placed += 1
            skipped += SESSIONS_PER_SUBJECT - placed

    await bulk_insert(session, ClassSchedule, schedules, "schedules")
    note = f", {skipped} sessions could not be placed" if skipped else ", no clashes"
    log(f"class schedules: {len(schedules):,}{note}")
    return len(schedules)


# ═════════════════════════════════════════════════════════════════════════════
#  3. ATTENDANCE
# ═════════════════════════════════════════════════════════════════════════════
async def create_attendance(
    session: AsyncSession,
    rng: random.Random,
    profiles: List[StudentProfile],
    propensity: Dict[int, float],
    by_cohort: Dict[Tuple[str, int], List[Tuple[Subject, CUR.Course]]],
    class_days: int,
) -> int:
    """
    A register for every student, in every lecture course of the semester they
    are currently sitting, over the last `class_days` teaching days.

    Labs and internships are left out on purpose: they are assessed by
    practical marks, not by a daily roll call, which is also how the college
    runs them.
    """
    days = working_days(class_days, date.today() - timedelta(days=1))
    rows: List[dict] = []
    now = datetime.now()

    for profile in profiles:
        rate = propensity[profile.student_id]
        subjects = [
            s for s, course in by_cohort.get((profile.department, profile.semester), ())
            if course.is_taught
        ]
        for subject in subjects:
            for day in days:
                present = rng.random() < rate
                rows.append({
                    "student_id": profile.student_id,
                    "subject_id": subject.subject_id,
                    "date": day,
                    "status": AttendanceStatus.PRESENT if present else AttendanceStatus.ABSENT,
                    "marked_by": subject.teacher_id,
                    "created_at": now,
                })

    await bulk_insert(session, Attendance, rows, "attendance")
    log(f"attendance marks: {len(rows):,} "
        f"({len(profiles):,} students over {len(days)} teaching days)")
    return len(rows)


# ═════════════════════════════════════════════════════════════════════════════
#  4. RESULTS
# ═════════════════════════════════════════════════════════════════════════════
async def create_results(
    session: AsyncSession,
    rng: random.Random,
    profiles: List[StudentProfile],
    propensity: Dict[int, float],
    by_cohort: Dict[Tuple[str, int], List[Tuple[Subject, CUR.Course]]],
    heads: Dict[str, User],
) -> Tuple[int, int]:
    """
    Marks for the semester each student is sitting, and for the one behind it.

    The publication state is the point. A finished semester is published in
    full. The running semester has its first internal published and its second
    still in draft, because a Teacher can enter marks but only a department
    head can release them — the two-person rule the application enforces, left
    mid-workflow so the approval screen has something to approve.
    """
    now = datetime.now()
    rows: List[dict] = []

    for profile in profiles:
        ability = propensity[profile.student_id]
        head = heads.get(profile.department)
        publisher = head.user_id if head else None

        # ── The semester behind them: finished, published, on the record ────
        if profile.semester > 1:
            previous = by_cohort.get((profile.department, profile.semester - 1), ())
            for subject, course in previous:
                if course.is_taught:
                    exams = (ExamType.INTERNAL_1, ExamType.INTERNAL_2, ExamType.SEMESTER)
                elif course.has_practical:
                    exams = (ExamType.PRACTICAL,)
                else:
                    continue
                for exam in exams:
                    maximum = FULL_MARKS[exam]
                    fraction = min(max(rng.gauss(ability, 0.085), 0.34), 0.99)
                    rows.append({
                        "student_id": profile.student_id,
                        "subject_id": subject.subject_id,
                        "exam_type": exam,
                        "marks": round(maximum * fraction, 1),
                        "max_marks": maximum,
                        "is_published": True,
                        "published_at": now - timedelta(days=rng.randint(40, 110)),
                        "published_by": publisher,
                        "created_at": now - timedelta(days=rng.randint(115, 150)),
                    })

        # ── The semester they are in: internal 1 out, internal 2 in draft ───
        current = by_cohort.get((profile.department, profile.semester), ())
        for subject, course in current:
            if not course.is_taught:
                continue
            for exam, published in (
                (ExamType.INTERNAL_1, True),
                (ExamType.INTERNAL_2, False),
            ):
                maximum = FULL_MARKS[exam]
                fraction = min(max(rng.gauss(ability, 0.085), 0.34), 0.99)
                rows.append({
                    "student_id": profile.student_id,
                    "subject_id": subject.subject_id,
                    "exam_type": exam,
                    "marks": round(maximum * fraction, 1),
                    "max_marks": maximum,
                    "is_published": published,
                    "published_at": now - timedelta(days=rng.randint(5, 20)) if published else None,
                    "published_by": publisher if published else None,
                    "created_at": now - timedelta(days=rng.randint(21, 40)),
                })

    await bulk_insert(session, Result, rows, "results")
    published = sum(1 for r in rows if r["is_published"])
    log(f"result entries: {len(rows):,} - {published:,} published, "
        f"{len(rows) - published:,} awaiting a department head")
    return len(rows), len(rows) - published


# ═════════════════════════════════════════════════════════════════════════════
#  5. EVERYTHING ELSE
# ═════════════════════════════════════════════════════════════════════════════
async def create_assignments(
    session: AsyncSession, rng: random.Random,
    by_cohort: Dict[Tuple[str, int], List[Tuple[Subject, CUR.Course]]],
) -> int:
    """Two pieces of work per lecture course, straddling today's date."""
    today = date.today()
    now = datetime.now()
    rows: List[dict] = []

    for entries in by_cohort.values():
        for subject, course in entries:
            if not course.is_taught:
                continue
            for unit in (1, 2):
                template = rng.choice(NP.ASSIGNMENT_TITLES)
                rows.append({
                    "subject_id": subject.subject_id,
                    "title": f"{template.format(unit=unit)} — {course.code}",
                    "description": NP.ASSIGNMENT_BRIEF,
                    "due_date": today + timedelta(days=rng.randint(-21, 28)),
                    "file_url": None,
                    "created_at": now - timedelta(days=rng.randint(3, 45)),
                })

    await bulk_insert(session, Assignment, rows, "assignments")
    log(f"assignments: {len(rows):,}")
    return len(rows)


async def create_complaints(
    session: AsyncSession, rng: random.Random,
    profiles: List[StudentProfile], heads: Dict[str, User], count: int,
) -> int:
    """
    Complaints spread across every category and every stage of the workflow,
    filed over the last three months so the trend chart has a shape.
    """
    now = datetime.now()
    rows: List[dict] = []
    authors = rng.sample(profiles, k=min(count, len(profiles)))

    for index, profile in enumerate(authors):
        category, title, description = NP.COMPLAINTS[index % len(NP.COMPLAINTS)]
        # Weighted towards resolved: most complaints do get dealt with.
        state = rng.choices(
            [ComplaintStatus.PENDING, ComplaintStatus.IN_PROGRESS, ComplaintStatus.RESOLVED],
            weights=[26, 22, 52],
        )[0]
        filed = now - timedelta(days=rng.randint(1, 92), hours=rng.randint(0, 23))
        resolved = state == ComplaintStatus.RESOLVED
        head = heads.get(profile.department)

        rows.append({
            "student_id": profile.student_id,
            "assigned_to": head.user_id if (head and state != ComplaintStatus.PENDING) else None,
            "category": ComplaintCategory(category),
            "title": title,
            "description": description,
            "status": state,
            "qr_token": generate_tracking_token("CMP"),
            "resolution_note": rng.choice(NP.RESOLUTION_NOTES) if resolved else None,
            "created_at": filed,
            "updated_at": filed + timedelta(days=rng.randint(0, 5)),
            "resolved_at": filed + timedelta(days=rng.randint(1, 9)) if resolved else None,
        })

    await bulk_insert(session, Complaint, rows, "complaints")
    by_state = {s.value: sum(1 for r in rows if r["status"] == s) for s in ComplaintStatus}
    log(f"complaints: {len(rows)} - " + ", ".join(f"{v} {k.lower()}" for k, v in by_state.items()))
    return len(rows)


async def create_events(
    session: AsyncSession, rng: random.Random,
    profiles: List[StudentProfile], organisers: List[User],
) -> Tuple[int, int]:
    """
    The college calendar, with registrations and door check-ins.

    Seat numbers are allocated explicitly rather than counted, because that is
    what the unique constraint on (event_id, seat_no) is for — it makes the
    database, not the application, the authority on capacity.
    """
    now = datetime.now()
    registrations: List[dict] = []
    events: List[Event] = []

    for title, venue, capacity, in_days, description in NP.EVENTS:
        events.append(Event(
            title=title, description=description,
            event_date=now + timedelta(days=in_days, hours=rng.randint(-3, 5)),
            venue=venue, capacity=capacity, is_open=in_days > 0,
            created_by=rng.choice(organisers).user_id,
            created_at=now - timedelta(days=abs(in_days) + rng.randint(7, 30)),
        ))
    session.add_all(events)
    await session.flush()

    for event, (_t, _v, capacity, in_days, _d) in zip(events, NP.EVENTS):
        # A popular event fills; a workshop does not. Never oversell.
        wanted = int(capacity * rng.uniform(0.35, 0.92))
        attendees = rng.sample(profiles, k=min(wanted, len(profiles), capacity))
        for seat, profile in enumerate(attendees, start=1):
            # Past events were attended; upcoming ones cannot have been.
            checked = in_days < 0 and rng.random() < 0.78
            registrations.append({
                "event_id": event.event_id,
                "student_id": profile.student_id,
                "seat_no": seat,
                "qr_token": generate_tracking_token("EVT"),
                "checked_in": checked,
                "checked_in_at": event.event_date + timedelta(minutes=rng.randint(-25, 40))
                if checked else None,
                "registered_at": event.created_at + timedelta(days=rng.randint(1, 6)),
            })

    await bulk_insert(session, EventRegistration, registrations, "registrations")
    attended = sum(1 for r in registrations if r["checked_in"])
    log(f"events: {len(events)} with {len(registrations):,} registrations "
        f"({attended:,} checked in at the door)")
    return len(events), len(registrations)


async def create_lost_found(
    session: AsyncSession, rng: random.Random,
    profiles: List[StudentProfile], count: int,
) -> int:
    today = date.today()
    now = datetime.now()
    rows: List[dict] = []

    for index in range(count):
        kind, title, category, description, location = NP.LOST_FOUND[index % len(NP.LOST_FOUND)]
        profile = rng.choice(profiles)
        days_ago = rng.randint(1, 60)
        # Most reports stay open; older ones have usually been settled.
        state = rng.choices(
            [ItemStatus.OPEN, ItemStatus.CLAIMED, ItemStatus.RETURNED, ItemStatus.CLOSED],
            weights=[58, 14, 20, 8],
        )[0] if days_ago > 7 else ItemStatus.OPEN
        rows.append({
            "reported_by": profile.user_id,
            "type": ItemType(kind),
            "title": title,
            "category": category,
            "description": description,
            "location": location,
            "image_url": None,
            "status": state,
            "reported_date": today - timedelta(days=days_ago),
            "created_at": now - timedelta(days=days_ago),
        })

    await bulk_insert(session, LostFoundItem, rows, "lost & found")
    log(f"lost & found: {len(rows)} reports")
    return len(rows)


async def create_notices(
    session: AsyncSession, rng: random.Random,
    admin: User, heads: Dict[str, User],
) -> int:
    """College-wide notices, plus a departmental set for every programme."""
    now = datetime.now()
    rows: List[dict] = []

    for index, (title, body, role, dept, pinned) in enumerate(NP.GENERAL_NOTICES):
        rows.append({
            "posted_by": admin.user_id,
            "title": title, "body": body,
            "target_role": UserRole(role) if role else None,
            "target_dept": dept, "is_pinned": pinned,
            "created_at": now - timedelta(days=index * 3 + rng.randint(0, 2)),
        })

    for programme in CUR.PROGRAMMES:
        head = heads[programme.code]
        for offset, (title, body, dept) in enumerate(NP.DEPARTMENT_NOTICES):
            rows.append({
                "posted_by": head.user_id,
                "title": title.format(dept=programme.code),
                "body": body.format(dept=programme.code),
                "target_role": None,
                "target_dept": dept.format(dept=programme.code),
                "is_pinned": False,
                "created_at": now - timedelta(days=rng.randint(1, 40), hours=offset),
            })

    await bulk_insert(session, Notice, rows, "notices")
    log(f"notices: {len(rows)} ({len(NP.GENERAL_NOTICES)} college-wide, "
        f"{len(rows) - len(NP.GENERAL_NOTICES)} departmental)")
    return len(rows)


async def create_audit_trail(
    session: AsyncSession, rng: random.Random, staff: dict, count: int = 420,
) -> int:
    """
    Backdated audit history.

    The application writes this table itself on every privileged request, so a
    fresh database has an empty trail until somebody clicks around. Seeding it
    means the admin's audit screen — including its "rejected actions only"
    filter — has something to show on the first visit. A share of the entries
    are 403s, because a trail that records only successes cannot answer the
    question an audit is asked.
    """
    now = datetime.now()
    actors = [*staff["admins"], *staff["heads"].values(),
              *[t for pool in staff["teachers"].values() for t in pool]]

    # (action, entity, method, path, allowed status codes)
    catalogue: Sequence[tuple] = (
        ("LOGIN", "User", "POST", "/api/auth/login", (200, 200, 200, 401)),
        ("MARK_ATTENDANCE", "Attendance", "POST", "/api/academics/attendance", (201, 201, 403)),
        ("ENTER_MARKS", "Result", "POST", "/api/academics/results", (201, 201, 403)),
        ("PUBLISH_RESULTS", "Result", "PATCH", "/api/academics/results/publish", (200, 403)),
        ("UPDATE_COMPLAINT", "Complaint", "PATCH", "/api/complaints", (200, 200, 403)),
        ("CREATE_NOTICE", "Notice", "POST", "/api/notices", (201, 403)),
        ("CREATE_EVENT", "Event", "POST", "/api/events", (201, 403)),
        ("SCAN_TICKET", "EventRegistration", "POST", "/api/events/checkin", (200, 200, 409)),
        ("CREATE_SUBJECT", "Subject", "POST", "/api/subjects", (201, 403)),
        ("UPDATE_USER", "User", "PATCH", "/api/users", (200, 403)),
        ("DELETE_USER", "User", "DELETE", "/api/users", (204, 403, 403)),
        ("EXPORT_REPORT", "Report", "GET", "/api/reports/system", (200, 403)),
    )
    agents = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Safari/605.1.15",
        "Mozilla/5.0 (Linux; Android 13) Chrome/125.0 Mobile Safari/537.36",
    )

    rows: List[dict] = []
    for _ in range(count):
        action, entity, method, path, codes = rng.choice(catalogue)
        actor = rng.choice(actors)
        status = rng.choice(codes)
        entity_id = rng.randint(1, 400)
        rows.append({
            "user_id": actor.user_id,
            "action": action,
            "entity": entity,
            "entity_id": entity_id,
            "detail": f"{action.replace('_', ' ').title()} on {entity} #{entity_id}"
                      + ("" if status < 400 else " — refused by the permission check"),
            "ip_address": f"10.10.{rng.randint(1, 12)}.{rng.randint(2, 250)}",
            "method": method,
            "path": f"{path}/{entity_id}" if method in ("PATCH", "DELETE") else path,
            "status_code": status,
            "user_agent": rng.choice(agents),
            "timestamp": now - timedelta(days=rng.randint(0, 45),
                                         hours=rng.randint(0, 23),
                                         minutes=rng.randint(0, 59)),
        })

    await bulk_insert(session, AuditLog, rows, "audit")
    refused = sum(1 for r in rows if r["status_code"] >= 400)
    log(f"audit trail: {len(rows)} entries ({refused} refused actions)")
    return len(rows)


# ═════════════════════════════════════════════════════════════════════════════
#  ORCHESTRATION
# ═════════════════════════════════════════════════════════════════════════════
async def seed(url: str, reset: bool, scale: str) -> None:
    settings_for_scale = SCALES[scale]
    rng = random.Random(RANDOM_SEED)
    started = time.perf_counter()

    engine = create_async_engine(url, echo=False, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    try:
        if reset:
            print("Dropping all tables ...")
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.drop_all)

        print("Ensuring schema ...")
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        # The guard runs on its own session. Querying on the seeding session
        # would implicitly open a transaction, and `session.begin()` below
        # would then fail with "a transaction is already begun".
        async with session_factory() as guard:
            existing = await guard.execute(select(func.count(User.user_id)))
            if int(existing.scalar_one() or 0) > 0:
                print("\nThe database already contains users - nothing was inserted.")
                print("Re-run with --reset to rebuild the dataset.")
                return

        async with session_factory() as session:
            # One transaction for the whole run: a failure anywhere leaves the
            # database untouched rather than half-populated.
            async with session.begin():
                # bcrypt is deliberately slow, and every demonstration account
                # shares one password, so it is hashed exactly once.
                step("Hashing the shared demonstration password ...")
                pw_hash = hash_password(DEMO_PASSWORD)
                book = EmailBook(CUR.MAIL_DOMAIN)

                step("People")
                staff = await create_staff(session, rng, book, pw_hash)
                profiles, propensity = await create_students(
                    session, rng, book, pw_hash, settings_for_scale["intake"]
                )

                step("Academic structure")
                by_cohort = await create_subjects(session, rng, staff["teachers"])
                await create_timetable(session, rng, by_cohort)

                step("The running term")
                await create_attendance(
                    session, rng, profiles, propensity, by_cohort,
                    int(settings_for_scale["class_days"]),
                )
                await create_results(
                    session, rng, profiles, propensity, by_cohort, staff["heads"]
                )
                await create_assignments(session, rng, by_cohort)

                step("Campus life")
                await create_complaints(
                    session, rng, profiles, staff["heads"],
                    int(settings_for_scale["complaints"]),
                )
                await create_events(
                    session, rng, profiles,
                    [*staff["heads"].values(), *staff["admins"]],
                )
                await create_lost_found(
                    session, rng, profiles, int(settings_for_scale["lost_found"])
                )
                await create_notices(session, rng, staff["admins"][0], staff["heads"])
                await create_audit_trail(session, rng, staff)

        # ── Verify against the database, not against our own counters ────────
        step("Verifying what was persisted")
        async with session_factory() as check:
            counts: Dict[str, int] = {}
            for label, column in (
                ("users", User.user_id),
                ("student profiles", StudentProfile.student_id),
                ("subjects", Subject.subject_id),
                ("class schedules", ClassSchedule.schedule_id),
                ("attendance marks", Attendance.attendance_id),
                ("result entries", Result.result_id),
                ("assignments", Assignment.assignment_id),
                ("complaints", Complaint.complaint_id),
                ("events", Event.event_id),
                ("event registrations", EventRegistration.reg_id),
                ("lost & found items", LostFoundItem.item_id),
                ("notices", Notice.notice_id),
                ("audit entries", AuditLog.log_id),
            ):
                counts[label] = int(
                    (await check.execute(select(func.count(column)))).scalar_one() or 0
                )

            # Per-programme breakdown, straight from the database.
            per_dept = (await check.execute(
                select(StudentProfile.department, func.count(StudentProfile.student_id))
                .group_by(StudentProfile.department)
            )).all()

            # A student to point the demonstration at: one mid-programme, so
            # they have a published semester behind them and a live one now.
            # Read back rather than constructed, so the address printed here is
            # provably one that exists and is active.
            demo_student = (await check.execute(
                select(StudentProfile)
                .where(StudentProfile.department == "BCSIT", StudentProfile.semester == 5)
                .order_by(StudentProfile.student_id).limit(1)
            )).scalar_one_or_none()
            demo_student_email = None
            if demo_student is not None:
                demo_student_email = (await check.execute(
                    select(User.email).where(
                        User.user_id == demo_student.user_id,
                        User.is_active.is_(True),
                    )
                )).scalar_one_or_none()

            # Every published role address, confirmed present and active. If a
            # programme were somehow missing one, it would be absent here
            # rather than printed as an instruction that does not work.
            role_logins = {
                row[0]: row[1] for row in (await check.execute(
                    select(User.email, User.full_name).where(
                        User.is_active.is_(True),
                        User.email.like("hod.%") | User.email.like("teacher.%"),
                    ).order_by(User.email)
                )).all()
            }

        total = sum(counts.values())
        width = max(len(k) for k in counts)
        for label, value in counts.items():
            print(f"  {label:<{width}}  {value:>9,}")
        print(f"  {'':<{width}}  {'':>9}")
        print(f"  {'total rows':<{width}}  {total:>9,}")

        if any(v == 0 for v in counts.values()):
            raise SystemExit("Some tables were left empty - the seed is incomplete.")

        # ── The summary somebody actually reads ─────────────────────────────
        elapsed = time.perf_counter() - started
        print(f"\nSeed complete in {elapsed:.1f}s  (scale: {scale})\n")

        print(f"  {CUR.COLLEGE_NAME} - {CUR.UNIVERSITY}")
        print(f"  {NP.COLLEGE_ADDRESS}")
        print("  " + "-" * 68)
        for faculty in sorted({p.faculty for p in CUR.PROGRAMMES}):
            print(f"  {faculty}")
            for programme in CUR.PROGRAMMES:
                if programme.faculty != faculty:
                    continue
                number = dict(per_dept).get(programme.code, 0)
                print(f"    {programme.code:<13} {number:>5} students   "
                      f"{programme.semesters} sem   {programme.name}")

        print(f"\n  Sign in with any account below - password: {DEMO_PASSWORD}")
        print("  " + "-" * 68)
        print(f"  Admin       admin@{CUR.MAIL_DOMAIN}")
        print(f"              registrar@{CUR.MAIL_DOMAIN}")
        print()
        print("  Every department has a head (Faculty) and a teacher, at a fixed")
        print("  address. Both are real staff members with real timetables.")
        width = max(len(p.code) for p in CUR.PROGRAMMES) + 2
        print(f"  {'':<{width}}{'Faculty - head of dept':<32}Teacher")
        for programme in CUR.PROGRAMMES:
            head = f"hod.{programme.mail_slug}@{CUR.MAIL_DOMAIN}"
            teacher = f"teacher.{programme.mail_slug}@{CUR.MAIL_DOMAIN}"
            if head not in role_logins or teacher not in role_logins:
                continue
            print(f"  {programme.code:<{width}}{head:<32}{teacher}")

        if demo_student_email and demo_student:
            print(f"\n  Student     {demo_student_email}")
            print(f"              {demo_student.full_name} | {demo_student.roll_no} | "
                  f"BCSIT semester {demo_student.semester}")
            print("\n  Any student's address is their roll number, without the")
            print("  dashes, in lower case:")
            print(f"      {demo_student.roll_no}  ->  {demo_student_email}")
        print()

    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed campus_hub_db with the Crimson College of Technology dataset.",
    )
    parser.add_argument("--reset", action="store_true",
                        help="drop every table before seeding")
    parser.add_argument("--scale", choices=sorted(SCALES), default="full",
                        help="how many students sit in each semester (default: full)")
    parser.add_argument("--url", default=None,
                        help="override the async database URL")
    args = parser.parse_args()

    url = async_database_url(args.url)

    # Before touching the database: a duplicated course code or a department
    # with no head would otherwise surface as an IntegrityError thousands of
    # rows in, naming a constraint rather than the mistake.
    try:
        CUR.validate_catalogue()
    except ValueError as exc:
        print(f"\n{exc}", file=sys.stderr)
        sys.exit(1)

    print(f"Target: {url.split('@')[-1] if '@' in url else url}")
    print(f"Catalogue: {len(CUR.PROGRAMMES)} programmes, "
          f"{CUR.total_courses()} courses, {CUR.total_seats():,} seats")

    try:
        asyncio.run(seed(url, args.reset, args.scale))
    except SystemExit:
        raise
    except Exception as exc:
        print(f"\nSeeding failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        print("Check that the database is running and the async driver is "
              "installed (aiomysql for MySQL, aiosqlite for SQLite).",
              file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
