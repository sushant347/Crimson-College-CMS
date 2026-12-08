"""Campus talent directory, personal submissions and scoped moderation."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.audit import write_audit_log
from app.database import get_db
from app.dependencies import get_current_student_profile, get_current_user, require_min_role
from app.models import StudentProfile, TalentEntry, UserRole
from app.services.campus_events import emit

router = APIRouter(prefix="/talent", tags=["Talent showcase"])
reviewer = require_min_role(UserRole.FACULTY)
admin = require_min_role(UserRole.ADMIN)


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=2, max_length=100)
    skill: str = Field(min_length=2, max_length=60)
    summary: str = Field(min_length=12, max_length=800)
    evidence: str = Field(min_length=12, max_length=2000)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    status: Literal["approved", "declined"]
    feedback: str = Field(min_length=3, max_length=500)


def record(db, user, entry_id, action, request):
    write_audit_log(db, user, action, "TalentEntry", entry_id, None, request)
    db.commit()


def transition(db, conditions, **values):
    result = db.execute(update(TalentEntry).where(*conditions).values(**values))
    if not result.rowcount:
        raise HTTPException(409, "The entry is unavailable or its status has changed.")


@router.post("", status_code=201)
def submit(body: Submission, request: Request, db: Session = Depends(get_db),
           student=Depends(get_current_student_profile), user=Depends(get_current_user)):
    if user.role != UserRole.STUDENT:
        raise HTTPException(403, "A student account is required to submit work.")
    entry = TalentEntry(student_id=student.student_id, **body.model_dump())
    db.add(entry)
    db.flush()
    record(db, user, entry.id, "TALENT_SUBMIT", request)
    return {"id": entry.id, "status": entry.status}


@router.get("")
def browse(view: Literal["directory", "mine", "review"] = "directory",
           q: Annotated[str, Query(max_length=100)] = "", featured: bool = False,
           before: Annotated[int | None, Query(gt=0)] = None,
           db: Session = Depends(get_db), user=Depends(get_current_user)):
    query = select(TalentEntry, StudentProfile.full_name, StudentProfile.department).join(StudentProfile)
    if view == "review":
        if user.role not in (UserRole.ADMIN, UserRole.FACULTY):
            raise HTTPException(403, "Faculty review access required.")
        query = query.where(TalentEntry.status == "pending")
        if user.role == UserRole.FACULTY:
            query = query.where(StudentProfile.department == user.department)
    elif view == "mine":
        query = query.where(StudentProfile.user_id == user.user_id)
    else:
        query = query.where(TalentEntry.status == "approved")
    if featured:
        query = query.where(TalentEntry.featured.is_(True))
    if before:
        query = query.where(TalentEntry.id < before)
    if term := q.strip():
        query = query.where(or_(TalentEntry.skill.icontains(term, autoescape=True),
                                TalentEntry.title.icontains(term, autoescape=True)))
    rows = db.execute(query.order_by(TalentEntry.id.desc()).limit(26)).all()
    items = []
    for entry, name, department in rows[:25]:
        item = {key: getattr(entry, key) for key in ("id", "title", "skill", "summary", "featured", "status")}
        item.update(author=name, department=department)
        if view != "directory":
            item.update(evidence=entry.evidence, feedback=entry.feedback)
        items.append(item)
    return {"items": items, "next": items[-1]["id"] if len(rows) > 25 else None}


@router.post("/{entry_id}/review")
def review(entry_id: int, body: Decision, request: Request, db: Session = Depends(get_db), user=Depends(reviewer)):
    students = select(StudentProfile.student_id).where(StudentProfile.user_id != user.user_id)
    if user.role == UserRole.FACULTY:
        students = students.where(StudentProfile.department == user.department)
    transition(db, [TalentEntry.id == entry_id, TalentEntry.status == "pending",
                    TalentEntry.student_id.in_(students)], status=body.status, feedback=body.feedback,
               reviewer_id=user.user_id)
    if body.status == "approved":
        emit(db, "talent.approved", entry_id, db.get(TalentEntry, entry_id).skill)
    record(db, user, entry_id, "TALENT_" + body.status.upper(), request)
    return {"status": body.status}


@router.post("/{entry_id}/withdraw")
def withdraw(entry_id: int, request: Request, db: Session = Depends(get_db),
             student=Depends(get_current_student_profile), user=Depends(get_current_user)):
    transition(db, [TalentEntry.id == entry_id, TalentEntry.student_id == student.student_id,
                    TalentEntry.status.in_(["approved", "pending"])], status="withdrawn", featured=False)
    record(db, user, entry_id, "TALENT_WITHDRAW", request)
    return {"status": "withdrawn"}


@router.post("/{entry_id}/curate/{action}")
def curate(entry_id: int, action: Literal["feature", "unfeature", "unpublish"], request: Request,
           db: Session = Depends(get_db), user=Depends(admin)):
    transition(db, [TalentEntry.id == entry_id, TalentEntry.status == "approved"],
               featured=action == "feature", status="removed" if action == "unpublish" else "approved")
    record(db, user, entry_id, "TALENT_" + action.upper(), request)
    return {"action": action}
