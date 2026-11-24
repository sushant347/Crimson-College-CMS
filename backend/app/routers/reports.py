"""
PDF report generation.

Every report is streamed rather than written to disk: nothing is persisted, so
there is no temporary file to clean up, no stale copy to leak, and concurrent
requests cannot collide over a shared filename.

``StreamingResponse`` is used with an explicit ``Content-Disposition:
attachment`` header, which is what makes the browser show a Save dialog instead
of rendering the PDF inline.
"""

from __future__ import annotations

import io
from datetime import date, datetime, timedelta
from typing import List, Optional, Sequence, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import case, false, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.dependencies import (
    get_current_student_profile,
    require_admin,
    require_admin_or_faculty,
    require_min_role,
)
from app.models import (
    Attendance,
    AttendanceStatus,
    Complaint,
    Event,
    EventRegistration,
    Result,
    StudentProfile,
    Subject,
    User,
    UserRole,
)
from app.routers.analytics import build_system_summary
from app.services.pdf_service import build_report, build_system_summary_pdf

router = APIRouter(prefix="/reports", tags=["Reports"])

staff_or_above = require_min_role(UserRole.TEACHER)

PRESENT_CASE = case((Attendance.status == AttendanceStatus.PRESENT.value, 1), else_=0)


def _pdf_response(payload: bytes, filename: str) -> StreamingResponse:
    """
    Wrap raw PDF bytes in a download response.

    ``BytesIO`` keeps the document in memory: these reports are a few tens of
    kilobytes, so streaming from RAM is both faster and safer than writing a
    temporary file and hoping something deletes it.
    """
    return StreamingResponse(
        io.BytesIO(payload),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            # Reports are point-in-time snapshots — never let a proxy serve a
            # stale copy of yesterday's figures.
            "Cache-Control": "no-store, must-revalidate",
            # Lets the browser show a progress bar for the download.
            "Content-Length": str(len(payload)),
        },
    )


# ═════════════════════════════════════════════════════════════════════════════
#  SYSTEM SUMMARY  (the administrator's report)
# ═════════════════════════════════════════════════════════════════════════════
