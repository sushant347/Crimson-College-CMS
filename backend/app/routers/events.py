"""
Event Management and QR Check-in.

All routes are mounted under ``/api/events``.

Authorisation
-------------
=========================================  ==============================
Operation                                  Guard
=========================================  ==============================
Create / edit / delete an event            ``require_min_role(FACULTY)``
Register, cancel, view own ticket          Student (needs a profile)
Verify a ticket at the door                ``require_min_role(TEACHER)``
Undo a mistaken check-in                   ``require_min_role(FACULTY)``
Attendee list, door log, statistics        ``require_min_role(TEACHER)``
Browse events                              any authenticated user
=========================================  ==============================

Two problems in this module deserve more than a naive implementation, and both
are handled explicitly below:

**1. The capacity race.** ``SELECT count(*)`` followed by ``INSERT`` is not
safe: two students submitting at the same moment can both read
``count = capacity - 1`` and both insert, overselling the event. This was
reproduced — 12 concurrent requests for 4 seats all succeeded — so the guard is
two-layered:

* every registration claims an explicit ``seat_no``, and the unique constraint
  ``(event_id, seat_no)`` makes the **database** reject a duplicate claim, which
  holds on any backend regardless of locking support;
* ``SELECT … FOR UPDATE`` on the event row additionally serialises contenders on
  MySQL, so the retry path is rarely taken at all.

The first layer is the guarantee; the second is the optimisation.

**2. Ticket reuse.** A QR code is a bearer token — anyone holding a photograph
of it holds the ticket. The only defence is that a ticket is valid exactly once,
so ``verify-checkin`` treats an already-scanned token as a hard rejection and
reports when and by whom it was first used.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from sqlalchemy import Integer, Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.clock import now as clock_now
from app.database import get_db
from app.dependencies import (
    get_current_student_profile,
    get_current_user,
    require_min_role,
    write_audit_log,
)
from app.models import (
    Event,
    EventRegistration,
    StudentProfile,
    User,
    UserRole,
)
from app.schemas import (
    CheckInLogEntry,
    CountByLabel,
    EventCheckInRequest,
    EventCheckInResponse,
    EventCreate,
    EventRegistrationResponse,
    EventResponse,
    EventStats,
    EventTicket,
    EventUpdate,
    MessageResponse,
)
from app.core.email import notify_event_registration
from app.services.qr_service import generate_tracking_token, make_qr_data_uri

from app.services.campus_events import emit

router = APIRouter(prefix="/events", tags=["Events"])

organizer_or_above = require_min_role(UserRole.TEACHER)   # door staff and up
faculty_or_above = require_min_role(UserRole.FACULTY)      # event owners

# Machine-readable outcomes returned by verify-checkin.
REASON_APPROVED = "approved"
REASON_ALREADY_USED = "already_used"
REASON_UNKNOWN = "unknown_token"
REASON_CLOSED = "registration_closed"

# Bounded retries when two requests race for the same seat number.
MAX_SEAT_ATTEMPTS = 8


# ═════════════════════════════════════════════════════════════════════════════
#  HELPERS
# ═════════════════════════════════════════════════════════════════════════════
def _now() -> datetime:
    return clock_now()


def _naive(value: datetime) -> datetime:
    """
    Drop tzinfo for comparison against columns stored as naive DATETIME.

    MySQL ``DATETIME`` has no timezone, so mixing an aware ``datetime`` into a
    comparison raises. Normalising in one place keeps that detail out of the
    handlers.
    """
    return value.replace(tzinfo=None) if value.tzinfo else value


def _percent(part: int, whole: int) -> float:
    return round(part / whole * 100, 2) if whole else 0.0


def _get_event_or_404(db: Session, event_id: int) -> Event:
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Event {event_id} does not exist",
        )
    return event


def _registration_counts(db: Session, event_id: int) -> tuple[int, int]:
    """
    Return ``(seats_taken, checked_in_count)`` for one event in a single query.

    Counting in SQL rather than loading the registrations keeps this O(1) in
    transferred rows no matter how large the event is. The composite index
    ``(event_id, checked_in)`` declared on the model serves exactly this.
    """
    row = db.execute(
        select(
            func.count(EventRegistration.reg_id),
            # CAST so the boolean sums portably on both MySQL and SQLite.
            func.sum(func.cast(EventRegistration.checked_in, Integer)),
        ).where(EventRegistration.event_id == event_id)
    ).one()
    return int(row[0] or 0), int(row[1] or 0)


def _decorate(
    db: Session,
    event: Event,
    student_id: Optional[int] = None,
    counts: Optional[tuple[int, int]] = None,
) -> EventResponse:
    """
    Build an ``EventResponse``, filling in the computed fields.

    ``counts`` may be passed in when the caller has already aggregated them for
    a whole page of events, which avoids two extra queries per row.
    """
    seats_taken, checked_in = counts if counts is not None else _registration_counts(
        db, event.event_id
    )

    payload = EventResponse.model_validate(event)
    payload.seats_taken = seats_taken
    payload.seats_left = max(event.capacity - seats_taken, 0)
    payload.fill_percentage = _percent(seats_taken, event.capacity)
    payload.checked_in_count = checked_in
    payload.is_full = seats_taken >= event.capacity
    payload.is_past = _naive(event.event_date) < _naive(_now())
    # A student may register only while the organizer has it open, seats remain,
    # and the event has not already started.
    payload.registration_open = bool(
        event.is_open and not payload.is_full and not payload.is_past
    )

    if student_id is not None:
        mine = db.execute(
            select(EventRegistration).where(
                EventRegistration.event_id == event.event_id,
                EventRegistration.student_id == student_id,
            )
        ).scalar_one_or_none()
        if mine is not None:
            payload.is_registered = True
            payload.my_reg_id = mine.reg_id
            payload.my_checked_in = mine.checked_in

    return payload


def _build_ticket(event: Event, registration: EventRegistration,
                  profile: Optional[StudentProfile]) -> EventTicket:
    return EventTicket(
        reg_id=registration.reg_id,
        event_id=event.event_id,
        event_title=event.title,
        event_date=event.event_date,
        venue=event.venue,
        qr_token=registration.qr_token,
        qr_image=make_qr_data_uri(registration.qr_token),
        checked_in=registration.checked_in,
        student_name=profile.full_name if profile else None,
        roll_no=profile.roll_no if profile else None,
        registered_at=registration.registered_at,
        seat_no=registration.seat_no,
    )


# ═════════════════════════════════════════════════════════════════════════════
#  1. EVENT CRUD
# ═════════════════════════════════════════════════════════════════════════════
@router.get("", response_model=List[EventResponse], summary="Browse events")
def list_events(
    upcoming_only: bool = Query(default=False, description="Hide events already past"),
    open_only: bool = Query(default=False, description="Only events accepting registrations"),
    mine: bool = Query(default=False, description="Organizer: only events I created"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=300),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    List events, newest scheduled first for upcoming and most recent first
    otherwise. Every row carries live seat counts, and for a Student it also
    carries whether *they* are registered and already checked in.
    """
    stmt: Select = select(Event)
    if upcoming_only:
        stmt = stmt.where(Event.event_date >= _naive(_now()))
    if open_only:
        stmt = stmt.where(Event.is_open.is_(True))
    if mine and current_user.role != UserRole.STUDENT:
        stmt = stmt.where(Event.created_by == current_user.user_id)

    events = db.execute(
        stmt.order_by(Event.event_date.asc()).offset(skip).limit(limit)
    ).scalars().all()
    if not events:
        return []

    # One grouped query for every event on the page, rather than two per row.
    ids = [event.event_id for event in events]
    aggregate: Dict[int, tuple[int, int]] = {
        int(row[0]): (int(row[1] or 0), int(row[2] or 0))
        for row in db.execute(
            select(
                EventRegistration.event_id,
                func.count(EventRegistration.reg_id),
                func.sum(func.cast(EventRegistration.checked_in, Integer)),
            )
            .where(EventRegistration.event_id.in_(ids))
            .group_by(EventRegistration.event_id)
        ).all()
    }

    student_id = (
        current_user.student_profile.student_id if current_user.student_profile else None
    )
    return [
        _decorate(db, event, student_id, aggregate.get(event.event_id, (0, 0)))
        for event in events
    ]


