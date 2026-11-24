"""
Lost & Found — reporting with image upload, searching, and match suggestions.

Two design points worth stating up front.

**Uploads are multipart, not two-step.** ``POST /lost-found`` accepts
``multipart/form-data`` so the listing and its photograph arrive in one request.
The alternative — upload the image, get a URL, then post JSON referencing it —
leaks orphaned files whenever the second request never arrives. All file handling
is delegated to ``app.utils.storage``, which discards the client's filename,
verifies magic bytes against the extension, and enforces the size cap while
streaming.

**Matching happens on write, not only on demand.** When a "Found" item is
posted, the response already contains the plausible "Lost" reports, so the
person who found a wallet immediately sees who lost it. The same suggestions
remain available afterwards through ``GET /lost-found/{id}/matches``.
"""

from __future__ import annotations

from datetime import date as date_type
from typing import List, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import get_current_user, write_audit_log
from app.models import ItemStatus, ItemType, LostFoundItem, User, UserRole
from app.schemas import (
    LostFoundCreateResponse,
    LostFoundResponse,
    LostFoundUpdate,
    MatchSuggestion,
    MessageResponse,
)
from app.utils.matching import (
    MATCH_WINDOW_DAYS,
    annotate_scores,
    find_potential_matches,
)
from app.core.email import notify_lost_found_match
from app.utils.storage import IMAGE_EXTENSIONS, MAX_IMAGE_BYTES, delete_upload, save_upload

router = APIRouter(prefix="/lost-found", tags=["Lost & Found"])


# ═════════════════════════════════════════════════════════════════════════════
#  HELPERS
# ═════════════════════════════════════════════════════════════════════════════
def _get_item_or_404(db: Session, item_id: int) -> LostFoundItem:
    stmt = (
        select(LostFoundItem)
        .options(selectinload(LostFoundItem.reporter))
        .where(LostFoundItem.item_id == item_id)
    )
    item = db.execute(stmt).scalar_one_or_none()
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Listing {item_id} does not exist",
        )
    return item


def _assert_can_modify(item: LostFoundItem, user: User) -> None:
    """The reporter may edit their own listing; staff may moderate any."""
    if item.reported_by == user.user_id:
        return
    if user.role in (UserRole.FACULTY, UserRole.ADMIN):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You did not report this item",
    )


def _to_suggestions(item: LostFoundItem, candidates: List[LostFoundItem]) -> List[MatchSuggestion]:
    """Convert scored candidates into the response shape."""
    return [
        MatchSuggestion(
            item_id=candidate.item_id,
            type=candidate.type,
            title=candidate.title,
            category=candidate.category,
            description=candidate.description,
            location=candidate.location,
            image_url=candidate.image_url,
            reported_date=candidate.reported_date,
            reporter_email=candidate.reporter.email if candidate.reporter else None,
            match_score=score,
            days_apart=abs((candidate.reported_date - item.reported_date).days),
        )
        for candidate, score in annotate_scores(item, candidates)
    ]


