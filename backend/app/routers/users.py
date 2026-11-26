"""User & student-profile administration (Admin / Faculty)."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import false, func, or_, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.database import get_db
from app.dependencies import (
    get_current_student_profile,
    get_current_user,
    require_admin,
    require_admin_or_faculty,
    require_staff,
    write_audit_log,
)
from app.models import StudentProfile, User, UserRole
from app.schemas import (
    MessageResponse,
    StudentProfileResponse,
    StudentProfileUpdate,
    UserCreate,
    UserResponse,
    UserUpdate,
    UserWithProfile,
)

router = APIRouter(prefix="/users", tags=["Users"])


def _scope_by_department(stmt, current_user: User, requested_department: Optional[str]):
    """
    Apply department scoping to a ``User``-based query.

    Admin may filter explicitly by ``requested_department`` (or not filter at
    all). Faculty is always confined to their own department regardless of
    what they ask for — the same rule complaints.py/notices.py apply — and a
    Faculty account with no department set fails closed to nothing. The check
    is against ``users.department`` for staff rows and
    ``student_profiles.department`` for student rows, since the two model
    departments differently, so a department filter reaches both a
    department's staff and its students in one query.
    """
    department = requested_department
    if current_user.role == UserRole.FACULTY:
        if not current_user.department:
            return stmt.where(false())
        department = current_user.department

    if not department:
        return stmt

    return stmt.outerjoin(
        StudentProfile, StudentProfile.user_id == User.user_id
    ).where(
        or_(
            User.department == department,
            StudentProfile.department == department,
        )
    )


@router.get("", response_model=List[UserWithProfile], summary="List users")
def list_users(
    role: Optional[UserRole] = None,
    department: Optional[str] = Query(
        default=None, max_length=80,
        description="Admin only: narrow to one department. Faculty is always "
                    "confined to their own regardless of this value.",
    ),
    is_active: Optional[bool] = None,
    search: Optional[str] = Query(default=None, max_length=100),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=2000),
    response: Response = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_or_faculty),
):
    """
    Admin sees every account and may filter by department. Faculty is
    confined to their own department — the same rule complaints.py/notices.py
    apply. Role and department filters combine (AND), so an Admin can ask for
    e.g. ``department=BCA&role=Student`` to see one department's students, or
    ``department=BCA&role=Teacher`` for that department's teachers.
    """
    stmt = select(User)
    stmt = _scope_by_department(stmt, current_user, department)

    if role is not None:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    if search:
        # Names matter more than addresses to whoever is looking someone up, so
        # search covers both rather than making them guess the local part.
        stmt = stmt.where(
            User.email.ilike(f"%{search}%") | User.full_name.ilike(f"%{search}%")
        )
    # The list remains a JSON array for backwards compatibility. The exact
    # matching total travels in a response header so a paginated UI can decide
    # whether another page exists without downloading every account.
    total = int(db.execute(stmt.with_only_columns(func.count(User.user_id)).order_by(None))
                .scalar_one() or 0)
    response.headers["X-Total-Count"] = str(total)

    stmt = stmt.order_by(User.created_at.desc(), User.user_id.desc()).offset(skip).limit(limit)
    return db.execute(stmt).scalars().all()


@router.get("/role-counts", summary="Account counts per role (Faculty / Admin)")
def user_role_counts(
    department: Optional[str] = Query(default=None, max_length=80),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_or_faculty),
):
    """
    Totals per role, independent of any list filter or page size.

    This is what the summary cards on the User management screen read.
    Computing them from an already-filtered, already-paginated page of rows
    is what made the Teacher/Faculty/Admin cards read 0 the moment the Role
    filter was set to Student — the other roles were simply never fetched.
    A single ``GROUP BY`` gives every card its true count in one query.
    """
    stmt = select(User.role, func.count(User.user_id))
    stmt = _scope_by_department(stmt, current_user, department)
    stmt = stmt.group_by(User.role)

    counts = {r.value: 0 for r in UserRole}
    for role, count in db.execute(stmt).all():
        counts[role.value if hasattr(role, "value") else str(role)] = int(count)
    return counts


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED,
             summary="Create a user (Admin)")
def create_user(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    email = payload.email.lower().strip()
    if db.execute(select(User).where(User.email == email)).scalar_one_or_none():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    # `users.department` scopes a *staff* member to a programme. A student's
    # department belongs on their profile, and duplicating it here would give
    # the two rows a way to disagree.
    staff_department = (
        payload.department
        if payload.role in (UserRole.TEACHER, UserRole.FACULTY)
        else None
    )
    user = User(email=email, password_hash=hash_password(payload.password),
                role=payload.role, is_active=True,
                full_name=payload.full_name, department=staff_department)
    db.add(user)
    db.flush()

    if payload.role == UserRole.STUDENT and payload.roll_no and payload.full_name:
        db.add(StudentProfile(
            user_id=user.user_id, roll_no=payload.roll_no, full_name=payload.full_name,
            semester=payload.semester or 1, department=payload.department or "General",
            phone=payload.phone,
        ))

    write_audit_log(db, admin, "CREATE", "User", user.user_id, f"role={payload.role.value}", request)
    db.commit()
    db.refresh(user)
    return user


@router.get("/teachers", response_model=List[UserResponse], summary="List teachers")
def list_teachers(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """Available to any authenticated user — needed to populate subject forms."""
    return db.execute(
        select(User)
        .where(User.role.in_([UserRole.TEACHER, UserRole.FACULTY]), User.is_active.is_(True))
        .order_by(User.email)
    ).scalars().all()


@router.get("/students", response_model=List[StudentProfileResponse],
            summary="List student profiles (Teacher / Faculty / Admin)")
def list_students(
    department: Optional[str] = None,
    semester: Optional[int] = Query(default=None, ge=1, le=8),
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff),
):
    """
    Roll numbers, phone numbers and full names for every matching student —
    PII a plain Student has no business reading about their classmates, so
    this now requires staff. Teacher/Faculty are further confined to their
    own department, the same rule complaints.py/notices.py apply; a staff
    account with no department set fails closed to nothing. Admin is
    unrestricted.
    """
    stmt = select(StudentProfile)
    if current_user.role in (UserRole.TEACHER, UserRole.FACULTY):
        if not current_user.department:
            stmt = stmt.where(false())
        else:
            stmt = stmt.where(StudentProfile.department == current_user.department)
    if department:
        stmt = stmt.where(StudentProfile.department == department)
    if semester:
        stmt = stmt.where(StudentProfile.semester == semester)
    if search:
        stmt = stmt.where(
            StudentProfile.full_name.ilike(f"%{search}%")
            | StudentProfile.roll_no.ilike(f"%{search}%")
        )
    return db.execute(stmt.order_by(StudentProfile.roll_no)).scalars().all()


@router.get("/me/profile", response_model=StudentProfileResponse, summary="My student profile")
def my_profile(profile: StudentProfile = Depends(get_current_student_profile)):
    return profile


@router.put("/me/profile", response_model=StudentProfileResponse, summary="Update my profile")
def update_my_profile(
    payload: StudentProfileUpdate,
    db: Session = Depends(get_db),
    profile: StudentProfile = Depends(get_current_student_profile),
):
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    return profile


@router.get("/{user_id}", response_model=UserWithProfile, summary="Get one user")
def get_user(user_id: int, db: Session = Depends(get_db),
             current_user: User = Depends(require_admin_or_faculty)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")

    if current_user.role == UserRole.FACULTY:
        target_department = user.department or (
            user.student_profile.department if user.student_profile else None
        )
        if not current_user.department or target_department != current_user.department:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This user is outside your department",
            )
    return user


@router.put("/{user_id}", response_model=UserResponse, summary="Update a user (Admin)")
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")

    # An admin must not be able to lock themselves out of the system.
    if user.user_id == admin.user_id and payload.is_active is False:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot deactivate your own account")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(user, field, value)

    write_audit_log(db, admin, "UPDATE", "User", user_id, None, request)
    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", response_model=MessageResponse, summary="Delete a user (Admin)")
def delete_user(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if user.user_id == admin.user_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot delete your own account")

    # Guard against removing the last remaining administrator.
    if user.role == UserRole.ADMIN:
        admin_count = db.execute(
            select(func.count()).select_from(User).where(
                User.role == UserRole.ADMIN, User.is_active.is_(True)
            )
        ).scalar_one()
        if admin_count <= 1:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "Cannot delete the last active administrator")

    write_audit_log(db, admin, "DELETE", "User", user_id, user.email, request)
    db.delete(user)   # cascades remove the profile and its dependent records
    db.commit()
    return MessageResponse(detail="User deleted")