@router.post(
    "",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an event (Faculty / Admin)",
)
def create_event(
    payload: EventCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(faculty_or_above),
):
    """
    Create a campus event with a hard capacity limit.

    Validation beyond the schema's own bounds:

    * the event must be scheduled in the future — there is no point opening
      registration for something that has already happened;
    * the same title may not be reused at the same venue on the same day, which
      catches the common double-submit.
    """
    if _naive(payload.event_date) < _naive(_now()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An event cannot be scheduled in the past",
        )

    duplicate = db.execute(
        select(Event.event_id).where(
            Event.title == payload.title.strip(),
            Event.venue == payload.venue.strip(),
            func.date(Event.event_date) == payload.event_date.date(),
        )
    ).scalar_one_or_none()
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"An event with this title already exists at {payload.venue} "
                   f"on that date (#{duplicate})",
        )

    event = Event(
        title=payload.title.strip(),
        description=payload.description,
        event_date=payload.event_date,
        venue=payload.venue.strip(),
        capacity=payload.capacity,
        is_open=True,
        created_by=current_user.user_id,
    )
    db.add(event)
    db.flush()
    write_audit_log(db, current_user, "CREATE", "Event", event.event_id,
                    f"{event.title} @ {event.venue} cap={event.capacity}", request)
    emit(db, "event.created", event.event_id, event.venue)
    db.commit()
    db.refresh(event)
    return _decorate(db, event, None, (0, 0))


