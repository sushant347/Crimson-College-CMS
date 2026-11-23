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
