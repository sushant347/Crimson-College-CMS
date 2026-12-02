"""
Normalize class schedule rooms to enforce one canonical room per
(department, semester) pair.

Usage:
    python normalize_rooms.py --dry-run    # report changes, do not commit
    python normalize_rooms.py --apply      # apply changes to the DB

The script:
 - For each (department, semester) pair with ClassSchedule rows, chooses a
   canonical room (most frequent, fallback to deterministic token).
 - For pairs with no existing room, allocates a deterministic room token
   like 'BCA-3' (and appends -2, -3 if collisions exist).
 - Updates `class_schedules.room` to the canonical room for all rows in the
   pair.

This script is intended for local/dev databases. Review the dry-run output
before using --apply on a production dataset.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from typing import Optional, Tuple

import os
import sys

# When invoked as a script the working directory may be the scripts folder,
# which prevents Python from finding the `app` package sibling. Add the
# repository `backend` directory to `sys.path` so `import app` works.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.database import SessionLocal
from app.models import ClassSchedule, Subject
from sqlalchemy import select, func


def canonical_token(department: Optional[str], semester: int) -> str:
    return f"{(department or 'GEN').upper()}-{semester}"


def gather_pairs(session):
    # Return all (semester, department) pairs that have subject/schedule rows
    stmt = (
        select(Subject.semester, Subject.department)
        .join(ClassSchedule, ClassSchedule.subject_id == Subject.subject_id)
        .distinct()
    )
    return session.execute(stmt).all()


def most_common_room_for_pair(session, semester, department) -> Optional[str]:
    stmt = (
        select(ClassSchedule.room)
        .join(Subject, Subject.subject_id == ClassSchedule.subject_id)
        .where(Subject.semester == semester, Subject.department == department)
    )
    rows = [r[0] for r in session.execute(stmt).all() if r[0]]
    if not rows:
        return None
    cnt = Counter([r.strip() for r in rows])
    most, _ = cnt.most_common(1)[0]
    return most


def room_claimed_by_other(session, room: str) -> Optional[Tuple[int, Optional[str]]]:
    stmt = (
        select(Subject.semester, Subject.department)
        .select_from(ClassSchedule)
        .join(Subject, Subject.subject_id == ClassSchedule.subject_id)
        .where(func.lower(ClassSchedule.room) == room.strip().lower())
        .limit(1)
    )
    row = session.execute(stmt).one_or_none()
    if row is None:
        return None
    return row[0], row[1]


def update_pair(session, semester, department, assigned_room, dry_run=True):
    # Update every schedule row for subjects matching this pair
    stmt = (
        select(ClassSchedule)
        .join(Subject, Subject.subject_id == ClassSchedule.subject_id)
        .where(Subject.semester == semester, Subject.department == department)
    )
    rows = session.execute(stmt).scalars().all()
    changed = []
    for r in rows:
        current = (r.room or '').strip()
        if current.lower() != assigned_room.strip().lower():
            changed.append((r.schedule_id, current, assigned_room))
            if not dry_run:
                r.room = assigned_room
    return changed


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Show changes only")
    parser.add_argument("--apply", action="store_true", help="Apply changes")
    args = parser.parse_args(argv)

    if not args.dry_run and not args.apply:
        print("Specify --dry-run or --apply")
        return

    session = SessionLocal()
    try:
        pairs = gather_pairs(session)
        if not pairs:
            print("No schedule rows found — nothing to do.")
            return

        plan = []
        # map of room->(semester, department) that claims it
        claimed = {}

        for semester, department in pairs:
            dept_key = department  # may be None
            # find most common room used by this pair
            room = most_common_room_for_pair(session, semester, department)
            if room:
                # adopt existing most-common room
                assigned = room.strip()
            else:
                # generate a deterministic token, ensure uniqueness
                base = canonical_token(department, semester)
                candidate = base
                suffix = 1
                while True:
                    claim = room_claimed_by_other(session, candidate)
                    if claim is None:
                        assigned = candidate
                        break
                    existing_sem, existing_dept = claim
                    if existing_sem == semester and (existing_dept or "") == (department or ""):
                        assigned = candidate
                        break
                    suffix += 1
                    candidate = f"{base}-{suffix}"

            plan.append((semester, department, assigned))

        # Show plan and potential updates
        total_changes = 0
        for semester, department, assigned in plan:
            changed = update_pair(session, semester, department, assigned, dry_run=True)
            if changed:
                print(f"Pair Semester={semester} Department={department or ''} -> assign room {assigned}")
                for sid, cur, new in changed:
                    print(f"  Schedule {sid}: {cur or '<empty>'} -> {new}")
                total_changes += len(changed)
            else:
                print(f"Pair Semester={semester} Department={department or ''} -> room {assigned} (no changes)")

        print(f"\nSummary: {len(plan)} pairs evaluated, {total_changes} rows would change.")

        if args.apply:
            # Re-run and persist
            for semester, department, assigned in plan:
                changed = update_pair(session, semester, department, assigned, dry_run=False)
                if changed:
                    for sid, cur, new in changed:
                        print(f"Applying: Schedule {sid}: {cur or '<empty>'} -> {new}")
            session.commit()
            print("Applied changes and committed.")
        else:
            print("Dry-run complete. No changes applied.")

    finally:
        session.close()


if __name__ == '__main__':
    main()