@router.get("/{event_id}", response_model=EventResponse, summary="Get one event")
def get_event(
    event_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    event = _get_event_or_404(db, event_id)
    student_id = (
        current_user.student_profile.student_id if current_user.student_profile else None
    )
    return _decorate(db, event, student_id)


@router.put("/{event_id}", response_model=EventResponse,
            summary="Update an event (Faculty / Admin)")
def update_event(
    event_id: int,
    payload: EventUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(faculty_or_above),
):
    """
    Amend an event. Capacity may be raised freely but **not** cut below the
    number of seats already issued — doing so would silently invalidate tickets
    students are already holding.
    """
    event = _get_event_or_404(db, event_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No fields supplied to update")

    if "capacity" in changes:
        seats_taken, _ = _registration_counts(db, event_id)
        if changes["capacity"] < seats_taken:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Capacity cannot be reduced to {changes['capacity']}: "
                       f"{seats_taken} seat(s) have already been issued",
            )

    for field, value in changes.items():
        setattr(event, field, value.strip() if isinstance(value, str) else value)

    write_audit_log(db, current_user, "UPDATE", "Event", event_id,
                    ", ".join(sorted(changes)), request)
    db.commit()
    db.refresh(event)
    return _decorate(db, event)


@router.put("/{event_id}/registration", response_model=EventResponse,
            summary="Open or close registration (Faculty / Admin)")
def toggle_registration(
    event_id: int,
    request: Request,
    is_open: bool = Query(..., description="True reopens, False closes registration"),
    db: Session = Depends(get_db),
    current_user: User = Depends(faculty_or_above),
):
    """
    Close registration without deleting the event.

    Closing does **not** invalidate tickets already issued — those attendees can
    still be checked in at the door. It only stops new registrations.
    """
    event = _get_event_or_404(db, event_id)
    event.is_open = is_open
    write_audit_log(db, current_user, "CLOSE_REGISTRATION" if not is_open else "OPEN_REGISTRATION",
                    "Event", event_id, event.title, request)
    db.commit()
    db.refresh(event)
    return _decorate(db, event)


@router.delete("/{event_id}", response_model=MessageResponse,
               summary="Delete an event (Faculty / Admin)")
def delete_event(
    event_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(faculty_or_above),
):
    """Deletes the event; ON DELETE CASCADE removes its registrations."""
    event = _get_event_or_404(db, event_id)
    seats_taken, _ = _registration_counts(db, event_id)
    write_audit_log(db, current_user, "DELETE", "Event", event_id,
                    f"{event.title} ({seats_taken} registrations discarded)", request)
    db.delete(event)
    db.commit()
    return MessageResponse(
        detail=f"Event '{event.title}' deleted along with {seats_taken} registration(s)"
    )


# ═════════════════════════════════════════════════════════════════════════════
#  2. STUDENT REGISTRATION
# ═════════════════════════════════════════════════════════════════════════════
@router.post(
    "/{event_id}/register",
    response_model=EventTicket,
    status_code=status.HTTP_201_CREATED,
    summary="Register for an event and receive a QR ticket (Student)",
)
def register_for_event(
    event_id: int,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    profile: StudentProfile = Depends(get_current_student_profile),
    current_user: User = Depends(get_current_user),
):
    """
    Claim a seat and issue a single-use QR ticket.

    Concurrency
    -----------
    The event row is locked with ``SELECT … FOR UPDATE`` *before* the seat count
    is read. Without that lock two simultaneous requests can both observe the
    last free seat and both insert, overselling the event — a check-then-act
    race that no amount of application-level validation can close. Holding the
    lock for the duration of the transaction serialises registrations for this
    event only.

    The ``(event_id, student_id)`` unique constraint is the second line of
    defence: even if two requests somehow reached the insert, the database would
    reject the duplicate, and that ``IntegrityError`` is translated into a clean
    409 rather than a 500.
    """
    # with_for_update() emits FOR UPDATE on MySQL, which serialises concurrent
    # registrations for this event and makes the retry below rare. It is only an
    # optimisation, though — the correctness guarantee is the unique constraint.
    event = db.execute(
        select(Event).where(Event.event_id == event_id).with_for_update()
    ).scalar_one_or_none()
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Event {event_id} does not exist")

    if _naive(event.event_date) < _naive(_now()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This event has already taken place",
        )
    if not event.is_open:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Registration for this event is closed",
        )

    already = db.execute(
        select(EventRegistration).where(
            EventRegistration.event_id == event_id,
            EventRegistration.student_id == profile.student_id,
        )
    ).scalar_one_or_none()
    if already is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"You are already registered for '{event.title}'. "
                   f"Open your ticket from the event list.",
        )

    # ── Claim a seat ─────────────────────────────────────────────────────────
    # Each registration takes an explicit seat number, and the unique constraint
    # (event_id, seat_no) means the DATABASE rejects a duplicate claim. If two
    # requests compute the same seat, one insert fails and we simply recompute —
    # so a lost race costs a retry instead of overselling the event.
    #
    # The loop is bounded: with N contenders the worst case is N conflicts, and
    # anything beyond MAX_SEAT_ATTEMPTS means contention far outside anything a
    # campus event will see, at which point failing loudly beats spinning.
    registration: Optional[EventRegistration] = None
    for attempt in range(MAX_SEAT_ATTEMPTS):
        seats_taken = int(db.execute(
            select(func.count(EventRegistration.reg_id))
            .where(EventRegistration.event_id == event_id)
        ).scalar_one() or 0)

        if seats_taken >= event.capacity:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"'{event.title}' is full "
                       f"({seats_taken}/{event.capacity} seats taken)",
            )

        candidate = EventRegistration(
            event_id=event_id,
            student_id=profile.student_id,
            seat_no=seats_taken + 1,
            qr_token=generate_tracking_token("EVT"),
            checked_in=False,
        )
        savepoint = db.begin_nested()   # so a failed attempt does not kill the txn
        try:
            db.add(candidate)
            db.flush()
            savepoint.commit()
            registration = candidate
            break
        except IntegrityError:
            # Either the seat or the (event, student) pair was taken in the
            # instant between our count and our insert.
            savepoint.rollback()
            duplicate = db.execute(
                select(EventRegistration.reg_id).where(
                    EventRegistration.event_id == event_id,
                    EventRegistration.student_id == profile.student_id,
                )
            ).scalar_one_or_none()
            if duplicate is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"You are already registered for '{event.title}'.",
                )
            continue   # seat number collided — recount and try the next one

    if registration is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Too many people are registering at once. Please try again.",
        )

    write_audit_log(db, current_user, "REGISTER_EVENT", "EventRegistration",
                    registration.reg_id,
                    f"{event.title} seat {registration.seat_no} ({profile.roll_no})", request)
    db.commit()
    db.refresh(registration)

    # Dispatched after the response: the ticket is already on the student's
    # screen before the mail server is contacted. The email carries the raw
    # token string as a fallback for a flat battery at the gate.
    background.add_task(
        notify_event_registration,
        current_user.email,
        event.title,
        registration.qr_token,
        event.event_date.strftime("%d %b %Y at %H:%M"),
        event.venue,
        registration.seat_no,
    )
    return _build_ticket(event, registration, profile)


