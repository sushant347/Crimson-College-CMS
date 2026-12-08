"""Administrator workspace for navigation, feature flags and campus automations."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit_log
from app.core.config import settings
from app.database import get_db
from app.dependencies import get_current_user, require_min_role
from app.models import AutomationJob, CmsRevision, ComplaintCategory, UserRole
from app.services.campus_config import Appearance, Configuration, DEFAULTS, ROUTES, StrictModel, latest, visible_menu, with_appearance

router = APIRouter(prefix="/cms", tags=["Campus CMS"])
admin = require_min_role(UserRole.ADMIN)


class Version(StrictModel):
    expected_version: int = Field(ge=0)


class Draft(Version):
    document: Configuration


def describe(row):
    return {"id": row.id, "state": row.state, "created_at": row.created_at, "actor_id": row.actor_id}


@router.get("/appearance", response_model=Appearance)
def appearance(db: Session = Depends(get_db)):
    live = latest(db, published=True)
    return with_appearance(live.document if live else DEFAULTS)["appearance"]


@router.get("/navigation")
def navigation(db: Session = Depends(get_db), user=Depends(get_current_user)):
    live = latest(db, published=True)
    return visible_menu(live.document if live else DEFAULTS, user.role.value)


@router.get("/workspace")
def workspace(db: Session = Depends(get_db), user=Depends(admin)):
    head, live = latest(db), latest(db, published=True)
    history = db.scalars(select(CmsRevision).where(CmsRevision.state == "published")
                         .order_by(CmsRevision.id.desc()).limit(50))
    return {"version": head.id if head else 0, "live": live.id if live else 0,
            "document": with_appearance(head.document if head else DEFAULTS), "history": [describe(row) for row in history],
            "routes": sorted(ROUTES), "categories": [c.value for c in ComplaintCategory],
            "peer_approval": settings.CMS_REQUIRE_PEER_APPROVAL,
            "own_draft": bool(head and head.state == "draft" and user.user_id == head.actor_id),
            "live_document": with_appearance(live.document if live else DEFAULTS),
            "webhook_available": bool(settings.CMS_WEBHOOK_URL)}


@router.post("/preview/{role}")
def preview(role: UserRole, document: Configuration, user=Depends(admin)):
    return visible_menu(document.model_dump(), role.value)


def append(db, request, user, expected, state, document, detail):
    row = CmsRevision(id=expected + 1, actor_id=user.user_id, state=state, document=document)
    db.add(row)
    try:
        write_audit_log(db, user, "CMS_" + state.upper(), "CmsRevision", row.id, detail, request)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Another admin changed the workspace. Reload before saving.")
    return describe(row)


def require_version(db, expected):
    head = latest(db)
    if (head.id if head else 0) != expected:
        raise HTTPException(409, "The workspace has changed. Reload to see the latest revision.")
    return head


@router.put("/draft")
def draft(payload: Draft, request: Request, db: Session = Depends(get_db), user=Depends(admin)):
    head = require_version(db, payload.expected_version)
    document = payload.document.model_dump()
    if "appearance" not in payload.document.model_fields_set and head:
        document["appearance"] = with_appearance(head.document)["appearance"]
    return append(db, request, user, payload.expected_version, "draft", document, "Saved draft")


def check_actions(document):
    if not settings.CMS_WEBHOOK_URL and any(rule["action"] == "webhook" for rule in document["rules"]):
        raise HTTPException(422, "Configure the campus HTTPS webhook receiver before enabling this action.")


@router.post("/publish")
def publish(payload: Version, request: Request, db: Session = Depends(get_db), user=Depends(admin)):
    head = require_version(db, payload.expected_version)
    if not head or head.state != "draft":
        raise HTTPException(409, "Save a draft before publishing.")
    if settings.CMS_REQUIRE_PEER_APPROVAL and user.user_id == head.actor_id:
        raise HTTPException(403, "A different administrator must publish this draft.")
    check_actions(head.document)
    return append(db, request, user, head.id, "published", head.document, f"Published draft {head.id}")


@router.post("/rollback/{version}")
def rollback(version: int, payload: Version, request: Request, db: Session = Depends(get_db), user=Depends(admin)):
    require_version(db, payload.expected_version)
    target = db.get(CmsRevision, version)
    if version != 0 and (not target or target.state != "published"):
        raise HTTPException(404, "Published version not found.")
    document = target.document if target else DEFAULTS
    check_actions(document)
    if settings.CMS_REQUIRE_PEER_APPROVAL:
        return append(db, request, user, payload.expected_version, "draft", document, f"Proposed restore of version {version}")
    return append(db, request, user, payload.expected_version, "published", document, f"Restored version {version}")


@router.get("/jobs")
def jobs(before: int | None = None, db: Session = Depends(get_db), user=Depends(admin)):
    query = select(AutomationJob)
    if before is not None:
        query = query.where(AutomationJob.id < before)
    rows = db.scalars(query.order_by(AutomationJob.id.desc()).limit(50))
    return [{k: getattr(row, k) for k in ("id", "revision_id", "event", "entity_id", "rule_name",
                                           "action", "message", "status", "created_at")} for row in rows]


@router.post("/jobs/{job_id}/complete")
def complete(job_id: int, request: Request, db: Session = Depends(get_db), user=Depends(admin)):
    result = db.execute(update(AutomationJob).where(AutomationJob.id == job_id,
                        AutomationJob.status == "open").values(status="done"))
    if not result.rowcount:
        raise HTTPException(409, "This task is no longer open.")
    write_audit_log(db, user, "CMS_COMPLETE", "AutomationJob", job_id, "Completed review", request)
    db.commit()
    return {"status": "done"}