# ═════════════════════════════════════════════════════════════════════════════
#  CREATE  (multipart/form-data)
# ═════════════════════════════════════════════════════════════════════════════
@router.post(
    "",
    response_model=LostFoundCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Report a lost or found item, with an optional photo",
)
def create_item(
    request: Request,
    background: BackgroundTasks,
    item_type: ItemType = Form(..., alias="type", description="Lost or Found"),
    title: str = Form(..., max_length=150),
    description: str = Form(..., min_length=5),
    category: Optional[str] = Form(default=None, max_length=60),
    location: Optional[str] = Form(default=None, max_length=120),
    reported_date: Optional[date_type] = Form(default=None),
    image: Optional[UploadFile] = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Create a listing from ``multipart/form-data``.

    The image is optional. When present it is validated and stored by
    ``save_upload``: the client filename is thrown away in favour of a UUID, the
    magic bytes must agree with the extension, and the 5 MB cap is applied while
    streaming rather than after buffering.

    The file is written **before** the row is inserted, and removed again if the
    insert fails — so the two never disagree. The response carries any plausible
    counterpart listings found within the ±14 day window.
    """
    if reported_date is None:
        reported_date = date_type.today()
    if reported_date > date_type.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An item cannot be reported with a future date",
        )

    image_url: Optional[str] = None
    if image is not None and image.filename:
        image_url = save_upload(
            image,
            "images",
            allowed_extensions=IMAGE_EXTENSIONS,
            max_bytes=MAX_IMAGE_BYTES,
            verify_image=True,
        )

    item = LostFoundItem(
        reported_by=current_user.user_id,
        type=item_type,
        title=title.strip(),
        category=category.strip() if category else None,
        description=description.strip(),
        location=location.strip() if location else None,
        image_url=image_url,
        status=ItemStatus.OPEN,
        reported_date=reported_date,
    )
    db.add(item)
    try:
        db.flush()
        write_audit_log(db, current_user, "REPORT_ITEM", "LostFoundItem", item.item_id,
                        f"{item_type.value}: {item.title}", request)
        db.commit()
    except Exception:
        db.rollback()
        # Do not leave the uploaded file behind if the row never landed.
        if image_url:
            delete_upload(image_url)
        raise
    db.refresh(item)

    matches = find_potential_matches(db, item)
    suggestions = _to_suggestions(item, matches)

    # Tell the people on the other side of each match, off the request path.
    # Someone who reported a loss a week ago is not watching the board; an email
    # is the only way they learn their item has turned up.
    for candidate in matches:
        if candidate.reporter is not None and candidate.reporter.email:
            background.add_task(
                notify_lost_found_match,
                candidate.reporter.email,
                candidate.title,
                item.title,
                item.location,
            )

    if suggestions:
        counterpart = "loss report" if item_type == ItemType.FOUND else "found listing"
        message = (
            f"Listing published. {len(suggestions)} possible {counterpart}"
            f"{'s' if len(suggestions) != 1 else ''} found in the last "
            f"{MATCH_WINDOW_DAYS} days — check the suggestions below."
        )
    else:
        message = (
            f"Listing published. No matching reports in the last "
            f"{MATCH_WINDOW_DAYS} days; you will need to check back."
        )

    return LostFoundCreateResponse(
        item=LostFoundResponse.model_validate(item),
        match_count=len(suggestions),
        match_window_days=MATCH_WINDOW_DAYS,
        suggested_matches=suggestions,
        message=message,
    )


# ═════════════════════════════════════════════════════════════════════════════
#  READ
# ═════════════════════════════════════════════════════════════════════════════
@router.get("", response_model=List[LostFoundResponse], summary="Browse listings")
def list_items(
    item_type: Optional[ItemType] = Query(default=None, alias="type"),
    item_status: Optional[ItemStatus] = Query(default=None, alias="status"),
    category: Optional[str] = Query(default=None, max_length=60),
    search: Optional[str] = Query(default=None, max_length=100),
    mine: bool = Query(default=False, description="Only listings I reported"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=300),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Browse the board. Listings are public to every authenticated user, because
    reuniting an item requires the owner to be able to find it.
    """
    stmt = select(LostFoundItem).options(selectinload(LostFoundItem.reporter))

    if item_type is not None:
        stmt = stmt.where(LostFoundItem.type == item_type)
    if item_status is not None:
        stmt = stmt.where(LostFoundItem.status == item_status)
    if category:
        stmt = stmt.where(LostFoundItem.category == category)
    if mine:
        stmt = stmt.where(LostFoundItem.reported_by == current_user.user_id)
    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(
            or_(
                LostFoundItem.title.ilike(pattern),
                LostFoundItem.description.ilike(pattern),
                LostFoundItem.location.ilike(pattern),
                LostFoundItem.category.ilike(pattern),
            )
        )

    return db.execute(
        stmt.order_by(LostFoundItem.reported_date.desc(), LostFoundItem.created_at.desc())
        .offset(skip).limit(limit)
    ).scalars().all()


@router.get("/categories", response_model=List[str], summary="Categories in use")
def list_categories(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """Distinct categories, so the filter dropdown reflects real data."""
    rows = db.execute(
        select(LostFoundItem.category)
        .where(LostFoundItem.category.is_not(None))
        .distinct()
        .order_by(LostFoundItem.category)
    ).scalars().all()
    return [row for row in rows if row]


@router.get("/{item_id}", response_model=LostFoundResponse, summary="Get one listing")
def get_item(item_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return _get_item_or_404(db, item_id)


@router.get(
    "/{item_id}/matches",
    response_model=List[MatchSuggestion],
    summary="Suggested matches for a listing",
)
def suggest_matches(
    item_id: int,
    window_days: int = Query(
        default=MATCH_WINDOW_DAYS, ge=1, le=90,
        description="Widen or narrow the date window",
    ),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """
    Re-run the matcher for an existing listing.

    Open items of the opposite type, in the same category, reported within
    ±``window_days``, ranked by plausibility. Widening the window is allowed up
    to 90 days for a cold case.
    """
    item = _get_item_or_404(db, item_id)
    matches = find_potential_matches(db, item, window_days=window_days)
    return _to_suggestions(item, matches)


# ═════════════════════════════════════════════════════════════════════════════
#  UPDATE / DELETE
# ═════════════════════════════════════════════════════════════════════════════
@router.put("/{item_id}", response_model=LostFoundResponse, summary="Update a listing")
def update_item(
    item_id: int,
    payload: LostFoundUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = _get_item_or_404(db, item_id)
    _assert_can_modify(item, current_user)

    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No fields supplied to update")

    for field, value in changes.items():
        setattr(item, field, value.strip() if isinstance(value, str) else value)
    db.commit()
    db.refresh(item)
    return item


@router.put("/{item_id}/image", response_model=LostFoundResponse,
            summary="Replace a listing's photo")
def replace_image(
    item_id: int,
    image: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Swap the photo, deleting the previous file so uploads do not accumulate."""
    item = _get_item_or_404(db, item_id)
    _assert_can_modify(item, current_user)

    previous = item.image_url
    item.image_url = save_upload(
        image, "images",
        allowed_extensions=IMAGE_EXTENSIONS,
        max_bytes=MAX_IMAGE_BYTES,
        verify_image=True,
    )
    db.commit()
    db.refresh(item)

    if previous:
        delete_upload(previous)
    return item


@router.put("/{item_id}/status", response_model=LostFoundResponse,
            summary="Mark claimed / returned / closed")
def set_status(
    item_id: int,
    new_status: ItemStatus = Query(..., alias="status"),
    request: Request = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Move a listing through its lifecycle. Closing it removes it from future match
    suggestions, which is what stops resolved cases cluttering the board.
    """
    item = _get_item_or_404(db, item_id)
    _assert_can_modify(item, current_user)

    previous = item.status
    if previous == new_status:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"This listing is already marked {previous.value}",
        )

    item.status = new_status
    write_audit_log(db, current_user, "UPDATE_ITEM_STATUS", "LostFoundItem", item_id,
                    f"{previous.value} -> {new_status.value}", request)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", response_model=MessageResponse, summary="Remove a listing")
def delete_item(
    item_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Deletes the row and its uploaded photo together."""
    item = _get_item_or_404(db, item_id)
    if item.reported_by != current_user.user_id and current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You did not report this item",
        )

    image_url = item.image_url
    write_audit_log(db, current_user, "DELETE", "LostFoundItem", item_id, item.title, request)
    db.delete(item)
    db.commit()

    if image_url:
        delete_upload(image_url)
    return MessageResponse(detail="Listing removed")