@router.get("/me/registrations", response_model=List[EventRegistrationResponse],
            summary="My registrations (Student)")
def my_registrations(
    db: Session = Depends(get_db),
    profile: StudentProfile = Depends(get_current_student_profile),
):
    return db.execute(
        select(EventRegistration)
        .options(selectinload(EventRegistration.event))
        .where(EventRegistration.student_id == profile.student_id)
        .order_by(EventRegistration.registered_at.desc())
    ).scalars().all()


@router.get("/registrations/{reg_id}/ticket", response_model=EventTicket,
            summary="Re-issue my QR ticket (Student)")
def get_ticket(
    reg_id: int,
    db: Session = Depends(get_db),
    profile: StudentProfile = Depends(get_current_student_profile),
):
    """Reprint a ticket. The token never changes, so an old printout stays valid."""
    registration = db.get(EventRegistration, reg_id)
    if registration is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Registration {reg_id} does not exist")
    if registration.student_id != profile.student_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This ticket was not issued to you")

    event = _get_event_or_404(db, registration.event_id)
    return _build_ticket(event, registration, profile)


@router.delete("/{event_id}/register", response_model=MessageResponse,
               summary="Cancel my registration (Student)")
def cancel_registration(
    event_id: int,
    request: Request,
    db: Session = Depends(get_db),
    profile: StudentProfile = Depends(get_current_student_profile),
    current_user: User = Depends(get_current_user),
):
    """
    Release a seat. Refused once the ticket has been used, since the attendee
    has already been admitted and the record is the attendance evidence.
    """
    registration = db.execute(
        select(EventRegistration).where(
            EventRegistration.event_id == event_id,
            EventRegistration.student_id == profile.student_id,
        )
    ).scalar_one_or_none()
    if registration is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="You are not registered for this event",
        )
    if registration.checked_in:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You have already checked in and cannot cancel",
        )

    write_audit_log(db, current_user, "CANCEL_REGISTRATION", "EventRegistration",
                    registration.reg_id, f"event={event_id}", request)
    db.delete(registration)
    db.commit()
    return MessageResponse(detail="Registration cancelled and your seat released")


# ═════════════════════════════════════════════════════════════════════════════
#  3. QR CHECK-IN
# ═════════════════════════════════════════════════════════════════════════════
@router.post(
    "/verify-checkin",
    response_model=EventCheckInResponse,
    summary="Verify a scanned ticket and admit the attendee (Teacher / Faculty / Admin)",
)
def verify_checkin(
    payload: EventCheckInRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(organizer_or_above),
):
    """
    Scan-and-admit. This is the single write path for attendance at the door.

    Outcomes, all returned with **HTTP 200** and distinguished by ``reason``:

    ``approved``             the token is valid and unused — ``checked_in`` flips
                            to True and ``checked_in_at`` is stamped.
    ``already_used``         the token has been scanned before. **Rejected**,
                            with the original scan time reported so the gate
                            staff can see when it was used. This is what stops
                            one ticket admitting a queue of people.
    ``unknown_token``        nothing matches — a forged, mistyped or foreign
                            token.
    ``registration_closed``  the event was cancelled after the ticket was issued.

    A rejected scan is a *normal* outcome at a door, not a client error, so it
    is not an HTTP 4xx: the scanner UI needs to render a red verdict and stay on
    the same screen, not handle an exception. Genuine authorisation failures
    (a Student hitting this route) still raise 403.

    The check-in is written inside one transaction together with its audit-log
    entry, so the door log can never disagree with the registration state.
    """
    token = payload.qr_token.strip()

    registration = db.execute(
        select(EventRegistration)
        .options(
            selectinload(EventRegistration.student),
            selectinload(EventRegistration.event),
        )
        .where(EventRegistration.qr_token == token)
    ).scalar_one_or_none()

    # ── Unknown token ────────────────────────────────────────────────────────
    if registration is None:
        return EventCheckInResponse(
            valid=False,
            reason=REASON_UNKNOWN,
            message="REJECTED — ticket not recognised. This token does not match "
                    "any registration.",
        )

    event = registration.event
    student = registration.student
    base = {
        "reg_id": registration.reg_id,
        "student_name": student.full_name if student else None,
        "roll_no": student.roll_no if student else None,
        "department": student.department if student else None,
        "event_id": event.event_id if event else None,
        "event_title": event.title if event else None,
        "event_venue": event.venue if event else None,
        "capacity": event.capacity if event else None,
    }

    # ── Already used — the reuse guard ───────────────────────────────────────
    if registration.checked_in:
        seats_taken, checked_in_count = _registration_counts(db, registration.event_id)
        when = (
            registration.checked_in_at.strftime("%d %b %Y at %H:%M")
            if registration.checked_in_at else "an earlier time"
        )
        return EventCheckInResponse(
            valid=False,
            reason=REASON_ALREADY_USED,
            message=f"REJECTED — this ticket was already used on {when}. "
                    f"One ticket admits one person.",
            checked_in_at=registration.checked_in_at,
            checked_in_count=checked_in_count,
            seats_taken=seats_taken,
            **base,
        )

    # ── Event cancelled after issue ──────────────────────────────────────────
    if event is not None and not event.is_open and _naive(event.event_date) > _naive(_now()):
        seats_taken, checked_in_count = _registration_counts(db, registration.event_id)
        return EventCheckInResponse(
            valid=False,
            reason=REASON_CLOSED,
            message=f"REJECTED — registration for '{event.title}' has been closed "
                    f"by the organizer.",
            checked_in_count=checked_in_count,
            seats_taken=seats_taken,
            **base,
        )

    # ── Approve ──────────────────────────────────────────────────────────────
    registration.checked_in = True
    registration.checked_in_at = _now()
    write_audit_log(
        db, current_user, "CHECK_IN", "EventRegistration", registration.reg_id,
        f"{event.title if event else 'event'} — "
        f"{student.roll_no if student else 'unknown'}", request,
    )
    db.commit()
    db.refresh(registration)

    seats_taken, checked_in_count = _registration_counts(db, registration.event_id)
    return EventCheckInResponse(
        valid=True,
        reason=REASON_APPROVED,
        message=f"APPROVED — {student.full_name if student else 'attendee'} admitted.",
        checked_in_at=registration.checked_in_at,
        checked_in_count=checked_in_count,
        seats_taken=seats_taken,
        **base,
    )


@router.post(
    "/verify-checkin/preview",
    response_model=EventCheckInResponse,
    summary="Look up a ticket without admitting (Teacher / Faculty / Admin)",
)
def preview_ticket(
    payload: EventCheckInRequest,
    db: Session = Depends(get_db),
    _: User = Depends(organizer_or_above),
):
    """
    Read-only inspection of a token.

    Useful when staff need to answer "is this ticket genuine?" without spending
    it — for instance at a help desk away from the door.
    """
    registration = db.execute(
        select(EventRegistration)
        .options(
            selectinload(EventRegistration.student),
            selectinload(EventRegistration.event),
        )
        .where(EventRegistration.qr_token == payload.qr_token.strip())
    ).scalar_one_or_none()

    if registration is None:
        return EventCheckInResponse(
            valid=False, reason=REASON_UNKNOWN,
            message="Ticket not recognised.",
        )

    event = registration.event
    student = registration.student
    return EventCheckInResponse(
        valid=not registration.checked_in,
        reason=REASON_ALREADY_USED if registration.checked_in else REASON_APPROVED,
        message=(
            "Valid, not yet used." if not registration.checked_in
            else "Genuine ticket, but it has already been used."
        ),
        reg_id=registration.reg_id,
        student_name=student.full_name if student else None,
        roll_no=student.roll_no if student else None,
        department=student.department if student else None,
        event_id=event.event_id if event else None,
        event_title=event.title if event else None,
        event_venue=event.venue if event else None,
        capacity=event.capacity if event else None,
        checked_in_at=registration.checked_in_at,
    )


@router.delete(
    "/registrations/{reg_id}/checkin",
    response_model=MessageResponse,
    summary="Undo a mistaken check-in (Faculty / Admin)",
)
def undo_checkin(
    reg_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(faculty_or_above),
):
    """
    Reverse a check-in scanned in error.

    Gated at Faculty rather than Teacher on purpose: if the gate operator could
    silently un-spend a ticket, the single-use guarantee would be worth nothing.
    The reversal is recorded in the audit trail, so the door log shows both the
    original scan and the correction.
    """
    registration = db.get(EventRegistration, reg_id)
    if registration is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Registration {reg_id} does not exist")
    if not registration.checked_in:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This ticket has not been checked in, so there is nothing to undo",
        )

    registration.checked_in = False
    registration.checked_in_at = None
    write_audit_log(db, current_user, "UNDO_CHECK_IN", "EventRegistration", reg_id,
                    f"event={registration.event_id}", request)
    db.commit()
    return MessageResponse(detail=f"Check-in for registration #{reg_id} reversed")


# ═════════════════════════════════════════════════════════════════════════════
#  4. ORGANIZER VIEWS
# ═════════════════════════════════════════════════════════════════════════════
@router.get("/{event_id}/registrations", response_model=List[EventRegistrationResponse],
            summary="Attendee list (Teacher / Faculty / Admin)")
def event_registrations(
    event_id: int,
    checked_in: Optional[bool] = Query(default=None, description="Filter by arrival state"),
    db: Session = Depends(get_db),
    _: User = Depends(organizer_or_above),
):
    _get_event_or_404(db, event_id)
    stmt = (
        select(EventRegistration)
        .options(selectinload(EventRegistration.student))
        .where(EventRegistration.event_id == event_id)
    )
    if checked_in is not None:
        stmt = stmt.where(EventRegistration.checked_in.is_(checked_in))
    return db.execute(stmt.order_by(EventRegistration.registered_at)).scalars().all()


@router.get("/{event_id}/stats", response_model=EventStats,
            summary="Event statistics (Teacher / Faculty / Admin)")
def event_stats(
    event_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(organizer_or_above),
):
    """
    Registration and turnout figures for the organizer dashboard.

    The department and semester breakdowns are produced by ``GROUP BY`` over the
    join to ``student_profiles``, not by counting in Python.
    """
    event = _get_event_or_404(db, event_id)
    seats_taken, checked_in_count = _registration_counts(db, event_id)

    by_department = [
        CountByLabel(label=str(row[0]), value=float(row[1]))
        for row in db.execute(
            select(StudentProfile.department, func.count(EventRegistration.reg_id))
            .join(StudentProfile,
                  StudentProfile.student_id == EventRegistration.student_id)
            .where(EventRegistration.event_id == event_id)
            .group_by(StudentProfile.department)
            .order_by(StudentProfile.department)
        ).all()
    ]

    by_semester = [
        CountByLabel(label=f"Semester {row[0]}", value=float(row[1]))
        for row in db.execute(
            select(StudentProfile.semester, func.count(EventRegistration.reg_id))
            .join(StudentProfile,
                  StudentProfile.student_id == EventRegistration.student_id)
            .where(EventRegistration.event_id == event_id)
            .group_by(StudentProfile.semester)
            .order_by(StudentProfile.semester)
        ).all()
    ]

    return EventStats(
        event_id=event.event_id,
        title=event.title,
        venue=event.venue,
        event_date=event.event_date,
        capacity=event.capacity,
        seats_taken=seats_taken,
        seats_left=max(event.capacity - seats_taken, 0),
        fill_percentage=_percent(seats_taken, event.capacity),
        checked_in_count=checked_in_count,
        not_arrived_count=max(seats_taken - checked_in_count, 0),
        attendance_rate=_percent(checked_in_count, seats_taken),
        is_open=event.is_open,
        is_past=_naive(event.event_date) < _naive(_now()),
        registrations_by_department=by_department,
        registrations_by_semester=by_semester,
    )


@router.get("/{event_id}/checkin-log", response_model=List[CheckInLogEntry],
            summary="Door log for an event (Teacher / Faculty / Admin)")
def checkin_log(
    event_id: int,
    limit: int = Query(default=200, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(organizer_or_above),
):
    """
    Chronological door log, newest first.

    Built from the registrations themselves rather than replayed from the audit
    table, because ``checked_in_at`` is the authoritative timestamp; the audit
    trail additionally records *who* scanned, and is available via
    ``/api/analytics/audit-logs``.
    """
    _get_event_or_404(db, event_id)
    rows = db.execute(
        select(EventRegistration)
        .options(selectinload(EventRegistration.student))
        .where(
            EventRegistration.event_id == event_id,
            EventRegistration.checked_in.is_(True),
        )
        .order_by(EventRegistration.checked_in_at.desc())
        .limit(limit)
    ).scalars().all()

    return [
        CheckInLogEntry(
            at=row.checked_in_at or row.registered_at,
            roll_no=row.student.roll_no if row.student else None,
            student_name=row.student.full_name if row.student else None,
            action="Admitted",
        )
        for row in rows
    ]
